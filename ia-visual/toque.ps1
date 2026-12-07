param([string]$Estado, [int]$Ms = 150)  # v2.1: era 300 ms (pulava passos no menu)
Set-Content -Path 'C:\Users\SEU_USUARIO\Muse\controle-estado.txt' -Value $Estado -NoNewline
Start-Sleep -Milliseconds $Ms
Set-Content -Path 'C:\Users\SEU_USUARIO\Muse\controle-estado.txt' -Value '0 0 0 0 0 0 0' -NoNewline
