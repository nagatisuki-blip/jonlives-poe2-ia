@echo off
powershell -NoProfile -File C:\Users\SEU_USUARIO\Muse\probe-foco.ps1 > C:\Users\SEU_USUARIO\Muse\probe-foco-out.txt 2>&1
echo SAIDA=%ERRORLEVEL% >> C:\Users\SEU_USUARIO\Muse\probe-foco-out.txt
