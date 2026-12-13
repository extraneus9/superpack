import runpy, sys
sys.argv.append("--pet")
runpy.run_path(__import__("os").path.join(__import__("os").path.dirname(__file__), "buddy_main.py"), run_name="__main__")
