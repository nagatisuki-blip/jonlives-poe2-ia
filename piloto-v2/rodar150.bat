@echo off
cd /d C:\Users\SEU_USUARIO\Muse\piloto-exe-v2
MusePilotoPoE2v2.exe --rodar 150 > rodar150-out.txt 2>&1
echo SAIDA=%ERRORLEVEL% >> rodar150-out.txt
