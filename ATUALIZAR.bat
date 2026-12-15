@echo off
cd /d "%~dp0"
title Atualizar Meu Muse

if not exist app\agente.py goto pastaerrada

echo.
echo Procurando arquivos novos na pasta Downloads...
echo.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d = Join-Path $env:USERPROFILE 'Downloads'; $n = 0; $z = Get-ChildItem -Path $d -Filter 'muse-atualizacao*.zip' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1; $marca = '.ultima-atualizacao'; if ($z -and ((-not (Test-Path $marca)) -or ($z.LastWriteTime -gt (Get-Item $marca).LastWriteTime))) { Expand-Archive -Path $z.FullName -DestinationPath '.' -Force; Set-Content -Path $marca -Value $z.Name; (Get-Item $marca).LastWriteTime = $z.LastWriteTime; Write-Host ('  Pacote aplicado: ' + $z.Name); $n++ }; foreach ($nome in 'agente','ferramentas','memoria','servidor','navegador','config') { $f = Get-ChildItem -Path $d -Filter ($nome + '*.py') -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1; $alvo = Join-Path 'app' ($nome + '.py'); if ($f -and ((-not (Test-Path $alvo)) -or ($f.LastWriteTime -gt (Get-Item $alvo).LastWriteTime))) { Copy-Item $f.FullName $alvo -Force; Write-Host ('  Atualizado: ' + $nome + '.py'); $n++ } }; if ($n -eq 0) { Write-Host '  Nenhum arquivo novo encontrado. O Muse ja esta atualizado.' }"

echo.
echo Desligando a versao antiga, se estiver rodando...
docker compose stop app >nul 2>&1
echo.
call INICIAR.bat
exit /b

:pastaerrada
echo.
echo Este arquivo precisa ficar DENTRO da pasta muse-clone,
echo junto com o INICIAR.bat. Mova ele para la e rode de novo.
pause
exit /b
