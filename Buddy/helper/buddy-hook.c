/* Buddy hook for macOS (the Windows one is buddy-hook.cs): Claude Code runs it on session events so the desktop
 * buddy knows what each session is doing.
 * Usage (written into ~/.claude/settings.json by Buddy's "Connect to Claude"):  buddy-hook <working|asking|done|end>
 * Writes ~/.claude/crab/sessions/<session_id>.json. Never blocks Claude: silent, always exits 0, gives up after 3 s.
 * Build: clang -O2 -o buddy-hook buddy-hook.c */
#include <ctype.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <sys/time.h>
#include <unistd.h>

#define CAP (4 * 1024 * 1024)

static void bail(int sig) { (void)sig; _exit(0); }

/* ---------------------------------------------------------------- tiny JSON reader (top-level string fields) */
static const char *skip_ws(const char *p, const char *e) { while (p < e && isspace((unsigned char)*p)) p++; return p; }

static const char *skip_string(const char *p, const char *e) {   /* p at opening quote -> just past closing quote */
    p++;
    while (p < e) {
        if (*p == '\\') { p += 2; continue; }
        if (*p == '"') return p + 1;
        p++;
    }
    return e;
}

static const char *skip_value(const char *p, const char *e) {
    p = skip_ws(p, e);
    if (p >= e) return e;
    if (*p == '"') return skip_string(p, e);
    if (*p == '{' || *p == '[') {
        int depth = 0;
        while (p < e) {
            if (*p == '"') { p = skip_string(p, e); continue; }
            if (*p == '{' || *p == '[') depth++;
            else if (*p == '}' || *p == ']') { depth--; if (depth == 0) return p + 1; }
            p++;
        }
        return e;
    }
    while (p < e && *p != ',' && *p != '}' && *p != ']') p++;     /* number, true, false, null */
    return p;
}

static void put_utf8(char **o, char *oe, unsigned cp) {
    char b[4]; int n;
    if (cp < 0x80) { b[0] = (char)cp; n = 1; }
    else if (cp < 0x800) { b[0] = (char)(0xC0 | (cp >> 6)); b[1] = (char)(0x80 | (cp & 0x3F)); n = 2; }
    else if (cp < 0x10000) { b[0] = (char)(0xE0 | (cp >> 12)); b[1] = (char)(0x80 | ((cp >> 6) & 0x3F)); b[2] = (char)(0x80 | (cp & 0x3F)); n = 3; }
    else { b[0] = (char)(0xF0 | (cp >> 18)); b[1] = (char)(0x80 | ((cp >> 12) & 0x3F)); b[2] = (char)(0x80 | ((cp >> 6) & 0x3F)); b[3] = (char)(0x80 | (cp & 0x3F)); n = 4; }
    if (*o + n < oe) { memcpy(*o, b, n); *o += n; }
}

static unsigned hex4(const char *p) {
    unsigned v = 0;
    for (int i = 0; i < 4; i++) {
        char c = p[i]; v <<= 4;
        if (c >= '0' && c <= '9') v |= c - '0';
        else if (c >= 'a' && c <= 'f') v |= c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') v |= c - 'A' + 10;
    }
    return v;
}

/* decode the JSON string at p (opening quote) into out (UTF-8, NUL-terminated) */
static void decode_string(const char *p, const char *e, char *out, size_t cap) {
    char *o = out, *oe = out + cap - 1;
    p++;
    while (p < e && *p != '"') {
        if (*p == '\\' && p + 1 < e) {
            char c = p[1]; p += 2;
            switch (c) {
                case 'n': c = '\n'; break; case 't': c = '\t'; break; case 'r': c = '\r'; break;
                case 'b': c = '\b'; break; case 'f': c = '\f'; break;
                case 'u':
                    if (p + 4 <= e) {
                        unsigned cp = hex4(p); p += 4;
                        if (cp >= 0xD800 && cp < 0xDC00 && p + 6 <= e && p[0] == '\\' && p[1] == 'u') {
                            unsigned lo = hex4(p + 2);
                            if (lo >= 0xDC00 && lo < 0xE000) { cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00); p += 6; }
                        }
                        put_utf8(&o, oe, cp);
                    }
                    continue;
                default: break;                               /* \" \\ \/ */
            }
            if (o < oe) *o++ = c;
            continue;
        }
        if (o < oe) *o++ = *p;
        p++;
    }
    *o = 0;
}

/* value of a top-level string field, or "" */
static void field(const char *buf, size_t len, const char *key, char *out, size_t cap) {
    const char *p = buf, *e = buf + len;
    out[0] = 0;
    p = skip_ws(p, e);
    if (p >= e || *p != '{') return;
    p++;
    size_t kl = strlen(key);
    while (p < e) {
        p = skip_ws(p, e);
        if (p >= e || *p == '}') return;
        if (*p == ',') { p++; continue; }
        if (*p != '"') return;
        const char *k = p + 1, *ke = skip_string(p, e) - 1;
        p = skip_ws(ke + 1, e);
        if (p >= e || *p != ':') return;
        p = skip_ws(p + 1, e);
        if ((size_t)(ke - k) == kl && memcmp(k, key, kl) == 0) {
            if (p < e && *p == '"') decode_string(p, e, out, cap);
            return;
        }
        p = skip_value(p, e);
    }
}

/* ---------------------------------------------------------------- text helpers */
static void json_escape(FILE *f, const char *s) {
    fputc('"', f);
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') { fputc('\\', f); fputc(c, f); }
        else if (c == '\n') fputs("\\n", f);
        else if (c == '\r') fputs("\\r", f);
        else if (c == '\t') fputs("\\t", f);
        else if (c < 0x20) fprintf(f, "\\u%04x", c);
        else fputc(c, f);
    }
    fputc('"', f);
}

static int is_name(char c) { return isalnum((unsigned char)c) || c == '_' || c == '-'; }

/* drop <tag ...>...</tag> blocks, then any other <...>, squeeze spaces, trim, keep 48 characters */
static void clean_prompt(const char *in, char *out, size_t cap) {
    size_t n = strlen(in);
    char *a = malloc(n + 1), *b = malloc(n + 1);
    if (!a || !b) { out[0] = 0; free(a); free(b); return; }
    size_t j = 0;
    for (size_t i = 0; i < n;) {
        if (in[i] == '<' && i + 1 < n && is_name(in[i + 1])) {
            size_t ns = i + 1, ne = ns;
            while (ne < n && is_name(in[ne])) ne++;
            const char *gt = memchr(in + ne, '>', n - ne);
            if (gt) {
                char close[80];
                size_t nl = ne - ns;
                if (nl < sizeof(close) - 4) {
                    close[0] = '<'; close[1] = '/'; memcpy(close + 2, in + ns, nl); close[2 + nl] = '>'; close[3 + nl] = 0;
                    const char *end = strstr(gt + 1, close);
                    if (end) { a[j++] = ' '; i = (size_t)(end - in) + nl + 3; continue; }
                }
            }
        }
        a[j++] = in[i++];
    }
    a[j] = 0;
    j = 0;
    for (size_t i = 0; a[i];) {
        if (a[i] == '<') {
            char *gt = strchr(a + i, '>');
            if (gt) { b[j++] = ' '; i = (size_t)(gt - a) + 1; continue; }
        }
        b[j++] = a[i++];
    }
    b[j] = 0;
    size_t o = 0, chars = 0; int space = 0;
    for (size_t i = 0; b[i] && o < cap - 1; i++) {
        unsigned char c = (unsigned char)b[i];
        if (isspace(c)) { space = 1; continue; }
        if ((c & 0xC0) != 0x80) {                             /* start of a character */
            if (space && o > 0) { if (chars >= 48 || o >= cap - 2) break; out[o++] = ' '; chars++; }
            if (chars >= 48) break;
            chars++;
        }
        space = 0;
        out[o++] = (char)c;
    }
    while (o > 0 && out[o - 1] == ' ') o--;
    out[o] = 0;
    free(a); free(b);
}

static void lower(char *s) { for (; *s; s++) *s = (char)tolower((unsigned char)*s); }

static char *read_all(FILE *f, size_t *len) {
    char *buf = malloc(CAP + 1);
    if (!buf) return NULL;
    size_t n = 0, r;
    while (n < CAP && (r = fread(buf + n, 1, CAP - n, f)) > 0) n += r;
    buf[n] = 0; *len = n;
    return buf;
}

int main(int argc, char **argv) {
    signal(SIGALRM, bail);
    alarm(3);
    const char *state = argc > 1 ? argv[1] : "working";
    size_t len = 0;
    char *in = read_all(stdin, &len);
    if (!in) return 0;

    static char sid[256], id[256], event[128], msg[4096], prompt[CAP / 4], cwd[4096];
    field(in, len, "session_id", sid, sizeof sid);
    field(in, len, "hook_event_name", event, sizeof event);
    field(in, len, "message", msg, sizeof msg);
    field(in, len, "prompt", prompt, sizeof prompt);
    field(in, len, "cwd", cwd, sizeof cwd);
    size_t k = 0;
    for (char *p = sid; *p && k < sizeof id - 1; p++) if (is_name(*p)) id[k++] = *p;
    id[k] = 0;
    if (!id[0]) strcpy(id, "unknown");

    const char *home = getenv("HOME");
    if (!home || !*home) return 0;
    char dir[4096], file[4352], tmp[4400];
    snprintf(dir, sizeof dir, "%s/.claude", home); mkdir(dir, 0755);
    snprintf(dir, sizeof dir, "%s/.claude/crab", home); mkdir(dir, 0755);
    snprintf(dir, sizeof dir, "%s/.claude/crab/sessions", home); mkdir(dir, 0755);
    snprintf(file, sizeof file, "%s/%s.json", dir, id);
    if (strcmp(state, "end") == 0) { unlink(file); return 0; }

    /* Notification fires for several reasons; only "needs input / permission" ones mean asking */
    if (strcmp(state, "asking") == 0 && strcmp(event, "Notification") == 0 && msg[0]) {
        lower(msg);
        if (!strstr(msg, "permission") && !strstr(msg, "input") && !strstr(msg, "waiting") &&
            !strstr(msg, "question") && !strstr(msg, "approve")) return 0;
    }

    static char label[512], folder[1024];
    FILE *pf = fopen(file, "rb");
    if (pf) {
        size_t pl = 0; char *prev = read_all(pf, &pl); fclose(pf);
        if (prev) { field(prev, pl, "label", label, sizeof label); field(prev, pl, "folder", folder, sizeof folder); free(prev); }
    }
    if (prompt[0] && !label[0]) clean_prompt(prompt, label, sizeof label);
    if (cwd[0]) {
        size_t n = strlen(cwd);
        while (n > 1 && (cwd[n - 1] == '/' || cwd[n - 1] == '\\')) cwd[--n] = 0;
        const char *base = strrchr(cwd, '/');
        snprintf(folder, sizeof folder, "%s", base ? base + 1 : cwd);
    }

    struct timeval tv; gettimeofday(&tv, NULL);
    long long ms = (long long)tv.tv_sec * 1000 + tv.tv_usec / 1000;
    snprintf(tmp, sizeof tmp, "%s.tmp", file);
    FILE *f = fopen(tmp, "wb");
    if (!f) return 0;
    fputs("{\"id\":", f); json_escape(f, id);
    fputs(",\"state\":", f); json_escape(f, state);
    fputs(",\"label\":", f); json_escape(f, label);
    fputs(",\"folder\":", f); json_escape(f, folder);
    fprintf(f, ",\"t\":%lld}", ms);
    fclose(f);
    rename(tmp, file);
    return 0;
}
