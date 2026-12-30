import tempfile
import unittest
from pathlib import Path
import central
from pairing import pairing_script

class ManagementTests(unittest.TestCase):
    def test_existing_and_managed_clients(self):
        config={"reference":"windows-ups","agents":{"windows-ups":{"role":"ups","token_hash":central.digest("test-old")}}}
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/"db"
            central.init_db(db)
            self.assertTrue(central.agent_ok(central.effective_config(db,config),"windows-ups","Bearer test-old"))
            rotated=central.manage(db,config,"rotate","windows-ups")
            effective=central.effective_config(db,config)
            self.assertFalse(central.agent_ok(effective,"windows-ups","Bearer test-old"))
            self.assertTrue(central.agent_ok(effective,"windows-ups","Bearer "+rotated["token"]))
            central.manage(db,config,"remove","windows-ups")
            self.assertNotIn("windows-ups",central.effective_config(db,config)["agents"])
            with self.assertRaises(ValueError):
                central.manage(db,config,"add","windows-ups","client")
            central.manage(db,config,"add","windows-ups","ups")
            self.assertIn("windows-ups",central.effective_config(db,config)["agents"])
    def test_script(self):
        script=pairing_script("__SERVER_B64__ __ID_B64__ __CERT_B64__","192.168.211.5:8443","windows-ups",b"certificate")
        self.assertNotIn(b"__CERT_B64__",script)
        with self.assertRaises(ValueError):
            pairing_script("","bad'host","windows-ups",b"x")
