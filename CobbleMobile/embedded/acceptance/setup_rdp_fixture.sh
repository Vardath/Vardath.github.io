#!/usr/bin/env bash
# Disposable CI runner only; never run on user's computer.
set -euo pipefail
test "${GITHUB_ACTIONS:-}" = true
test "${RUNNER_OS:-}" = Linux
id cobblefixture >/dev/null 2>&1 && { echo Already-present test user; exit 1; }
# Restrict listener before provisioning: runtime masks block service startup.
# Do not overwrite the runner's service-start policy.
sudo systemctl mask --runtime xrdp.service xrdp-sesman.service
trap 'sudo systemctl stop xrdp.service xrdp-sesman.service 2>/dev/null || true; sudo systemctl unmask --runtime xrdp.service xrdp-sesman.service >/dev/null 2>&1 || true' ERR
sudo apt-get update -q
sudo apt-get install -y xrdp xorgxrdp python3-tk dbus-x11
sudo useradd -m -s /bin/bash cobblefixture
# Synthetic disposable credential; no user or actual account.
printf 'cobblefixture:TestOnly4739\n' | sudo chpasswd
sudo install -m 0644 CobbleMobile/embedded/acceptance/rdp_scene.py /home/cobblefixture/rdp_scene.py
printf '#!/bin/sh\nexec /usr/bin/python3 /home/cobblefixture/rdp_scene.py\n' | sudo tee /home/cobblefixture/.xsession >/dev/null
sudo chmod 700 /home/cobblefixture/.xsession
sudo chown cobblefixture:cobblefixture /home/cobblefixture/.xsession /home/cobblefixture/rdp_scene.py
sudo python3 - <<'PY'
from pathlib import Path
p=Path('/etc/xrdp/xrdp.ini');s=p.read_text();a,b=s.split('[Logging]',1)
import re
a,n=re.subn(r'^port=.*$', 'port=tcp://127.0.0.1:3389',a,count=1,flags=re.M);assert n==1
a,n=re.subn(r'^security_layer=.*$', 'security_layer=tls',a,count=1,flags=re.M);assert n==1
p.write_text(a+'[Logging]'+b)
PY
sudo adduser xrdp ssl-cert
sudo systemctl unmask --runtime xrdp.service xrdp-sesman.service
sudo systemctl start xrdp
ss -ltn | grep -F '127.0.0.1:3389'
if ss -ltn | grep -E '(^|[[:space:]])(0\.0\.0\.0|\*|\[::\]):3389'; then sudo systemctl stop xrdp; exit 1; fi
