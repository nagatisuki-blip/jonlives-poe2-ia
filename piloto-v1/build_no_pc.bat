@echo off
REM Reconstroi o MusePilotoPoE2.exe no proprio PC (Windows 11, Python 3.12)
cd /d %~dp0
pip install --quiet pyinstaller
pyinstaller --clean --onefile --windowed --name MusePilotoPoE2 muse_piloto.py
if exist dist\MusePilotoPoE2.exe (
  copy /y dist\MusePilotoPoE2.exe MusePilotoPoE2.exe
  echo.
  echo OK: MusePilotoPoE2.exe pronto.
) else (
  echo.
  echo FALHOU: dist\MusePilotoPoE2.exe nao foi criado. Veja o erro acima.
)
pause
