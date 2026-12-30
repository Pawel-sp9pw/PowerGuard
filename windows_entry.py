"""Standalone Windows launcher. Runs as the current user, not as a service."""
import os
import sys
from pathlib import Path
from powerguard import main

if __name__ == "__main__":
    if not any(arg == "--data" or arg.startswith("--data=") for arg in sys.argv[1:]):
        directory = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "PowerGuard" / "data"
        sys.argv.extend(["--data", str(directory)])
    main()
