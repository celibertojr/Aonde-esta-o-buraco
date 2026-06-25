#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# "Onde está o buraco" — script de desenvolvimento.
# Sem argumento, abre um MENU numerado. Também aceita subcomandos diretos:
#   ./dev.sh menu     abre o menu interativo (padrão)
#   ./dev.sh setup    cria a .venv, instala as dependências e verifica tudo
#   ./dev.sh doctor   verifica se todos os requisitos estão satisfeitos
#   ./dev.sh test     roda a suíte de testes (pytest)
#   ./dev.sh serve    sobe a API + frontend em http://127.0.0.1:8000
#   ./dev.sh check    setup + test
# ---------------------------------------------------------------------------
set -euo pipefail

# entra na pasta backend, independentemente de onde o script foi chamado
cd "$(dirname "$0")/backend"

PY="${PYTHON:-python3}"          # use PYTHON=python ./dev.sh ... se preferir
VENV=".venv"

_ativar_venv() {
  if [ -f "$VENV/bin/activate" ]; then
    # shellcheck disable=SC1091
    source "$VENV/bin/activate"
  elif [ -f "$VENV/Scripts/activate" ]; then   # venv criada no Windows
    # shellcheck disable=SC1091
    source "$VENV/Scripts/activate"
  else
    echo "venv não encontrada — use a opção 2 (setup) primeiro." >&2
    return 1
  fi
}

cmd_setup() {
  if [ ! -d "$VENV" ]; then
    echo ">> criando ambiente virtual em backend/$VENV ..."
    "$PY" -m venv "$VENV"
  fi
  _ativar_venv
  echo ">> instalando dependências (runtime + testes) ..."
  python -m pip install --upgrade pip >/dev/null
  python -m pip install -r requirements-dev.txt
  echo ">> verificando requisitos ..."
  python check_requirements.py
}

cmd_doctor() { _ativar_venv && python check_requirements.py; }

cmd_test() {
  [ -d "$VENV" ] || cmd_setup
  _ativar_venv
  echo ">> rodando testes ..."
  python -m pytest tests/ -q
}

cmd_serve() {
  [ -d "$VENV" ] || cmd_setup
  _ativar_venv
  echo ">> servidor em http://127.0.0.1:8000  (Ctrl+C para parar)"
  uvicorn main:app --reload
}

cmd_menu() {
  while true; do
    echo
    echo "===== Onde esta o buraco - menu ====="
    echo " 1) Verificar requisitos (doctor)"
    echo " 2) Instalar/atualizar dependencias (setup)"
    echo " 3) Rodar testes (pytest)"
    echo " 4) Subir servidor (http://127.0.0.1:8000)"
    echo " 5) Verificar + testar (check)"
    echo " 0) Sair"
    read -rp "Escolha uma opcao: " opc || break
    case "$opc" in
      1) ( cmd_doctor ) || true ;;
      2) ( cmd_setup ) || true ;;
      3) ( cmd_test ) || true ;;
      4) ( cmd_serve ) || true ;;
      5) ( cmd_setup && cmd_test ) || true ;;
      0) echo "ate logo."; break ;;
      *) echo "opcao invalida." ;;
    esac
    [ "$opc" = "0" ] || read -rp "Pressione Enter para voltar ao menu..." _ || true
  done
}

case "${1:-}" in
  setup)  cmd_setup ;;
  doctor) cmd_doctor ;;
  test)   cmd_test ;;
  serve)  cmd_serve ;;
  check)  cmd_setup && cmd_test ;;
  menu|"") cmd_menu ;;
  *) echo "comando desconhecido: $1"; cmd_menu ;;
esac
