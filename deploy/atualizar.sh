#!/usr/bin/env bash
# Atualiza o "Onde está o buraco" no VPS: puxa o código novo do GitHub,
# instala dependências que mudaram e reinicia o serviço (o banco não é tocado).
# Uso:  sudo bash /opt/ondeburaco/deploy/atualizar.sh
set -euo pipefail

APP_DIR="/opt/ondeburaco"

[ "$(id -u)" -eq 0 ] || { echo "ERRO: rode com sudo/root."; exit 1; }

echo ">> backup de seguranca antes de atualizar ..."
/usr/local/bin/ondeburaco-backup.sh || true

echo ">> puxando codigo novo ..."
git -C "$APP_DIR" pull --ff-only

echo ">> dependencias ..."
"$APP_DIR/.venv/bin/pip" install -q -r "$APP_DIR/backend/requirements.txt"

echo ">> reiniciando o servico ..."
systemctl restart ondeburaco
sleep 2
systemctl --no-pager --lines=0 status ondeburaco | head -3

echo ">> atualizado."
