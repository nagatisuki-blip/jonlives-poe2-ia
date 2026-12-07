@echo off
cd /d C:\Users\SEU_USUARIO\Muse\piloto-exe-v2
MusePilotoPoE2v2.exe --selftest > selftest-out.txt 2>&1
echo SAIDA=%ERRORLEVEL% >> selftest-out.txt
