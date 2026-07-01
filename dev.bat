@echo off
rem ---------------------------------------------------------------------------
rem  "Onde esta o buraco" - script de desenvolvimento (Windows / cmd.exe).
rem  Sem argumento, abre um MENU numerado. Tambem aceita subcomandos diretos:
rem    dev.bat menu     abre o menu interativo (padrao)
rem    dev.bat setup    cria a .venv, instala as dependencias e verifica tudo
rem    dev.bat doctor   verifica se todos os requisitos estao satisfeitos
rem    dev.bat test     testes do backend (pytest) + sintaxe do frontend (Node)
rem    dev.bat serve    sobe a API + frontend em http://127.0.0.1:8000
rem    dev.bat check    setup + test  (rode antes dos testes praticos)
rem
rem  Codigo de saida: 0 = tudo OK; 1 = alguma falha (util para automacao).
rem ---------------------------------------------------------------------------
setlocal EnableExtensions

rem entra na pasta backend, independentemente de onde o .bat foi chamado
cd /d "%~dp0backend"

set "VENV=.venv"
if not defined PYTHON set "PYTHON=python"

set "CMD=%~1"
if not defined CMD set "CMD=menu"

if /i "%CMD%"=="menu"   goto menu
if /i "%CMD%"=="setup"  call :do_setup & goto fim
if /i "%CMD%"=="doctor" call :do_doctor & goto fim
if /i "%CMD%"=="test"   call :do_test_full & goto fim
if /i "%CMD%"=="serve"  call :do_serve_full & goto fim
if /i "%CMD%"=="check"  call :do_check & goto fim
goto menu

rem ------------------------------- MENU -------------------------------
:menu
echo.
echo ===== Onde esta o buraco - menu =====
echo  1^) Verificar requisitos ^(doctor^)
echo  2^) Instalar/atualizar dependencias ^(setup^)
echo  3^) Rodar testes ^(pytest + sintaxe do frontend^)
echo  4^) Subir servidor ^(http://127.0.0.1:8000^)
echo  5^) Verificar + testar TUDO ^(check - use antes dos testes praticos^)
echo  0^) Sair
set "opc="
set /p "opc=Escolha uma opcao: "
if "%opc%"=="0" goto fim
if "%opc%"=="1" call :do_doctor & goto menu_pause
if "%opc%"=="2" call :do_setup & goto menu_pause
if "%opc%"=="3" call :do_test_full & goto menu_pause
if "%opc%"=="4" call :do_serve_full & goto menu_pause
if "%opc%"=="5" call :do_check & goto menu_pause
echo opcao invalida.
goto menu

:menu_pause
echo.
pause
goto menu

rem ----------------------------- subrotinas -----------------------------
:do_setup
if not exist "%VENV%\Scripts\python.exe" (
  echo ^>^> criando ambiente virtual em backend\%VENV% ...
  "%PYTHON%" -m venv "%VENV%"
  if errorlevel 1 (
    echo ERRO ao criar a venv. Verifique se o Python esta instalado e no PATH.
    exit /b 1
  )
)
if not exist "%VENV%\Scripts\python.exe" (
  echo ERRO: venv incompleta ^(falta %VENV%\Scripts\python.exe^).
  echo Apague a pasta backend\%VENV% e rode 'dev.bat setup' de novo.
  exit /b 1
)
call "%VENV%\Scripts\activate.bat"
echo ^>^> instalando dependencias ^(runtime + testes^) ...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements-dev.txt
if errorlevel 1 (
  echo [X] falha ao instalar dependencias.
  exit /b 1
)
echo ^>^> verificando requisitos ...
python check_requirements.py
exit /b %errorlevel%

:do_doctor
if not exist "%VENV%\Scripts\python.exe" (
  echo venv nao encontrada - use a opcao 2 ^(setup^) primeiro.
  exit /b 1
)
call "%VENV%\Scripts\activate.bat"
python check_requirements.py
exit /b %errorlevel%

:do_setup_if_needed
if exist "%VENV%\Scripts\python.exe" exit /b 0
call :do_setup
exit /b %errorlevel%

:do_js_check
where node >nul 2>nul
if errorlevel 1 (
  echo    [aviso] Node.js nao encontrado - pulando a checagem de sintaxe do
  echo            frontend ^(opcional; https://nodejs.org para habilitar^).
  exit /b 0
)
echo ^>^> checando sintaxe do frontend ^(node --check app.js^) ...
node --check "..\frontend\app.js"
if errorlevel 1 exit /b 1
echo    frontend\app.js sem erros de sintaxe.
exit /b 0

:do_test_full
call :do_setup_if_needed
if errorlevel 1 (
  echo [X] setup falhou - nao da para rodar os testes.
  exit /b 1
)
call "%VENV%\Scripts\activate.bat"
echo ^>^> rodando testes do backend ^(pytest^) ...
python -m pytest tests/ -q
if errorlevel 1 (
  echo.
  echo [X] TESTES DO BACKEND FALHARAM - corrija antes dos testes praticos.
  exit /b 1
)
call :do_js_check
if errorlevel 1 (
  echo.
  echo [X] SINTAXE DO FRONTEND COM ERRO - corrija antes dos testes praticos.
  exit /b 1
)
echo.
echo [OK] Tudo passou: backend testado e frontend sem erro de sintaxe.
exit /b 0

:do_serve_full
call :do_setup_if_needed
if errorlevel 1 (
  echo [X] setup falhou - nao da para subir o servidor.
  exit /b 1
)
call "%VENV%\Scripts\activate.bat"
echo ^>^> servidor em http://127.0.0.1:8000  ^(Ctrl+C para parar^)
uvicorn main:app --reload
exit /b %errorlevel%

:do_check
call :do_setup
if errorlevel 1 (
  echo.
  echo [X] SETUP FALHOU - veja as mensagens acima.
  exit /b 1
)
call :do_test_full
exit /b %errorlevel%

:fim
endlocal & exit /b %errorlevel%
