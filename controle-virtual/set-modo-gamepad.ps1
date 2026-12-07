# Troca o metodo de entrada do PoE 2 para gamepad (controle) no config.
# Valores validos de user_input_mode (confirmado em configs reais):
# mouse_and_keyboard, wasd, gamepad. Backup antes de editar.
$cfg = 'C:\Users\SEU_USUARIO\Documents\My Games\Path of Exile 2\poe2_production_Config.ini'
Copy-Item $cfg "$cfg.bak-muse-gamepad-20261207" -Force
$texto = Get-Content $cfg -Raw
if ($texto -match 'user_input_mode=gamepad') {
    Write-Output 'ja estava gamepad'
} else {
    $texto = $texto -replace 'user_input_mode=\w+', 'user_input_mode=gamepad'
    Set-Content $cfg $texto -Encoding ASCII
    Write-Output 'user_input_mode=gamepad aplicado'
}
Select-String -Path $cfg -Pattern 'user_input_mode|auto_input' | ForEach-Object { $_.Line }
