// Buddy's crash safety. Runs the buddy (Buddy.exe --pet --child) and brings it back if it crashes or freezes.
// A normal quit (exit code 0) ends both. Usage: buddy-keeper.exe <path to Buddy.exe>
using System;
using System.Diagnostics;
using System.IO;
using System.Text.RegularExpressions;
using System.Threading;
using System.Collections.Generic;

class BuddyKeeper {
    static string Home() {
        var h = Environment.GetEnvironmentVariable("USERPROFILE");
        if (string.IsNullOrEmpty(h)) h = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        return Path.Combine(h, ".claude", "crab");
    }

    static void Log(string msg) {
        try { File.AppendAllText(Path.Combine(Home(), "crab-error.log"), DateTime.Now.ToString("ddd MMM d HH:mm:ss yyyy") + " keeper: " + msg + "\n"); } catch { }
    }

    static double BeatAge() {   // seconds since the buddy last wrote its position (it does several times a second)
        try {
            var txt = File.ReadAllText(Path.Combine(Home(), "friends", "pos-0.json"));
            var m = Regex.Match(txt, "\"t\":\\s*([0-9.]+)");
            if (!m.Success) return -1;
            double t = double.Parse(m.Groups[1].Value, System.Globalization.CultureInfo.InvariantCulture);
            return (DateTime.UtcNow - new DateTime(1970, 1, 1)).TotalSeconds - t;
        } catch { return -1; }
    }

    static int Main(string[] args) {
        if (args.Length < 1) return 1;
        bool fresh;
        using (var mx = new Mutex(false, "Local\\BuddyKeeper", out fresh)) {
            if (!fresh) return 0;                         // a keeper is already looking after the buddy
            var crashes = new List<DateTime>();
            while (true) {
                var psi = new ProcessStartInfo(args[0], "--pet --child") { UseShellExecute = false, CreateNoWindow = true,
                    WorkingDirectory = Path.GetDirectoryName(args[0]) };
                Process p;
                try { p = Process.Start(psi); } catch (Exception e) { Log("can't start buddy: " + e.Message); return 1; }
                var started = DateTime.UtcNow; int stale = 0; bool frozen = false;
                while (!p.WaitForExit(10000)) {
                    double age = BeatAge();
                    if ((DateTime.UtcNow - started).TotalSeconds > 45 && age > 60) {
                        if (++stale >= 2) {                // twice in a row: really frozen, not just waking from sleep
                            Log("buddy frozen (" + (int)age + " s without a heartbeat), restarting");
                            try { p.Kill(); p.WaitForExit(5000); } catch { }
                            frozen = true; break;
                        }
                    } else stale = 0;
                }
                int rc = frozen ? -1 : p.ExitCode;
                p.Dispose();
                if (rc == 0) return 0;                     // normal quit (Stop button, shutdown)
                var now = DateTime.UtcNow;
                crashes.RemoveAll(t => (now - t).TotalMinutes > 10);
                crashes.Add(now);
                if (!frozen) Log("buddy stopped unexpectedly (exit " + rc + "), restarting");
                if (crashes.Count > 5) { Log("too many restarts in 10 minutes, giving up until next start"); return 0; }
                Thread.Sleep(2000);
            }
        }
    }
}
