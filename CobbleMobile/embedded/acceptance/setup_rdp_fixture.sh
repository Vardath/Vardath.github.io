#!/usr/bin/env bash
# Disposable CI runner only; never run on user's computer.
set -euo pipefail
test "${GITHUB_ACTIONS:-}" = true
test "${RUNNER_OS:-}" = Linux
id cobblefixture >/dev/null 2>&1 && { echo Already-present test user; exit 1; }
# Restrict listener before provisioning: runtime masks block service startup.
# Do not overwrite the runner's service-start policy.
sudo systemctl mask --runtime xrdp.service xrdp-sesman.service
fixture_failed() {
    local code=$?
    trap - ERR
    echo "RDP fixture provisioning failed (status $code)"
    sudo systemctl stop xrdp.service xrdp-sesman.service 2>/dev/null || true
    sudo systemctl status xrdp.service xrdp-sesman.service --no-pager || true
    sudo journalctl -u xrdp.service -u xrdp-sesman.service --no-pager -n 80 || true
    ss -H -ltn 'sport = :3389' || true
    sudo systemctl unmask --runtime xrdp.service xrdp-sesman.service >/dev/null 2>&1 || true
    exit "$code"
}
trap fixture_failed ERR
# A disposable package mirror or package-service stall must end this test
# with actionable diagnostics, rather than holding the entire CI queue.
apt_options=(-o Acquire::Retries=2 -o Acquire::http::Timeout=25 -o Acquire::https::Timeout=25 -o DPkg::Lock::Timeout=60)
echo 'Updating fixture package index (bounded)'
sudo timeout --kill-after=15s 300s apt-get "${apt_options[@]}" update -q
echo 'Installing fixture packages (bounded)'
sudo timeout --kill-after=15s 420s apt-get "${apt_options[@]}" install -y xrdp xorgxrdp python3-tk dbus-x11
echo 'Fixture dependencies installed'
sudo useradd -m -s /bin/bash cobblefixture
# Synthetic disposable credential; no user or actual account.
printf 'cobblefixture:TestOnly4739\n' | sudo chpasswd
sudo install -m 0644 CobbleMobile/embedded/acceptance/rdp_scene.py /home/cobblefixture/rdp_scene.py
printf '#!/bin/sh\nexec /usr/bin/python3 -u /home/cobblefixture/rdp_scene.py >> /home/cobblefixture/cobble-rdp-scene.log 2>&1\n' | sudo tee /home/cobblefixture/.xsession >/dev/null
sudo chmod 700 /home/cobblefixture/.xsession
sudo chown cobblefixture:cobblefixture /home/cobblefixture/.xsession /home/cobblefixture/rdp_scene.py
sudo python3 - <<'PY'
from pathlib import Path
p=Path('/etc/xrdp/xrdp.ini');s=p.read_text();a,b=s.split('[Logging]',1)
import re
a,n=re.subn(r'^port=.*$', 'port=tcp://127.0.0.1:3389',a,count=1,flags=re.M);assert n==1
a,n=re.subn(r'^security_layer=.*$', 'security_layer=tls',a,count=1,flags=re.M);assert n==1
# xrdp's normal autorun chooses Xorg only after valid username/password.
a,n=re.subn(r'^[;#]?[ \t]*autorun=.*$', 'autorun=Xorg',a,flags=re.M)
if n==0:a=a.replace('[Globals]','[Globals]\nautorun=Xorg',1)
assert n<=1 and '[Xorg]' in b
assert re.findall(r'^autorun=(.*)$',a,re.M)==['Xorg']
assert re.findall(r'^port=(.*)$',a,re.M)==['tcp://127.0.0.1:3389']
assert re.findall(r'^security_layer=(.*)$',a,re.M)==['tls']
p.write_text(a+'[Logging]'+b)
PY
sudo adduser xrdp ssl-cert
sudo systemctl unmask --runtime xrdp.service xrdp-sesman.service
echo 'Starting loopback-only synthetic RDP service'
sudo systemctl start xrdp
# Service startup can be asynchronous. Reject any non-loopback binding
# rather than assuming a missing listener means that it is safe.
ready=false
for attempt in $(seq 1 30); do
    listeners="$(ss -H -ltn 'sport = :3389' | awk '{print $4}')"
    if [ -n "$listeners" ]; then
        printf 'RDP listener: %s\n' "$listeners"
        if [ "$listeners" != '127.0.0.1:3389' ]; then
            echo 'Unexpected RDP bind; stopping fixture'
            sudo systemctl stop xrdp.service xrdp-sesman.service
            false
        fi
        ready=true
        break
    fi
    sleep 1
done
test "$ready" = true
sudo systemctl is-active xrdp.service xrdp-sesman.service
echo 'Verified disposable RDP listener is bound only to IPv4 loopback'
