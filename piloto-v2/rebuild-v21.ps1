# Reconstroi o MusePilotoPoE2v2.exe no PC (v2.1: movimento acelerado
# + orientacao rapida). Mesmos flags do build v2 anterior.
# CORRECAO 07/12 11:24: o build morria no ato porque o PyInstaller
# 7.0 emite um aviso DEPRECATION ("rodar como admin nao e
# necessario") e o $ErrorActionPreference='Stop' transformava o
# aviso em erro fatal. Agora: 'Continue' + verificacao do exe.
$ErrorActionPreference = 'Continue'
$dir = "C:\Users\SEU_USUARIO\Muse\piloto-exe-v2"
Start-Transcript -Path "$dir\build-v21-transcript.txt" -Force | Out-Null
Set-Location $dir
$py = "C:\Program Files\Python312\python.exe"
Write-Output "inicio do build: $(Get-Date)"
& $py -m PyInstaller --clean --noconfirm --onefile --windowed --name MusePilotoPoE2v2 muse_piloto_v2.py *>&1 | Tee-Object -FilePath "$dir\build-v21-log.txt"
Write-Output "PyInstaller saiu com codigo $LASTEXITCODE"
Stop-Transcript | Out-Null
if (Test-Path "$dir\dist\MusePilotoPoE2v2.exe") {
    Copy-Item "$dir\dist\MusePilotoPoE2v2.exe" "$dir\MusePilotoPoE2v2.exe" -Force
    Write-Output "OK: MusePilotoPoE2v2.exe reconstruido (v2.1)"
    Get-Item "$dir\MusePilotoPoE2v2.exe" | Select-Object LastWriteTime, Length | Format-List | Out-String | Write-Output
} else {
    Write-Output "FALHOU: dist\MusePilotoPoE2v2.exe nao foi criado"
    Get-Content "$dir\build-v21-log.txt" -Tail 30 | Write-Output
    exit 1
}
