"""Windows desktop launcher, diagnostic console and SCM entry point."""
import os
import sys
import webbrowser
from pathlib import Path
from powerguard import main

if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--service"]:
        from windows_service import dispatch
        dispatch()
    elif args == ["--configure"]:
        from windows_config_gui import launch
        launch()
    elif not args:
        from windows_config_gui import home
        home()
    else:
        if not any(arg == "--data" or arg.startswith("--data=") for arg in args):
            directory = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PowerGuard" / "data"
            args.extend(["--data", str(directory)])
        main(args)
