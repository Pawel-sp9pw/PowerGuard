#!/bin/bash
set -euo pipefail
ref="${1:?Specify tag or commit}"
cd /opt/powerguard
git fetch --tags origin
old=$(git rev-parse HEAD)
systemctl stop powerguard
if ! git checkout --detach "$ref" || ! python3 -m py_compile powerguard.py || ! systemctl start powerguard; then
  git checkout --detach "$old"
  systemctl start powerguard
  exit 1
fi
