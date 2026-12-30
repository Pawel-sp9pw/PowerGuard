"""Native Windows service, installed and started by Windows Installer."""
import logging
import os
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path

import servicemanager
import win32service
import win32serviceutil
from win32com.shell import shell, shellcon
from powerguard import main

class PowerGuardService(win32serviceutil.ServiceFramework):
    _svc_name_ = "PowerGuard"
    _svc_display_name_ = "PowerGuard"
    _svc_description_ = "Read-only UPS monitoring and local web dashboard."

    def __init__(self, args):
        super().__init__(args)
        self.stop_event = threading.Event()

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING, waitHint=10000)
        self.stop_event.set()

    def SvcShutdown(self):
        self.SvcStop()

    def SvcDoRun(self):
        try:
            directory = Path(shell.SHGetFolderPath(0, shellcon.CSIDL_LOCAL_APPDATA, 0, 0)) / "PowerGuard" / "service"
            directory.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(directory / "service.log", maxBytes=1024*1024, backupCount=3, encoding="utf-8")
            logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(message)s")
            logging.info("PowerGuard service starting; data at %s", directory)
            main(["--data", str(directory), "--source", "usb", "--forward-config", str(directory / "central-agent.json")], stop_event=self.stop_event)
            logging.info("PowerGuard service stopped")
        except Exception as exc:
            logging.exception("PowerGuard service failure")
            servicemanager.LogErrorMsg("PowerGuard: " + repr(exc))
            raise

def dispatch():
    servicemanager.Initialize()
    servicemanager.PrepareToHostSingle(PowerGuardService)
    servicemanager.StartServiceCtrlDispatcher()
