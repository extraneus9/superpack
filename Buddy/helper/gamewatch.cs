// Buddy's game guard: tells the buddy when a game is open so NOTHING is drawn over it.
// stdout: "game 1 <reason>" when a game opens, "game 0" when the last one closes. Re-sent every 30 s as a heartbeat.
// A game counts as open when ANY of these is true (checked every second, read-only, nothing injected):
//   1. Windows says a full-screen app / Direct3D game / presentation is running (SHQueryUserNotificationState)
//   2. the foreground window covers its whole monitor (borderless full-screen games)
//   3. a known game process is running (Rainbow Six etc.), or any exe living in a game library folder
//      (Steam steamapps\common, Ubisoft games, Epic, EA, Riot, Battle.net, Xbox) — even when alt-tabbed
// Exits when stdin closes (= the buddy is gone).
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;

static class GameWatch {
  [DllImport("shell32.dll")] static extern int SHQueryUserNotificationState(out int state);
  [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] static extern IntPtr GetShellWindow();
  [DllImport("user32.dll")] static extern IntPtr GetDesktopWindow();
  [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] static extern IntPtr MonitorFromWindow(IntPtr h, uint flags);
  [DllImport("user32.dll")] static extern bool GetMonitorInfo(IntPtr m, ref MONITORINFO mi);
  [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetClassName(IntPtr h, StringBuilder sb, int n);
  [DllImport("kernel32.dll")] static extern IntPtr OpenProcess(uint access, bool inherit, uint pid);
  [DllImport("kernel32.dll")] static extern bool CloseHandle(IntPtr h);
  [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool QueryFullProcessImageName(IntPtr h, int flags, StringBuilder sb, ref int size);
  struct RECT { public int L, T, R, B; }
  [StructLayout(LayoutKind.Sequential)] struct MONITORINFO { public int cbSize; public RECT rcMonitor, rcWork; public uint dwFlags; }

  // Known games by process name (lower case, no .exe). Rainbow Six first.
  static readonly HashSet<string> GAMES = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
    "RainbowSix", "RainbowSix_BE", "RainbowSix_Vulkan", "RainbowSixGame", "RainbowSix_Vulkan_BE",
    "VALORANT-Win64-Shipping", "cs2", "csgo", "FortniteClient-Win64-Shipping", "r5apex", "r5apex_dx12",
    "cod", "ModernWarfare", "BlackOps6", "GTA5", "GTA5_Enhanced", "RDR2", "Overwatch", "LeagueofLegends",
    "League of Legends", "RocketLeague", "eldenring", "Minecraft.Windows", "javaw_minecraft", "TslGame",
    "EscapeFromTarkov", "dota2", "bf2042", "bf6", "XDefiant", "TheFinals", "Discovery", "MarvelRivals",
    "Marvel-Win64-Shipping", "witcher3", "Cyberpunk2077", "FC25", "FC26", "NBA2K25", "NBA2K26", "deadlock",
  };
  // Folders where only games live. Anything running from here = a game.
  static readonly string[] LIBS = {
    @"\steamapps\common\", @"\ubisoft game launcher\games\", @"\ubisoft\games\", @"\epic games\",
    @"\ea games\", @"\electronic arts\", @"\riot games\", @"\battle.net\", @"\xboxgames\", @"\windowsapps\microsoft.minecraft",
  };
  // Things that live in those folders but are NOT games (never block on them).
  static readonly HashSet<string> NOT_GAMES = new HashSet<string>(StringComparer.OrdinalIgnoreCase) {
    "wallpaper32", "wallpaper64", "webwallpaper32", "ui32", "steam", "steamwebhelper", "steamservice",
    "EpicGamesLauncher", "EpicWebHelper", "EADesktop", "EABackgroundService", "EALauncher", "EALocalHostSvc",
    "RiotClientServices", "RiotClientUx", "RiotClientUxRender", "RiotClientCrashHandler", "Battle.net", "Agent",
    "upc", "UbisoftGameLauncher", "UbisoftConnect", "UplayWebCore", "UplayService", "CrashReporter",
    "UnityCrashHandler64", "UnityCrashHandler32", "CrashReportClient", "vc_redist.x64", "vc_redist.x86", "DXSETUP",
    "BEService", "BEService_x64", "EasyAntiCheat", "EasyAntiCheat_EOS", "vgc", "vgtray",
  };

  static volatile bool quit = false;

  static string ImagePath(uint pid) {
    IntPtr h = OpenProcess(0x1000, false, pid); // PROCESS_QUERY_LIMITED_INFORMATION
    if (h == IntPtr.Zero) return null;
    try { var sb = new StringBuilder(1024); int n = sb.Capacity; return QueryFullProcessImageName(h, 0, sb, ref n) ? sb.ToString() : null; }
    finally { CloseHandle(h); }
  }

  [DllImport("psapi.dll")] static extern bool EnumProcesses(uint[] ids, int size, out int needed);

  // Light on the PC: each running program is looked at ONCE (name + folder); after that a second's check
  // only lists process ids, which costs next to nothing.
  static readonly Dictionary<uint, string> seen = new Dictionary<uint, string>();   // pid -> game name, or "" if not a game

  static string Classify(uint pid) {
    string path = ImagePath(pid), name = null;
    if (path != null) name = Path.GetFileNameWithoutExtension(path);
    else { try { using (var p = Process.GetProcessById((int)pid)) name = p.ProcessName; } catch { } }  // protected (anti-cheat) games
    if (name == null) return "";
    if (GAMES.Contains(name)) return name;
    if (path != null && !NOT_GAMES.Contains(name)) {
      string low = path.ToLowerInvariant();
      foreach (var lib in LIBS) if (low.Contains(lib)) return name;
    }
    return "";
  }

  static string GameProcess() {
    var ids = new uint[4096]; int needed;
    if (!EnumProcesses(ids, ids.Length * 4, out needed)) return null;
    int n = needed / 4;
    var alive = new HashSet<uint>();
    string hit = null;
    for (int i = 0; i < n; i++) {
      uint pid = ids[i]; if (pid == 0) continue;
      alive.Add(pid);
      string g;
      if (!seen.TryGetValue(pid, out g)) { g = Classify(pid); seen[pid] = g; }
      if (hit == null && g != "") hit = g;
    }
    if (seen.Count > alive.Count) {                      // forget closed programs (pids get reused)
      var dead = new List<uint>(); foreach (var k in seen.Keys) if (!alive.Contains(k)) dead.Add(k);
      foreach (var k in dead) seen.Remove(k);
    }
    return hit;
  }

  static string FullScreenForeground() {
    IntPtr fg = GetForegroundWindow();
    if (fg == IntPtr.Zero || fg == GetShellWindow() || fg == GetDesktopWindow()) return null;
    var cls = new StringBuilder(256); GetClassName(fg, cls, 256);
    string c = cls.ToString();
    if (c == "Progman" || c == "WorkerW" || c == "Shell_TrayWnd") return null; // desktop / taskbar
    RECT r; if (!GetWindowRect(fg, out r)) return null;
    var mi = new MONITORINFO(); mi.cbSize = Marshal.SizeOf(typeof(MONITORINFO));
    if (!GetMonitorInfo(MonitorFromWindow(fg, 2), ref mi)) return null;
    var m = mi.rcMonitor;
    if (r.L <= m.L && r.T <= m.T && r.R >= m.R && r.B >= m.B) {
      uint pid; GetWindowThreadProcessId(fg, out pid);
      string path = ImagePath(pid);
      string name = path != null ? Path.GetFileNameWithoutExtension(path) : "?";
      // full-screen browsers / video players / editors are not games: let notifications through for those
      string[] work = { "chrome", "brave", "msedge", "firefox", "vlc", "the player", "resolve", "explorer", "claude", "code", "ApplicationFrameHost" };
      foreach (var w in work) if (string.Equals(name, w, StringComparison.OrdinalIgnoreCase)) return null;
      return "fullscreen:" + name;
    }
    return null;
  }

  static string Check() {
    string g = GameProcess();
    if (g != null) return "process:" + g;
    int st; if (SHQueryUserNotificationState(out st) == 0 && st == 3) return "d3d-fullscreen"; // QUNS_RUNNING_D3D_FULL_SCREEN
    return FullScreenForeground();
  }

  static void Main(string[] args) {
    if (args.Length > 0 && args[0] == "--once") { string r = Check(); Console.WriteLine(r == null ? "game 0" : "game 1 " + r); return; }
    var reader = new Thread(() => { try { while (Console.In.ReadLine() != null) { } } catch { } quit = true; });
    reader.IsBackground = true; reader.Start();
    string last = "unset"; DateTime beat = DateTime.MinValue;
    while (!quit) {
      string r = null;
      try { r = Check(); } catch { }
      string line = r == null ? "game 0" : "game 1 " + r;
      bool changed = (r == null) != (last == "game 0") || last == "unset";
      if (changed || (DateTime.UtcNow - beat).TotalSeconds > 30) {
        try { Console.WriteLine(line); Console.Out.Flush(); } catch { return; }
        last = line; beat = DateTime.UtcNow;
      }
      Thread.Sleep(1000);
    }
  }
}
