@echo off
cd /d "%~dp0"
title Meu Muse

echo.
echo Buscando a versao mais nova do Muse no GitHub...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; $url = 'https://github.com/ageunobre/meu-muse/archive/refs/heads/main.zip'; $tmp = Join-Path $env:TEMP 'muse-update'; Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue; New-Item -ItemType Directory -Path $tmp | Out-Null; try { Invoke-WebRequest -Uri $url -OutFile (Join-Path $tmp 'm.zip') -UseBasicParsing -TimeoutSec 60; Expand-Archive -Path (Join-Path $tmp 'm.zip') -DestinationPath $tmp -Force; $src = Join-Path $tmp 'meu-muse-main'; if (-not (Test-Path (Join-Path $src 'app'))) { throw 'pacote incompleto' }; New-Item -ItemType Directory -Path 'app' -Force | Out-Null; Copy-Item -Path (Join-Path $src 'app\*') -Destination 'app' -Recurse -Force; foreach ($f in 'Dockerfile','requirements.txt','docker-compose.yml','ATUALIZAR.bat','.env.example','README.md') { $p = Join-Path $src $f; if (Test-Path $p) { Copy-Item $p '.' -Force } }; Write-Host '  Muse atualizado com a versao mais nova.' } catch { Write-Host '  Nao consegui baixar a atualizacao. Usando a versao que ja esta no PC.' }"

if exist .env goto subir

echo.
echo ===== Configuracao inicial =====
echo.
set /p CHAVE=Cole sua chave do Gemini com o botao direito do mouse e aperte Enter:
if "%CHAVE%"=="" goto semchave

> .env echo PROVEDOR=google
>> .env echo GOOGLE_API_KEY=%CHAVE%
>> .env echo ANTHROPIC_API_KEY=
>> .env echo MODELO_PRINCIPAL=gemini-3.5-flash-lite
>> .env echo DATABASE_URL=postgresql://muse:muse@localhost:5432/muse
>> .env echo HEADLESS=true
>> .env echo MUSE_SENHA=
>> .env echo MAX_PASSOS=60
echo.
echo Arquivo .env criado com sucesso.

:subir
echo.
echo Verificando o Docker...
docker info >nul 2>&1
if errorlevel 1 goto semdocker

docker compose stop app >nul 2>&1
echo Docker OK. Subindo o agente - na primeira vez demora de 5 a 15 minutos.
echo Quando aparecer "Uvicorn running on http://0.0.0.0:8000", abra http://localhost:8000
echo Para desligar, aperte Ctrl+C nesta janela.
echo.
docker compose up --build
pause
exit /b

:semdocker
echo.
echo O Docker Desktop nao esta aberto ou ainda esta iniciando.
echo Abra o Docker Desktop, espere aparecer "Engine running" e rode este arquivo de novo.
pause
exit /b

:semchave
echo Nenhuma chave colada. Rode este arquivo de novo.
pause
exit /b
