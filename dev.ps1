<#
  "Onde está o buraco" — script de desenvolvimento (Windows / PowerShell).
  Sem argumento, abre um MENU numerado. Também aceita subcomandos diretos:
    .\dev.ps1 menu     abre o menu interativo (padrão)
    .\dev.ps1 setup    cria a .venv, instala as dependências e verifica tudo
    .\dev.ps1 doctor   verifica se todos os requisitos estão satisfeitos
    .\dev.ps1 test     roda a suíte de testes (pytest)
    .\dev.ps1 serve    sobe a API + frontend em http://127.0.0.1:8000
    .\dev.ps1 check    setup + test

  Se o PowerShell bloquear a execução de scripts, rode assim:
    powershell -ExecutionPolicy Bypass -File .\dev.ps1
#>
param([string]$Comando = "menu")
$ErrorActionPreference = "Stop"

# entra na pasta backend, independentemente de onde o script foi chamado
Set-Location (Join-Path $PSScriptRoot "backend")

$Venv = ".venv"
$Py = if ($env:PYTHON) { $env:PYTHON } else { "python" }   # use $env:PYTHON p/ trocar

function Ativar-Venv {
  $ativar = Join-Path $Venv "Scripts\Activate.ps1"
  if (-not (Test-Path $ativar)) {
    throw "venv não encontrada — use a opção 2 (setup) primeiro."
  }
  . $ativar
}

function Cmd-Setup {
  if (-not (Test-Path $Venv)) {
    Write-Host ">> criando ambiente virtual em backend\$Venv ..."
    & $Py -m venv $Venv
  }
  Ativar-Venv
  Write-Host ">> instalando dependências (runtime + testes) ..."
  python -m pip install --upgrade pip | Out-Null
  python -m pip install -r requirements-dev.txt
  Write-Host ">> verificando requisitos ..."
  python check_requirements.py
}

function Cmd-Doctor {
  Ativar-Venv
  python check_requirements.py
}

function Cmd-Test {
  if (-not (Test-Path $Venv)) { Cmd-Setup }
  Ativar-Venv
  Write-Host ">> rodando testes ..."
  python -m pytest tests/ -q
}

function Cmd-Serve {
  if (-not (Test-Path $Venv)) { Cmd-Setup }
  Ativar-Venv
  Write-Host ">> servidor em http://127.0.0.1:8000  (Ctrl+C para parar)"
  uvicorn main:app --reload
}

function Menu {
  while ($true) {
    Write-Host ""
    Write-Host "===== Onde esta o buraco - menu ====="
    Write-Host " 1) Verificar requisitos (doctor)"
    Write-Host " 2) Instalar/atualizar dependencias (setup)"
    Write-Host " 3) Rodar testes (pytest)"
    Write-Host " 4) Subir servidor (http://127.0.0.1:8000)"
    Write-Host " 5) Verificar + testar (check)"
    Write-Host " 0) Sair"
    $opc = Read-Host "Escolha uma opcao"
    if ($opc -eq "0") { Write-Host "ate logo."; break }
    try {
      switch ($opc) {
        "1" { Cmd-Doctor }
        "2" { Cmd-Setup }
        "3" { Cmd-Test }
        "4" { Cmd-Serve }
        "5" { Cmd-Setup; Cmd-Test }
        default { Write-Host "opcao invalida." }
      }
    } catch {
      Write-Host ("Erro: " + $_.Exception.Message)
    }
    Write-Host ""
    Read-Host "Pressione Enter para voltar ao menu" | Out-Null
  }
}

switch ($Comando) {
  "setup"  { Cmd-Setup }
  "doctor" { Cmd-Doctor }
  "test"   { Cmd-Test }
  "serve"  { Cmd-Serve }
  "check"  { Cmd-Setup; Cmd-Test }
  "menu"   { Menu }
  default  { Menu }
}
