# Passo 1e: desativar Steam Input so para o PoE 2 (AppID 2694490)
# 1) fecha o jogo e a Steam  2) backup do localconfig.vdf
# 3) insere UseSteamControllerConfig 0 no bloco apps/2694490
# 4) poe o PoE2 em modo gamepad no config do jogo
$ErrorActionPreference = 'Continue'
Write-Output '=== fechando jogo ==='
Stop-Process -Name PathOfExileSteam -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 5
Get-Process PathOfExileSteam -ErrorAction SilentlyContinue | Select-Object Id | Format-Table | Out-String | Write-Output
Write-Output '=== fechando Steam ==='
Stop-Process -Name steam -Force -ErrorAction SilentlyContinue
Stop-Process -Name steamwebhelper -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 8
Get-Process steam, steamwebhelper -ErrorAction SilentlyContinue | Select-Object Name, Id | Format-Table | Out-String | Write-Output

$lc = 'C:\Program Files (x86)\Steam\userdata\SEU_STEAM_USER_ID\config\localconfig.vdf'
Write-Output ('localconfig antes: ' + (Get-Item $lc).LastWriteTime + ' bytes=' + (Get-Item $lc).Length)
Copy-Item $lc "$lc.bak-muse-20261207" -Force
Write-Output 'backup criado: localconfig.vdf.bak-muse-20261207'

$txt = [IO.File]::ReadAllText($lc)
if ($txt -match 'UseSteamControllerConfig') {
  Write-Output 'JA EXISTE UseSteamControllerConfig no arquivo - nao vou duplicar'
  Select-String -Path $lc -Pattern 'UseSteamControllerConfig' | ForEach-Object { $_.LineNumber.ToString() + ': ' + $_.Line.Trim() } | Write-Output
} else {
  $tab = [char]9
  $insert = $tab + $tab + $tab + $tab + $tab + '"UseSteamControllerConfig"' + $tab + $tab + '"0"'
  $pattern = '("2694490"\s*\{\s*"LastPlayed"\s*"1796617368"[^}]*?"LaunchOptions"\s*"[^"]*")'
  $novo = [regex]::Replace($txt, $pattern, '$1' + "`r`n" + $insert, 1)
  if ($novo -eq $txt) {
    Write-Output 'ERRO: padrao do bloco 2694490 nao encontrado - arquivo NAO alterado'
  } else {
    [IO.File]::WriteAllText($lc, $novo, (New-Object System.Text.UTF8Encoding($false)))
    Write-Output 'UseSteamControllerConfig 0 inserido no bloco apps/2694490'
  }
}
Write-Output '=== verificacao ==='
Select-String -Path $lc -Pattern 'UseSteamControllerConfig|LaunchOptions' | ForEach-Object { $_.LineNumber.ToString() + ': ' + $_.Line.Trim() } | Write-Output
Write-Output ('localconfig depois: ' + (Get-Item $lc).LastWriteTime + ' bytes=' + (Get-Item $lc).Length)

Write-Output '=== PoE2 modo gamepad ==='
& 'C:\Users\SEU_USUARIO\Muse\set-modo-gamepad.ps1'
Write-Output '=== FIM 1e ==='
