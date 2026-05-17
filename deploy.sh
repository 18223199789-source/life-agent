#!/bin/bash
# Life Agent 部署脚本 — 适用于 Ubuntu/Debian 云服务器
# 使用方法: chmod +x deploy.sh && sudo ./deploy.sh

set -e
echo "=== Life Agent 部署开始 ==="

# ---------- 1. 系统依赖 ----------
apt update
apt install -y python3 python3-pip python3-venv nginx certbot python3-certbot-nginx sqlite3

# ---------- 2. 创建应用目录 ----------
mkdir -p /opt/life-agent
cp -r . /opt/life-agent/
cd /opt/life-agent

# ---------- 3. Python 环境 ----------
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install fastapi uvicorn pydantic openai chromadb tiktoken pyjwt bcrypt networkx
deactivate

# ---------- 4. systemd 服务 (自动重启) ----------
cat > /etc/systemd/system/life-agent.service << 'SERVICE'
[Unit]
Description=Life Agent
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/opt/life-agent
ExecStart=/opt/life-agent/venv/bin/python server.py --port 7862
Restart=always
RestartSec=5
Environment="DEEPSEEK_API_KEY=your-api-key-here"

[Install]
WantedBy=multi-user.target
SERVICE

systemctl daemon-reload
systemctl enable life-agent
systemctl start life-agent
echo "systemd 服务已启动"

# ---------- 5. Nginx 反代 + HTTPS ----------
read -p "输入你的域名 (如 life.example.com): " DOMAIN

cat > /etc/nginx/sites-available/life-agent << 'NGINX'
server {
    listen 80;
    server_name DOMAIN_PLACEHOLDER;

    location / {
        proxy_pass http://127.0.0.1:7862;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 120s;
    }
}
NGINX

sed -i "s/DOMAIN_PLACEHOLDER/$DOMAIN/" /etc/nginx/sites-available/life-agent

ln -sf /etc/nginx/sites-available/life-agent /etc/nginx/sites-enabled/
rm -f /etc/nginx/sites-enabled/default
nginx -t && systemctl reload nginx

# ---------- 6. HTTPS 证书 ----------
certbot --nginx -d $DOMAIN --non-interactive --agree-tos -m admin@$DOMAIN || echo "证书申请跳过，手动执行: certbot --nginx -d $DOMAIN"

# ---------- 7. 每日备份 ----------
cat > /etc/cron.d/life-agent-backup << 'CRON'
0 3 * * * root cp /opt/life-agent/data/users /opt/life-agent/backup/users-$(date +\%Y\%m\%d) -r 2>/dev/null
CRON

mkdir -p /opt/life-agent/backup

# ---------- 完成 ----------
echo ""
echo "=== 部署完成 ==="
echo "访问: https://$DOMAIN"
echo "检查状态: systemctl status life-agent"
echo "查看日志: journalctl -u life-agent -f"
echo ""
echo "记得去 /opt/life-agent 设置你的 DEEPSEEK_API_KEY:"
echo "  编辑 /etc/systemd/system/life-agent.service 里的 Environment"
echo "  然后 systemctl daemon-reload && systemctl restart life-agent"
