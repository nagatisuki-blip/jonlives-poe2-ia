param([string]$Seq, [int]$Ms = 150, [int]$GapMs = 60)
# Sequencia de toques no controle virtual em UMA so chamada.
# Seq: codigos de botoes separados por virgula.
# D-pad: cima=1 baixo=2 esquerda=4 direita=8; A=4096 B=8192
# X=16384 Y=32768; 0 = pausa (sem botao, so espera).
# Cada toque: $Ms ms pressionado + $GapMs ms de folga.
# Antes, cada toque era 1 SSH + 1 powershell (~3 s por toque);
# agora a sequencia inteira custa ~($Ms+$GapMs) por toque.
$estado = 'C:\Users\SEU_USUARIO\Muse\controle-estado.txt'
foreach ($cod in ($Seq -split ',')) {
    $cod = $cod.Trim()
    if ($cod -eq '') { continue }
    Set-Content -Path $estado -Value "0 0 0 0 $cod 0 0" -NoNewline
    Start-Sleep -Milliseconds $Ms
    Set-Content -Path $estado -Value '0 0 0 0 0 0 0' -NoNewline
    Start-Sleep -Milliseconds $GapMs
}
Write-Output "sequencia concluida: $Seq"
