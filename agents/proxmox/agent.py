"""Proxmox heartbeat-only agent; no power control in alpha."""
import argparse
import logging
import time
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from telemetry import send_sample
from local_rehearsal import Rehearsal

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--config",required=True)
    parser.add_argument("--state",default="/var/lib/powerguard-agent/rehearsal.json")
    args=parser.parse_args()
    rehearsal=Rehearsal(args.state)
    last=None
    while True:
        try:
            reply=send_sample(args.config,{"source":"client","state":"unknown","timestamp":int(time.time()),"rehearsal":rehearsal.status()})
            rehearsal.accept(reply.get("plan"))
        except (OSError,ValueError,KeyError,TypeError):
            logging.warning("Central heartbeat failed")
        status=rehearsal.status()
        if status!=last:
            logging.warning("DRY-RUN: %s",status)
            last=status
        time.sleep(5)
if __name__=="__main__":
    main()
