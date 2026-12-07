#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Sincroniza a sabedoria da IA visual com guias/wiki de PoE 2.

Busca as paginas do Fextralife Wiki (Keth, A Cidade das Sete Aguas),
extrai as frases sobre inimigos, chefes, segredos e rota, e grava em
`sabedoria-poe2.json` (campo `fontes_web`) + atualiza `atualizado_em`.
Nunca apaga as regras compiladas de `guia-aprendizado.md` — so soma.

Uso:
  python3 sincronizar-sabedoria.py [--json caminho/sabedoria-poe2.json]
"""
import argparse
import datetime
import json
import re
import sys
import urllib.request
from pathlib import Path

WIKI = {
    "keth": "https://pathofexile2.wiki.fextralife.com/Keth",
    "cidade_sete_aguas": "https://pathofexile2.wiki.fextralife.com/The+City+of+Seven+Waters",
}
CHAVES = ("Kabala", "Shrine", "Keth", "Lost City", "Buried Shrines",
          "Azarian", "Serpent", "Venom", "checkpoint", "amulet", "gold")
UA = {"User-Agent": "Mozilla/5.0 (Muse IA Visual PoE2 - sincronizar-sabedoria)"}


def buscar(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        html = r.read().decode("utf-8", "replace")
    texto = re.sub(r"<[^>]+>", " ", html)
    texto = re.sub(r"\s+", " ", texto)
    return texto


def extrair(texto):
    frases = []
    for pedaco in re.split(r"(?<=[.!?])\s+", texto):
        p = pedaco.strip()
        if 40 < len(p) < 400 and any(k.lower() in p.lower() for k in CHAVES):
            frases.append(p)
    # tira repetidas, mantem ordem
    unicas = []
    for f in frases:
        if f not in unicas:
            unicas.append(f)
    return unicas[:40]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", default=str(
        Path(__file__).resolve().parent / "sabedoria-poe2.json"))
    args = ap.parse_args()
    caminho = Path(args.json)
    dados = json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else {}
    fontes_web = dados.get("fontes_web", {})
    for nome, url in WIKI.items():
        try:
            frases = extrair(buscar(url))
            fontes_web[nome] = {"url": url, "frases": frases,
                                "n_frases": len(frases)}
            print(f"{nome}: {len(frases)} frases uteis de {url}")
        except Exception as e:
            print(f"{nome}: FALHOU ({e}) — mantido o que ja havia", file=sys.stderr)
    dados["fontes_web"] = fontes_web
    dados["atualizado_em"] = datetime.datetime.now(
        datetime.timezone(datetime.timedelta(hours=-3))).isoformat()
    caminho.write_text(json.dumps(dados, ensure_ascii=False, indent=2),
                       encoding="utf-8")
    print(f"sabedoria atualizada: {caminho}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
