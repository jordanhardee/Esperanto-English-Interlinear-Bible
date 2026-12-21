#!/bin/bash
# One-time setup for the About page visitor counter, then a normal deploy.
# Run on the Mac. Builds on the Mac, never on the VPS.
set -euo pipefail
VPS="root@100.96.43.17"
cd "$HOME/Downloads/Esperanto-English-Interlinear-Bible"

echo "Updating code..."
git switch main
git pull --ff-only origin main
grep -q 'id="biblio-visitors"' about.html || { echo "The visitor counter is not on main yet. Stopping."; exit 1; }

echo "Building website (about 30 seconds)..."
python3 build.py
unzip -l Biblio-By-Verse.zip | grep -E '\.(json|mp3)$' && { echo "Zip unexpectedly contains audio files. Stopping."; exit 1; } || true

echo "Copying to the VPS..."
scp visitor_counter.py "$VPS:/usr/local/bin/biblio-visitor-counter"
scp Biblio-By-Verse.zip "$VPS:/tmp/Biblio-By-Verse.zip"

echo "Setting up the VPS..."
ssh "$VPS" 'bash -s' <<'EOF'
set -e
chmod 755 /usr/local/bin/biblio-visitor-counter

# 1. Caddy: log page loads with the IP address hashed, cookies removed, old logs deleted after 3 days.
mkdir -p /var/log/caddy && chown caddy:caddy /var/log/caddy
[ -f /etc/caddy/Caddyfile.before-visitors ] || cp /etc/caddy/Caddyfile /etc/caddy/Caddyfile.before-visitors
python3 - /etc/caddy/Caddyfile <<'PY'
import pathlib,sys
p=pathlib.Path(sys.argv[1]);t=p.read_text()
if 'biblio-access.log' in t:sys.exit(print('Caddy logging already set up'))
head='biblio.jordanhardee.com {\n'
assert t.count(head)==1,'site block not found'
log='''    log {
        output file /var/log/caddy/biblio-access.log {
            roll_size 5MiB
            roll_keep 2
            roll_keep_for 72h
        }
        format filter {
            wrap json
            fields {
                request>remote_ip hash
                request>client_ip hash
                request>headers>Cookie delete
                request>headers>Authorization delete
                request>headers>Referer delete
            }
        }
    }

'''
p.write_text(t.replace(head,head+log))
PY
if ! caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1; then
  cp /etc/caddy/Caddyfile.before-visitors /etc/caddy/Caddyfile
  echo "Caddy rejected the new config, so the old one was put back. Nothing else changed."; exit 1
fi
systemctl reload caddy

# 2. Count visitors every 15 minutes.
mkdir -p /var/lib/biblio-visitors
cat > /etc/systemd/system/biblio-visitors.service <<'UNIT'
[Unit]
Description=Count Biblio visitors
[Service]
Type=oneshot
Nice=19
ExecStart=/usr/bin/python3 /usr/local/bin/biblio-visitor-counter
UNIT
cat > /etc/systemd/system/biblio-visitors.timer <<'UNIT'
[Unit]
Description=Count Biblio visitors every 15 minutes
[Timer]
Persistent=true
OnCalendar=*:0/15
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now biblio-visitors.timer

# 3. Install the site.
unzip -tq /tmp/Biblio-By-Verse.zip
unzip -oq /tmp/Biblio-By-Verse.zip -d /var/www/biblio
rm /tmp/Biblio-By-Verse.zip
/usr/bin/python3 /usr/local/bin/biblio-visitor-counter
EOF

echo "Done. Checking the live counter file:"
curl -s https://biblio.jordanhardee.com/visitors.json; echo
