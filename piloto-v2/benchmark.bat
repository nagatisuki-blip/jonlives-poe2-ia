@echo off
cd /d C:\Users\SEU_USUARIO\Muse\piloto-exe-v2
MusePilotoPoE2v2.exe --benchmark > benchmark-out.txt 2>&1
echo SAIDA=%ERRORLEVEL% >> benchmark-out.txt
