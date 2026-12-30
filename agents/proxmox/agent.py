"""Proxmox heartbeat-only agent; no power control in alpha."""
import argparse
import logging
import time
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from telemetry import send_sample

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--config",required=True)
    args=parser.parse_args()
    while True:
        try:
            send_sample(args.config,{"source":"client","state":"unknown","timestamp":int(time.time())})
        except (OSError,ValueError,KeyError,TypeError):
            logging.warning("Central heartbeat failed")
        time.sleep(5)
if __name__=="__main__":
    main()
