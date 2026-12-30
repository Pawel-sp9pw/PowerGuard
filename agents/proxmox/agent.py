"""Read-only agent. Never executes shutdown in this alpha."""
import argparse
import json
import time
import urllib.request

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--server", required=True)
    args = p.parse_args()
    while True:
        try:
            with urllib.request.urlopen(args.server.rstrip("/")+"/api/v1/status",timeout=5) as response:
                sample=json.load(response)
            state=sample.get("state","unknown")
            if sample.get("source")=="simulator" or abs(time.time()-sample.get("timestamp",0))>30:
                state="unknown"
            print("PowerGuard:",state,"(monitor only)",flush=True)
        except (OSError, ValueError, TypeError) as exc:
            print("PowerGuard: unknown:",exc,flush=True)
        time.sleep(5)

if __name__=="__main__":
    main()
