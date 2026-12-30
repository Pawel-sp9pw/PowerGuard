import tempfile
import unittest
import sqlite3
from pathlib import Path
from contextlib import closing
import central
import planner
from local_rehearsal import Rehearsal

class PlannerTests(unittest.TestCase):
    def test_outage_and_local_countdown(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"db"
            central.init_db(db)
            cfg={"reference":"ups","agents":{"ups":{"role":"ups"},"pve":{"role":"client"}}}
            planner.set_policy(db,"pve",60,120,30,1)
            with self.assertRaises(ValueError):
                planner.set_policy(db,"pve",100,120,30,1)
            with closing(sqlite3.connect(db)) as con,con:
                planner.observe(con,"unknown",90)
                planner.observe(con,"battery",100)
                planner.observe(con,"unknown",110)
            plan=planner.agent_plan(db,cfg,"pve",120)
            self.assertEqual(plan["remaining"],40)
            state=Path(d)/"state.json"
            local=Rehearsal(state)
            local.accept(plan,120)
            self.assertEqual(Rehearsal(state).status(160)["phase"],"due")
            with closing(sqlite3.connect(db)) as con,con:
                planner.observe(con,"online",170)
            local.accept(planner.agent_plan(db,cfg,"pve",170),170)
            self.assertEqual(local.status(170)["phase"],"idle")
            planner.add_test(db,"pass","observed return to mains",180)
            self.assertEqual(planner.tests(db)[0]["result"],"pass")
