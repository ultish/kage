#!/usr/bin/env bash
# Deploy Kage to hana: rsync, build there (hana is amd64, the Mac is not), run as a user Quadlet.
#
#   ./scripts/deploy-hana.sh                  deploy, then install the daily backup
#   ./scripts/deploy-hana.sh --copy-library   first deploy: also copy this Mac's books, notes and progress
#   ./scripts/deploy-hana.sh --dry-run        list what would be sent; change nothing
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
HOST="${DEPLOY_HOST:-jimmy@hana-server}"
PORT="${DEPLOY_PORT:-8792}"
DRY_RUN=0
COPY_LIBRARY=0

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    --copy-library) COPY_LIBRARY=1 ;;
    -h | --help) sed -n '2,6s/^# \{0,1\}//p' "$0"; exit 0 ;;
    *) echo "unknown arg: $arg" >&2; exit 2 ;;
  esac
done

for f in vendor/woof/woof_ja_int8.npz vendor/tsqyomi/model.onnx data/jmdict.sqlite data/pitch_accent.sqlite data/word_frequency.sqlite; do
  [[ -s "$ROOT/$f" ]] || { echo "missing $f; run ./scripts/setup.sh first" >&2; exit 1; }
done

RSYNC=(rsync -az --delete
  --exclude .git --exclude .venv --exclude .claude --exclude .pytest_cache --exclude __pycache__ --exclude .DS_Store
  --exclude 'data/kage.sqlite*' --exclude data/audio)

if [[ "$DRY_RUN" -eq 1 ]]; then
  echo "==> dry run: would send to ${HOST}:kage/"
  "${RSYNC[@]}" -n -v "${ROOT}/" "${HOST}:kage/"
  exit 0
fi

echo "==> rsync ${ROOT}/ -> ${HOST}:kage/"
"${RSYNC[@]}" "${ROOT}/" "${HOST}:kage/"

if [[ "$COPY_LIBRARY" -eq 1 ]]; then
  if ssh -o BatchMode=yes "$HOST" 'test -e kage-data/kage.sqlite'; then
    echo "hana already has a Kage library; not overwriting it. Run again without --copy-library." >&2
    exit 1
  fi
  echo "==> copy library"
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' EXIT
  sqlite3 -readonly "$ROOT/data/kage.sqlite" ".backup '$tmp/kage.sqlite'"
  ssh -o BatchMode=yes "$HOST" 'mkdir -p kage-data'
  rsync -az "$tmp/kage.sqlite" "${HOST}:kage-data/kage.sqlite"
fi

echo "==> build + start on ${HOST}"
ssh -o BatchMode=yes "$HOST" env PORT="$PORT" bash -s <<'REMOTE'
set -euo pipefail
QUADLET_DIR="${HOME}/.config/containers/systemd"
mkdir -p "${HOME}/kage-data" "$QUADLET_DIR"

if ! systemctl --user is-active --quiet kage.service && ss -tlnH "sport = :${PORT}" | grep -q .; then
  echo "port ${PORT} is already used by something else" >&2
  exit 1
fi

cd "${HOME}/kage"
podman build -t localhost/kage:latest .

cat >"${QUADLET_DIR}/kage.container" <<EOF
[Unit]
Description=kage Japanese shadowing practice

[Container]
Image=localhost/kage:latest
ContainerName=kage
Network=host
Volume=${HOME}/kage-data:/data:Z
Environment=HOST=0.0.0.0
Environment=PORT=${PORT}

[Service]
Restart=always

[Install]
WantedBy=default.target
EOF

# Quadlet generates the unit; do not `enable` it.
systemctl --user daemon-reload
systemctl --user restart kage.service

for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:${PORT}/api/books" >/dev/null 2>&1; then
    systemctl --user --no-pager --lines=0 status kage.service
    exit 0
  fi
  sleep 1
done
echo "Kage did not start; last logs:" >&2
journalctl --user -u kage.service -n 80 --no-pager >&2 || true
exit 1
REMOTE

echo "==> daily backup (hana -> this Mac)"
"${ROOT}/scripts/install-hana-backup.sh"

cat <<EOF

Kage is running on hana. To reach it over Tailscale, open the port once:
  ssh -t ${HOST} "sudo ufw allow from 100.64.0.0/10 to any port ${PORT} proto tcp comment 'kage tailscale'"
Then open: http://hana-server.taile9bee4.ts.net:${PORT}/

For http://kage.hana-server/ at home as well, see docs/hana-server.md.
EOF
