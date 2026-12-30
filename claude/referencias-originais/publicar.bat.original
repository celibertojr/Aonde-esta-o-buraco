@echo off
rem ===========================================================================
rem  publicar.bat - envia "Onde esta o buraco" para o GitHub via SSH.
rem  Uso:
rem    publicar.bat                  commit com mensagem padrao
rem    publicar.bat "sua mensagem"   commit com mensagem propria (entre aspas)
rem
rem  Roda na pasta do projeto. Respeita o .gitignore (CLAUDE.md, MEMORY.md,
rem  STATUS.md, .venv, *.db etc. NAO sao enviados).
rem ===========================================================================
setlocal EnableExtensions
cd /d "%~dp0"

set "RC=0"
set "REMOTO=git@github.com:celibertojr/Aonde-esta-o-buraco.git"
set "BRANCH=main"
set "MSG=%~1"
if "%MSG%"=="" set "MSG=Atualiza Onde esta o buraco"

rem caminho do repo com barras normais, como o git espera no safe.directory
set "REPO_FS=%CD:\=/%"

rem --- 1) git instalado? ---
where git >nul 2>nul
if errorlevel 1 (
  echo ERRO: git nao encontrado no PATH. Instale o Git para Windows:
  echo   https://git-scm.com/download/win
  set "RC=1"
  goto fim
)

rem --- 2) resolve o aviso "dubious ownership" em drives D:, pendrives etc. ---
git config --global --get-all safe.directory 2>nul | findstr /i /c:"%REPO_FS%" >nul
if errorlevel 1 (
  echo ^>^> registrando pasta como segura ^(safe.directory^) ...
  git config --global --add safe.directory "%REPO_FS%"
)

rem --- 3) inicializa o repo, se necessario ---
if not exist ".git" (
  echo ^>^> inicializando repositorio git ...
  git init || goto erro
)

rem --- 4) garante a branch main (idempotente, mesmo sem commits) ---
git branch -M %BRANCH%

rem --- 5) garante o remoto 'origin' apontando para o repo certo ---
git remote get-url origin >nul 2>nul
if errorlevel 1 (
  echo ^>^> configurando remoto origin ...
  git remote add origin %REMOTO% || goto erro
) else (
  git remote set-url origin %REMOTO%
)

rem --- 6a) identidade do git configurada? (evita erro criptico no commit) ---
git config user.name >nul 2>nul && git config user.email >nul 2>nul
if errorlevel 1 (
  echo ERRO: identidade do git nao configurada. Rode uma vez:
  echo   git config --global user.name  "Seu Nome"
  echo   git config --global user.email "voce@email.com"
  set "RC=1"
  goto fim
)

rem --- 6b) testa a chave SSH (so avisa; nao aborta) ---
echo ^>^> verificando acesso SSH ao GitHub ...
ssh -T -o StrictHostKeyChecking=accept-new -o BatchMode=yes -o ConnectTimeout=10 git@github.com 2>&1 | findstr /i "successfully celibertojr" >nul
if errorlevel 1 (
  echo    [aviso] nao confirmei a autenticacao SSH ^(pode ser chave com senha^).
  echo            Se o push falhar, teste:  ssh -T git@github.com
)

rem --- 7) prepara o commit e mostra o que vai entrar ---
echo ^>^> arquivos que entrarao no commit:
git add .
git status --short

rem --- 8) ha algo para commitar? ---
git diff --cached --quiet
if not errorlevel 1 goto sem_mudancas

set "CONFIRMA="
set /p "CONFIRMA=Confirmar commit e push para %BRANCH%? (s/N): "
if /i not "%CONFIRMA%"=="s" (
  echo cancelado.
  goto fim
)
git commit -m "%MSG%" || goto erro
goto do_push

:sem_mudancas
echo ^>^> nada novo para commitar; tentando apenas enviar o que ja existe ...

:do_push
echo ^>^> enviando para o GitHub (%BRANCH%) ...
git push -u origin %BRANCH%
if errorlevel 1 goto erro_push
echo.
echo ^>^> concluido com sucesso.
goto fim

:erro_push
echo.
echo ERRO no push. Causas comuns:
echo   - o repo remoto ja tem commits ^(ex.: criado com README^):
echo       git pull --rebase origin %BRANCH%
echo     e rode este script de novo;
echo   - chave SSH nao configurada/autorizada no GitHub:
echo       ssh -T git@github.com
set "RC=1"
goto fim

:erro
echo ERRO durante a operacao git. Veja as mensagens acima.
set "RC=1"

:fim
echo.
pause
endlocal & exit /b %RC%
