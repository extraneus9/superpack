// Buddy hook: Claude Code runs this on session events so the desktop buddy knows what each session is doing.
// Usage (written into ~/.claude/settings.json by Buddy's "Connect to Claude"):  buddy-hook.exe <working|asking|done|end>
// Writes ~/.claude/crab/sessions/<session_id>.json. Never blocks Claude: silent, always exits 0, gives up after 3 s.
using System;
using System.Collections.Generic;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

class BuddyHook {
    static int Main(string[] args) {
        var t = new Thread(() => Run(args.Length > 0 ? args[0] : "working"));
        t.IsBackground = true; t.Start();
        t.Join(3000);
        return 0;
    }

    static string S(Dictionary<string, object> d, string k) {
        object v; return d != null && d.TryGetValue(k, out v) && v != null ? v.ToString() : "";
    }

    static void Run(string state) {
        try {
            var stdin = new StreamReader(Console.OpenStandardInput(), Encoding.UTF8).ReadToEnd();
            var js = new JavaScriptSerializer();
            var ev = string.IsNullOrWhiteSpace(stdin) ? new Dictionary<string, object>() : js.Deserialize<Dictionary<string, object>>(stdin);
            var id = Regex.Replace(S(ev, "session_id"), @"[^\w-]", "");
            if (id == "") id = "unknown";
            var home = Environment.GetEnvironmentVariable("USERPROFILE");
            if (string.IsNullOrEmpty(home)) home = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
            var dir = Path.Combine(home, ".claude", "crab", "sessions");
            Directory.CreateDirectory(dir);
            var file = Path.Combine(dir, id + ".json");
            if (state == "end") { try { File.Delete(file); } catch { } return; }
            Dictionary<string, object> prev = null;
            try { prev = js.Deserialize<Dictionary<string, object>>(File.ReadAllText(file, Encoding.UTF8)); } catch { }
            // Notification fires for several reasons; only "needs input / permission" ones mean asking.
            if (state == "asking" && S(ev, "hook_event_name") == "Notification") {
                var msg = S(ev, "message").ToLowerInvariant();
                if (msg != "" && !Regex.IsMatch(msg, "permission|input|waiting|question|approve")) return;
            }
            var label = S(prev, "label");
            var prompt = S(ev, "prompt");
            if (prompt != "" && label == "") {
                var clean = Regex.Replace(prompt, @"<([\w-]+)[^>]*>[\s\S]*?</\1>", " ");
                clean = Regex.Replace(Regex.Replace(clean, "<[^>]+>", " "), @"\s+", " ").Trim();
                if (clean != "") label = clean.Length > 48 ? clean.Substring(0, 48) : clean;
            }
            var cwd = S(ev, "cwd");
            var folder = cwd != "" ? Path.GetFileName(cwd.TrimEnd('\\', '/')) : S(prev, "folder");
            var outd = new Dictionary<string, object> {
                { "id", id }, { "state", state }, { "label", label }, { "folder", folder },
                { "t", (long)(DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalMilliseconds }
            };
            var tmp = file + ".tmp";
            File.WriteAllText(tmp, js.Serialize(outd), new UTF8Encoding(false));
            if (File.Exists(file)) File.Delete(file);
            File.Move(tmp, file);
        } catch { }
    }
}
