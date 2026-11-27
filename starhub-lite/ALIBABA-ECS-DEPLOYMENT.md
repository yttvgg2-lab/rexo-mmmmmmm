# Deploy StarHub Lite on Alibaba Cloud ECS (Ubuntu 24.04)

This guide targets the existing single-admin StarHub Lite app on an Ubuntu ECS
instance. It keeps SQLite and uploaded files on persistent server storage.

## 1. Prepare the server

Connect with SSH as your normal Ubuntu user, then run:

```bash
sudo apt update
sudo apt install -y git python3 python3-venv nginx certbot python3-certbot-nginx
sudo useradd --system --create-home --home-dir /opt/starhub-lite --shell /usr/sbin/nologin starhub || true
sudo mkdir -p /opt/starhub-lite /var/lib/starhub-lite/uploads
sudo chown -R starhub:starhub /opt/starhub-lite /var/lib/starhub-lite
```

Clone the repository and install the app files:

```bash
sudo -u starhub git clone https://github.com/yttvgg2-lab/rexo-mmmmmmm.git /opt/starhub-lite/repo
sudo chown -R starhub:starhub /opt/starhub-lite
```

The app entry point is `/opt/starhub-lite/repo/starhub-lite/app.py`.

## 2. Create production secrets

Generate two different secrets locally on the server:

```bash
python3 -c 'import secrets; print(secrets.token_urlsafe(32))'
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Create a protected environment file. Replace the placeholders; never commit
this file or paste its values into chat:

```bash
sudo install -m 600 -o root -g root /dev/null /etc/starhub-lite.env
sudo nano /etc/starhub-lite.env
```

Add:

```ini
APP_ENV=production
ADMIN_PASSWORD=REPLACE_WITH_A_UNIQUE_LONG_PASSWORD
SESSION_SECRET=REPLACE_WITH_THE_SECOND_RANDOM_SECRET
DATA_DIR=/var/lib/starhub-lite
PORT=8000
```

The password must be at least 14 characters and the session secret at least
32 characters. Keep this file readable only by root.

## 3. Create a Python virtual environment and systemd service

```bash
sudo -u starhub python3 -m venv /opt/starhub-lite/venv
sudo tee /etc/systemd/system/starhub-lite.service >/dev/null <<'EOF'
[Unit]
Description=StarHub Lite
After=network.target

[Service]
Type=simple
User=starhub
Group=starhub
WorkingDirectory=/opt/starhub-lite/repo/starhub-lite
EnvironmentFile=/etc/starhub-lite.env
ExecStart=/opt/starhub-lite/venv/bin/python app.py --port 8000
Restart=always
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ReadWritePaths=/var/lib/starhub-lite

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now starhub-lite
sudo systemctl status starhub-lite --no-pager
```

## 4. Configure a free hostname and HTTPS

Choose a free hostname from a dynamic DNS provider such as DuckDNS and point
its A record to the ECS public IPv4 address. Wait until DNS resolves correctly.

Replace `chat.example.duckdns.org` below with the hostname you registered:

```bash
sudo tee /etc/nginx/sites-available/starhub-lite >/dev/null <<'EOF'
server {
    listen 80;
    server_name chat.example.duckdns.org;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 180s;
    }
}
EOF
sudo ln -s /etc/nginx/sites-available/starhub-lite /etc/nginx/sites-enabled/starhub-lite
sudo nginx -t
sudo systemctl reload nginx
sudo certbot --nginx -d chat.example.duckdns.org
```

Use a valid DNS hostname for HTTPS; a free hostname is not the same as a
free domain registration. Certbot needs inbound ports 80 and 443 reachable.

## 5. Alibaba Cloud security group

Allow inbound:
- TCP 22 only from your own IP (recommended).
- TCP 80 from the Internet (certificate issuance and HTTP redirect).
- TCP 443 from the Internet.

Do not open TCP 8000 to the Internet. The app listens on localhost-facing
Nginx proxy path and should not be accessed directly from the public network.

## 6. Verify

```bash
curl -i http://127.0.0.1:8000/api/health
sudo journalctl -u starhub-lite -n 100 --no-pager
```

Then open the HTTPS hostname in a browser. You should see the administrator
login screen. Sign in using the password configured in the protected
environment file.

## 7. Backups

Back up both the SQLite database and uploads directory. Stop the service or
use SQLite's backup API for a consistent live backup. Store backups somewhere
other than this same server.

## Current product scope

This deployment guide does not imply every requested social/chat feature is
already implemented. The current application is a single-owner AI companion
chat app with conversation history, attachments, browser-based voice
interaction, themes and a visual appearance editor. It is not yet a
multi-user messaging service: invited accounts, user-to-user private chats,
presence, read receipts and push notifications require separate product work.
