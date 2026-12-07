#!/usr/bin/env python3
"""Sequencia de toques no D-pad/botoes em UMA so conexao SSH.

Uso: dpad.py cima cima direita A [ms=150] [gap=60]
  - cada toque: 150 ms (1 passo no menu, sem pular), 60 ms entre
    toques. Total de 4 toques: ~0,8 s + 1 SSH (~3 s) = ~4 s.
  - ANTES: 1 toque.py por toque = 1 SSH + 1 powershell cada,
    ~3 s POR toque (4 toques = ~12 s, com risco de pular passos
    quando dois toques se sobrepunham). Medido em 07/12/2026.
Nomes: cima, baixo, esquerda, direita, A, B, X, Y, zero (pausa).
Ex: dpad.py cima A        -> sobe 1 item e confirma
    dpad.py baixo baixo A -> desce 2 itens e confirma
"""
import subprocess
import sys
import time

NOMES = {"cima": "1", "baixo": "2", "esquerda": "4", "direita": "8",
         "A": "4096", "B": "8192", "X": "16384", "Y": "32768",
         "zero": "0", "pausa": "0"}


def main():
    args = [a for a in sys.argv[1:]]
    ms = "150"
    gap = "60"
    passos = []
    for a in args:
        if a.startswith("ms="):
            ms = a[3:]
        elif a.startswith("gap="):
            gap = a[4:]
        elif a.lower() in NOMES:
            passos.append(NOMES[a.lower()])
        elif a in NOMES:
            passos.append(NOMES[a])
        else:
            print(f"toque desconhecido: {a} (use: {sorted(NOMES)})",
                  file=sys.stderr)
            return 2
    if not passos:
        print("Uso: dpad.py cima baixo A [ms=150] [gap=60]",
              file=sys.stderr)
        return 2
    seq = ",".join(passos)
    cmd = (
        'powershell -NoProfile -File '
        'C:\\Users\\SEU_USUARIO\\Muse\\dpad-sequencia.ps1 '
        f'"{seq}" {ms} {gap}'
    )
    t0 = time.time()
    r = subprocess.run(
        ["python3", "/home/hatch/workspace/pc-access/pc_rapido.py", cmd],
        capture_output=True, text=True,
    )
    print(r.stdout, end="")
    print(r.stderr, end="", file=sys.stderr)
    print(f"sequencia de {len(passos)} toques em "
          f"{time.time() - t0:.1f}s total")
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
