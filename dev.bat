@echo off
rem ---------------------------------------------------------------------------
rem  "Onde esta o buraco" - script de desenvolvimento (Windows / cmd.exe).
rem  Sem argumento, abre um MENU numerado. Tambem aceita subcomandos diretos:
rem    dev.bat menu     abre o menu interativo (padrao)
rem    dev.bat setup    cria a .venv, instala as dependencias e verifica tudo
rem    dev.bat doctor   verifica se todos os requisitos estao satisfeitos
rem    dev.bat test     roda a suite de testes (pytest)
rem    dev.bat serve    sobe a API + frontend em http://127.0.0.1:8000
rem    dev.bat check    setup + test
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
echo  3^) Rodar testes ^(pytest^)
echo  4^) Subir servidor ^(http://127.0.0.1:8000^)
echo  5^) Verificar + testar ^(check^)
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
if not exist "%VENV%\" (
  echo ^>^> criando ambiente virtual em backend\%VENV% ...
  "%PYTHON%" -m venv "%VENV%"
  if errorlevel 1 (
    echo ERRO ao criar a venv. Verifique se o Python esta instalado e no PATH.
    exit /b 1
  )
)
call "%VENV%\Scripts\activate.bat"
echo ^>^> instalando dependencias ^(runtime + testes^) ...
python -m pip install --upgrade pip >nul
python -m pip install -r requirements-dev.txt
if errorlevel 1 exit /b 1
echo ^>^> verificando requisitos ...
python check_requirements.py
exit /b %errorlevel%

:do_doctor
if not exist "%VENV%\" (
  echo venv nao encontrada - use a opcao 2 ^(setup^) primeiro.
  exit /b 1
)
call "%VENV%\Scripts\activate.bat"
python check_requirements.py
exit /b %errorlevel%

:do_setup_if_needed
if not exist "%VENV%\" call :do_setup
exit /b 0

:do_test_full
call :do_setup_if_needed
call "%VENV%\Scripts\activate.bat"
echo ^>^> rodando testes ...
python -m pytest tests/ -q
exit /b %errorlevel%

:do_serve_full
call :do_setup_if_needed
call "%VENV%\Scripts\activate.bat"
echo ^>^> servidor em http://127.0.0.1:8000  ^(Ctrl+C para parar^)
uvicorn main:app --reload
exit /b %errorlevel%

:do_check
call :do_setup
if errorlevel 1 exit /b 1
call "%VENV%\Scripts\activate.bat"
echo ^>^> rodando testes ...
python -m pytest tests/ -q
exit /b %errorlevel%

:fim
endlocal
