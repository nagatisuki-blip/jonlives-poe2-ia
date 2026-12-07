#!/usr/bin/env python3
"""Pulso curto de botao no controle virtual (um toque, sem repeticao).

Uso: toque.py "<LX LY RX RY BOTOES LT RT>" [ms]
Ex: toque.py "0 0 0 0 1 0 0"      -> D-pad Cima, 300ms
    toque.py "0 0 0 0 4096 0 0" 600 -> botao A, 600ms
"""
import subprocess
import sys

ESTADO = sys.argv[1]
# v2.1 (07/12): 150 ms (era 300) — 1 passo no menu, sem pular.
# Para varios toques seguidos, use dpad.py (1 so SSH para a
# sequencia inteira) em vez de um toque.py por toque.
MS = sys.argv[2] if len(sys.argv) > 2 else "150"
cmd = (
    'powershell -NoProfile -File C:\\Users\\SEU_USUARIO\\Muse\\toque.ps1 '
    f'"{ESTADO}" {MS}'
)
r = subprocess.run(
    ["python3", "/home/hatch/workspace/pc-access/pc_rapido.py", cmd],
    capture_output=True, text=True,
)
print(r.stdout, end="")
print(r.stderr, end="", file=sys.stderr)
sys.exit(r.returncode)
