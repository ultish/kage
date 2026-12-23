#!/usr/bin/env bash
# Run from the Mac: daily timer on hana that snapshots Kage's library and copies it here.
# Reuses the hana -> Mac backup key that crypto-tax and risu already set up.
set -euo pipefail

HOST="${DEPLOY_HOST:-jimmy@hana-server}"
MAC_DIR="${BACKUP_MAC_DIR:-Documents/kage-backups}"

mkdir -p "${HOME}/${MAC_DIR}"
ssh -o BatchMode=yes "$HOST" "ssh -o BatchMode=yes -o ConnectTimeout=10 macbook true" ||
  echo "hana can't reach this Mac right now; snapshots will wait on hana" >&2

ssh -o BatchMode=yes "$HOST" bash -s <<REMOTE
set -euo pipefail
units="\${HOME}/.config/systemd/user"
mkdir -p "\$units"

cat >"\$units/kage-backup.service" <<EOF
[Unit]
Description=kage sqlite snapshot + push to Mac

[Service]
Type=oneshot
Environment=BACKUP_MAC_DIR=${MAC_DIR}
ExecStart=%h/kage/scripts/hana-backup.sh
EOF

# 02:00 UTC: after crypto-tax, risu, kura and tanuki.
cat >"\$units/kage-backup.timer" <<EOF
[Unit]
Description=Daily kage sqlite backup (no-op if unchanged)

[Timer]
OnCalendar=*-*-* 02:00:00
Persistent=true
RandomizedDelaySec=10m

[Install]
WantedBy=timers.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now kage-backup.timer
systemctl --user start kage-backup.service
ls -la "\${HOME}/kage-backups"
REMOTE
