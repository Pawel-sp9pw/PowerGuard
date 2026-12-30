"""Persisted local countdown; output is informational only, including after disconnect."""
import json
import os
import time
from pathlib import Path

class Rehearsal:
    def __init__(self,path):
        self.path=Path(path)
        self.data={}
        try:
            self.data=json.loads(self.path.read_text())
        except (OSError,ValueError):
            pass

    def accept(self,plan,now=None):
        now=int(time.time()) if now is None else now
        if not isinstance(plan,dict) or plan.get("mode")!="dry-run":
            return
        incident=plan.get("incident")
        remaining=plan.get("remaining")
        if type(incident) is int and incident>0 and plan.get("configured") is True and type(remaining) is int and 0<=remaining<=86400:
            deadline=now+remaining
            if self.data.get("incident")==incident and type(self.data.get("deadline")) is int:
                deadline=min(deadline,self.data["deadline"])
            new={"incident":incident,"deadline":deadline,"configured":True}
        elif incident is None or plan.get("configured") is False:
            new={"incident":0,"configured":bool(plan.get("configured"))}
        else:
            return
        if new!=self.data:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            tmp=self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(new))
            os.replace(tmp,self.path)
            self.data=new

    def status(self,now=None):
        now=int(time.time()) if now is None else now
        incident=self.data.get("incident",0)
        if not self.data.get("configured"):
            phase="unconfigured"
        elif not incident:
            phase="idle"
        else:
            phase="due" if now>=self.data.get("deadline",now) else "waiting"
        return {"incident":incident,"phase":phase}
