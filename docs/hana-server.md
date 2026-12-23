# Kage on hana-server

| | |
| --- | --- |
| Deploy | `./scripts/deploy-hana.sh` (first time: add `--copy-library`) |
| Port | `8792` |
| Tailscale | http://hana-server.taile9bee4.ts.net:8792/ |
| LAN | http://kage.hana-server/ (after the steps below) |
| Quadlet | `~/.config/containers/systemd/kage.container` |
| Library | `~/kage-data/kage.sqlite` |
| Audio cache | `~/kage-data/audio/` (not backed up; it regenerates) |
| Backup | `kage-backup.timer`, daily about 02:00 UTC, to `~/Documents/kage-backups/` on the Mac |

Kage has no login. Keep it on the LAN and Tailscale; never open 8792 to Anywhere.

Once it runs on hana, its library is separate from the one on the Mac. Use one of them, not both.

## Once, by hand (sudo)

Tailscale access:

    ssh -t jimmy@hana-server "sudo ufw allow from 100.64.0.0/10 to any port 8792 proto tcp comment 'kage tailscale'"

LAN name: add this to `~/Developer/hana-server/Caddyfile`, run that repo's `./deploy.sh`, and follow what it prints.

    http://kage.hana-server {
    	reverse_proxy 127.0.0.1:8792
    }

## Troubleshooting

    ssh jimmy@hana-server systemctl --user status kage.service
    ssh jimmy@hana-server journalctl --user -u kage.service -n 80
