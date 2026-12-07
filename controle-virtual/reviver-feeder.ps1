# Revive via controle do FEEDER (indice 0, o que o jogo escuta):
# D-pad BAIXO 600ms + A 800ms, escrevendo em controle-estado.txt.
# (07/12/2026 17:19: D-pad CIMA + A falhou 3x seguidas apos a morte
# das 17:13, e A sozinho falhou 2x — o foco do controle na tela da
# morte NAO estava no botao REVIVER; D-pad BAIXO + A reviveu na
# 1a tentativa. O Y (alternar tela da morte) funcionava — o input
# chegava ao jogo, so o foco estava no lugar errado.)
# O MuseReviver antigo plugava um SEGUNDO controle (indice 1) e o jogo
# ignorava — por isso o revive de 14:28:19 nao funcionou.
$E = 'C:\Users\joaoluiz\Muse\controle-estado.txt'
Set-Content -Path $E -Value '0 0 0 0 2 0 0' -NoNewline
Start-Sleep -Milliseconds 600
Set-Content -Path $E -Value '0 0 0 0 0 0 0' -NoNewline
Start-Sleep -Milliseconds 400
Set-Content -Path $E -Value '0 0 0 0 4096 0 0' -NoNewline
Start-Sleep -Milliseconds 800
Set-Content -Path $E -Value '0 0 0 0 0 0 0' -NoNewline
'REVIVER-FEEDER ok'
