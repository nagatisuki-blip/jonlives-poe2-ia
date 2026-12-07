@echo off
cd /d C:\Users\SEU_USUARIO\Muse\piloto-exe-v2
MusePilotoPoE2v2.exe --observar 60 > observar-out.txt 2>&1
echo SAIDA=%ERRORLEVEL% >> observar-out.txt
