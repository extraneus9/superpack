"""Buddy entry point (Buddy.exe / Buddy.app).  No arguments = control panel (starts the pet) · --pet = the walking buddy."""
import ctypes, sys

APP_ID = "alva.buddy"
try:  # taskbar groups every Buddy window under Buddy's own identity and icon, not Python's
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
except Exception:
    pass

if __name__ == "__main__":
    if "--uninstall" in sys.argv:             # run by the uninstaller: take Buddy out of Claude and out of startup
        import os
        try:
            import buddy_connect
            if buddy_connect.status().get("connected"): buddy_connect.disconnect()
        except Exception:
            pass
        try: os.remove(os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup\Buddy.lnk"))
        except Exception: pass
        try: os.remove(os.path.join(os.path.expanduser("~"), "Library", "LaunchAgents", "com.alva.buddy.plist"))   # macOS
        except Exception: pass
    elif "--sizes" in sys.argv:
        import buddy_sizes
        buddy_sizes.main()
    elif "--pet" in sys.argv and "--friend" not in sys.argv and "--child" not in sys.argv and getattr(sys, "frozen", False):
        import os, subprocess                    # crash safety: a tiny native keeper runs the buddy and restarts it
        here = os.path.dirname(sys.executable)
        keeper = next((k for k in (os.path.join(here, "assets", "buddy-keeper.exe"),
                                   os.path.join(here, "_internal", "assets", "buddy-keeper.exe")) if os.path.exists(k)), None)
        if keeper:
            subprocess.Popen([keeper, sys.executable], creationflags=0x08000000 | 0x00000008, close_fds=True)  # detached
        else:
            import buddy_pet
            buddy_pet.main()
    elif "--pet" in sys.argv:
        import buddy_pet
        buddy_pet.main()
    else:
        import buddy_panel
        buddy_panel.main()
