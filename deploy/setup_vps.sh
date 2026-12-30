#!/usr/bin/env bash
# ===========================================================================
#  setup_vps.sh — instala "Onde está o buraco" num VPS Ubuntu/Debian zerado.
#
#  Uso (como root, no VPS):
#      sudo bash setup_vps.sh                  -> HTTPS em <IP>.sslip.io
#      sudo bash setup_vps.sh meudominio.com   -> HTTPS no seu domínio
#
#  O que faz: instala Python + Caddy, clona o repositório, cria a venv,
#  gera SECRET_KEY, configura o serviço systemd (reinicia sozinho), HTTPS
#  automático (Let's Encrypt via Caddy) e backup diário do banco.
#  Idempotente: rodar de novo atualiza sem perder dados.
#
#  Dados persistentes (banco + caches IBGE + backups): /var/lib/ondeburaco
# ===========================================================================
set -euo pipefail

REPO="https://github.com/celibertojr/Aonde-esta-o-buraco.git"
APP_DIR="/opt/ondeburaco"
DADOS_DIR="/var/lib/ondeburaco"
ENV_FILE="/etc/ondeburaco.env"
DOMINIO="${1:-}"

[ "$(id -u)" -eq 0 ] || { echo "ERRO: rode com sudo/root."; exit 1; }

echo ">> [1/7] pacotes do sistema ..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -y -q
apt-get install -y -q --no-install-recommends \
  git python3-venv python3-pip sqlite3 curl ca-certificates gnupg ufw

echo ">> [2/7] Caddy (servidor web com HTTPS automatico) ..."
if ! command -v caddy >/dev/null 2>&1; then
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' \
    | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' \
    > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -y -q && apt-get install -y -q caddy
fi

echo ">> [3/7] codigo do projeto ..."
if [ -d "$APP_DIR/.git" ]; then
  git -C "$APP_DIR" pull --ff-only
else
  git clone "$REPO" "$APP_DIR" || {
    echo "ERRO: nao consegui clonar $REPO"
    echo "Se o repositorio for privado, torne-o publico ou configure uma deploy key."
    exit 1
  }
fi
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install -q --upgrade pip
"$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/backend/requirements.txt"

echo ">> [4/7] dados persistentes + SECRET_KEY ..."
mkdir -p "$DADOS_DIR/backups"
if [ ! -f "$ENV_FILE" ]; then
  SECRET=$("$APP_DIR/.venv/bin/python" -c "import secrets; print(secrets.token_urlsafe(64))")
  {
    echo "SECRET_KEY=$SECRET"
    echo "DATABASE_URL=sqlite:///$DADOS_DIR/buracos.db"
    echo "DADOS_DIR=$DADOS_DIR"
  } > "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  echo "   SECRET_KEY gerada e guardada em $ENV_FILE (nao versionada)."
fi
chown -R www-data:www-data "$DADOS_DIR"

echo ">> [5/7] servico systemd (sobe sozinho e reinicia se cair) ..."
cat > /etc/systemd/system/ondeburaco.service <<EOF
[Unit]
Description=Onde esta o buraco (FastAPI/uvicorn)
After=network-online.target
Wants=network-online.target

[Service]
User=www-data
Group=www-data
WorkingDirectory=$APP_DIR/backend
EnvironmentFile=$ENV_FILE
ExecStart=$APP_DIR/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF

echo ">> [6/7] backup diario do banco (mantem os 14 mais recentes) ..."
cat > /usr/local/bin/ondeburaco-backup.sh <<'FIM'
#!/bin/sh
D=/var/lib/ondeburaco
[ -f "$D/buracos.db" ] || exit 0
sqlite3 "$D/buracos.db" ".backup '$D/backups/buracos-$(date +%F).db'" || exit 1
ls -1t "$D"/backups/buracos-*.db 2>/dev/null | tail -n +15 | xargs -r rm --
FIM
chmod +x /usr/local/bin/ondeburaco-backup.sh
cat > /etc/systemd/system/ondeburaco-backup.service <<EOF
[Unit]
Description=Backup diario do buracos.db

[Service]
Type=oneshot
User=www-data
ExecStart=/usr/local/bin/ondeburaco-backup.sh
EOF
cat > /etc/systemd/system/ondeburaco-backup.timer <<EOF
[Unit]
Description=Agenda diaria do backup do buracos.db

[Timer]
OnCalendar=daily
Persistent=true

[Install]
WantedBy=timers.target
EOF

echo ">> [7/7] HTTPS (Caddy) + firewall ..."
IP=$(curl -4s --max-time 8 https://api.ipify.org || true)
[ -n "$IP" ] || IP=$(curl -4s --max-time 8 https://ifconfig.me || true)
if [ -z "$DOMINIO" ]; then
  if [ -z "$IP" ]; then
    echo "ERRO: nao descobri o IP publico. Rode de novo passando um dominio:"
    echo "  sudo bash setup_vps.sh meudominio.com"
    exit 1
  fi
  DOMINIO="$(echo "$IP" | tr . -).sslip.io"
  echo "   sem dominio proprio: usando $DOMINIO (DNS automatico gratuito)"
fi
cat > /etc/caddy/Caddyfile <<EOF
$DOMINIO {
    reverse_proxy 127.0.0.1:8000
    encode gzip
}
EOF

ufw allow OpenSSH >/dev/null 2>&1 || true
ufw allow 80/tcp  >/dev/null 2>&1 || true
ufw allow 443/tcp >/dev/null 2>&1 || true
ufw --force enable >/dev/null 2>&1 || true

systemctl daemon-reload
systemctl enable --now ondeburaco
systemctl enable --now ondeburaco-backup.timer
systemctl enable caddy >/dev/null 2>&1 || true
systemctl reload caddy 2>/dev/null || systemctl restart caddy

echo
echo "============================================================"
echo "  PRONTO!  O site deve responder em:  https://$DOMINIO"
echo "  (o primeiro acesso pode levar ~30 s: certificado + IBGE)"
echo "------------------------------------------------------------"
echo "  logs ao vivo:   journalctl -u ondeburaco -f"
echo "  atualizar app:  sudo bash $APP_DIR/deploy/atualizar.sh"
echo "  backups em:     $DADOS_DIR/backups/"
echo "============================================================"
