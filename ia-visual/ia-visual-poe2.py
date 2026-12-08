#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IA VISUAL — Path of Exile 2 (Darkmaister, Guerreiro Nv.26, Keth)
===============================================================
Ve a tela do jogo em tempo real (mss + OpenCV), decide o que fazer e
controla o Darkmaister pelo controle virtual ViGEm (via o feeder
persistente MuseControlePersistente, que aplica o estado de
C:\\Users\\SEU_USUARIO\\Muse\\controle-estado.txt a cada ~100ms).

O QUE ELA ENXERGA:
  - HP e mana pelos orbes (mesmas formulas do piloto-combate.ps1)
  - Inimigos: barras de vida vermelhas + movimento ao redor do personagem
  - Paredes/travamento: mudanca so nas bordas da tela
  - Pausa / morte (HP zerado)

O QUE ELA DECIDE (maestro, separado da execucao):
  PAUSADO | MORTO | CRITICO (HP<25%: LB+RT+recuo, para se nao recuperar)
  FRASCO (vida D-pad cima HP<85%, mana D-pad direita mana<30% — NUNCA
  teclado "1"/"2", que troca o modo de entrada e trava o analogico)
  | RECUO (dano sem inimigo visivel)
  ATACAR (Y -> RB -> X, mira com analogico direito) | APROXIMAR | DESVIAR
  EXPLORAR (andar em varios angulos, variacao humana)
  Estados no JOGAR (Joao, 07/12/2026): EXPLORAR (so anda, NAO ataca nada,
  nem inimigo aparente) <-> ATACAR (so com inimigo CONFIRMADO: barra
  vermelha, dano no HP, ou aproximacao agressiva). Sem varredura no vazio.
MODO CHEFE (Joao, 07/12/2026 14:44 — nao desviar do chefe, aprimorar
a batalha): a barra larga no topo da tela identifica o chefe; contra
ele o frasco de vida sai aos 90% (85% normal), apos rajada >= 10% a
IA fica 4 s afastada com escudo sem atacar (so volta com HP >= 70%),
cada ciclo de combo Y->RB->X e seguido de 2 s de respiro de lado, e
em HP critico ela foge com LB+RT+frasco em vez de parar a rodada.

PONTUACAO PySC2 (07/12/2026 — licoes do google-deepmind/pysc2, ver
~/workspace/poe2/pysc2-aprendizado.md): como no BaseAgent (reward
acumulado) e nos mini-games (score por evento, ex. DefeatRoaches
+10 por abate / -1 por unidade perdida), a rodada ganha pontos
puros de avaliacao — NAO mudam nenhuma decisao: +1 por golpe
confirmado, -10 por morte, -5 por ataque sem inimigo (acao fora
da mascara de acoes validas), -1 por travada, +10 se terminar
sem morrer. Serve para comparar rodadas e medir se uma mudanca
ajudou ou piorou, sem precisar de rede neural nem API do jogo
(PoE 2 nao tem API — so visao de tela).

OVERLAY: janela sempre no topo, canto superior esquerdo (nao cobre o centro),
mostra HP%, mana%, inimigo + distancia, proxima acao e tempo de decisao (ms).
A janela nunca rouba o foco do jogo (WS_EX_NOACTIVATE + WS_EX_TRANSPARENT).

SABEDORIA (100% de sabedoria, ligada em guias/wiki/videos):
  A IA carrega `sabedoria-poe2.json` (compilado de `guia-aprendizado.md` +
  Fextralife Wiki + videos do Mano Imp e Professor Lih) e usa nas decisoes:
  combo Y->RB (Pancada prepara, Esmaga detona), ritmo de combate (atacar
  DEPOIS de desviar), escudo recarrega parado 4s sem dano, ponto fraco
  raio 1% (recuar cedo em Keth), rota por fases, meta de XP 28,5 antes de
  Jamanra, taticas da Kabala e do Azarian, e so atacar com barra vermelha
  confirmada (nunca NPCs da vila).
  WIKI FEXTRALIFE (07/12/2026, estudo amplo — ver guia-aprendizado.md):
  Y 1x e cancelar no RB (o 2o golpe da Pancada e lento); chefe:
  Terremoto -> X, e procurar a gema Perfect Strike; rolar ATRAVES do
  chefe, nunca para tras; RT em rajadas curtas (segurar o escudo ate
  encher o medidor quebra a postura; flash vermelho = imbloqueavel);
  Topaz Charm (+25% raio por 4 s) e o remedio imediato do raio 1%;
  Ato 2 precisa de 85% bruto para 75% efetivo (penalidade -10%);
  escudo recarrega 12,5%/s apos 4 s, e caos tira o dobro do escudo;
  ascendencia recomendada: Tita (decisao do Joao); Arauto Vulcanico
  ligado (30 Espirito, overkill >=20% explode). A regra ativa aparece no overlay e no
  status.json ("sabedoria"). O script `sincronizar-sabedoria.py` atualiza
  o JSON a partir do wiki.

MOVIMENTACAO (modulo dedicado): a classe Movimentacao decide PARA ONDE
andar, quando desviar, quando pular, quando recuar — com comandos rapidos
e precisos pelo ViGEm — e APRENDE com cada movimento: registra o resultado
de cada manobra (travou? chegou? tomou dano?) e ajusta a proxima decisao
(evita setores que travaram, alterna o lado do desvio quando o anterior
falhou, nao repete salto que nao aproximou). Estado persistido em
`ia-visual-movimento.json`.

Modos:
  --modo observar : so anda (devagar), ve e mostra. Sem ataques. Defesa ligada.
  --modo jogar    : joga de verdade (ataques, rotacao, recuo, frascos).
  --duracao SEG   : tempo maximo da rodada (padrao 600).
  --rumo LX,LY   : direcao de exploracao (analogico esquerdo, -20000..20000).

Parada: escrever PARAR em C:\\Users\\SEU_USUARIO\\Muse\\ia-visual-controle.txt
        ou esperar a duracao. Ao sair, zera o controle e grava o resumo.
"""
import argparse
import ctypes
import json
import math
import os
import random
import subprocess
import sys
import time
import traceback
from pathlib import Path

import numpy as np
import cv2
import mss
import tkinter as tk

# ---------------------------------------------------------------- constantes
MUSE = Path(r"C:\Users\SEU_USUARIO\Muse")
ESTADO = MUSE / "controle-estado.txt"
LOG = MUSE / "ia-visual-log.txt"
STATUS = MUSE / "ia-visual-status.json"
CONTROLE = MUSE / "ia-visual-controle.txt"
RESUMO = MUSE / "ia-visual-resumo.json"

W, H = 1440, 900
CX, CY = 720, 450

# Botoes XUSB (mesmos do piloto-combate.ps1)
A, B, X, Y, LB, RB = 4096, 8192, 16384, 32768, 256, 512
VIEW, START_BTN = 32, 16  # View (Back) abre o inventario; Start abre o menu
# D-pad (campo BOTOES do controle virtual)
DPAD_CIMA, DPAD_BAIXO, DPAD_ESQ, DPAD_DIR = 1, 2, 4, 8

RUMOS = {
    "L": (20000, 0), "LESTE": (20000, 0),
    "ESE": (19000, 6000), "SE": (14000, 14000), "SSE": (6000, 19000),
    "S": (0, 20000), "SSO": (-6000, 19000), "SO": (-14000, 14000),
    "OSO": (-19000, 4000), "O": (-20000, 0), "OESTE": (-20000, 0),
    "ONO": (-19000, -4000), "NO": (-14000, -14000), "N": (0, -20000),
    "NE": (14000, -14000), "ENE": (19000, -6000),
}

# ---------------------------------------------------------------- sabedoria
# Base de conhecimento (guias + wiki + videos) — ver sabedoria-poe2.json.
# Se o arquivo nao existir no PC, usa os padroes embutidos (nunca quebra).
SABEDORIA_ARQ = MUSE / "ia-visual-poe2" / "sabedoria-poe2.json"
MOVIMENTO_ARQ = MUSE / "ia-visual-poe2" / "ia-visual-movimento.json"
SABEDORIA_PADRAO = {
    "personagem": {"ponto_fraco": "raio 1%", "ponto_forte": "caos 49%",
                   "anel_protegido": "Pecado Original"},
    "regras_decisao": {
        "combo_grupo": {"sequencia": ["Y", "RB", "X", "A", "B"]},
        # REEL ZYRAAN (08/12/2026 — ERRO 12, SO O DPS): o DPS exibido
        # nao captura tudo — suporte que atinge MAIS inimigos pode
        # baixar o DPS do painel e melhorar o combate real. Nao trocar
        # gema/habilidade so porque o DPS caiu; avaliar por tempo de
        # kill (grupo/chefe) e mana. Por isso o Y (AoE) continua
        # abrindo o combo mesmo com DPS menor que o X. Detalhe em
        # sabedoria-poe2.json > regras_decisao.dps_nao_e_tudo.
        "dps_nao_e_tudo": {},
        # REEL ZYRAAN (08/12/2026 — ERRO 11, PONTOS PASSIVOS): ler as
        # TAGS da habilidade antes de escolher o no — dano de fogo NAO
        # e necessariamente magia; "dano magico aumentado" nao ajuda
        # habilidade de ATAQUE de fogo. So nos com as tags do Guerreiro
        # (Ataque/slam/corpo a corpo/area/fisico). Implacavel verificado:
        # +15% armadura, +0,5% regen, +10 FOR — nenhum bonus depende de
        # tag de dano, continua sendo a alocacao certa do ponto restante.
        # Detalhe em sabedoria-poe2.json > regras_decisao.tags_passivas.
        "tags_passivas": {},
        "escudo_recarrega": {},
        "rajada_chefe": {},
        "ritmo_combate": {},
        "so_atacar_com_certeza": {},
        # WIKI FEXTRALIFE (07/12/2026 — guia-aprendizado.md, secao Wiki
        # Fextralife): Rolling Slam tem 2 golpes e o 2o e lento — Y 1x e
        # cancelar no RB ja e o que a IA faz (Y 1x/ciclo, RB no tick
        # seguinte); contra chefe rolar ATRAVES dele, nunca para tras;
        # RT em rajadas curtas (segurar o escudo ate encher o medidor
        # quebra a postura); Topaz Charm = remedio imediato do raio 1%
        # (recomendacao — a IA nao equipa charme sozinha); chefe sem
        # Perfect Strike: Terremoto no chao -> X enquanto espera explodir.
        "cancelar_segundo_golpe": {},
        "chefe_rolar_atraves": {"descricao": "Contra chefe colado, rolar ATRAVES dele / para o lado, nunca para tras em linha reta — implementado: rajada com chefe <= 200 px rola de lado (LB+RT). Recuo reto so com HP critico <25% ou para recarregar longe."},
        "escudo_quebra_postura": {},
        "charme_topazio": {},
        "terremoto_chefe": {},
        # YOUTUBE (07/12/2026 — SirGog "POE 2 Act 2 Definitive Boss
        # Guide: Jamanra" + Mobalytics/Game8): Jamanra, a Abominacao,
        # chefe final do Ato 2, NAO mata de um golpe so — a morte vem
        # de ficar com 30% de vida por 1 s sem frasco e levar mais um
        # golpe. Por isso: (1) tempestade de areia (15 s, dano sobe de
        # ~30/s para ~500/s): ir IMEDIATO para tras da Asala — ela
        # fica no canto superior-esquerdo ou inferior-esquerdo da
        # arena; NAO bater no chefe durante a tempestade, matar so os
        # atendentes fracos; depois da tempestade o chefe demora
        # segundos para se recuperar = janela segura de dano;
        # (2) ECONOMIZAR frascos: chegar na fase final com 3-5
        # cargas (as cargas recarregam na transicao para a fase 2,
        # aos 65%); (3) fase 2: pilares de raio + redemoinho juntos
        # encurralam na borda — ir para o CENTRO da arena, nao para
        # a borda; (4) Overhead Sword Slam e o maior matador, Ten
        # Thousand Spears e Machinegun Portals na fase 4; ficar
        # PERTO e ATRAS dele (os ataques miram a frente). Preparo:
        # >= 700 de vida efetiva, >= 10/s de regen de vida, raio
        # 50-75% (Irmas de Garukhan +10% antes da luta). Detalhe em
        # sabedoria-poe2.json > wiki_fextralife.chefes_ato2.
        "jamanra_abominacao": {},
        # YOUTUBE (07/12/2026 — Keyson "Campaign Layouts" +
        # Mobalytics Campaign Layout Act 2): ABRACAR A PAREDE — em
        # zona procedural, colar numa parede e seguir SEMPRE o mesmo
        # lado dela ate a saida (a saida fica no canto oposto a
        # entrada). Keth: saida oposta ao inicio, borda externa;
        # Kabala fica a esquerda/direita de um azulejo em forma de
        # cabeca. Cidade Perdida: 2 retangulos divididos por ponte
        # em V — procurar a ponte nos cantos do 1o retangulo (Tumba
        # Dourada: gema de espirito), no 2o ir direto ao fim (azulejo
        # em forma de asa = chefe). Buried Shrines: 2 retangulos com
        # 2 pontes gemeas, abracar a parede para o leste; Coracao de
        # Keth tem azulejo em forma de coroa, depois de passagem
        # estreita. Ordem dos 3 ramos do deserto: Badlands -> Keth ->
        # Vale por ULTIMO (cada chefe final sobe o nivel dos ramos
        # restantes — o Darkmaister ja fez o Vale primeiro, entao
        # Keth esta mais dificil, mas com drops de gema melhores).
        "abracar_parede": {},
        # YOUTUBE (07/12/2026 — LexD "Warrior Tech Ep. 3" +
        # Exiled Ascendants): CANCELAR ANIMACAO — o 2o golpe da
        # Pancada e lento e o RB ja cancela ele (regra acima), e a
        # Investida com Escudo (B) tambem pode ser cancelada: o
        # passo lateral entre combos (ATACAR pausa entre combos)
        # JA faz isso — depois do B, a IA nao fica parada na
        # recuperacao da animacao, ela reposiciona de lado e comeca
        # o proximo ciclo. Suporte Brink I/II na Pancada faz o
        # primeiro golpe preparar o atordoamento mais rapido sem
        # gastar o atordoamento — procurar esse suporte.
        "cancelar_animacao_escudo": {},
    },
    # WIKI FEXTRALIFE (07/12/2026): resumo das licoes que viraram regra
    # (detalhe em sabedoria-poe2.json > wiki_fextralife).
    "wiki_fextralife": {
        "ascendencia_recomendada": "Tita (decisao do Joao)",
        "arauto": "Arauto Vulcanico LIGADO, 30 Espirito; overkill >=20% explode (raio 1 m, ignite 3 s)",
        "charme_prioridade": "Topaz Charm (+25% raio por 4 s ao tomar dano de raio)",
        "resistencia_ato2": "precisa de 85% bruto de raio para 75% efetivo (penalidade -10%)",
        "procurar_gema": "Perfect Strike (matador de chefe)",
        # YOUTUBE (07/12/2026 — SirGog + Mobalytics/Game8): Jamanra
        # nao mata de um golpe — mata quem fica com 30% de vida sem
        # frasco. Tempestade 15 s: atras da Asala (canto sup/inf
        # esquerdo). Economizar frascos p/ a fase final (3-5 cargas;
        # recarregam aos 65%). Fase 2: pilares + redemoinho -> ir
        # para o CENTRO, nao para a borda. Preparo: >= 700 vida
        # efetiva, >= 10/s regen, raio 50-75%.
        "jamanra_abominacao": "tempestade: atras da Asala (sup/inf esquerdo), nao bater no chefe; frascos economizados p/ fase final (3-5 cargas); fase 2: centro da arena",
    },
    "rota": {"caravana_para_keth": "OSO a pe",
             "keth_para_cidade_perdida": "leste, canto oposto ao waypoint"},
    "farm_xp": {"meta": "nivel 28,5 antes de Jamanra"},
}


def carregar_sabedoria():
    for caminho in (SABEDORIA_ARQ,
                    Path(__file__).resolve().parent / "sabedoria-poe2.json"):
        try:
            if caminho.exists():
                dados = json.loads(caminho.read_text(encoding="utf-8"))
                if isinstance(dados, dict) and dados.get("regras_decisao"):
                    return dados
        except Exception:
            pass
    return dict(SABEDORIA_PADRAO)

# ---------------------------------------------------------------- util
def max_corrida_horizontal(mascara):
    """Maior corrida horizontal de pixels True, em qualquer linha.

    Usado no detector de chefe: a barra de vida do chefe e uma linha
    horizontal longa e fina; a pedra vermelha e fragmentada. Medido nos
    prints de 07/12/2026: barra da Bruxa Cultista = 208 px; sem chefe =
    78 px (pedra), 54 px (tela da morte), 4 px (vivo). Limiar 150 px.
    """
    m = np.asarray(mascara).astype(np.int8)
    if m.size == 0 or not m.any():
        return 0
    pad = np.zeros((m.shape[0], 1), dtype=np.int8)
    d = np.diff(np.concatenate([pad, m, pad], axis=1), axis=1)
    ini = np.argwhere(d == 1)
    fim = np.argwhere(d == -1)
    if len(ini) == 0:
        return 0
    return int(np.max(fim[:, 1] - ini[:, 1]))


# LOCOMOCAO PELO MINIMAPA (Joao, 07/12/2026 19:04): o minimapa fica
# no canto superior direito (x ~1180-1440, y ~5-200). Nele o jogo
# marca objetivo/saida em VERMELHO e waypoint em AZUL/ciano. A funcao
# recebe o recorte do minimapa (BGR, numpy) e devolve o marcador
# mais forte: (cor, x, y, rumo_analogico) ou None. O rumo e o
# analógico esquerdo que anda NA DIRECAO do marcador na tela
# (inverso do mapeamento analogico->tela: sx=LX+LY, sy=LY-LX).
# O centro (seta do jogador, ~25 px) e ignorado. Sem OCR nao da
# para ler o NOME do marcador — so a cor e a direcao.
MINIMAPA_CENTRO = (1330, 100)


def _agrupar_pontos_minimapa(xs, ys, gap_x=12.0, gap_y=15.0):
    """Agrupa pixels do minimapa em aglomerados (so numpy, sem cv2):
    varre por x crescente e junta pontos proximos (fragmentos do
    mesmo icone ficam a poucos px; icones distintos ficam a ~50 px).
    Devolve a lista de (media_x, media_y, n) por aglomerado."""
    import numpy as _np
    if len(xs) == 0:
        return []
    _ord = _np.argsort(xs)
    _xs = [float(xs[i]) for i in _ord]
    _ys = [float(ys[i]) for i in _ord]
    _grupos = []
    _gx, _gy, _n = [_xs[0]], [_ys[0]], 1
    _max_x = _xs[0]
    for _x, _y in zip(_xs[1:], _ys[1:]):
        _my = sum(_gy) / len(_gy)
        if (_x - _max_x) <= gap_x and abs(_y - _my) <= gap_y:
            _gx.append(_x)
            _gy.append(_y)
            _n += 1
            _max_x = max(_max_x, _x)
        else:
            _grupos.append((sum(_gx) / len(_gx), sum(_gy) / len(_gy), _n))
            _gx, _gy, _n = [_x], [_y], 1
            _max_x = _x
    _grupos.append((sum(_gx) / len(_gx), sum(_gy) / len(_gy), _n))
    return _grupos


def direcao_marcador_minimapa(recorte, origem=(1180, 5)):
    """Acha marcador vermelho (objetivo/saida) ou azul (waypoint) no
    recorte do minimapa. Devolve dict ou None.
    FIX 08/12/2026 (rodadas 9-12: a IA nunca achou o prompt do
    waypoint): o minimapa tem DOIS icones azuis perto do jogador —
    o waypoint (leste, junto ao rotulo "Ponto de Controle") e um
    cristal azul (oeste-sul, ~50 px de distancia). A media de TODOS
    os pixels azuis caia ENTRE os dois (fantasma a ~30 px ao
    sudoeste) e a IA seguia o fantasma para dentro da parede, alem
    de declarar "chegou" (dist < 45) sem estar na pedra. Agora os
    pixels sao agrupados e vale o aglomerado MAIS A LESTE (o do
    rotulo "Ponto de Controle"); o rumo e a distancia sao dele."""
    try:
        import numpy as _np
        b = recorte[:, :, 0]
        g = recorte[:, :, 1]
        r = recorte[:, :, 2]
        for _cor, _masc in (
                ("vermelho", (r > 150) & (g < 90) & (b < 90)),
                ("azul", (b > 130) & (g > 100) & (r < 100))):
            ys, xs = _np.where(_masc)
            if len(xs) < 6:
                continue
            # ignora o centro (seta do jogador)
            _cx, _cy = MINIMAPA_CENTRO[0] - origem[0], MINIMAPA_CENTRO[1] - origem[1]
            _ok = [i for i in range(len(xs))
                   if abs(int(xs[i]) - _cx) > 25 or abs(int(ys[i]) - _cy) > 25]
            if len(_ok) < 6:
                continue
            _grupos = _agrupar_pontos_minimapa(
                [xs[i] for i in _ok], [ys[i] for i in _ok])
            _grupos = [gr for gr in _grupos if gr[2] >= 6]
            if not _grupos:
                continue
            _mx_c, _my_c, _n = max(_grupos, key=lambda gr: gr[0])
            _mx = float(_mx_c) + origem[0]
            _my = float(_my_c) + origem[1]
            _dx = _mx - MINIMAPA_CENTRO[0]
            _dy = _my - MINIMAPA_CENTRO[1]
            _mag = math.hypot(_dx, _dy) or 1.0
            _sx, _sy = _dx / _mag, _dy / _mag
            _lx = int((_sx - _sy) / 2 * 19000)
            _ly = int((_sx + _sy) / 2 * 19000)
            return {"cor": _cor, "x": _mx, "y": _my,
                    "dist_px": float(_mag),
                    "rumo": (_lx, _ly)}
    except Exception:
        return None
    return None


def chegou_waypoint(dist_px, limiar=45.0):
    """Chegou no waypoint? O marcador AZUL e o proprio waypoint: com
    ele a <45 px no minimapa o personagem ja esta colado na pedra —
    seguir o rumo azul ai so empurra ele PARA DENTRO da estrutura
    (34 travadas na rodada 05:54 — o azul ficava a 13-36 px o tempo
    todo e a direcao media dos pixels da borda do marcador tremia).
    Chegou = parar de seguir o azul e procurar o prompt do painel."""
    try:
        return float(dist_px) < float(limiar)
    except Exception:
        return False


def normalizar_texto_ocr(texto):
    """Normaliza texto do tesseract para comparacao (minusculas, sem
    acento, espacos colapsados)."""
    if not texto:
        return ""
    import unicodedata
    t = unicodedata.normalize("NFKD", str(texto))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(t.lower().split())


def eh_runa(texto):
    """O rotulo OCR lido e de uma RUNA? ("Runa da Tempestade Menor",
    "Lesser Storm Rune", "Runa Menor..."). A cor da etiqueta da runa
    e dourada como a de unico — sem OCR nao da para separar; com OCR
    o nome decide. Sem texto, False (nao inventa tier)."""
    t = normalizar_texto_ocr(texto)
    return ("runa" in t) or ("rune" in t)


def detectar_pins_painel(img):
    """Detecta os pins AZUIS no painel do Mapa do Deserto / Pontos de
    Controle (frame 1440x900, BGR). O painel nao mostra o nome da
    zona — o destino e escolhido pela POSICAO RELATIVA dos pins:
    Caravana fica a OESTE do Vale, Keth a LESTE da Caravana.
    Exclui o overlay da IA (x<560,y<330), o minimapa (x>1180,y<200)
    e a barra inferior (y>800). Devolve [(x, y), ...] ordenados por x.
    Sem pin azul, []. Puro (testavel com imagem sintetica)."""
    try:
        import numpy as _np
        import cv2 as _cv2
        b = img[:, :, 0].astype(_np.int16)
        g = img[:, :, 1].astype(_np.int16)
        r = img[:, :, 2].astype(_np.int16)
        masc = ((b > 130) & (g > 100) & (r < 100)).astype(_np.uint8)
        # zera as areas que nao sao o mapa do painel
        masc[:330, :560] = 0
        masc[:200, 1180:] = 0
        masc[800:, :] = 0
        n, _l, st, _ce = _cv2.connectedComponentsWithStats(masc, 8)
        pins = []
        for i in range(1, n):
            x, y, w, h, area = (int(v) for v in st[i])
            if 20 <= area <= 800 and 5 <= w <= 40 and 5 <= h <= 40:
                pins.append((x + w // 2, y + h // 2))
        return sorted(pins)
    except Exception:
        return []


def escolher_pin_oeste(pins, atual):
    """Dentre os pins do painel, o da Caravana: o mais a OESTE do pin
    da zona atual (x bem menor). Sem pin a oeste, None."""
    if not pins or atual is None:
        return None
    oeste = [p for p in pins if p[0] < atual[0] - 100]
    if not oeste:
        return None
    return min(oeste, key=lambda p: p[0])


def escolher_pin_leste(pins, atual):
    """Dentre os pins do painel, o de Keth (Mapa do Deserto na
    Caravana): o mais a LESTE do pin da zona atual (x bem maior).
    Sem pin a leste, None."""
    if not pins or atual is None:
        return None
    leste = [p for p in pins if p[0] > atual[0] + 100]
    if not leste:
        return None
    return max(leste, key=lambda p: p[0])


# ------------------------------------------------------------------ OCR
# OCR (Joao, 08/12/2026 — frente 3: "sem OCR"): o tesseract 5.4 foi
# instalado no PC (winget UB-Mannheim.TesseractOCR, 06:0x) para ler o
# que a visao por cor nao le: nome do item no chao (runa x unico),
# rastreador de missoes (coluna direita) e nome da zona (banner).
# REGRA DE OURO: OCR NUNCA roda no tick — roda numa thread separada
# com fila; o loop so ENFILEIRA o pedido e COLHE o resultado quando
# pronto (o tick continua a 60-80 ms). Sem tesseract instalado a
# classe fica indisponivel e a IA joga como antes (só cor).
import queue as _queue
import threading as _threading


class OCR:
    """Leitor OCR fora do tick (tesseract via subprocesso)."""

    CAMINHOS = (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe")

    def __init__(self, executor=None, ativo=True):
        self.bin = None
        try:
            import shutil as _sh
            self.bin = _sh.which("tesseract")
        except Exception:
            pass
        if not self.bin:
            for _c in self.CAMINHOS:
                try:
                    if os.path.exists(_c):
                        self.bin = _c
                        break
                except Exception:
                    pass
        self.disponivel = bool(self.bin) and bool(ativo)
        self._executor = executor  # injetavel nos testes
        self._fila = _queue.Queue()
        self._resultados = _queue.Queue()
        self._pendentes = set()
        self._avisado = False
        if self.disponivel:
            t = _threading.Thread(target=self._trabalhar, daemon=True)
            t.start()

    def _trabalhar(self):
        while True:
            try:
                chave, crop, psm, lang = self._fila.get()
                try:
                    texto = self.ler_texto(crop, psm=psm, lang=lang)
                except Exception:
                    texto = ""
                self._resultados.put((chave, texto or ""))
                self._pendentes.discard(chave)
            except Exception:
                time.sleep(0.1)

    def ler_texto(self, crop, psm=7, lang="por+eng"):
        """Le o texto de um crop BGR (numpy). Sincrono — so chamar
        fora do tick (a thread) ou nos testes. Devolve str (vazia se
        falhar). Upscale 3x + Otsu: etiqueta pequena fica legivel."""
        if not self.disponivel:
            return ""
        if self._executor is not None:
            return self._executor(crop, psm, lang)
        try:
            import tempfile
            g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            g = cv2.resize(g, None, fx=3, fy=3,
                           interpolation=cv2.INTER_CUBIC)
            _, g = cv2.threshold(g, 0, 255,
                                 cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            with tempfile.NamedTemporaryFile(suffix=".png",
                                            delete=False) as f:
                caminho = f.name
            try:
                cv2.imwrite(caminho, g)
                r = subprocess.run(
                    [self.bin, caminho, "stdout", "--psm", str(psm),
                     "-l", lang], capture_output=True, timeout=5)
                return r.stdout.decode("utf-8", "replace").strip()
            finally:
                try:
                    os.unlink(caminho)
                except Exception:
                    pass
        except Exception:
            return ""

    def solicitar(self, chave, crop, psm=7, lang="por+eng"):
        """Enfileira um pedido (nao bloqueia). Sem OCR, nao faz nada.
        Mesma chave pendente nao duplica."""
        if not self.disponivel or chave in self._pendentes:
            return False
        try:
            self._pendentes.add(chave)
            self._fila.put((chave, crop, psm, lang))
            return True
        except Exception:
            return False

    def coletar(self):
        """Colhe todos os resultados prontos (nao bloqueia).
        Devolve [(chave, texto), ...]."""
        out = []
        try:
            while True:
                out.append(self._resultados.get_nowait())
        except Exception:
            pass
        return out


def validar_barra_inimigo(w, h, area):
    """Barra de vida de verdade x fragmento de pedra vermelha (Vale dos Titas).

    Medido em ~300 prints (07/12/2026): a pedra vermelha gera componentes
    w 8-14, h 7-9, aspecto ~1,0-1,4 e preenchimento 0,26-0,48; barra de
    verdade (ex.: print-ia-revive2, print-jogo-008, print-ia-relog) tem
    w 23-27, h 2-5, aspecto 4,8-13,5 e preenchimento 0,59-0,98. Exigir
    formato de barra: comprida e fina, bem preenchida — pedra nao passa.
    """
    s = CONFIG["sensor"]
    if not (s["barra_w_min"] <= w <= s["barra_w_max"]
            and s["barra_h_min"] <= h <= s["barra_h_max"]
            and s["barra_area_min"] <= area <= s["barra_area_max"]):
        return False
    if area / (w * h) < s["barra_fill_min"]:
        return False
    if w / h < s["barra_aspecto_min"]:
        return False
    return True


def confianca_inimigo(fonte, leituras, tomou_dano=False, chefe_perto=False,
                      fontes=None):
    """CONFIANCA (glossario IA + confianca-06.py, 08/12/2026): quanto
    a IA tem certeza de que aquilo e um inimigo. 0.7 = 70% de certeza.
    A IA so considera a deteccao com confianca >= conf=0.6 (config
    sensor.confianca_min). Soma: fonte (barra 0.6 / movimento 0.4 /
    dano 0.3) + 0.1 por leitura extra (ate +0.2) + 0.2 se tomou dano
    + 0.2 se e chefe (a barra do topo confirma). Exemplos: barra
    2 leituras = 0.7 (confirma); movimento sozinho 2 leituras = 0.5
    (rejeitado — precisa de 3 = 0.6); movimento + chefe 2 leituras
    = 0.7 (confirma); movimento + dano 2 leituras = 0.7 (confirma).
    Reproduz exatamente as regras de 2/3 leituras de antes, agora
    como um unico numero configuravel.
    CORRECAO BINARIA (08/12/2026): fontes = {"barra": bool,
    "movimento": bool, "dano": bool} (config binario.*) — fonte
    DESLIGADA contribui 0.0 (binario: conta ou nao conta). None =
    todas ligadas (comportamento antigo)."""
    _on = fontes if isinstance(fontes, dict) else {}
    _liga = {"barra": _on.get("inimigo_barra", True),
             "movimento": _on.get("inimigo_movimento", True),
             "dano": _on.get("inimigo_dano", True)}
    base = {"barra": 0.6, "movimento": 0.4, "dano": 0.3}.get(fonte, 0.0)
    if not _liga.get(fonte, True):
        base = 0.0
    conf = base + 0.1 * min(max(leituras - 1, 0), 2)
    if tomou_dano:
        conf += 0.2
    if chefe_perto:
        conf += 0.2
    return min(1.0, conf)


def decisoes_binarias(cfg, confianca=None, chefe=False, rajada_pct=0.0,
                      rajada_idade_s=999.0, hp=1.0, mana=1.0,
                      tomando_dano=False, travado_s=0.0, chefe_dist_px=None):
    """CORRECOES BINARIAS (Joao, 08/12/2026): os 9 SIM/NAO da IA
    calculados de uma vez, a partir dos limiares das secoes de
    origem — sem recomparar numeros em varios lugares. Tudo aqui
    e booleano puro: >= limiar = SIM, abaixo = NAO.
    - inimigo: confianca >= sensor.confianca_min (0.6).
    - chefe: barra larga no topo (latch) — ja e booleano.
    - perigo: rajada CONFIRMADA >= sobrevivencia.rajada_min (10% de
      HP num tick, confirmada no tick seguinte — ver a confirmacao
      binaria de rajada) ha no maximo 10 s.
    - critico: HP < frascos.hp_critico (25%) OU mana <
      frascos.mana_critico (10%).
    - pode_interagir: HP >= interagiveis.hp_min (50%) e sem tomar
      dano (pegar item / abrir bau / waypoint).
    - travado: sem se mover ha >= movimento.tempo_travado_s (1,2 s)
      — parede/canto a frente.
    - chefe_colado: chefe a <= sobrevivencia.rolar_atraves_dist_px
      (200 px) — rolar de lado em vez de recuar em linha reta.
    - pode_atacar: inimigo E NAO perigo E NAO critico.
    - deve_fugir: critico OU perigo.
    Devolve dict de bool; valores ausentes (None) viram NAO."""
    _s = cfg.get("sensor", {})
    _sv = cfg.get("sobrevivencia", {})
    _f = cfg.get("frascos", {})
    _it = cfg.get("interagiveis", {})
    _mv = cfg.get("movimento", {})
    _conf_min = float(_s.get("confianca_min", 0.6) or 0.6)
    _raj_min = float(_sv.get("rajada_min", 0.10) or 0.10)
    _hp_crit = float(_f.get("hp_critico", 0.25) or 0.25)
    _mn_crit = float(_f.get("mana_critico", 0.10) or 0.10)
    _hp_it = float(_it.get("hp_min", 0.50) or 0.50)
    _trav_s = float(_mv.get("tempo_travado_s", 1.2) or 1.2)
    _colado = float(_sv.get("rolar_atraves_dist_px", 200) or 200)
    inimigo = bool(confianca is not None and confianca >= _conf_min)
    chefe_b = bool(chefe)
    perigo = bool(rajada_pct >= _raj_min and rajada_idade_s <= 10.0)
    critico = bool(hp < _hp_crit or mana < _mn_crit)
    pode_interagir = bool(hp >= _hp_it and not tomando_dano)
    travado = bool(travado_s >= _trav_s)
    chefe_colado = bool(chefe_b and chefe_dist_px is not None
                        and chefe_dist_px <= _colado)
    return {"inimigo": inimigo, "chefe": chefe_b, "perigo": perigo,
            "critico": critico, "pode_interagir": pode_interagir,
            "travado": travado, "chefe_colado": chefe_colado,
            "pode_atacar": bool(inimigo and not perigo and not critico),
            "deve_fugir": bool(critico or perigo)}


def iou_caixas(a, b):
    """IoU (confianca-06.py iou=0.7): intersecao / uniao de duas
    caixas {"x", "y", "w", "h"} (centro x, y + largura/altura).
    1.0 = a mesma caixa; 0.0 = sem sobreposicao."""
    ax0, ay0 = a["x"] - a["w"] / 2.0, a["y"] - a["h"] / 2.0
    ax1, ay1 = a["x"] + a["w"] / 2.0, a["y"] + a["h"] / 2.0
    bx0, by0 = b["x"] - b["w"] / 2.0, b["y"] - b["h"] / 2.0
    bx1, by1 = b["x"] + b["w"] / 2.0, b["y"] + b["h"] / 2.0
    ix = max(0.0, min(ax1, bx1) - max(ax0, bx0))
    iy = max(0.0, min(ay1, by1) - max(ay0, by0))
    inter = ix * iy
    if inter <= 0:
        return 0.0
    union = a["w"] * a["h"] + b["w"] * b["h"] - inter
    return inter / union if union > 0 else 0.0


def dedup_barras(barras, iou_min=0.7):
    """Dedupe de barras (IoU >= 0.7 = a MESMA deteccao): duas caixas
    sobrepostas contam 1 inimigo, nao 2 — sem isso o multi-inimigo
    (B5) disparava com 1 inimigo so. Mantem a maior caixa de cada
    grupo sobreposto. Entrada: lista de (x, y, dist, w, h)."""
    unicas = []
    for b in sorted(barras, key=lambda t: t[3] * t[4], reverse=True):
        _d = {"x": b[0], "y": b[1], "w": b[3], "h": b[4]}
        if any(iou_caixas(_d, {"x": u[0], "y": u[1], "w": u[3],
                               "h": u[4]}) >= iou_min for u in unicas):
            continue
        unicas.append(b)
    return unicas


def mesma_deteccao(a, b, limiar_px=80):
    """A mesma deteccao em 2 frames? (estabilidade de posicao — o
    IoU em forma de distancia: a barra de verdade move-se devagar,
    a pedra vermelha pula de lugar.) a/b = dicts com x, y."""
    return math.hypot(a["x"] - b["x"], a["y"] - b["y"]) <= limiar_px


def rotulo_inimigo(ini, chefe=False):
    """ROTULO (glossario IA): a caixa desenhada dizendo 'aqui esta
    um inimigo' — a IA trabalha com rotulos, nao com pixels crus.
    O rotulo vai na deteccao confirmada e no overlay (linha
    Sensores): CHEFE / INIMIGO (barra) / MOVIMENTO / DANO."""
    if chefe:
        return "CHEFE"
    return {"barra": "INIMIGO", "movimento": "MOVIMENTO",
            "dano": "DANO"}.get((ini or {}).get("fonte"), "INIMIGO")


# ------------------------------------------------- config editavel (Joao)
# Arquivo ia-config.json ao lado deste script (no PC:
# C:\Users\SEU_USUARIO\Muse\ia-visual-poe2\ia-config.json). O Joao edita
# os numeros e a proxima rodada ja usa — sem mexer no codigo. Lido
# no inicio de cada rodada (IAVisual.__init__); arquivo ausente ou
# invalido = valores padrao abaixo + aviso no log. Valores fora do
# limite sao ajustados para o limite mais proximo (nunca quebram a IA).
CONFIG_ARQUIVO = Path(__file__).resolve().parent / "ia-config.json"
CONFIG_PADRAO = {
    # RESPOSTA (Joao, 07/12/2026 22:45: "melhora a resposta"): o
    # decidir() puro mede 0,01 ms — o atraso real estava no tick:
    # visao ~110 ms + holds de 200 ms + trazer_jogo() 0,3 s a cada
    # 10 s. tick_ms = meta do loop (60 ms; o sleep so existe quando
    # a visao e mais rapida que isso) e saida_checkpoint_s = nos
    # primeiros 20 s da rodada a IA so anda no rumo da missao, sem
    # parar para bau/item (o chefe ronda o checkpoint e reviver +
    # ficar farmando ali repetia a morte 15/16 do dia).
    "geral": {"modo": "jogar", "duracao_s": 600, "rumo": "OSO",
              "tick_ms": 60, "saida_checkpoint_s": 20,
              # MODO HISTORIA (Joao, 07/12/2026 22:49): progresso da
              # historia acima de farm — a IA segue o marcador do
              # minimapa/missao, nao para para item comum no caminho
              # e segura o painel do waypoint aberto para calibrar a
              # viagem (em vez de fechar com B na hora).
              "modo_historia": True},
    "sensor": {"barra_w_min": 16, "barra_w_max": 90, "barra_h_min": 2,
               "barra_h_max": 6, "barra_area_min": 20, "barra_area_max": 600,
               "barra_fill_min": 0.55, "barra_aspecto_min": 4.0,
               "distancia_max_px": 250, "estabilidade_px": 80,
               "leituras_confirmar": 2, "tempo_sem_confirmacao_s": 2.5,
               # CONFIANCA (glossario IA + confianca-06.py, 08/12/2026):
               # so vira inimigo confirmado a deteccao com confianca
               # >= 0.6 (conf=0.6). A confianca soma: fonte (barra 0.6 /
               # movimento 0.4 / dano 0.3) + 0.1 por leitura extra (ate
               # +0.2) + 0.2 se tomou dano + 0.2 se e chefe (barra do
               # topo confirma). Reproduz as regras antigas: barra 2
               # leituras = 0.7; movimento sozinho 2 leituras = 0.5
               # (rejeitado — precisa de 3 = 0.6); movimento + chefe
               # 2 leituras = 0.7. iou_min = 0.7 (confianca-06.py):
               # duas barras com IoU >= 0.7 sao a MESMA deteccao
               # (dedupe — nao conta o inimigo 2x).
               "confianca_min": 0.6, "iou_min": 0.7},
    # CORRECOES BINARIAS (Joao, 08/12/2026 — "coloque uma certa
    # quantidade de correcoes binarias"): cada detector/decisao vira
    # um SIM/NAO claro, com chave liga/desliga por fonte de
    # deteccao. Desligar uma fonte zera a contribuicao dela (binario:
    # conta ou nao conta, sem meio-termo). Os limiares continuam nas
    # secoes de origem (sensor.confianca_min, sobrevivencia.rajada_
    # min, frascos.hp_critico/mana_critico, interagiveis.hp_min,
    # movimento.tempo_travado_s, sobrevivencia.rolar_atraves_dist_px)
    # — aqui so ficam as chaves. A funcao decisoes_binarias() le
    # esses limiares e devolve os 9 SIM/NAO de uma vez (inimigo,
    # chefe, perigo, critico, pode_interagir, travado, chefe_colado,
    # pode_atacar, deve_fugir) — o decidir usa esses booleanos em
    # vez de recomparar numeros em varios lugares.
    "binario": {"inimigo_barra": True, "inimigo_movimento": True,
                "inimigo_dano": True},
    "frascos": {"hp_vida": 0.85, "hp_vida_chefe": 0.90, "hp_mana": 0.30,
                "hp_critico": 0.25, "mana_critico": 0.10,
                "cooldown_vida_s": 3.0, "cooldown_vida_critico_s": 1.0,
                "cooldown_mana_s": 5.0, "cooldown_mana_critico_s": 2.5},
    # DEFESA CURTA (Joao, 07/12/2026 18:33): "diminua a velocidade
    # que ele defende e aumente a velocidade de ataque". Antes cada
    # rajada renovava 2 s de afastar (HP>=70%) ou 4 s (HP<70%), a
    # janela so abria 1,5 s depois da rajada e cada ciclo terminava
    # com 0,8-2 s de respiro de escudo — na rodada 18:27 o chefe
    # dava rajada a cada 2-3 s, entao a defesa se renovava sem parar
    # e o ataque quase nao acontecia (43 ataques em 225 s, 26 ticks
    # afastado, 17 recuos). Agora: afastar 1,0 s / 2,5 s, janela
    # 0,8 s, respiro 0,4 s / 1,2 s. A defesa continua existindo
    # (rajada, critico e RECUPERAR LONGE nao mudaram) — so dura
    # menos, para o ataque voltar mais rapido.
    "sobrevivencia": {"rajada_min": 0.10, "afastar_chefe_s": 2.5,
                      "afastar_chefe_hp_alto_s": 1.0,
                      "hp_recuperar": 0.35, "hp_recuperar_chefe": 0.60,
                      "hp_voltar_luta": 0.70, "janela_ataque_s": 0.8,
                      # ROLAR ATRAVES DO CHEFE (Joao, 07/12/2026 23:46 —
                      # "melhorar a movimentacao dos ataques com combos
                      # e defesa" no corpo a corpo): rajada com o chefe
                      # COLADO (<= rolar_atraves_dist_px) nao recua em
                      # linha reta para tras — fica no cone frontal do
                      # proximo golpe. Rola DE LADO (passo lateral +
                      # LB + RT), atravessando o flanco do chefe.
                      "rolar_atraves_chefe": True,
                      "rolar_atraves_dist_px": 200},
    # COMBO A/X/Y/B (Joao, 07/12/2026 18:32 + 18:33): a rotacao era
    # SO Y->RB->X — A (ataque basico) e B (Investida com Escudo) NUNCA
    # eram usados em combate (A so em NPC/pickup, B so para fechar
    # menu/dialogo). O Joao viu certo: demorava para usar os poderes
    # atribuidos a A, X, Y e B porque 2 deles nem existiam na rotacao.
    # Agora a rotacao e Y -> RB -> X -> A -> B (5 passos): Y prepara
    # (AoE), RB detona, X limpa (maior DPS), A e o basico rapido sem
    # custo de mana, B fecha com a Investida (dano + empurrao, so de
    # perto). passo_ms: cada botao fica 170 ms segurado (antes 220 ms)
    # — o feeder aplica o estado a cada ~100 ms, entao 170 ms garante
    # pelo menos 1 ciclo completo do feeder; 100-150 ms ja era 1 passo
    # nos testes de toque, 170 ms tem margem sem atrasar o ciclo.
    "combo": {"sequencia": ["Y", "RB", "X", "A", "B"],
              "passo_ms": 170,
              "pausa_entre_combos_s": 0.4, "respiro_chefe_s": 1.2,
              "respiro_chefe_hp_alto_s": 0.4,
              "revidar_hp_min": 0.50, "revidar_mana_min": 0.15,
              "pausa_multi_s": 0.2, "b5_min_inimigos": 3,
              "dist_muito_proximo_px": 150,
              # ROTACAO CONTRA CHEFE (Joao, 08/12/2026 — "se nao
              # conseguir de primeira voce vai mudando as habilidades"):
              # T1 = sequencia padrao; T2 abre com Salto (LB) de longe;
              # T3 abre com Investida (B) de perto, com escudo.
              # indice_chefe = qual rotacao usar (0=T1, 1=T2, 2=T3);
              # cada morte para o chefe avanca uma (registrar_morte) e
              # persiste no config. Comeca em 1 (T2): a T1 ja perdeu
              # 7 vezes para o chefe no dia 08/12/2026.
              "indice_chefe": 1,
              # COMBATE CORPO A CORPO (Joao, 07/12/2026 23:46):
              # guarda_pausa_chefe = na pausa entre combos contra
              # chefe, levanta o escudo (RT) enquanto reposiciona de
              # lado — e quando o chefe contra-ataca; flanco_chefe_
              # graus = aproximacao do chefe em angulo (flanco), nao
              # de frente para o golpe frontal dele.
              "guarda_pausa_chefe": True, "flanco_chefe_graus": 35},
    "movimento": {"tempo_travado_s": 1.2, "janela_travadas_s": 60,
                  "fuga_3a_s": 60, "setor_punido_s": 60},
    "equipar": {"hp_min_equipar": 0.70, "tentativas_por_rodada": 1},
    # MISSAO (Joao, 07/12/2026 18:01): passo atual da missao principal
    # (0 = Vale dos Titas -> Keth). O passo e salvo em
    # ia-visual-missao.json e avancado ao entrar numa nova zona; edite
    # aqui so para CORRIGIR o passo se a IA avancou errado.
    "missao": {"passo": 0},
    # INTERAGIVEIS (Joao, 07/12/2026 18:57): baus, barris, vasos,
    # santuarios, alavancas, portais e waypoint — todos usam o mesmo
    # prompt verde do botao A do controle. hp_min = so interage com
    # HP >= 50% e sem estar tomando dano; max_tentativas = A's num
    # mesmo ponto antes de bloquear a celula ate o fim da rodada.
    # CORRECAO (Joao, 07/12/2026 22:45): o bloqueio de A's NAO
    # bastava — o Frasco de Mana Grandioso atras da pedra do
    # checkpoint (rodada 22:41, 134 s, 0 ataques) nunca chegava a
    # dist <= 300, entao o A nunca era tentado e a IA andava em
    # "INTERAGIR — indo ate o objeto" para sempre. Agora a
    # APROXIMACAO tambem tem prazo (tempo_aproximar_s, mesmo
    # padrao do Lich: 2 ciclos falhos -> celula bloqueada na
    # rodada; o 1o ciclo so ignora o ponto por 30 s).
    "interagiveis": {"hp_min": 0.50, "max_tentativas": 3,
                     "tempo_aproximar_s": 8.0, "max_ciclos_falhos": 2},
    # TALENTOS (Joao, 07/12/2026 18:58): aplicar_sozinho NUNCA pode
    # ser True — a IA so LE a arvore e RECOMENDA; aplicar ponto
    # errado custa ouro para respeitar. So o Joao aprova e aplica.
    "talentos": {"aplicar_sozinho": False},
    # MOUSE VIRTUAL (Joao, 07/12/2026 16:59): alem do controle ViGEm,
    # um mouse virtual (pynput, movimento humano em curva) para menus
    # e inventario — onde o controle nao alcanca ou o botao nao esta
    # confirmado (ex.: abrir o inventario com a tecla I). Cada comando
    # pode ser ligado/desligado aqui. O mouse NUNCA move o personagem
    # no mundo (so o controle analogico move); so clica em menus.
    "mouse": {"ativado": True, "centro_x": 720, "centro_y": 450,
              "mover_ms": 400,
              "comandos": {"mover": True, "clicar": True,
                           "duplo_clique": False, "botao_direito": True,
                           "rolar": False}},
    # WAYPOINT / MAPA DO DESERTO (Joao, 07/12/2026 23:44 — "foque em
    # melhorar o waypoint"): pins = posicoes (x, y) dos destinos no
    # painel do Mapa do Deserto em 1440x900, CALIBRADAS COM PRINT REAL
    # (sesso 23:47) — sem pin calibrado a IA abre o painel, segura
    # 10 s para o print e fecha com B (nao viaja no escuro).
    # destino = para onde viajar quando o passo da missao pede viagem
    # (passo 0: Vale -> Keth). seguir_marcador_azul = andar ate o
    # waypoint seguindo o marcador AZUL do minimapa (em vez de so o
    # vermelho da missao). navegar_mouse = clicar no pin com o mouse
    # virtual; se falhar, tenta D-pad + A; se falhar, fecha com B.
    # VERIFICADO AO VIVO 08/12/2026 00:00: no painel, D-pad CIMA move
    # a selecao entre os pins (LB/RB nao ciclam visivelmente); o
    # painel NAO mostra o nome da zona (so "Ir ao Ponto de
    # Controle"); o pin azul ao norte do Vale e o proprio waypoint
    # do Vale (viajar para ele nao sai do lugar); os pins de
    # Keth/Caravana ficam a oeste, fora da vista inicial (panear
    # com D-pad ESQUERDA); o mouse nao foi verificado neste painel
    # (o hover nao mostrou tooltip nem trocou o modo de entrada).
    # dist_chegada_px (08/12/2026 — 53 travadas em 532 s): com o
    # marcador AZUL a menos que isso no minimapa, o personagem ja
    # chegou no waypoint — seguir o azul ai empurra ele para dentro
    # da pedra; a IA para de seguir e procura o prompt (lado oeste).
    "waypoint": {"pins": {}, "destino": "Keth",
                 "seguir_marcador_azul": True, "navegar_mouse": True,
                 "dist_chegada_px": 45},
    # OCR (08/12/2026 — frente 3): tesseract 5.4 no PC (winget
    # UB-Mannheim.TesseractOCR). ativado=False desliga o OCR (a IA
    # volta a jogar so por cor). intervalo_missao_s = a cada quantos
    # segundos le o rastreador de missoes (coluna direita) — fora do
    # tick, numa thread; o tick nunca espera o OCR.
    "ocr": {"ativado": True, "intervalo_missao_s": 180},
    # EXECUCAO HUMANA (guia IA para jogos complexos + guia de
    # movimentos humanos, 08/12/2026): movimento com variacoes
    # naturais — movimentos PERFEITOS ou REPETITIVOS sao detectados
    # imediatamente como bot. humano=False desliga tudo (volta ao
    # comportamento exato de antes). tempo_reacao_min/max_ms =
    # espera ALEATORIA (180-450 ms) antes do 1o golpe num inimigo
    # novo (nunca em rajada, critico, revidar ou chefe).
    # hesitacao_prob = chance (12%) de 1 pausa ALEATORIA (0,25-0,6 s)
    # antes de comecar um combo (so com HP >= 70%, sem chefe, sem
    # dano). variacao_aproximar_graus = erro de angulo ao aproximar
    # de longe (> 180 px — de perto a precisao nao pode falhar).
    # desvio_alvo_px = desvio ALEATORIO de +-12 px no alvo ao
    # aproximar/atacar de longe (> 180 px). sequencias_variaveis =
    # sorteia a abertura (aproximar/atacar/recuar) por engajamento
    # (ver SEQUENCIAS_VARIAVEIS).
    "execucao": {"humano": True, "tempo_reacao_min_ms": 180,
                 "tempo_reacao_max_ms": 450,
                 "hesitacao_prob": 0.12, "hesitacao_min_ms": 250,
                 "hesitacao_max_ms": 600,
                 "variacao_aproximar_graus": 5, "desvio_alvo_px": 12,
                 "sequencias_variaveis": True},
    # APRENDIZADO (glossario IA, 08/12/2026): taxa de aprendizado =
    # o quanto a IA ajusta a cada morte (passo do ajuste pos-morte).
    # Muito alta (> 1.5) = oscila e nao aprende bem (o ajuste pula
    # de um extremo ao outro); muito baixa (< 0.3) = aprende devagar
    # demais. 1.0 = o passo atual (afastar +0,5 s, frasco +2%).
    # E uma IA de REGRAS com ajuste numerico limitado — nao existe
    # aprendizado sozinho em PoE (o guia confirma: o que existe sao
    # sistemas de regras escritos por humanos e ajustados a mao).
    "aprendizado": {"taxa": 1.0},
}
# SEQUENCIAS VARIAVEIS (guia movimentos humanos, 08/12/2026):
# ordens possiveis de aproximar/atacar/recuar no inicio de um
# engajamento seguro — um humano nao repete sempre a mesma
# abertura. So vale antes do combo comecar (HP >= 70%, sem chefe,
# sem dano, sem rajada); "atacar" comeca o combo e o resto da
# sequencia e descartado (o combo assume a luta).
SEQUENCIAS_VARIAVEIS = [["aproximar", "atacar", "recuar"],
                        ["recuar", "atacar", "aproximar"],
                        ["atacar", "recuar", "atacar"]]
# (secao, chave) -> (min, max): fora disso, ajusta para o limite.
CONFIG_LIMITES = {
    ("sensor", "barra_w_min"): (4, 40), ("sensor", "barra_w_max"): (20, 200),
    ("sensor", "barra_h_min"): (1, 4), ("sensor", "barra_h_max"): (3, 12),
    ("sensor", "barra_area_min"): (5, 200), ("sensor", "barra_area_max"): (100, 2000),
    ("sensor", "barra_fill_min"): (0.2, 0.9), ("sensor", "barra_aspecto_min"): (2.0, 8.0),
    ("sensor", "distancia_max_px"): (100, 600), ("sensor", "estabilidade_px"): (20, 200),
    ("sensor", "leituras_confirmar"): (1, 5), ("sensor", "tempo_sem_confirmacao_s"): (0.5, 10.0),
    ("sensor", "confianca_min"): (0.0, 0.95), ("sensor", "iou_min"): (0.5, 0.95),
    ("execucao", "tempo_reacao_min_ms"): (0, 450), ("execucao", "tempo_reacao_max_ms"): (180, 600),
    ("execucao", "hesitacao_prob"): (0.0, 0.2),
    ("execucao", "hesitacao_min_ms"): (100, 600), ("execucao", "hesitacao_max_ms"): (250, 900),
    ("execucao", "variacao_aproximar_graus"): (0, 15), ("execucao", "desvio_alvo_px"): (0, 20),
    ("aprendizado", "taxa"): (0.1, 2.0),
    ("frascos", "hp_vida"): (0.5, 0.98), ("frascos", "hp_vida_chefe"): (0.5, 0.90),
    ("frascos", "hp_mana"): (0.1, 0.9), ("frascos", "hp_critico"): (0.1, 0.5),
    ("frascos", "mana_critico"): (0.0, 0.5),
    ("frascos", "cooldown_vida_s"): (0.5, 10.0), ("frascos", "cooldown_vida_critico_s"): (0.5, 5.0),
    ("frascos", "cooldown_mana_s"): (0.5, 15.0), ("frascos", "cooldown_mana_critico_s"): (0.5, 10.0),
    ("sobrevivencia", "rajada_min"): (0.03, 0.5), ("sobrevivencia", "afastar_chefe_s"): (1.0, 20.0),
    ("sobrevivencia", "afastar_chefe_hp_alto_s"): (0.5, 10.0),
    ("sobrevivencia", "hp_recuperar"): (0.15, 0.8), ("sobrevivencia", "hp_recuperar_chefe"): (0.3, 0.9),
    ("sobrevivencia", "hp_voltar_luta"): (0.5, 0.95),
    ("sobrevivencia", "janela_ataque_s"): (0.3, 3.0),
    ("combo", "pausa_entre_combos_s"): (0.0, 3.0), ("combo", "respiro_chefe_s"): (0.0, 5.0),
    ("combo", "respiro_chefe_hp_alto_s"): (0.0, 5.0),
    ("combo", "passo_ms"): (120, 250),
    ("combo", "pausa_multi_s"): (0.1, 0.8),
    ("combo", "b5_min_inimigos"): (2, 5),
    ("combo", "dist_muito_proximo_px"): (80, 250),
    ("combo", "revidar_hp_min"): (0.2, 0.9), ("combo", "revidar_mana_min"): (0.0, 0.6),
    ("combo", "flanco_chefe_graus"): (0, 90),
    ("combo", "indice_chefe"): (0, 2),
    ("sobrevivencia", "rolar_atraves_dist_px"): (100, 400),
    ("movimento", "tempo_travado_s"): (0.5, 5.0), ("movimento", "janela_travadas_s"): (10, 300),
    ("movimento", "fuga_3a_s"): (10, 180), ("movimento", "setor_punido_s"): (10, 300),
    ("waypoint", "dist_chegada_px"): (20, 120),
    ("ocr", "intervalo_missao_s"): (60, 600),
    ("equipar", "hp_min_equipar"): (0.5, 0.95), ("equipar", "tentativas_por_rodada"): (1, 3),
    ("missao", "passo"): (0, 4),
    ("interagiveis", "hp_min"): (0.3, 0.9),
    ("interagiveis", "max_tentativas"): (1, 5),
    ("interagiveis", "tempo_aproximar_s"): (2.0, 30.0),
    ("interagiveis", "max_ciclos_falhos"): (1, 3),
    ("geral", "tick_ms"): (30, 100),
    ("geral", "saida_checkpoint_s"): (0, 60),
    ("mouse", "centro_x"): (0, 1440), ("mouse", "centro_y"): (0, 900),
    ("mouse", "mover_ms"): (100, 2000),
    ("geral", "duracao_s"): (60, 3600),
}


def carregar_config():
    """Le ia-config.json (ao lado do script) e mescla com o padrao.

    Devolve (cfg, origem, alterados): cfg = dict aninhado pronto para
    uso; origem = 'arquivo' | 'padrao' | 'padrao (arquivo invalido)';
    alterados = lista de 'secao.chave=valor' diferentes do padrao.
    Chaves desconhecidas sao ignoradas; valores invalidos usam o padrao.
    """
    cfg = {s: dict(v) for s, v in CONFIG_PADRAO.items()}
    origem = "padrao"
    try:
        if CONFIG_ARQUIVO.exists():
            dados = json.loads(CONFIG_ARQUIVO.read_text(encoding="utf-8"))
            if isinstance(dados, dict):
                origem = "arquivo"
                for secao, valores in dados.items():
                    if secao.startswith("_") or secao not in cfg:
                        continue
                    if not isinstance(valores, dict):
                        continue
                    for chave, valor in valores.items():
                        if chave.startswith("_") or chave not in cfg[secao]:
                            continue
                        # pins do Mapa do Deserto (waypoint.pins):
                        # dict nome -> [x, y] em 1440x900. O merge
                        # generico so aceita bool em sub-dicionario —
                        # aqui valida as coordenadas e aceita como esta.
                        if secao == "waypoint" and chave == "pins" \
                                and isinstance(valor, dict):
                            _pins = {}
                            for _nome, _xy in valor.items():
                                try:
                                    _x, _y = int(_xy[0]), int(_xy[1])
                                    if 0 <= _x <= 1440 and 0 <= _y <= 900:
                                        _pins[str(_nome)] = [_x, _y]
                                except Exception:
                                    continue
                            cfg[secao][chave] = _pins
                            continue
                        # lista (ex.: combo.sequencia): aceita so se
                        # for lista de botoes validos (Y/RB/X/A/B/LB/RT);
                        # qualquer outro valor mantem o padrao.
                        if isinstance(cfg[secao][chave], list) \
                                and isinstance(valor, list):
                            _validos = {"Y", "RB", "X", "A", "B", "LB"}
                            _seq = [str(x).upper() for x in valor
                                    if str(x).upper() in _validos]
                            if _seq:
                                cfg[secao][chave] = _seq
                            continue
                        # sub-dicionario (ex.: mouse.comandos): mescla
                        # chave a chave, sem apagar as que faltarem.
                        if isinstance(cfg[secao][chave], dict) \
                                and isinstance(valor, dict):
                            for k2, v2 in valor.items():
                                if k2 in cfg[secao][chave] \
                                        and isinstance(v2, bool):
                                    cfg[secao][chave][k2] = v2
                            continue
                        try:
                            lim = CONFIG_LIMITES.get((secao, chave))
                            if lim is not None:
                                valor = max(lim[0], min(lim[1], float(valor)))
                                if isinstance(CONFIG_PADRAO[secao][chave], int):
                                    valor = int(valor)
                            cfg[secao][chave] = valor
                        except Exception:
                            pass
    except Exception:
        origem = "padrao (arquivo invalido)"
        cfg = {s: dict(v) for s, v in CONFIG_PADRAO.items()}
    alterados = [f"{s}.{c}={cfg[s][c]}" for s in cfg for c in cfg[s]
                 if cfg[s][c] != CONFIG_PADRAO[s][c]]
    return cfg, origem, alterados


CONFIG, _CONFIG_ORIGEM, _CONFIG_ALT = carregar_config()


def salvar_config(cfg=None):
    """Persiste ajustes aprendidos em ia-config.json.

    CAUSA RAIZ (07/12/2026 23:47): o aprendizado pos-morte ajustava
    self.cfg EM MEMORIA (afastar_chefe_s 2.5 -> 3.0, frasco chefe
    90% -> 92%) mas nunca gravava no arquivo — ao morrer, o processo
    acabava e a proxima rodada recarregava os valores antigos. O mesmo
    ajuste ("afastar apos rajada 3.0s") foi "reaprendido" 5x no dia
    (22:36, 22:39, 22:57, 23:00, 23:03) sem nunca valer de verdade.
    Agora grava: le o arquivo atual, atualiza SO os valores das
    chaves conhecidas e regrava — os comentarios _doc/_comentario do
    arquivo sao preservados (nao sao tocados). Devolve True se salvou.
    """
    try:
        dados = {}
        if CONFIG_ARQUIVO.exists():
            dados = json.loads(CONFIG_ARQUIVO.read_text(encoding="utf-8"))
            if not isinstance(dados, dict):
                dados = {}
        src = cfg if cfg is not None else CONFIG
        for secao, valores in src.items():
            if secao.startswith("_") or secao not in CONFIG_PADRAO:
                continue
            if not isinstance(valores, dict):
                continue
            alvo = dados.get(secao)
            if not isinstance(alvo, dict):
                alvo = {}
                dados[secao] = alvo
            for chave, valor in valores.items():
                if chave.startswith("_") or chave not in CONFIG_PADRAO[secao]:
                    continue
                alvo[chave] = valor
        CONFIG_ARQUIVO.write_text(json.dumps(dados, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
        return True
    except Exception:
        return False


def agora():
    return time.strftime("%H:%M:%S")


def log(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{agora()} {msg}\n")
    except Exception:
        pass


def escrever_estado(lx=0, ly=0, rx=0, ry=0, botoes=0, lt=0, rt=0):
    try:
        tmp = str(ESTADO) + ".tmp"
        with open(tmp, "w", encoding="ascii") as f:
            f.write(f"{int(lx)} {int(ly)} {int(rx)} {int(ry)} {int(botoes)} {int(lt)} {int(rt)}")
        os.replace(tmp, ESTADO)
    except Exception:
        pass


def zerar():
    escrever_estado()


# ---------------------------------------------------------------- foco do jogo
_user32 = ctypes.windll.user32


_hwnd_cache = None


def _hwnd_jogo():
    # RESPOSTA (Joao, 07/12/2026 23:46 — "respostas atrasadas"): a
    # janela do jogo nao muda durante a rodada; enumerar TODAS as
    # janelas a cada checagem de foco (1x/10 s + a cada trazer_jogo)
    # e desperdicio. Guarda o hwnd e reusa enquanto a janela existir
    # e estiver visivel; se morrer, enumera de novo.
    global _hwnd_cache
    if _hwnd_cache is not None:
        try:
            if _user32.IsWindowVisible(_hwnd_cache):
                return _hwnd_cache
        except Exception:
            pass
        _hwnd_cache = None
    hwnds = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def enum_cb(hwnd, _):
        pid = ctypes.c_ulong(0)
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            import psutil  # noqa
        except Exception:
            pass
        hwnds.append(hwnd)
        return True

    # abordagem simples: procurar janela visivel cujo titulo contenha Path of Exile
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def cb(hwnd, _):
        if not _user32.IsWindowVisible(hwnd):
            return True
        buf = ctypes.create_unicode_buffer(256)
        _user32.GetWindowTextW(hwnd, buf, 256)
        if "Path of Exile" in buf.value:
            found.append(hwnd)
        return True

    _user32.EnumWindows(cb, 0)
    _hwnd_cache = found[0] if found else None
    return _hwnd_cache


_ult_tarefa_foco = 0.0


def _jogo_em_foco():
    try:
        h = _hwnd_jogo()
        return bool(h) and _user32.GetForegroundWindow() == h
    except Exception:
        return False


def trazer_jogo():
    # CAUSA RAIZ (07/12/2026 14:00): SetForegroundWindow chamado de um
    # processo em segundo plano (pythonw da tarefa) e IGNORADO pelo
    # Windows — o jogo perdia o foco para janelas powershell das tarefas
    # e a IA nunca o recuperava sozinha; o controle virtual e ignorado
    # sem foco. Agora verifica o foco de verdade e, se falhar, usa a
    # tarefa interativa MuseTrazerJogo (o powershell dela vira primeiro
    # plano e consegue focar o jogo). No max 1x/30 s.
    global _ult_tarefa_foco
    try:
        h = _hwnd_jogo()
        if h:
            _user32.ShowWindow(h, 9)  # SW_RESTORE
            _user32.SetForegroundWindow(h)
            time.sleep(0.3)
            if _jogo_em_foco():
                return True
    except Exception:
        pass
    try:
        if time.time() - _ult_tarefa_foco > 30:
            _ult_tarefa_foco = time.time()
            subprocess.run(["schtasks", "/run", "/tn", "MuseTrazerJogo"],
                           capture_output=True, timeout=15)
            time.sleep(1.0)
            return _jogo_em_foco()
    except Exception:
        pass
    return False


# ---------------------------------------------------------------- itens e missoes
# IDENTIFICAR ITENS (Joao, 07/12/2026 18:03): a IA identifica o que esta
# no chao e no inventario PELA COR da etiqueta/nome — sem OCR ela nao le
# o nome nem os numeros do item (isso esta dito no codigo desde o inicio
# e continua valendo). Cores do PoE 2 (guias: loot filter):
#   unico  = laranja/dourado (R alto, G medio, B baixo, R-G >= 40)
#   raro   = amarelo (R e G altos e proximos, B baixo)
#   magico = azul (B alto, R baixo)
#   gema_quest = verde (G alto, R baixo) — gemas sem lapidar E itens de
#     missao/relíquia (a Relíquia do Clã Kabala cai com texto verde)
#   moeda  = marrom/dourado escuro (orbes de moeda: Exalted, Chaos,
#     Divine, Regal, Alchemy, Transmutation, Jeweller's, Vaal...)
#   runa   = etiqueta DOURADA como a de unico (a cor nao separa —
#     a runa so vira tier proprio via OCR do nome, ver eh_runa);
#     prioridade maxima: a Runa da Tempestade Menor (+10% raio) e a
#     solucao do ponto fraco (raio 1%) — pegar antes de unico comum.
#   normal = branco (ignorado — so vale com qualidade/soquete, que a
#     visao nao distingue; nao pega branco para nao lotar o inventario)
# A cor da moeda se sobrepoe em parte a do unico (marrom x dourado):
# o unico tem prioridade e a classificacao e aproximada — cada item
# classificado vai para o log, para o Joao corrigir se errar.
PRIORIDADE_TIER = {"runa": 0, "unico": 1, "gema_quest": 2, "moeda": 3,
                   "raro": 4, "magico": 5}
TIER_NOME = {"runa": "RUNA", "unico": "UNICO", "raro": "RARO",
             "magico": "MAGICO", "gema_quest": "GEMA/QUEST",
             "moeda": "MOEDA"}


def tier_etiqueta(b, g, r):
    """Classifica UM pixel de etiqueta (BGR, ints) no tier do PoE 2.
    Devolve 'unico'/'raro'/'magico'/'gema_quest'/'moeda' ou None.
    'runa' NAO e tier de cor: a etiqueta da runa e dourada como a de
    unico — a runa so vira tier proprio via OCR do nome (eh_runa),
    em Equipamento.avaliar_item."""
    if r > 140 and 90 <= g < 180 and b < 110 and (r - g) >= 40:
        return "unico"
    if r > 160 and g > 140 and b < 130 and 0 <= (r - g) < 40 and (r - b) > 60:
        return "raro"
    if b > 150 and 80 <= g < 180 and r < 120 and (b - r) > 40:
        return "magico"
    if g > 130 and r < 120 and b < 140 and (g - r) > 30:
        return "gema_quest"
    if 120 <= r < 190 and 70 <= g <= 140 and b < 90 and 15 <= (r - g) < 60:
        return "moeda"
    return None


def etiqueta_texto(w, h, area):
    """Uma etiqueta de item no chao e TEXTO de 1 linha: fina e larga.
    FALSO POSITIVO (Joao, 08/12/2026 01:24 — "item unico indo ate ele
    toda hora"): os potes de barro do checkpoint e os cristais da
    essencia do Lich Ressecado passam no filtro de COR (laranja/marrom,
    7132 px na mascara unico num frame real) e pedacos deles passavam
    no filtro de tamanho (19x10 e 10x12 medidos) — mas sao BLOBs, nao
    texto. Rotulo real ("Goldrim", "Orb of ...") tem aspecto >= ~3
    (largo e fino); exige w >= 2*h para cortar os blobs na origem."""
    return (20 <= area <= 600 and 8 <= w <= 120 and 2 <= h <= 12
            and w >= 2 * h)


def mascara_tier(bc, gc, rc, tier):
    """Mascara booleana de um tier sobre os canais BGR (ints) de um campo."""
    if tier == "unico":
        return (rc > 140) & (gc >= 90) & (gc < 180) & (bc < 110) & ((rc - gc) >= 40)
    if tier == "raro":
        return (rc > 160) & (gc > 140) & (bc < 130) & ((rc - gc) >= 0) & ((rc - gc) < 40) & ((rc - bc) > 60)
    if tier == "magico":
        return (bc > 150) & (gc >= 80) & (gc < 180) & (rc < 120) & ((bc - rc) > 40)
    if tier == "gema_quest":
        return (gc > 130) & (rc < 120) & (bc < 140) & ((gc - rc) > 30)
    if tier == "moeda":
        return (rc >= 120) & (rc < 190) & (gc >= 70) & (gc <= 140) & (bc < 90) & ((rc - gc) >= 15) & ((rc - gc) < 60)
    return np.zeros(bc.shape, dtype=bool)


# MISSOES (Joao, 07/12/2026 18:01): alem de farmar, a IA progride na
# missao do Ato 2 "A Cidade das Sete Aguas" (Game8: Keth -> Cidade
# Perdida -> Buried Shrines -> Azarian -> Essencia da Agua -> Zarka).
# Sem OCR a IA nao le o rastreador de missoes na tela (so ve que ele
# existe, pelo texto dourado na coluna da direita) — o progresso e
# guiado pela rota: cada vez que ela ENTRA numa nova instancia seguindo
# o rumo da missao, avanca um passo. O passo fica salvo em
# ia-visual-missao.json e pode ser corrigido pelo Joao em ia-config.json
# (missao.passo). O farm continua: a missao so muda o RUMO do explorar.
MISSAO_ARQ = MUSE / "ia-visual-poe2" / "ia-visual-missao.json"
MISSAO_NOME = "A Cidade das Sete Águas"
PASSOS_MISSAO = [
    {"zona": "Vale dos Titãs", "objetivo": "Voltar à Caravana e usar o Mapa do Deserto para Keth",
     "rumo": "OSO", "detalhe": "CORREÇÃO wiki 07/12/2026: NÃO há saída a pé do Vale para Keth — a viagem entre zonas é pelo Mapa do Deserto na Caravana (portal de volta, pin de Keth). O rumo OSO aqui é só o rumo do farm no Vale; o Vale é o ramo de A Crown of Stone (3 Selos Antigos -> Clasped Entry -> Titan Grotto), não de A Cidade das Sete Águas"},
    {"zona": "Keth", "objetivo": "Entrar na Cidade Perdida",
     "rumo": "L", "detalhe": "entrada no canto oposto ao waypoint, leste; rota Fextralife: leste, depois norte, seguir a parede da esquerda para o sul, leste-nordeste até a ponte para a plataforma na arena em forma de lágrima (entrada da Cidade Perdida); pegar a Relíquia do Clã Kabala (texto verde, cai de inimigo comum) e, se seguro, Kabala (Livro de Especialização); Kabala fica no Venom Pit, terço do meio, checkpoint ao lado de prédio redondo semi-enterrado"},
    {"zona": "Cidade Perdida", "objetivo": "Achar Buried Shrines",
     "rumo": "OSO", "detalhe": "entrada diretamente oposta à entrada da Cidade Perdida; corredores estreitos ligando salas — NÃO lutar no corredor (Sand Spirits/Terracotta batem em sequência), puxar para sala aberta; procurar a Tumba Dourada (Gema de Espírito sem lapidar); pular o Ninth Treasure na Galleria (só dá joia)"},
    {"zona": "Buried Shrines", "objetivo": "Derrotar Azarian e pegar a Essência da Água",
     "rumo": "OSO", "detalhe": "duas regiões; entrada do Coração de Keth no fim oposto da 2ª região; duas pontes com packs mágicos garantidos; Elemental Offering: UM vaso só — raio primeiro (raio em 1% é o ponto fraco), fogo se o raio já estiver resolvido (Azarian usa fogo); Azarian, the Forsaken Son — não acertar os braseiros dos cantos; depois Vestíbulo das Chuvas -> Santuário da Deusa da Água, falar com Halani, usar Everburning Cinders na estátua, pegar a Essência da Água"},
    {"zona": "Caravana Ardura", "objetivo": "Voltar a Zarka e entregar",
     "rumo": "OSO", "detalhe": "falar com Zarka na caravana; depois: A Theft of Ivory e A Crown of Stone para o Horn of Vastiri"},
]


# MISSOES DO ATO 2 — TODAS (Joao, 07/12/2026 22:50).
MISSOES_ATO2 = [
    {"nome": "The Trail of Corruption", "tipo": "principal",
     "zona": "Vastiri Outskirts / Mawdun Quarry",
     "objetivo": "Chegar à Caravana Ardura com a Sekhema Asala",
     "status": "concluida", "detalhe": "Darkmaister ja esta na Caravana/Keth — 1a metade do Ato 2 atravessada"},
    {"nome": "A Crown of Stone", "tipo": "secundaria (mapa atual)",
     "zona": "Vale dos Titãs",
     "objetivo": "Ativar os 3 Selos Antigos e abrir a Clasped Entry, derrotar Zalmarath",
     "status": "em_andamento", "detalhe": "PRIMEIRA A CONCLUIR — 0/3 selos confirmados na tela; rumo OSO + marcador vermelho do minimapa"},
    {"nome": "A Cidade das Sete Águas", "tipo": "principal",
     "zona": "Keth → Cidade Perdida → Buried Shrines",
     "objetivo": "Pegar a Essência da Água com Azarian e entregar a Zarka",
     "status": "em_andamento", "detalhe": "passo 1/5 — parado no Vale; so anda voltando a Keth pelo Mapa do Deserto"},
    {"nome": "Relíquias / Ancient Vows", "tipo": "secundaria",
     "zona": "Vale dos Titãs / Keth",
     "objetivo": "Oferecer a Relíquia do Clã Kabala + Relíquia do Sol no altar",
     "status": "em_andamento", "detalhe": "altar perto do waypoint do Vale; reliquias sao texto verde no chao"},
    {"nome": "Abandoned Shrine", "tipo": "secundaria",
     "zona": "Keth",
     "objetivo": "Achar o santuário e abrir o baú (amuleto + ouro)",
     "status": "nao_iniciada", "detalhe": "dentro de prédio intacto em Keth; emboscada de areia ao abrir"},
    {"nome": "Kabala / Venom Pit", "tipo": "secundaria",
     "zona": "Keth",
     "objetivo": "Derrotar Kabala, Constrictor Queen",
     "status": "nao_iniciada", "detalhe": "Livro de Especialização (+2 pontos) + gema Nv. 6/7"},
    {"nome": "Elemental Offering", "tipo": "secundaria",
     "zona": "Buried Shrines",
     "objetivo": "Oferecer UM vaso no altar elemental (raio primeiro)",
     "status": "nao_iniciada", "detalhe": "resistência elemental permanente — raio em 1% é o ponto fraco"},
    {"nome": "A Theft of Ivory", "tipo": "secundaria",
     "zona": "Caravana Ardura",
     "objetivo": "Missão da caravana (marfim)",
     "status": "nao_verificada", "detalhe": "existe nos guias; estado do Darkmaister não confirmado na tela"},
    {"nome": "Trial of the Sekhemas (Ascendência Titã)", "tipo": "ascendencia",
     "zona": "Caravana Ardura",
     "objetivo": "Fazer o Trial com a chave Djinn Barya da Balbala",
     "status": "nao_iniciada", "detalhe": "ascendência Titã é a recomendada (decisão do João)"},
    {"nome": "Jamanra / The Dreadnought", "tipo": "principal (chefe final do Ato 2)",
     "zona": "Dreadnought",
     "objetivo": "Derrotar Jamanra, a Abominação, e fechar o Ato 2",
     "status": "nao_iniciada", "detalhe": "só depois da Essência da Água; preparo: vida efetiva ≥700, raio 50-75%"},
]


# MISSOES SECUNDARIAS (Joao, 07/12/2026 18:57): alem da principal,
# a IA faz as secundarias do Ato 2 quando esta no caminho. A do mapa
# atual (Vale dos Titas) e A Crown of Stone — e a prioridade agora
# (Joao, 07/12/2026 18:59: "acaba com a missao nesse mapa logo").
# Sem OCR a IA nao le o rastreador nem o nome do selo na tela: o
# progresso e guiado pela zona + pelos itens verdes no chao
# (gema_quest: selos e reliquias tem texto verde) + pela entrada em
# instancia nova (Clasped Entry / Titan Grotto). A secundaria ativa
# aparece no status/resumo e no log da rodada.
MISSOES_SECUNDARIAS = [
    {"nome": "A Crown of Stone", "zona": "Vale dos Titãs",
     "objetivo": "Ativar os 3 Selos Antigos (Rajendra, Shakti, Sundari) e abrir a Clasped Entry",
     "rumo": "OSO",
     "detalhe": "Selos com texto verde, perto de checkpoints, qualquer ordem; Clasped Entry = rocha trancada, icone vermelho no minimapa, cercada por 3 cranios de pedra — a rocha desmorona sozinha ao se aproximar -> Titan Grotto -> Dais of Reckoning -> Zalmarath, o Colosso -> Flame Ruby -> entregar a Zarka",
     "recompensa": "Flame Ruby; Altar de Reliquias (Ancient Vows): +1 slot de charme",
     "prioridade": 1},
    {"nome": "Relíquias / Ancient Vows", "zona": "Vale dos Titãs",
     "objetivo": "Pegar a Relíquia do Clã Kabala (verde) e a Relíquia do Sol e oferecer no altar",
     "rumo": "OSO",
     "detalhe": "Reliquia do Cla Kabala cai de inimigo comum em Keth (texto verde); Reliquia do Sol nos Bone Pits; altar perto do waypoint do Vale dos Titas",
     "recompensa": "+1 slot de charme (escolher 30% mais cargas de charme)",
     "prioridade": 2},
    {"nome": "Abandoned Shrine", "zona": "Keth",
     "objetivo": "Achar o santuário abandonado dentro de prédio intacto e abrir o baú",
     "rumo": "L",
     "detalhe": "Bau: amuleto magico + ouro; emboscada de areia ao abrir — limpar os inimigos ANTES de abrir, nunca abrir cercado ou sem frascos (a regra de seguranca dos interagiveis ja cobre isso)",
     "recompensa": "Amuleto magico + ouro",
     "prioridade": 1},
    {"nome": "Kabala / Venom Pit", "zona": "Keth",
     "objetivo": "Derrotar Kabala, Constrictor Queen, no Venom Pit",
     "rumo": "L",
     "detalhe": "Venom Pit no terco do meio; checkpoint ao lado de predio redondo semi-enterrado; paredes de osso + slam — sair do poco quando as paredes subirem",
     "recompensa": "Livro de Especializacao (+2 pontos passivos de conjunto de armas) + gema Nv. 6/7",
     "prioridade": 2},
    {"nome": "Elemental Offering", "zona": "Buried Shrines",
     "objetivo": "Oferecer UM vaso no altar elemental",
     "rumo": "OSO",
     "detalhe": "UM vaso so — RAIO primeiro (raio em 1% e o ponto fraco), fogo so se o raio ja estiver resolvido",
     "recompensa": "Resistencia elemental permanente",
     "prioridade": 1},
    {"nome": "Trial of the Sekhemas (Ascendência Titã)", "zona": "Caravana Ardura",
     "objetivo": "Fazer o Trial of the Sekhemas com a chave Djinn Barya da Balbala",
     "rumo": "OSO",
     "detalhe": "Ascendencia recomendada: Tita (decisao do Joao); Warbringer e gritos/totens; Smith of Kitava nao serve (exige armadura branca)",
     "recompensa": "Ascendencia Tita (slams, armadura, vida; Giant's Blood: arma 2M + escudo)",
     "prioridade": 3},
]

# WAYPOINT / PONTO DE CONTROLE (Joao, 07/12/2026 18:58 — "ja sabe
# usar o ponto de controle?"; atualizado 23:47 — "foque em melhorar
# o waypoint"): auditoria honesta do que a IA sabe.
# SABE: (1) reviver NO checkpoint — ao morrer a IA para (MORTO) e o
# reviver-feeder externo (MuseReviverFeeder, D-pad + A) traz o
# Darkmaister de volta no ponto de controle, com vida/mana cheias
# (provado varias vezes em 07/12/2026, ex. 17:51, 1a tentativa);
# (2) entrar em zona nova pelo Gerenciador de Instancia com A
# (travado 3 s, sem limite de tentativas); (3) a rota de viagem
# entre zonas e pelo Mapa do Deserto na Caravana (texto da missao);
# (4) o prompt verde do WAYPOINT tambem dispara o A (classe
# Interagiveis) e abre o painel de viagem; (5) ANDAR ate o waypoint
# seguindo o marcador AZUL do minimapa (quando o passo da missao
# pede viagem, modo historia); (6) NAVEGAR no painel do Mapa do
# Deserto e escolher o destino — mouse virtual no pin CALIBRADO
# (config waypoint.pins, com print real) + fallback D-pad + A;
# sem pin calibrado, abre o painel, segura 10 s para o print e
# fecha com B (nao viaja no escuro). NAO SABE AINDA: detectar em
# qual zona esta pela tela (sem OCR) — a chegada e confirmada pela
# tela de carregamento apos a viagem, e o passo da missao avanca.
WAYPOINT_SABE = {
    "reviver_no_checkpoint": "sim — via reviver-feeder externo (IA para ao morrer)",
    "entrar_zona_nova_instancia": "sim — Gerenciador de Instancia com A",
    "rota_mapa_do_deserto": "sim — em texto (Caravana -> pin de Keth)",
    "abrir_painel_waypoint": "sim — prompt verde A (Interagiveis, desde 07/12/2026)",
    "escolher_destino_mapa_deserto": "sim (D-pad) — D-pad move a selecao entre os pins (LB/RB nao ciclam visivelmente); o painel NAO mostra o nome da zona (so 'Ir ao Ponto de Controle') — o destino e escolhido pela posicao relativa e a chegada e verificada por confirmar_viagem; o pin azul ao norte do Vale e o proprio waypoint do Vale (viajar para ele nao sai do lugar); os pins de Keth/Caravana ficam a oeste, fora da vista inicial (panear com D-pad ESQUERDA); mouse nao verificado neste painel (o hover nao mostrou tooltip nem trocou o modo)",
    "andar_ate_waypoint": "sim — segue o marcador AZUL do minimapa quando o passo pede viagem (desde 07/12/2026 23:47)",
    "detectar_zona_pela_tela": "parcial — chegada confirmada pela tela de carregamento apos a viagem (sem OCR do nome da zona)",
}


class Missao:
    """Progresso da missao principal (passo salvo entre rodadas)."""

    def __init__(self, passo_inicial=None):
        self.passo = 0
        # NA CARAVANA (08/12/2026 — frente 1): chegou na Caravana pelo
        # waypoint mas ainda nao foi para Keth (passo 0 continua — a
        # Caravana nao e passo da missao, e o meio do caminho). Com
        # True, o painel que abre e o Mapa do Deserto (mesa), nao o de
        # waypoints. Persiste no mesmo JSON do passo.
        self.na_caravana = False
        if passo_inicial is not None:
            self.passo = max(0, min(len(PASSOS_MISSAO) - 1, int(passo_inicial)))
            return
        for caminho in (MISSAO_ARQ,
                        Path(__file__).resolve().parent / "ia-visual-missao.json"):
            try:
                if caminho.exists():
                    dados = json.loads(caminho.read_text(encoding="utf-8"))
                    self.passo = max(0, min(len(PASSOS_MISSAO) - 1,
                                            int(dados.get("passo", 0))))
                    self.na_caravana = bool(dados.get("na_caravana", False))
                    break
            except Exception:
                pass

    def atual(self):
        return PASSOS_MISSAO[self.passo]

    def secundaria_ativa(self):
        """Secundaria do mapa atual (zona do passo da missao
        principal): a de maior prioridade (menor numero) na zona.
        No Vale dos Titas e A Crown of Stone — a missao a terminar
        antes de avancar (Joao, 07/12/2026 18:59)."""
        zona = self.atual()["zona"]
        cands = [m for m in MISSOES_SECUNDARIAS if m["zona"] == zona]
        if not cands:
            return None
        return sorted(cands, key=lambda m: m["prioridade"])[0]

    def texto_secundaria(self):
        sec = self.secundaria_ativa()
        if sec is None:
            return "nenhuma secundaria conhecida nesta zona"
        return (f"{sec['nome']} — {sec['objetivo']} "
                f"(recompensa: {sec['recompensa']})")

    def rumo(self):
        return self.atual()["rumo"]

    def texto(self):
        a = self.atual()
        return (f"{MISSAO_NOME} — passo {self.passo + 1}/{len(PASSOS_MISSAO)}: "
                f"{a['zona']} → {a['objetivo']} (rumo {a['rumo']})")

    # PROGRESSO DA HISTORIA (Joao, 07/12/2026 22:49 — "continue o
    # end game... nao conseguiu nem chegar a 50% da historia"):
    # medida honesta, em 6 blocos iguais = os 6 Atos da campanha
    # COMPLETA da 1.0 (patch notes oficiais, 08/12/2026:
    # pathofexile2.com/br/community/post/683). O modelo antigo
    # (Ato 1/2/3 Normal + Ato 1/2/3 Cruel, do Early Access) NAO
    # vale mais: a 1.0 apresenta a campanha como 6 atos, Atos 5 e 6
    # com 24 areas, 18 chefes unicos novos, e os Interludes foram
    # removidos. Ato 1 feito = 16,7%. Ato 2: chegar a Keth (passo 0
    # da missao) vale ~50% do Ato 2; cada passo da missao soma ~8%
    # (passo 4 = voltar a Zarka = ~82% do Ato 2). Hoje: passo 0 =
    # ~25% da historia total (1,5/6 atos) — o numero nao mudou,
    # mas o denominador sim: antes era 6 blocos Normal+Cruel, agora
    # sao 6 atos. Ato 3 = Dreadnought/Jamanra no fim. E ESTIMATIVA
    # (sem OCR a IA nao le o rastreador de missoes), nao contagem
    # exata de quests.
    def progresso_historia(self):
        ato2_pct = 0.50 + self.passo * 0.08
        pct = (1.0 + ato2_pct) / 6.0 * 100.0
        falta = ["A Cidade das Sete Águas (Keth → Cidade Perdida → "
                 "Buried Shrines → Azarian → Essência da Água → Zarka)",
                 "Ato 3 (Dreadnought — Jamanra)",
                 "Ato 4",
                 "Ato 5 (Oriath — Ordem do Crepúsculo)",
                 "Ato 6 (final — a Besta)",
                 "Endgame (Atlas / Mapas / liga Conquerors of Wraeclast)"]
        return {"pct": round(pct, 1), "ato": 2, "ato_pct": round(ato2_pct * 100, 1),
                "passo": self.passo + 1, "total_passos": len(PASSOS_MISSAO),
                "falta": falta}

    # MISSOES DO ATO 2 — LISTA COMPLETA (Joao, 07/12/2026 22:50:
    # "as missoes estao todas ai e voce nao fez nem uma"). Status
    # honesto a partir do que se sabe do Darkmaister (Nv. 27, chegou
    # a Keth/Vale — a 1a metade do Ato 2 esta feita; o resto nao):
    # concluida = zona/missao ja atravessada; em_andamento = passo
    # atual; nao_iniciada = nem comecou; nao_verificada = existe nos
    # guias mas o estado do Darkmaister nao foi confirmado na tela.
    # A PRIMEIRA a concluir e A Crown of Stone (missao do mapa
    # atual, Vale dos Titas) — 3 selos -> Clasped Entry -> Zalmarath
    # -> Flame Ruby; a principal (Cidade das Sete Aguas) so anda
    # quando ele voltar a Keth pelo Mapa do Deserto.
    def lista_ato2(self):
        return MISSOES_ATO2

    def ao_entrar_instancia(self):
        """Avança um passo ao entrar numa nova zona seguindo a missão.
        Devolve o texto do novo passo ou None (já no último passo)."""
        if self.passo >= len(PASSOS_MISSAO) - 1:
            return None
        self.passo += 1
        self.salvar()
        return self.texto()

    def avancar_para_zona(self, zona):
        """Avanca o passo para a zona informada (viagem por waypoint
        confirmada pela tela de carregamento). So avanca UM passo e
        so se a zona for a do PROXIMO passo — viajar para a Caravana
        (cidade) no meio da missao nao pula etapas. Devolve o texto
        do novo passo ou None (zona desconhecida ou nao e o proximo
        passo)."""
        if (self.passo + 1 < len(PASSOS_MISSAO)
                and PASSOS_MISSAO[self.passo + 1]["zona"] == zona):
            self.passo += 1
            self.na_caravana = False
            self.salvar()
            return self.texto()
        return None

    def chegar_caravana(self):
        """Chegou na Caravana pelo waypoint (viagem confirmada): nao
        avanca o passo (a Caravana nao e passo da missao), mas marca
        que o painel daqui para frente e o Mapa do Deserto."""
        self.na_caravana = True
        self.salvar()
        return self.texto()

    def salvar(self):
        try:
            MISSAO_ARQ.write_text(json.dumps(
                {"missao": MISSAO_NOME, "passo": self.passo,
                 "na_caravana": bool(self.na_caravana),
                 "objetivo": self.atual()["objetivo"]},
                ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass


# ---------------------------------------------------------------- visao
class Visao:
    def __init__(self):
        try:
            self.sct = mss.MSS()
        except Exception:
            self.sct = mss.mss()
        self.mon = self.sct.monitors[1]  # tela primaria (1440x900 no desktop real)
        self.prev_gray = None
        self.prev_small_u = None
        self.prev_bordas = None
        self.prev_bordas_t = 0.0
        # GPU (OpenCL/RX 570): acelera cvtColor/resize/inRange/absdiff/threshold.
        # Se OpenCL nao estiver disponivel, cai para CPU automaticamente.
        try:
            self.usar_gpu = bool(cv2.ocl.haveOpenCL())
            if self.usar_gpu:
                cv2.ocl.setUseOpenCL(True)
                self.usar_gpu = bool(cv2.ocl.useOpenCL())
        except Exception:
            self.usar_gpu = False
        # mascara de anel (movimento so ao redor do personagem, fora do centro)
        yy, xx = np.mgrid[0:450, 0:720]
        r2 = (xx - 360) ** 2 + (yy - 225) ** 2
        self.anel = ((r2 >= 25 ** 2) & (r2 <= 190 ** 2)).astype(np.uint8)
        self.anel_u = cv2.UMat((self.anel * 255)) if self.usar_gpu else None
        # pontos das bordas (mesmos do piloto antigo)
        self.borda_pts = []
        for x in range(0, 1101, 20):
            self.borda_pts.append((x, 30))
        for y in range(100, 701, 20):
            self.borda_pts.append((20, y))
        for y in range(300, 701, 20):
            self.borda_pts.append((1420, y))

    def capturar(self):
        shot = self.sct.grab(self.mon)
        img = np.array(shot, dtype=np.uint8)[:, :, :3]  # BGRA -> BGR
        # seguranca: se a sessao nao for 1440x900, normaliza (todas as
        # coordenadas de visao sao calibradas para 1440x900)
        if img.shape[1] != W or img.shape[0] != H:
            img = cv2.resize(img, (W, H), interpolation=cv2.INTER_AREA)
        return img

    def analisar(self, img):
        """Retorna dict com tudo que a IA ve neste frame.

        RESPOSTA (Joao, 07/12/2026 23:46 — "respostas atrasadas"): o
        tick ao vivo media ~116 ms (p95 125 ms) contra a meta de
        60 ms — e a visao dominava. Causa: quase todo detector fazia
        `.astype(int)` (int64 = 8 bytes/px) nos 3 canais de crops
        grandes, a cada tick. Regra agora: comparacao pura usa o
        uint8 original (resultado identico); onde ha ARITMETICA
        (ex.: `rc - gc >= 40`, `bf > rf + 40` — uint8 transbordaria)
        usa int16 (2 bytes/px). Nada muda na logica, so no custo.
        PULAR QUADROS (avaliado 08/12/2026, pular-quadros.py): NAO
        aplicado no loop principal — analisar 1 e pular 2 triplicaria
        a confirmacao do inimigo (2 leituras: 120 ms -> 360 ms) e
        perderia barras breves; o gargalo era o custo POR quadro,
        nao a quantidade de quadros, e o uint8/int16 ja baixou o
        tick ao vivo de ~116 ms para ~81 ms (media, rodada 00:18).
        Os detectores caros ja tem gating proprio (arvore_passiva
        so com tela escura). Se o tick voltar a passar de 100 ms,
        a opcao e pular so os detectores caros (item/inventario) a
        cada 3 ticks, nunca HP/mana/barra/chefe.
        """
        t0 = time.perf_counter()
        out = {}
        # GPU (OpenCL/RX 570): sobe o frame uma vez e faz as ops pesadas na GPU.
        # Sem OpenCL, usa o caminho CPU original.
        if self.usar_gpu:
            u = cv2.UMat(img)
            gray_u = cv2.cvtColor(u, cv2.COLOR_BGR2GRAY)
            gray = gray_u.get()
            # HP / mana pelos orbes via inRange (GPU) + countNonZero
            hp_crop = img[690:860:3, 60:215:3]
            m_hp = cv2.inRange(cv2.UMat(hp_crop), np.array([0, 0, 121]), np.array([89, 89, 255]))
            frac_v = cv2.countNonZero(m_hp) / (hp_crop.shape[0] * hp_crop.shape[1])
            out["hp"] = max(0.0, min(1.0, (frac_v - 0.016) / 0.164))
            mn_crop = img[690:860:3, 1225:1385:3]
            m_mn = cv2.inRange(cv2.UMat(mn_crop), np.array([111, 0, 0]), np.array([255, 149, 99]))
            frac_m = cv2.countNonZero(m_mn) / (mn_crop.shape[0] * mn_crop.shape[1])
            out["mana"] = max(0.0, min(1.0, (frac_m - 0.016) / 0.27))
        else:
            u = None
            gray_u = None
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            hp_crop = img[690:860:3, 60:215:3]
            b, g, r = hp_crop[:, :, 0], hp_crop[:, :, 1], hp_crop[:, :, 2]
            frac_v = float(np.mean((r > 120) & (g < 90) & (b < 90)))
            out["hp"] = max(0.0, min(1.0, (frac_v - 0.016) / 0.164))
            mn_crop = img[690:860:3, 1225:1385:3]
            b2, g2, r2 = mn_crop[:, :, 0], mn_crop[:, :, 1], mn_crop[:, :, 2]
            frac_m = float(np.mean((b2 > 110) & (r2 < 100) & (g2 < 150)))
            out["mana"] = max(0.0, min(1.0, (frac_m - 0.016) / 0.27))

        # --- dialogo de instancia / zona (caixa escura central + titulo dourado) ---
        # Faixa do titulo alargada (220:300, x550:890): no Gerenciador de
        # Instancia REAL o titulo "GERENCIADOR DE INSTANCIA" fica em
        # y~255-280 e a faixa antiga (220:260) nao o pegava — o dialogo
        # passava batido e a IA caia em "LEITURA invalida" (orbes
        # escurecidos pelo dialogo). Descoberto no print de 12:33.
        caixa = gray[220:600, 500:940]
        titulo = img[220:300, 550:890]
        bt, gt, rt = titulo[:, :, 0], titulo[:, :, 1], titulo[:, :, 2]
        out["dialogo"] = bool(float(np.mean(caixa)) < 55 and
                              np.mean((rt > 150) & (gt > 110) & (bt < 90)) > 0.015)

        # Gerenciador de Instancia REAL (saida de zona): alem do titulo
        # dourado, tem a linha "NOVA INSTANCIA" — retangulo de borda
        # dourada em y~365-430, x~470-970. Sem essa linha e falso
        # positivo de cenario (porta da caravana) — nunca apertar A nele.
        out["instancia"] = False
        if out["dialogo"]:
            try:
                linha = img[365:430, 470:970]
                bl, gl, rl = (linha[:, :, 0], linha[:, :, 1], linha[:, :, 2])
                # PORTA FALSA (Vale dos Titas, 13:38): com o jogo PAUSADO
                # os orbes escurecem e a armadura DOURADA do Darkmaister
                # (no centro da tela) cai na faixa do titulo e na linha
                # "NOVA INSTANCIA" — o detector disparava e a IA ficava
                # apertando A num dialogo que nao existe. O dialogo REAL
                # tem a lista de instancias VAZIA: um painel PRETO puro
                # (y450:590, x500:940, 100% dos pixels < 20). Na tela
                # pausada normal essa regiao e o mundo escurecido (~10%
                # preto, media ~54). Exigir > 60% preto separa os dois.
                lista = gray[450:590, 500:940]
                preto = float(np.mean(lista < 20))
                out["instancia"] = bool(
                    float(np.mean((rl > 140) & (gl > 100) & (bl < 130))) > 0.01
                    and preto > 0.6)
            except Exception:
                pass

        # --- dialogo com NPC (layout diferente do de instancia) ---
        # Validado nos prints reais: com o dialogo do Shambrin aberto o
        # painel central fica escuro (media 33) e a barra inferior tem
        # texto claro (0,028); fechado, painel 61 e barra 0,001. O detector
        # antigo nao via o dialogo do NPC (titulo fora da faixa) — por isso
        # a maquina de NPC falhou 3x em 11:37.
        if not out["dialogo"]:
            painel_npc = gray[440:760, 450:1050]
            barra_npc = img[725:765, 550:950]
            claro_barra = float(np.mean(barra_npc.mean(axis=2) > 150))
            out["dialogo"] = bool(float(np.mean(painel_npc)) < 75
                                  and claro_barra > 0.02)

        # --- painel de viagem (Pontos de Controle / Mapa do Deserto) ---
        # FIX 08/12/2026 (rodadas 3-4): o painel e o mapa em tela
        # cheia, nao um dialogo central — dialogo ficava False com o
        # painel aberto: a maquina de viagem nunca rodava, os pins nao
        # eram detectados e o B de "tela escura 8 s" fechava o painel
        # (08:21:46-08:21:55, rodada 4). O painel tem titulo dourado
        # "PONTOS DE CONTROLE" no topo (y5:35) e a barra inferior com
        # "A Ir ao Ponto de Controle | LB Navegar | RB Panoramica"
        # (y865:895) — nenhum dos dois existe na visao do mundo.
        # FIX 08/12/2026 (rodadas 17/19/20): o dialogo generico tem 3
        # fontes e so UMA e o painel de viagem — as outras duas dao
        # falso positivo e sequestram a viagem: o detector de NPC
        # dispara no INVENTARIO (painel escuro + icones claros) e no
        # mundo perto da pedra (pedra escura + fogo claro). O painel
        # REAL ("PONTOS DE CONTROLE", print-wp-selecao-caravana-0219)
        # e o UNICO com titulo dourado no topo + barra inferior clara
        # (ouro 0,041 medido; inventario/mundo: 0,000). Por isso o ramo
        # da viagem passa a exigir dialogo_painel (so esta fonte) —
        # o dialogo generico segue valendo para instancia/NPC.
        out["dialogo_painel"] = False
        if not out["dialogo"]:
            try:
                titulo_wp = img[5:35, 550:900]
                bw, gw, rw = (titulo_wp[:, :, 0], titulo_wp[:, :, 1],
                              titulo_wp[:, :, 2])
                ouro_topo = float(np.mean((rw > 150) & (gw > 110)
                                          & (bw < 90)))
                barra_wp = img[865:895, 450:1000]
                claro_wp = float(np.mean(barra_wp.mean(axis=2) > 150))
                out["dialogo_painel"] = bool(ouro_topo > 0.01
                                             and claro_wp > 0.01)
                out["dialogo"] = out["dialogo_painel"]
            except Exception:
                pass

        # --- NPC: prompt "Falar" (circulo verde do botao A flutuando) ---
        # Validado nos prints: perto do Shambrin, dialogo fechado, ha um
        # circulo verde (~18 px) em (849,311); com o dialogo aberto, zero.
        # Varre o campo (fora do minimapa e da barra de habilidades).
        # INTERAGIVEIS (Joao, 07/12/2026 18:57): o mesmo circulo
        # verde do botao A que aparece perto de NPC ("Falar") aparece
        # perto de BAU, barril, vaso, santuario, alavanca, portal e
        # WAYPOINT — no modo Controle o jogo usa o mesmo prompt de
        # interacao para tudo. Sem OCR nao da para ler o texto do
        # prompt ("Abrir", "Falar", "Viajar"), entao a IA guarda a
        # POSICAO do prompt em out["prompt_interagir"] e a classe
        # Interagiveis decide: perto de NPC com a maquina de NPC
        # ativa, o NPC manda; senao, e bau/objeto/waypoint e o A abre.
        out["prompt_falar"] = False
        out["prompt_interagir"] = None
        try:
            campo_p = img[180:500, 300:1100]
            bp, gp, rp = (campo_p[:, :, 0], campo_p[:, :, 1], campo_p[:, :, 2])
            masc_p = ((gp > 150) & (rp < 130) & (bp < 130)).astype(np.uint8)
            n_p, _lp, st_p, _cp = cv2.connectedComponentsWithStats(
                masc_p, connectivity=8)
            for i in range(1, n_p):
                _x, _y, w, h, area = st_p[i]
                if 10 <= area <= 150 and 5 <= w <= 20 and 5 <= h <= 20:
                    out["prompt_falar"] = True
                    _px = 300 + _x + w // 2
                    _py = 180 + _y + h // 2
                    out["prompt_interagir"] = {
                        "x": float(_px), "y": float(_py),
                        "dist": float(math.hypot(_px - CX, _py - CY))}
                    break
        except Exception:
            pass
        if out["dialogo"]:
            out["prompt_falar"] = False
            out["prompt_interagir"] = None

        # --- NPC: opcoes do dialogo (linhas de texto claro) + loja ---
        out["opcoes_npc"] = 0
        out["loja_aberta"] = False
        if out["dialogo"]:
            area_opc = img[500:715, 470:900]
            claro_opc = area_opc.mean(axis=2) > 170
            n_opc = 0
            for y0 in range(0, claro_opc.shape[0] - 28, 28):
                if float(np.mean(claro_opc[y0:y0 + 28, :])) > 0.015:
                    n_opc += 1
            out["opcoes_npc"] = n_opc
            # loja: grade de itens = muitos retangulos pequenos na tela
            try:
                cinza_loja = gray[150:750, 250:1200]
                _, limiar = cv2.threshold(cinza_loja, 60, 255,
                                          cv2.THRESH_BINARY)
                contornos, _ = cv2.findContours(
                    limiar, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                n_grade = sum(1 for c in contornos
                              if 800 <= cv2.contourArea(c) <= 6000)
                out["loja_aberta"] = bool(n_grade > 12)
            except Exception:
                pass

        # --- pausado (texto dourado "JOGO PAUSADO" embaixo, no centro) ---
        # CAUSA RAIZ (07/12/2026 ~12:00): falso positivo na Caravana — a
        # cupula DOURADA da carrocaria entra nesta faixa quando o personagem
        # esta ao sul do vagao e dispara "pausado"/"menu" com HP em 97%,
        # paralisando a IA em ciclos de 60 s. O menu/pausa DE VERDADE
        # escurece os orbes (HP lido vai a ~0), entao so vale se HP < 0.5.
        # CORRECAO (07/12/2026 14:10): a faixa antiga olhava o TOPO
        # (y95:145), mas o "JOGO PAUSADO" fica EMBAIXO (y~760-790,
        # x~660-790, visto no print de 14:07) — e no topo fica o banner
        # dourado da zona ("A GRUTA DO TITA"), que disparava "pausado"
        # com o dialogo aberto. Faixa corrigida para o texto real.
        faixa = img[750:800, 600:850]
        bf, gf, rf = faixa[:, :, 0], faixa[:, :, 1], faixa[:, :, 2]
        # tela_pausa (07/12/2026 16:47): o texto "JOGO PAUSADO" existe
        # tambem quando o mapa/inventario pausa o jogo COM OS ORBES
        # CHEIOS (HP 97%) — a View abriu o mapa e pausou, mas o
        # "pausado" com gate HP<0.5 nao viu. tela_pausa = texto
        # dourado presente, sem gate de HP; serve para NAO confundir
        # a tela de pausa/mapa com inventario aberto.
        out["tela_pausa"] = bool(np.mean((rf > 150) & (gf > 110) & (bf < 90)) > 0.05)
        out["pausado"] = bool(out["tela_pausa"] and out["hp"] < 0.5)

        # --- menu do jogo aberto (banner dourado "MENU DO JOGO") ---
        # Quando o menu esta aberto os orbes escurecem e a leitura de HP vai
        # a ~0 — sem este sinal a IA declarava "MORTO" por leitura invalida.
        # Com o menu aberto a IA ESPERA sem apertar nada (outro agente ou o
        # Joao pode estar usando o menu — nunca brigar por ele).
        # Mesmo falso positivo da cupula dourada: exigir HP < 0.5.
        banner = img[125:170, 590:860]
        bb, gb, rb = (banner[:, :, 0], banner[:, :, 1], banner[:, :, 2])
        out["menu_aberto"] = bool(
            np.mean((rb > 150) & (gb > 110) & (bb < 90)) > 0.04
            and out["hp"] < 0.5)

        # --- controle perdido? (tela toda escura + texto branco central) ---
        # O jogo mostra "CONECTE UM CONTROLE OU PRESSIONE A..." quando o
        # ViGEm cai; a tela escurece muito e o texto branco atravessa o meio.
        media_geral = float(np.mean(gray))
        out["media_geral"] = media_geral  # FIX 08/12/2026 (rodada 9):
        # confirmar_viagem precisa distinguir loading de verdade (tela
        # quase preta) de orbes escuros com o mundo claro (painel/
        # inventario) — sem este campo a viagem confirmava sem viajar.
        faixa_txt = gray[370:410, 200:1250]
        branco = float(np.mean(faixa_txt > 200))
        out["sem_controle"] = bool(media_geral < 50 and branco > 0.03
                                   and not out["pausado"] and not out["dialogo"])

        # --- frame anomalo (video do Joao, 07/12/2026 ~15:11) ---
        # Por ~1 s o mundo 3D ficou AZUL SOLIDO (UI intacta) e voltou
        # sozinho — falha de render. Naquele frame o detector de barra
        # achou "Inimigo: SIM 125px (barra)" sem inimigo nenhum
        # (fragmento vermelho da UI). Sem mundo, nao ha inimigo: ignora
        # barra/movimento/chefe/item nesse tick. Os orbes (UI) continuam
        # validos — so a deteccao de mundo e desligada.
        out["frame_anomalo"] = False
        try:
            campo_f = img[150:700, 200:1200]
            # aritmetica (bf > rf + 40): int16, nao uint8 (transborda)
            # e nao int64 (8 bytes/px) — ver regra no topo de analisar().
            bf, gf, rf = (campo_f[:, :, 0].astype(np.int16),
                          campo_f[:, :, 1].astype(np.int16),
                          campo_f[:, :, 2].astype(np.int16))
            azul = float(np.mean((bf > 120) & (bf > rf + 40) & (bf > gf + 40)))
            out["frame_anomalo"] = bool(azul > 0.5)
        except Exception:
            pass

        # --- inimigo por barra de vida vermelha (certeza alta) ---
        barra = None
        campo = img[80:700, 60:1380]
        if self.usar_gpu:
            mask_u = cv2.inRange(cv2.UMat(campo), np.array([0, 0, 151]), np.array([89, 89, 255]))
            mask = cv2.resize(mask_u, (660, 310), interpolation=cv2.INTER_NEAREST).get()
        else:
            bc, gc, rc = campo[:, :, 0], campo[:, :, 1], campo[:, :, 2]
            mask = ((rc > 150) & (gc < 90) & (bc < 90)).astype(np.uint8)
            mask = cv2.resize(mask, (660, 310), interpolation=cv2.INTER_NEAREST)
        n, _lbl, stats, cent = cv2.connectedComponentsWithStats(mask, connectivity=8)
        melhor = None
        # MULTI-INIMIGO (Joao, 07/12/2026 17:21): contar TODAS as barras
        # validas perto (<= 250 px) e o centro do grupo — com varios
        # inimigos a IA mira no meio do grupo e usa AoE (Y/RB), em vez
        # de focar um so devagar. A pedra vermelha nao passa na validacao
        # (ver validar_barra_inimigo), entao nao infla a contagem.
        barras_perto = []
        for i in range(1, n):
            x, y, w, h, area = stats[i]
            # BARRA DE VERDADE (Joao, 07/12/2026 16:31): a pedra vermelha
            # do Vale dos Titas gerava "barra" com w 8-14, h 7-9, aspecto
            # ~1 e preenchimento < 0,5 — validar_barra_inimigo exige
            # formato de barra (comprida, fina, preenchida); pedra nao passa.
            if not validar_barra_inimigo(w, h, area):
                continue
            cxp = (x + w / 2) * 2 + 60
            cyp = (y + h / 2) * 2 + 80
            d = math.hypot(cxp - CX, cyp - CY)
            if d <= 250:
                barras_perto.append((cxp, cyp, d, w, h))
            if melhor is None or d < melhor[2]:
                melhor = (cxp, cyp, d, w, h)
        # DEDUPE IoU (confianca-06.py iou=0.7, 08/12/2026): duas barras
        # sobrepostas sao a MESMA deteccao — sem isso o multi-inimigo
        # (B5) disparava com 1 inimigo so.
        barras_perto = dedup_barras(
            barras_perto, float(CONFIG["sensor"].get("iou_min", 0.7) or 0.7))
        out["n_barras"] = len(barras_perto)
        if barras_perto:
            gx = sum(b[0] for b in barras_perto) / len(barras_perto)
            gy = sum(b[1] for b in barras_perto) / len(barras_perto)
            out["grupo_xy"] = (gx, gy)
        else:
            out["grupo_xy"] = None
        if melhor is not None:
            barra = {"x": melhor[0], "y": melhor[1], "dist": melhor[2], "fonte": "barra",
                     "w": melhor[3], "h": melhor[4]}

        # --- inimigo por movimento (diferenca de frames no anel) ---
        mov = None
        if self.usar_gpu:
            small_u = cv2.resize(gray_u, (720, 450), interpolation=cv2.INTER_AREA)
            small = small_u.get()
            if self.prev_small_u is not None:
                diff_u = cv2.absdiff(small_u, self.prev_small_u)
                _, th_u = cv2.threshold(diff_u, 28, 255, cv2.THRESH_BINARY)
                th = cv2.bitwise_and(th_u, th_u, mask=self.anel_u).get()
                cnts, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            else:
                cnts = []
            self.prev_small_u = small_u
            self.prev_gray = small
        else:
            small = cv2.resize(gray, (720, 450), interpolation=cv2.INTER_AREA)
            if self.prev_gray is not None:
                diff = cv2.absdiff(small, self.prev_gray)
                _, th = cv2.threshold(diff, 28, 255, cv2.THRESH_BINARY)
                th = cv2.bitwise_and(th, th, mask=self.anel * 255)
                cnts, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            else:
                cnts = []
            self.prev_gray = small
        melhor_m = None
        for c in cnts:
            area = cv2.contourArea(c)
            if area < 40:
                continue
            m = cv2.moments(c)
            if m["m00"] == 0:
                continue
            cxp = m["m10"] / m["m00"] * 2
            cyp = m["m01"] / m["m00"] * 2
            d = math.hypot(cxp - CX, cyp - CY)
            if melhor_m is None or area > melhor_m[3]:
                melhor_m = (cxp, cyp, d, area)
        if melhor_m is not None:
            mov = {"x": melhor_m[0], "y": melhor_m[1], "dist": melhor_m[2], "fonte": "movimento"}

        # barra de vida tem prioridade (certeza); movimento como apoio
        out["inimigo"] = barra if barra is not None else mov
        out["inimigo_barra"] = barra is not None
        out["inimigo_mov"] = mov is not None

        # --- chefe: barra de vida larga no topo (nome + HP do boss) ---
        # O chefe (ex.: Maraketh Renascido, Bruxa Cultista) mostra uma
        # barra vermelha larga e continua no topo central da tela.
        # Detectar e o que liga o "modo chefe" da IA (frasco mais cedo,
        # janela de ataque curta, afastamento longo apos rajada).
        # MEDIDO (07/12/2026 17:21, no print da morte): o vermelho vivo
        # (r>170) NUNCA dispara — a barra do chefe e vermelho ESCURO
        # (r~100-140, frac=0,0000) e o modo chefe nunca ligava (CHF nao
        # nas 2 rodadas, mesmo com o chefe batendo). Relaxar a cor
        # sozinho nao serve: a pedra vermelha do Vale no topo da tela
        # dispara (frac=0,18 sem chefe). O que separa e o FORMATO: a
        # barra e uma linha horizontal longa e fina — maior corrida
        # horizontal 208 px com chefe vs 78/54/4 px sem chefe (medido
        # em 4 prints). Limiar 150 px (ver max_corrida_horizontal).
        out["chefe"] = False
        try:
            topo = img[35:115, 420:1020]
            # aritmetica (rt > gt + 30): int16 — ver regra no topo.
            bt, gt, rt = (topo[:, :, 0].astype(np.int16), topo[:, :, 1].astype(np.int16),
                          topo[:, :, 2].astype(np.int16))
            masc_chefe = (rt > 90) & (rt > gt + 30) & (rt > bt + 30)
            out["chefe"] = bool(max_corrida_horizontal(masc_chefe) >= 150)
        except Exception:
            pass
        # Frame anomalo: sem mundo, sem inimigo e sem chefe nesse tick.
        if out["frame_anomalo"]:
            out["inimigo"] = None
            out["chefe"] = False

        # --- equipamentos: itens no chao por cor/tier ---
        # IDENTIFICAR ITENS (Joao, 07/12/2026 18:03): cada etiqueta no
        # chao e classificada pela cor (tier_etiqueta): unico (laranja),
        # raro (amarelo), magico (azul), gema_quest (verde: gemas sem
        # lapidar e reliquias/itens de missao) e moeda (marrom: orbes).
        # Branco (normal) e ignorado. O melhor item por prioridade
        # (unico > gema_quest > moeda > raro > magico) vai para
        # out["item_chao"]; out["item_unico"] continua existindo (so
        # quando o melhor e unico) para o codigo antigo nao quebrar.
        # O campo EXCLUI a coluna da direita (x > 1100): a lista de
        # missoes em dourado ("A Trilha da Corrupcao" etc.) disparava
        # falso positivo em 11:48-11:49 — nao e item, e texto da interface.
        out["item_unico"] = None
        out["item_chao"] = None
        out["itens_chao"] = []
        try:
            campo_u = img[80:700, 60:1100]
            # mascara_tier faz aritmetica (rc - gc): int16.
            bc, gc, rc = (campo_u[:, :, 0].astype(np.int16),
                          campo_u[:, :, 1].astype(np.int16),
                          campo_u[:, :, 2].astype(np.int16))
            for _tier in ("unico", "gema_quest", "moeda", "raro", "magico"):
                _masc = mascara_tier(bc, gc, rc, _tier).astype(np.uint8)
                _masc = cv2.resize(_masc, (520, 310), interpolation=cv2.INTER_NEAREST)
                _n, _l, _st, _ce = cv2.connectedComponentsWithStats(_masc, connectivity=8)
                _melhor = None
                for i in range(1, _n):
                    x, y, w, h, area = _st[i]
                    # etiqueta de item e texto fino de 1 linha; brilho do
                    # portal/decoracao e maior e mais alto (falso positivo)
                    # — etiqueta_texto exige ainda w >= 2*h (blobs de
                    # potes/cristais sao quadrados, texto e largo e fino).
                    if etiqueta_texto(w, h, area):
                        cxp = (x + w / 2) * 2 + 60
                        cyp = (y + h / 2) * 2 + 80
                        d = math.hypot(cxp - CX, cyp - CY)
                        if _melhor is None or d < _melhor[2]:
                            _melhor = (cxp, cyp, d)
                if _melhor is not None and _melhor[1] > 420 and _melhor[2] < 300:
                    out["itens_chao"].append(
                        {"tier": _tier, "x": _melhor[0], "y": _melhor[1],
                         "dist": _melhor[2]})
            if out["itens_chao"]:
                out["itens_chao"].sort(key=lambda it: PRIORIDADE_TIER[it["tier"]])
                out["item_chao"] = dict(out["itens_chao"][0])
                if out["item_chao"]["tier"] == "unico":
                    out["item_unico"] = dict(out["item_chao"])
        except Exception:
            pass
        if out["frame_anomalo"]:
            out["item_unico"] = None
            out["item_chao"] = None
            out["itens_chao"] = []

        # --- equipamentos: inventario aberto? item unico no inventario? ---
        # EQUIPAR (Joao, 07/12/2026 16:35): depois de pegar um unico, a
        # IA abre o inventario (View) e procura o item laranja na grade.
        # inventario_aberto = painel escuro no centro (mundo escurecido
        # pela tela de inventario). item_unico_inventario = celula laranja
        # na grade (x 780-1400, y 130-760): centro + tamanho em celulas
        # (celula ~52 px; origem estimada (800,150) — calibrar no print
        # ao vivo). O tamanho em celulas diz o SLOT: 1x1 = amuleto/anel
        # (NAO equipar — pode ser anel, e o Pecado Original e anel);
        # 2x2 = elmo/botas/luvas; 2x3 = peito/escudo; 1x2 = cinto;
        # 2x4 = arma 2M (NAO equipar — DPS nao verificavel sem OCR).
        out["inventario_aberto"] = False
        out["item_unico_inventario"] = None
        try:
            painel_inv = gray[200:750, 400:1100]
            out["inventario_aberto"] = bool(
                float(np.mean(painel_inv)) < 70
                and not out.get("dialogo") and not out.get("menu_aberto")
                and not out.get("tela_pausa"))
            if out["inventario_aberto"]:
                grade = img[130:760, 780:1400]
                # aritmetica (rg > gg + 30): int16 — ver regra no topo.
                bg, gg, rg = (grade[:, :, 0].astype(np.int16),
                              grade[:, :, 1].astype(np.int16),
                              grade[:, :, 2].astype(np.int16))
                masc_laranja = ((rg > 170) & (gg > 80) & (gg < 175)
                                & (bg < 90) & (rg > gg + 30))
                ys, xs = np.where(masc_laranja)
                if len(xs) >= 40:
                    x0, x1 = int(xs.min()), int(xs.max())
                    y0, y1 = int(ys.min()), int(ys.max())
                    cols = max(1, round((x1 - x0 + 1) / 52))
                    rows = max(1, round((y1 - y0 + 1) / 52))
                    cxp = 780 + (x0 + x1) // 2
                    cyp = 130 + (y0 + y1) // 2
                    if (cols, rows) in ((1, 1),):
                        grupo = "pequeno_1x1"  # amuleto ou anel
                    elif (cols, rows) in ((2, 2),):
                        grupo = "medio_2x2"  # elmo/botas/luvas
                    elif (cols, rows) in ((2, 3), (3, 2)):
                        grupo = "grande_2x3"  # peito/escudo
                    elif (cols, rows) in ((1, 2), (2, 1)):
                        grupo = "cinto_1x2"
                    elif rows >= 4 or cols >= 3:
                        grupo = "arma_2x4"
                    else:
                        grupo = "outro"
                    out["item_unico_inventario"] = {
                        "x": cxp, "y": cyp, "cols": cols, "rows": rows,
                        "grupo": grupo,
                        "col": max(0, (cxp - 800) // 52),
                        "row": max(0, (cyp - 150) // 52)}
        except Exception:
            pass

        # --- inventario: TODOS os itens da grade por cor/tier ---
        # INVENTARIO (Joao, 07/12/2026 18:03): alem do unico laranja, a
        # IA le a grade inteira (celula ~52 px, origem (800,150)) e
        # classifica cada celula ocupada por tier (unico/raro/magico/
        # gema_quest/moeda). Sem OCR ela nao le nomes nem numeros — a
        # identificacao e cor + tamanho (celulas). out["inventario_itens"]
        # = [{tier, cols, rows, x, y, grupo, col, row}] para o log e
        # para o equipar/vender. Celulas vazias nao aparecem.
        # CORRECAO (07/12/2026 18:11): a versao anterior pegava o
        # RETANGULO de TODOS os pixels do tier na grade — com 2 itens
        # do mesmo tier, ou com o inventario fechado e a tela escura,
        # saia "UNICO 12x12" (nao existe item 12x12). Agora cada item
        # e um COMPONENTE CONECTADO proprio (area >= 40 px, no maximo
        # 4x4 celulas = 208 px); mancha maior que isso e cenario/UI e
        # e descartada. E o inventariar() so registra quando o inventario
        # foi aberto de proposito pela IA (apos um pickup) — tela escura
        # do Vale dos Titas nao e inventario.
        out["inventario_itens"] = []
        try:
            if out["inventario_aberto"]:
                _grade = img[130:760, 780:1400]
                # mascara_tier faz aritmetica: int16.
                _bg, _gg, _rg = (_grade[:, :, 0].astype(np.int16),
                                 _grade[:, :, 1].astype(np.int16),
                                 _grade[:, :, 2].astype(np.int16))
                for _tier in ("unico", "raro", "magico", "gema_quest", "moeda"):
                    _m = mascara_tier(_bg, _gg, _rg, _tier).astype(np.uint8)
                    _n, _l, _st, _ce = cv2.connectedComponentsWithStats(_m, connectivity=8)
                    # CORRECAO 2 (07/12/2026 18:16): no inventario os itens
                    # sao ICONES (arte colorida), nao etiquetas de texto —
                    # cada icone tem dezenas de manchinhas laranja/marrom
                    # e a contagem virou "144 itens" de ruido. So vale o
                    # MAIOR componente de cada tier (no maximo 1 item por
                    # tier): e o mesmo criterio que o equipar ja usa para
                    # navegar ate o unico. Contagem completa da grade
                    # precisa de um print de referencia para calibrar.
                    _maior = None
                    for i in range(1, _n):
                        _x, _y, _w, _h, _area = _st[i]
                        if _area < 40 or _w > 208 or _h > 208:
                            continue
                        if _maior is None or _area > _maior[4]:
                            _maior = (_x, _y, _w, _h, _area)
                    if _maior is not None:
                        _x, _y, _w, _h, _area = _maior
                        _cols = max(1, round(_w / 52))
                        _rows = max(1, round(_h / 52))
                        _cxp = 780 + _x + _w // 2
                        _cyp = 130 + _y + _h // 2
                        if (_cols, _rows) == (1, 1):
                            _grupo = "pequeno_1x1"
                        elif (_cols, _rows) == (2, 2):
                            _grupo = "medio_2x2"
                        elif (_cols, _rows) in ((2, 3), (3, 2)):
                            _grupo = "grande_2x3"
                        elif (_cols, _rows) in ((1, 2), (2, 1)):
                            _grupo = "cinto_1x2"
                        elif _rows >= 4 or _cols >= 3:
                            _grupo = "arma_2x4"
                        else:
                            _grupo = "outro"
                        out["inventario_itens"].append(
                            {"tier": _tier, "cols": _cols, "rows": _rows,
                             "x": _cxp, "y": _cyp, "grupo": _grupo,
                             "col": max(0, (_cxp - 800) // 52),
                             "row": max(0, (_cyp - 150) // 52)})
                out["inventario_itens"].sort(
                    key=lambda it: PRIORIDADE_TIER[it["tier"]])
        except Exception:
            pass

        # --- equipamentos: requisito em vermelho no tooltip ---
        # No tooltip, requisito (nivel/FOR/DES) em vermelho = nao cumpre.
        tt = img[250:650, 700:1250]
        bt, gt, rt = tt[:, :, 0], tt[:, :, 1], tt[:, :, 2]
        out["requisito_vermelho"] = bool(
            float(np.mean((rt > 150) & (gt < 90) & (bt < 90))) > 0.008)

        # --- equipamentos: painel do personagem / arvore de passivas ---
        painel = gray[100:800, 60:500]
        tit_p = img[100:150, 150:450]
        bp, gp, rp = tit_p[:, :, 0], tit_p[:, :, 1], tit_p[:, :, 2]
        out["painel_personagem"] = bool(
            float(np.mean(painel)) < 60
            and float(np.mean((rp > 150) & (gp > 110) & (bp < 90))) > 0.02)
        out["arvore_passiva"] = False
        try:
            # RESPOSTA: o resize + threshold + contornos rodava TODO
            # tick, mas a arvore so existe com a tela escura
            # (media_geral < 60, exigido logo abaixo) — com a tela
            # clara o resultado ja seria False. So calcula no escuro.
            if media_geral < 60:
                mini = cv2.resize(gray, (720, 450), interpolation=cv2.INTER_AREA)
                _, thr = cv2.threshold(mini, 90, 255, cv2.THRESH_BINARY)
                cnts, _ = cv2.findContours(thr, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                n_nos = sum(1 for c in cnts if 15 <= cv2.contourArea(c) <= 150)
                # a arvore e uma tela bem escura; na vila os detalhes dourados
                # disparavam falso positivo em 11:37 — exige tela escura
                out["arvore_passiva"] = bool(n_nos > 80 and media_geral < 60)
        except Exception:
            pass
        # pontos passivos disponiveis: cruz DOURADA "+" com o numero
        # de pontos, acima da ponta direita da barra de habilidades.
        # BUG (Joao, 07/12/2026 23:47 — "vejo que tem meio uma cruz
        # piscando na tela com um numero 2"): o detector antigo olhava
        # img[830:890, 620:820] (faixa inferior central) e NUNCA via o
        # icone — a cruz esta em ~(987,767) em 1440x900 (medido no
        # print da morte 23:41: cruz dourada + "2" no canto inferior
        # direito, acima do orbe de mana). A IA nunca avisava dos
        # pontos — por isso os 2 pontos ficaram parados. Crop corrigido
        # para a regiao real do icone (740:800, 940:1030); o icone
        # PISCA (pulsa), entao o limiar e baixo (0.02) e o aviso sai
        # em qualquer frame em que ele esta aceso.
        barra_inf = img[740:800, 940:1030]
        bi, gi, ri = (barra_inf[:, :, 0], barra_inf[:, :, 1],
                      barra_inf[:, :, 2])
        out["pontos_passivos"] = bool(
            float(np.mean((ri > 150) & (gi > 110) & (bi < 90))) > 0.02)

        # --- NPC: opcao "Comprar ou Vender Itens" (botao X, lado direito) ---
        # Validado no print do Shambrin: texto claro 0,039 com o dialogo
        # aberto vs 0,001 fechado (ouro nao funciona — o texto e claro).
        out["opcao_loja"] = False
        if out["dialogo"]:
            area_loja = img[625:665, 740:1000]
            out["opcao_loja"] = bool(
                float(np.mean(area_loja.mean(axis=2) > 170)) > 0.02)

        # --- LOCOMOCAO: marcadores do minimapa (Joao, 07/12/2026 19:04) ---
        # Vermelho = objetivo/saida; azul = waypoint. A IA segue o
        # vermelho quando esta explorando (sem inimigo) — e o rumo
        # certo para a missao, em vez de andar no rumo fixo OSO.
        out["minimapa_marcador"] = None
        out["minimapa_waypoint"] = None
        try:
            _mm = direcao_marcador_minimapa(img[5:200, 1180:1440])
            if _mm is not None:
                if _mm["cor"] == "vermelho":
                    out["minimapa_marcador"] = _mm
                else:
                    out["minimapa_waypoint"] = _mm
        except Exception:
            pass

        # --- pins do painel de viagem (Mapa do Deserto / Pontos de
        # Controle): so com painel/dialogo aberto — a ViagemWaypoint
        # usa para calibrar a Caravana (oeste) e Keth (leste) sem
        # depender de print manual. Barato: 1 mascara + componentes.
        out["pins_painel"] = []
        try:
            if out.get("dialogo"):
                out["pins_painel"] = detectar_pins_painel(img)
        except Exception:
            out["pins_painel"] = []

        # --- paredes / travamento: mudanca so nas bordas ---
        # DESVIO ANTECIPADO (Joao, 07/12/2026): as bordas sao separadas
        # por lado (topo/esquerda/direita) para saber para onde desviar
        # ANTES de bater. E a regiao a frente do personagem (na direcao
        # do movimento) e medida: escura e uniforme = parede/madeira.
        agora_t = time.time()
        vals = np.array([float(gray[y, x]) for (x, y) in self.borda_pts])
        out["borda_diff"] = None
        out["borda_esq"] = None
        out["borda_dir"] = None
        if self.prev_bordas is not None and (agora_t - self.prev_bordas_t) > 0.9:
            dif = np.abs(vals - self.prev_bordas)
            out["borda_diff"] = float(np.mean(dif))
            out["borda_topo"] = float(np.mean(dif[0:56]))
            out["borda_esq"] = float(np.mean(dif[56:87]))
            out["borda_dir"] = float(np.mean(dif[87:108]))
            self.prev_bordas = vals
            self.prev_bordas_t = agora_t
        elif self.prev_bordas is None:
            self.prev_bordas = vals
            self.prev_bordas_t = agora_t
        # parede a frente: retangulo 120x120 a ~190 px do centro, na
        # direcao do movimento (analogico -> tela: sx=LX+LY, sy=LY-LX).
        out["parede_frente"] = False
        dm = getattr(self, "dir_mov", None)
        if dm:
            lx, ly = dm
            mag = math.hypot(lx, ly) or 1.0
            sdx, sdy = (lx + ly) / mag, (ly - lx) / mag
            m2 = math.hypot(sdx, sdy) or 1.0
            pcx = int(CX + (sdx / m2) * 190)
            pcy = int(CY + (sdy / m2) * 190)
            x0, x1 = max(0, pcx - 60), min(1440, pcx + 60)
            y0, y1 = max(0, pcy - 60), min(900, pcy + 60)
            patch = gray[y0:y1, x0:x1]
            if patch.size:
                out["parede_frente"] = bool(
                    float(np.mean(patch)) < 115
                    and float(np.std(patch)) < 14)
        # abertura nas 4 diagonais (para PARAR E REAVALIAR): o quanto cada
        # direcao esta livre — areia clara e texturizada = aberto; parede
        # escura e uniforme = fechado. Ordenado: o melhor primeiro.
        abert = []
        for (sx, sy) in ((0.7071, -0.7071), (0.7071, 0.7071),
                         (-0.7071, 0.7071), (-0.7071, -0.7071)):
            pcx = int(CX + sx * 190)
            pcy = int(CY + sy * 190)
            x0, x1 = max(0, pcx - 60), min(1440, pcx + 60)
            y0, y1 = max(0, pcy - 60), min(900, pcy + 60)
            p = gray[y0:y1, x0:x1]
            score = float(np.mean(p)) + float(np.std(p)) if p.size else 0.0
            lx = int((sx - sy) / 1.4142 * 19000)
            ly = int((sx + sy) / 1.4142 * 19000)
            abert.append((score, (lx, ly)))
        abert.sort(key=lambda t: -t[0])
        out["abertura"] = abert

        # --- menu/pausa: nao ha inimigo nem item para pegar ---
        # Com o MENU ABERTO a IA fica parada aguardando (Joao): nao marca
        # inimigo, nao ataca, nao persegue item. O overlay mostra
        # "Inimigo: nao". Sem isso, o movimento da vila (NPC/ave/jogador)
        # aparecia como "Inimigo: SIM" no overlay.
        if out.get("menu_aberto") or out.get("pausado"):
            out["inimigo"] = None
            out["inimigo_barra"] = False
            out["inimigo_mov"] = False
            out["item_unico"] = None
        if out.get("menu_aberto"):
            out["dialogo"] = False

        out["visao_ms"] = (time.perf_counter() - t0) * 1000.0
        return out


# ---------------------------------------------------------------- overlay
class Overlay:
    def __init__(self):
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.geometry("600x328+8+8")  # 600 px: a linha Sensores
        # (~70 caracteres) era cortada na borda direita com 470 px
        # (visto nos prints da rodada 17:12 — "HP BAIXO | MI...").
        # 328 px de altura: +1 linha para a B5 (Joao, 07/12/2026 17:32).
        self.root.configure(bg="#101010")
        self.vars = {}
        # 5 BARRAS DE ACAO (Joao, 07/12/2026 17:32 — B5 nova): B1 so
        # EXPLORAR, B4 ATACAR, B5 ROLAR E ATACAR (3+ inimigos). Cada
        # barra mostra a ultima acao ativa do seu grupo — a barra do
        # grupo da acao atual ganha "▶" e as outras mantem a ultima acao.
        self.barras = {"b1": "—", "b2": "—", "b3": "—", "b4": "—", "b5": "—"}
        linhas = [
            ("titulo", "IA VISUAL — PoE 2  •  Darkmaister", "#ffb347", 13),
            ("hp", "HP: --%", "#ff6b6b", 12),
            ("mana", "Mana: --%", "#6bb8ff", 12),
            # Linha "Inimigo: SIM/NAO" DESATIVADA (Joao, 07/12/2026 16:26):
            # a barra de inimigo saia do overlay porque ficava piscando e
            # marcando SIM sem inimigo visivel. A deteccao INTERNA continua
            # ativa e inalterada: so ataca com inimigo confirmado.
            # SENSORES (Joao, 07/12/2026 16:56): uma linha compacta com
            # todos os sensores (inimigo, rajada, parede, item, HP/mana,
            # chefe) — o inimigo volta a aparecer, agora dentro da linha
            # de sensores e com a validacao de barra corrigida.
            ("acao", "Ação: --", "#7dff8a", 12),
            ("sensores", "Sensores: --", "#e0e0e0", 10),
            # CORRECOES BINARIAS (08/12/2026): linha propria para os
            # 9 SIM/NAO (I=inimigo, P=perigo, C=critico, A=pode
            # atacar, F=deve fugir) — na linha de sensores o texto
            # era cortado pela largura fixa do overlay.
            ("binario", "BIN: --", "#e0e0e0", 10),
            ("barra1", "B1 Explorar: —", "#7dff8a", 11),
            ("barra2", "B2 Desviar/Canto/Reavaliar: —", "#ffd93d", 11),
            ("barra3", "B3 Item único/Frasco/Recuperar: —", "#6bb8ff", 11),
            ("barra4", "B4 Atacar: —", "#ff9d6b", 11),
            ("barra5", "B5 Rolar e Atacar: —", "#ff6bd8", 11),
            ("sabedoria", "Sabedoria: --", "#c9a7ff", 11),
            ("tempo", "Decisão: -- ms", "#cccccc", 11),
            ("status", "Modo: --", "#cccccc", 11),
        ]
        for key, txt, cor, tam in linhas:
            v = tk.StringVar(value=txt)
            self.vars[key] = v
            lbl = tk.Label(self.root, textvariable=v, fg=cor, bg="#101010",
                           font=("Consolas", tam, "bold"), anchor="w", justify="left")
            lbl.pack(fill="x", padx=8, pady=1)
        # nunca roubar foco nem cliques do jogo
        try:
            hwnd = self.root.winfo_id()
            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_TRANSPARENT = 0x00000020
            st = _user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            _user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                                   st | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT)
        except Exception:
            pass
        self.root.update_idletasks()
        self.root.update()

    def atualizar(self, d):
        try:
            self.vars["hp"].set(f"HP: {d['hp']*100:5.1f}%   {'!'*3 if d['hp'] < 0.30 else ''}")
            self.vars["mana"].set(f"Mana: {d['mana']*100:5.1f}%")
            # Linha "Inimigo" desativada do overlay (Joao, 07/12/2026):
            # d['inimigo'] continua sendo usado internamente para decidir
            # ataques/defesa, so nao e mais exibido na tela.
            self.vars["acao"].set(f"Ação: {d['acao']}")
            # --- EXPLORAR como opcao ativa (Joao, 07/12/2026 14:23): em
            # EXPLORAR a B1 mostra que ele so anda e nao ataca nada.
            if d.get("estado_acao") == "EXPLORAR":
                self.barras["b1"] = "EXPLORAR — só anda (sem ataques)"
                self.vars["sensores"].set(f"Sensores: {d.get('sensores', '--')}")
                self.vars["binario"].set(f"BIN: {d.get('binario', '--')}")
                self.vars["barra1"].set("▶ B1 Explorar: "
                                        "EXPLORAR — só anda (sem ataques)")
                self.vars["barra2"].set("   B2 Desviar/Canto/Reavaliar: "
                                        f"{self.barras['b2']}")
                self.vars["barra3"].set("   B3 Item único/Frasco/Recuperar: "
                                        f"{self.barras['b3']}")
                self.vars["barra4"].set("   B4 Atacar: "
                                        f"{self.barras['b4']}")
                self.vars["barra5"].set("   B5 Rolar e Atacar: "
                                        f"{self.barras['b5']}")
                self.vars["sabedoria"].set(f"Sabedoria: {d.get('sabedoria', '--')}")
                self.vars["tempo"].set(
                    f"Decisão: {d['ms']:.0f} ms  (média {d['ms_media']:.0f} ms | p95 {d['ms_p95']:.0f})")
                self.vars["status"].set(
                    f"Modo: {d['modo']}  •  {d['tempo']:.0f}s  •  {d['extra']}")
                self.root.update_idletasks()
                self.root.update()
                return
            # --- 5 barras de acao: classifica a acao atual por grupo ---
            # B1 so EXPLORAR, B4 ATACAR, B5 ROLAR E ATACAR (Joao,
            # 07/12/2026 17:32). A B5 e checada PRIMEIRO: "B5 ATACAR Y"
            # contem "ATACAR" e cairia na B4 se a ordem fosse outra.
            a = str(d['acao']).upper()
            grupo = None
            if "B5" in a:
                grupo = "b5"
            elif any(k in a for k in ("ITEM ÚNICO", "ITEM UNICO", "FRASCO", "RECUPERAR", "CURAR", "ESCUDO", "CRITICO", "EQUIPAR")):
                grupo = "b3"
            elif any(k in a for k in ("DESVIAR", "SAIR DO CANTO", "REAVALIAR", "RECUO", "FUGIR", "TRAVADO", "VOLTA 180", "DESVIO", "CHEFE", "RAJADA", "AFASTAR", "RESPIRAR")):
                grupo = "b2"
            elif any(k in a for k in ("APROXIMAR", "ATACAR", "COMBO", "PERSEGUIR", "IR ATE", "REVIDAR")):
                grupo = "b4"
            elif any(k in a for k in ("EXPLORAR", "ANDAR")):
                grupo = "b1"
            if grupo:
                self.barras[grupo] = d['acao']
            rotulos = {"b1": "B1 Explorar", "b2": "B2 Desviar/Canto/Reavaliar",
                       "b3": "B3 Item único/Frasco/Recuperar", "b4": "B4 Atacar",
                       "b5": "B5 Rolar e Atacar"}
            for k in ("b1", "b2", "b3", "b4", "b5"):
                marca = "▶ " if grupo == k else "   "
                self.vars["barra" + k[1]].set(f"{marca}{rotulos[k]}: {self.barras[k]}")
            self.vars["sensores"].set(f"Sensores: {d.get('sensores', '--')}")
            self.vars["binario"].set(f"BIN: {d.get('binario', '--')}")
            self.vars["sabedoria"].set(f"Sabedoria: {d.get('sabedoria', '--')}")
            self.vars["tempo"].set(
                f"Decisão: {d['ms']:.0f} ms  (média {d['ms_media']:.0f} ms | p95 {d['ms_p95']:.0f})")
            self.vars["status"].set(
                f"Modo: {d['modo']}  •  {d['tempo']:.0f}s  •  {d['extra']}")
            self.root.update_idletasks()
            self.root.update()
        except Exception:
            pass

    def fechar(self):
        try:
            self.root.destroy()
        except Exception:
            pass


# ---------------------------------------------------------------- movimentacao
class Movimentacao:
    """Modulo DEDICADO de movimentacao (so ele decide para onde andar).

    Responsabilidades: explorar no rumo, aproximar do inimigo (com salto
    quando longe), desviar de parede (90 graus), recuar de rajadas e
    reposicionar apos o desvio (ritmo de combate). Comandos rapidos e
    precisos: pulsos curtos de 200 ms no analogico, um relatorio ViGEm
    por decisao, sem sleeps longos no caminho.

    APRENDIZADO: cada manobra registra o resultado e ajusta a proxima:
      - setor que travou 2x seguidas e evitado por 30 s na exploracao;
      - desvio que bateu noutra parede em < 2 s inverte o lado na proxima;
      - salto que nao aproximou do inimigo nao se repete por 5 s;
      - recuo bloqueado (borda parada) usa a perpendicular oposta depois.
    Estado persistido em ia-visual-movimento.json (sobrevive a reinicios).
    """

    SETORES = 8  # 8 direcoes de bussola para o historico de travadas

    def __init__(self, rumo_base):
        self.rumo_base = rumo_base
        self.rand = random.Random()
        self.dir_atual = rumo_base
        self.jitter = (0, 0)
        self.ult_jitter = 0.0
        # --- aprendizado (persistido) ---
        self.travadas_setor = [0] * self.SETORES
        self.travada_setor_ate = [0.0] * self.SETORES
        # MEMORIA DE MAPA (Joao, 07/12/2026 16:57): total de travadas
        # por setor (nunca zera) + quantas vezes cada setor ja foi
        # punido — a punicao escala com a reincidencia (ver
        # registrar_travada). Persiste entre rodadas no JSON.
        self.travadas_total_setor = [0] * self.SETORES
        self.punicoes_setor = {}
        self.ult_desvio_falhou = 0.0
        self.lado_desvio = 1
        # ABRACAR A PAREDE (YouTube, 07/12/2026 — Keyson, "Campaign
        # Layouts: Quick & Dirty Tips | PoE 2 1.0" + Mobalytics
        # Campaign Layout Act 2): a regra nº 1 dos speedrunners para
        # atravessar zonas procedurais e colar numa parede e SEGUIR
        # sempre o mesmo lado dela — nao voltar 180° a cada beco sem
        # saida (isso faz ping-pong entre duas paredes). lado_parede
        # = +1 (parede a direita) ou -1 (parede a esquerda); persiste
        # entre rodadas e so troca quando a 3a travada seguida mostra
        # que esse lado tambem nao sai (ver desviar()).
        self.lado_parede = 1
        self.ult_salto = 0.0
        self.ult_salto_dist = 1e9
        self.salto_pendente = False
        self.salto_bloqueado_ate = 0.0
        self.recuo_bloqueado = False
        # Salto de fuga de canto (Joao, 07/12/2026 16:31): na 2a/3a
        # travada seguida o desvio escalado sai com salto LB.
        self.salto_fuga_pendente = False
        # --- fuga de canto (regra do Joao, 07/12/2026) ---
        self.travadas_seguidas = 0
        self.ult_travada = 0.0
        self.rumo_fuga = None
        self.rumo_fuga_ate = 0.0
        self.rumo_minimapa = None
        self.rumo_minimapa_ate = 0.0
        self.n_desvios = 0
        self.n_saltos = 0
        self.n_recuos = 0
        # MAPA (Joao, 07/12/2026 16:57): direcao mais aberta lida na
        # tela (abertura, 4 diagonais) — o explorar usa quando todos
        # os jitters caem em setor punido. Atualizado a cada tick.
        self.rumo_abertura = None
        # FRENTE 3 (08/12/2026 — 53 travadas em 532 s na rodada 05:54):
        # o fallback "todos os jitters em setor punido" usava SEMPRE o
        # rumo_abertura — e o reavaliar tambem — entao o personagem
        # andava no mesmo eixo (0,19000) <-> (0,-19000) e travava de
        # novo no mesmo bolso. Agora alterna: se o ultimo fallback
        # usou a abertura ha <30 s e travou de novo, abraca a parede
        # (lado_parede persistido) em vez de repetir a abertura.
        self.ult_fallback_abertura = 0.0
        self.ult_fallback_parede = 0.0
        self.carregar()

    # -- persistencia --
    def carregar(self):
        try:
            if MOVIMENTO_ARQ.exists():
                d = json.loads(MOVIMENTO_ARQ.read_text(encoding="utf-8"))
                self.travadas_setor = d.get("travadas_setor", self.travadas_setor)
                self.travadas_total_setor = d.get("travadas_total_setor",
                                                  self.travadas_total_setor)
                self.punicoes_setor = {int(k): int(v) for k, v in
                                       d.get("punicoes_setor", {}).items()}
                self.lado_desvio = d.get("lado_desvio", 1)
                self.lado_parede = d.get("lado_parede", 1)
                self.n_desvios = d.get("n_desvios", 0)
                self.n_saltos = d.get("n_saltos", 0)
                self.n_recuos = d.get("n_recuos", 0)
        except Exception:
            pass

    def salvar(self):
        try:
            MOVIMENTO_ARQ.parent.mkdir(parents=True, exist_ok=True)
            MOVIMENTO_ARQ.write_text(json.dumps({
                "travadas_setor": self.travadas_setor,
                "travadas_total_setor": self.travadas_total_setor,
                "punicoes_setor": self.punicoes_setor,
                "lado_desvio": self.lado_desvio,
                "lado_parede": self.lado_parede,
                "n_desvios": self.n_desvios,
                "n_saltos": self.n_saltos,
                "n_recuos": self.n_recuos,
            }, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

    # LOCOMOCAO PELO MINIMAPA (Joao, 07/12/2026 19:04): seguir o
    # marcador vermelho (objetivo/saida) por ate 10 s — o explorar
    # usa esse rumo em vez do rumo base fixo. A fuga de canto
    # continua tendo prioridade (sobrevivencia > missao).
    def seguir_minimapa(self, rumo, agora_t, dur=10.0):
        self.rumo_minimapa = rumo
        self.rumo_minimapa_ate = agora_t + dur

    def _setor(self, dx, dy):
        ang = math.atan2(dy, dx)  # -pi..pi
        return int(((ang + math.pi) / (2 * math.pi) * self.SETORES)) % self.SETORES

    # -- explorar: andar no rumo com variacao humana, evitando setores
    #    que travaram recentemente (aprendizado) --
    def explorar(self, agora_t):
        if agora_t - self.ult_jitter > 2.5:
            self.ult_jitter = agora_t
            # fuga de canto ativa: usa o rumo girado por 20 s
            if self.rumo_fuga and agora_t < self.rumo_fuga_ate:
                gx, gy = self.rumo_fuga
            elif self.rumo_minimapa and agora_t < self.rumo_minimapa_ate:
                gx, gy = self.rumo_minimapa
            else:
                gx, gy = self.rumo_base
            for _ in range(8):  # tenta 8 jitters ate achar setor nao punido
                jx = gx + self.rand.randint(-1200, 1200)
                jy = gy + self.rand.randint(-1200, 1200)
                if self.rand.random() < 0.10:
                    jx = gx + self.rand.randint(-4000, 4000)
                    jy = gy + self.rand.randint(-4000, 4000)
                jx = max(-20000, min(20000, jx))
                jy = max(-20000, min(20000, jy))
                setor = self._setor(jx, jy)
                if agora_t < self.travada_setor_ate[setor]:
                    continue  # setor punido por travada recente — tenta outro
                break
            else:
                # todos os jitters cairam em setor punido: prefere a
                # direcao mais aberta lida na tela (abertura, 4
                # diagonais — caminho livre rumo a Keth); sem ela,
                # ABRACA A PAREDE (YouTube 07/12/2026 — Keyson):
                # gira 90° sempre para o MESMO lado (lado_parede) e
                # segue colado na parede, em vez de voltar 180° — a
                # volta fazia ping-pong entre duas paredes no Vale
                # dos Titas (10 travadas na rodada 16:22).
                # ALTERNANCIA (08/12/2026): se a abertura ja foi o
                # fallback ha <30 s e travou de novo, a abertura
                # NAO tirou do bolso — abraca a parede desta vez.
                if (self.rumo_abertura is not None
                        and (agora_t - self.ult_fallback_abertura) > 30.0):
                    jx, jy = self.rumo_abertura
                    self.ult_fallback_abertura = agora_t
                elif self.lado_parede > 0:
                    jx, jy = gy, -gx
                    self.ult_fallback_parede = agora_t
                else:
                    jx, jy = -gy, gx
                    self.ult_fallback_parede = agora_t
            self.jitter = (jx, jy)
            mag = 18000 + self.rand.randint(0, 2000)
            self.dir_atual = (int(jx * mag / 20000), int(jy * mag / 20000))
        return self.dir_atual

    # -- aproximar do inimigo: anda na direcao dele; salta se longe --
    #    Retorna (lx, ly, rx, ry, usar_salto). O salto nao se repete se o
    #    anterior nao aproximou (aprendizado).
    def aproximar(self, ini, agora_t):
        dx, dy = ini["x"] - CX, ini["y"] - CY
        dd = max(1.0, ini["dist"])
        rx, ry = int(dx / dd * 20000), int(dy / dd * 20000)
        lx, ly = int(dx / dd * 18000), int(dy / dd * 18000)
        self.dir_atual = (lx, ly)
        if ini["dist"] > 350 and (agora_t - self.ult_salto) > 3.0 \
                and agora_t > self.salto_bloqueado_ate:
            self.ult_salto = agora_t
            self.ult_salto_dist = ini["dist"]
            self.n_saltos += 1
            return (lx, ly, rx, ry, True)
        return (lx, ly, rx, ry, False)

    def registrar_salto(self, dist_agora):
        # se o salto nao aproximou (dist nao caiu), bloqueia salto por 5 s
        if dist_agora >= self.ult_salto_dist - 20:
            self.salto_bloqueado_ate = time.time() + 5.0

    def flanquear(self, lx, ly, graus):
        """Gira um vetor de movimento (analogico) em `graus` para a
        direita — aproximacao em angulo (flanco), nao de frente para
        o golpe frontal do chefe. A mira (rx, ry) nao muda: so o
        movimento gira; o personagem chega no flanco do chefe."""
        ang = math.radians(graus)
        c, s = math.cos(ang), math.sin(ang)
        return (int(lx * c - ly * s), int(lx * s + ly * c))

    # -- desviar de parede: REGRA DO JOAO (fuga de canto, 07/12/2026) --
    # Travou >2 s -> desvia 90°; travou de novo logo depois -> volta pelo
    # caminho que veio (180°); travou de novo -> tenta outra direcao (rumo
    # girado 135° por 60 s). Nunca empurrar a mesma parede. Antes so
    # desviava 90° e voltava para o mesmo rumo — o personagem ficava
    # batendo no vagao da Caravana em loop por minutos.
    def desviar(self, agora_t, dir_atual=None):
        # FUGA DE CANTO CORRIGIDA (Joao, 07/12/2026 16:31 — 10 travadas
        # na rodada 16:22 com desvio de 90° repetido): o contador de
        # travadas seguidas zerava apos 10 s sem travar, mas as travadas
        # vinham a cada 11-46 s — sempre caia no 1o desvio (90°) e nunca
        # escalava para 180°/135°. E o desvio de 90° NAO fixava o rumo
        # desviado: ao fim dos 4 s o explorar voltava ao rumo base OSO,
        # direto na mesma parede. Agora: janela (config
        # movimento.janela_travadas_s) para contar travadas seguidas;
        # TODO desvio fixa o rumo desviado (rumo_fuga)
        # por 10-20 s; 2a/3a travada sai com salto LB (Salto Impactante).
        if agora_t - self.ult_travada > CONFIG["movimento"]["janela_travadas_s"]:
            self.travadas_seguidas = 0
        self.ult_travada = agora_t
        self.travadas_seguidas += 1
        gx, gy = self.rumo_base
        if self.travadas_seguidas == 1:
            lado = self.lado_desvio
            if (agora_t - self.ult_desvio_falhou) < 2.0:
                lado = -lado
            direcao = (gy, -gx) if lado > 0 else (-gy, gx)
            self.lado_desvio = -lado
            dur = 4.0
            rotulo = "desvio 90°"
            self.rumo_fuga = direcao
            self.rumo_fuga_ate = agora_t + 12.0
        elif self.travadas_seguidas == 2:
            dx, dy = dir_atual or (gx, gy)
            direcao = (-dx, -dy)
            dur = 3.0
            rotulo = "volta 180° (caminho de volta) + salto LB"
            self.rumo_fuga = direcao
            self.rumo_fuga_ate = agora_t + 10.0
            self.salto_fuga_pendente = True
        else:
            ang = math.atan2(gy, gx) + math.radians(135)
            mag = math.hypot(gx, gy) or 20000
            self.rumo_fuga = (int(math.cos(ang) * mag),
                              int(math.sin(ang) * mag))
            # 60 s (era 20 s — 07/12/2026 16:47: com 20 s o rumo de
            # fuga expirava e o rumo base OSO o devolvia ao mesmo
            # bolso de pedras; 7 travadas na rodada 16:42). Valor da
            # config: movimento.fuga_3a_s.
            self.rumo_fuga_ate = agora_t + CONFIG["movimento"]["fuga_3a_s"]
            direcao = self.rumo_fuga
            dur = 4.0
            rotulo = "nova direcao (rumo girado 135° por 60 s) + salto LB"
            self.salto_fuga_pendente = True
            # ABRACAR A PAREDE (YouTube 07/12/2026): 3 travadas
            # seguidas = esse lado da parede tambem nao sai — troca
            # o lado (direita <-> esquerda) para a proxima vez que
            # o explorar precisar abracar a parede.
            self.lado_parede = -self.lado_parede
            self.travadas_seguidas = 0
        self.n_desvios += 1
        self.dir_atual = direcao
        # Persiste o lado da parede (e os contadores) — sem isso a
        # troca de lado da 3a travada se perdia no fim da rodada.
        self.salvar()
        return direcao, agora_t + dur, rotulo

    def registrar_desvio_falhou(self, agora_t):
        self.ult_desvio_falhou = agora_t

    def registrar_travada(self, direcao, agora_t):
        setor = self._setor(*direcao)
        self.travadas_setor[setor] += 1
        # MEMORIA DE MAPA (Joao, 07/12/2026 16:57): setores onde travou
        # sao memorizados ENTRE rodadas (travadas_total_setor nunca
        # zera, fica no arquivo de movimento). Cada nova punicao no
        # mesmo setor dura mais: base (config setor_punido_s) x
        # (1 + punicoes anteriores no setor), ate 300 s — o bolso de
        # pedras do Vale dos Titas nao e esquecido na proxima rodada.
        if self.travadas_setor[setor] >= 2:
            self.punicoes_setor[setor] = self.punicoes_setor.get(setor, 0) + 1
            dur = min(300.0, CONFIG["movimento"]["setor_punido_s"]
                      * self.punicoes_setor[setor])
            self.travada_setor_ate[setor] = agora_t + dur
            self.travadas_setor[setor] = 0
            self.travadas_total_setor[setor] += 1
            log(f"MAPA: setor {setor} punido por {dur:.0f} s "
                f"(punicao #{self.punicoes_setor[setor]} no setor, "
                f"total {self.travadas_total_setor[setor]} travadas)")
        self.salvar()

    # -- recuar de rajada: para tras + escudo; se o recuo foi bloqueado
    #    (parede), a proxima vez usa a perpendicular oposta --
    def recuar(self, agora_t):
        self.n_recuos += 1
        dx, dy = -self.dir_atual[0], -self.dir_atual[1]
        if self.recuo_bloqueado:
            # perpendicular oposta ao rumo (foge da parede que bloqueou)
            gx, gy = self.rumo_base
            dx, dy = -gy, gx
            self.recuo_bloqueado = False
        self.dir_atual = (dx, dy)
        return (dx, dy)

    def registrar_recuo_bloqueado(self):
        self.recuo_bloqueado = True

    # -- reposicionar apos desvio (ritmo de combate): 1,5 s para o lado --
    def reposicionar(self):
        gx, gy = self.dir_atual
        return (gy, -gx)  # 90 graus para a direita do rumo atual

    def variar_direcao(self, lx, ly, graus_max, rng=None):
        """Variacao natural (guia IA jogos complexos, 08/12/2026):
        gira a direcao por um angulo aleatorio em [-graus_max,
        +graus_max] — o movimento nunca e perfeitamente reto (um
        humano erra o angulo a cada passo). Sem rng ou graus_max 0,
        devolve a direcao intacta. A magnitude e preservada."""
        if not graus_max:
            return (lx, ly)
        r = rng if rng is not None else random
        ang = math.radians(r.uniform(-graus_max, graus_max))
        ca, sa = math.cos(ang), math.sin(ang)
        return (int(lx * ca - ly * sa), int(lx * sa + ly * ca))


# ---------------------------------------------------------------- NPCs
class DialogoNPC:
    """Maquina de estados para conversar com NPCs (Zarka / Shambrin).

    Fluxo: PROCURAR (achar o NPC) -> APROXIMAR -> FALAR (A) ->
    AGUARDAR (dialogo abrir) -> LER_OPCOES -> NAVEGAR (D-pad + A) ->
    NA_LOJA / NA_OPCAO -> FECHAR (B) -> FIM.

    Seguranca: so funciona sem inimigo de verdade por perto (sem barra
    vermelha) e sem tomar dano — qualquer dano aborta e devolve o controle
    ao combate/sobrevivencia. Nunca compra sozinha: abrir a loja e
    identificar o item exige ler o nome/preco (OCR), entao a maquina abre
    a loja, registra que abriu e FECHA — a compra de um item especifico
    e feita pelo agente do anel (que ja compra com ouro do jogo) ou pelo
    Joao, com o print da loja. Aceitar/entregar missao: escolhe a primeira
    opcao do dialogo (geralmente a missao) e registra o que aconteceu.
    """

    def __init__(self, nome, acao="conversar"):
        self.nome = nome
        self.acao = acao  # conversar | loja | missao
        self.ativo = True
        self.estado = "PROCURAR"
        self.estado_desde = 0.0
        self.regra = f"NPC {nome}: procurando"
        self.opcoes = 0
        self.opcao_alvo = 0
        self.usar_x = False
        self.passos_navegacao = 0
        self.tentativas_falar = 0
        self.esperando_dialogo = False
        self.relatorio = []

    def _trocar(self, novo, agora_t, regra):
        self.estado = novo
        self.estado_desde = agora_t
        self.regra = regra
        self.relatorio.append(f"{novo}: {regra}")

    def abortar(self, motivo):
        log(f"NPC {self.nome}: abortado — {motivo}")
        self.relatorio.append(f"ABORTADO: {motivo}")
        self.ativo = False
        self.esperando_dialogo = False

    def concluir(self, motivo):
        log(f"NPC {self.nome}: concluido — {motivo}")
        self.relatorio.append(f"CONCLUIDO: {motivo}")
        self.ativo = False
        self.esperando_dialogo = False

    def passo(self, v, agora_t, mov, tomando_dano):
        """Um passo da maquina. Devolve (rotulo, estado, dur_ms) ou None
        (deixa o resto do decidir() andar — ex.: explorar ate o NPC)."""
        if not self.ativo:
            return None
        if tomando_dano:
            self.abortar("tomando dano — sobrevivencia primeiro")
            return None
        # timeout global por estado (nao travar a rodada)
        if self.estado_desde and (agora_t - self.estado_desde) > 25.0:
            self.abortar(f"timeout no estado {self.estado}")
            return None
        ini = v.get("inimigo")
        dist = ini["dist"] if ini else None

        if self.estado == "PROCURAR":
            if v.get("prompt_falar"):
                self._trocar("FALAR", agora_t, "prompt 'Falar' visivel — apertando A")
                return self.passo(v, agora_t, mov, tomando_dano)
            if ini is not None and ini.get("fonte") == "movimento" \
                    and dist is not None and dist <= 100:
                self._trocar("APROXIMAR", agora_t, "NPC por perto — aproximando")
                return self.passo(v, agora_t, mov, tomando_dano)
            self.regra = f"NPC {self.nome}: procurando (andar ate a vila)"
            return None  # deixa o explorar andar no rumo

        if self.estado == "APROXIMAR":
            if v.get("prompt_falar"):
                self._trocar("FALAR", agora_t, "chegou no NPC — apertando A")
                return self.passo(v, agora_t, mov, tomando_dano)
            if ini is None or dist is None or dist > 150:
                self._trocar("PROCURAR", agora_t, "perdeu o NPC de vista")
                return None
            lx, ly, rx, ry, _ = mov.aproximar(ini, agora_t)
            self.regra = f"NPC {self.nome}: aproximando ({dist:.0f}px)"
            return ("NPC APROXIMAR", (lx, ly, rx, ry, 0, 0, 0), 100)

        if self.estado == "FALAR":
            self.tentativas_falar += 1
            self.esperando_dialogo = True
            if self.tentativas_falar > 3:
                self.abortar("NPC nao abriu o dialogo apos 3 tentativas")
                return None
            self._trocar("AGUARDAR", agora_t,
                         f"falando com {self.nome} (tentativa {self.tentativas_falar})")
            return ("NPC FALAR A", (0, 0, 0, 0, A, 0, 0), 300)

        if self.estado == "AGUARDAR":
            if v.get("dialogo"):
                self._trocar("LER_OPCOES", agora_t, "dialogo aberto — lendo opcoes")
                return self.passo(v, agora_t, mov, tomando_dano)
            if (agora_t - self.estado_desde) > 3.0:
                self._trocar("FALAR", agora_t, "dialogo nao abriu — tentando de novo")
                return self.passo(v, agora_t, mov, tomando_dano)
            self.regra = f"NPC {self.nome}: aguardando dialogo abrir"
            return ("NPC AGUARDAR dialogo", (0, 0, 0, 0, 0, 0, 0), 200)

        if self.estado == "LER_OPCOES":
            self.opcoes = int(v.get("opcoes_npc", 0) or 0)
            self.esperando_dialogo = False
            # Loja: no dialogo do vendedor a opcao "Comprar ou Vender Itens"
            # tem o botao X (visto no print com o Shambrin) — apertar X
            # abre a loja direto, sem navegar na lista de conversa.
            self.usar_x = bool(self.acao == "loja" and v.get("opcao_loja"))
            self.opcao_alvo = 0
            self.passos_navegacao = 0
            self._trocar("NAVEGAR", agora_t,
                         f"dialogo com {self.opcoes} opcao(oes) — "
                         f"{'abrindo loja com X' if self.usar_x else 'indo para a opcao 1'}")
            return self.passo(v, agora_t, mov, tomando_dano)

        if self.estado == "NAVEGAR":
            if self.usar_x:
                self._trocar("NA_OPCAO", agora_t, "abrindo a loja com X")
                return ("NPC abrir loja X", (0, 0, 0, 0, X, 0, 0), 300)
            if self.passos_navegacao < self.opcao_alvo:
                self.passos_navegacao += 1
                self.regra = f"NPC {self.nome}: descendo para opcao {self.opcao_alvo + 1}"
                return ("NPC D-pad baixo", (0, 0, 0, 0, DPAD_BAIXO, 0, 0), 250)
            self._trocar("NA_OPCAO", agora_t, "confirmando opcao com A")
            return ("NPC confirmar A", (0, 0, 0, 0, A, 0, 0), 300)

        if self.estado == "NA_OPCAO":
            if v.get("loja_aberta"):
                if self.acao == "loja":
                    self._trocar("FECHAR", agora_t,
                                 "loja aberta — registrada (compra exige confirmar o item no print)")
                else:
                    self._trocar("FECHAR", agora_t, "loja aberta sem querer — fechando")
                return self.passo(v, agora_t, mov, tomando_dano)
            if v.get("dialogo"):
                # ainda no dialogo (missao aceita / conversa): fecha
                self._trocar("FECHAR", agora_t, "opcao feita — fechando dialogo")
                return self.passo(v, agora_t, mov, tomando_dano)
            self.concluir("dialogo encerrado apos a opcao")
            return None

        if self.estado == "FECHAR":
            if v.get("dialogo") or v.get("loja_aberta"):
                self.regra = f"NPC {self.nome}: fechando com B"
                return ("NPC FECHAR B", (0, 0, 0, 0, B, 0, 0), 350)
            self.concluir("dialogo fechado")
            return None

        return None


# ------------------------------------------------------------ mouse virtual
class Interagiveis:
    """BAUS E OBJETOS (Joao, 07/12/2026 18:57): bau, barril, vaso,
    santuario, alavanca, portal e waypoint — todos usam o prompt
    verde do botao A. So interage quando SEGURO: sem inimigo
    confirmado/hostil, sem chefe, HP >= config (50%) e sem estar
    tomando dano (2 s sem queda de HP). Depois de abrir, o que cair
    de bom e coletado pelo Equipamento.passo nos ticks seguintes
    (item no chao por cor/tier) — abrir nao coleta sozinho.
    Confirmacao igual a do pickup: o prompt tem que SUMIR por 2 s
    apos o A (bau aberto); se persistir apos 3 tentativas na mesma
    celula, o ponto e bloqueado ate o fim da rodada (ex.: prompt
    de NPC na vila, ou objeto inalcançavel). Sem OCR nao da para
    saber SE era bau, santuario ou waypoint — o log registra
    'objeto interagivel' + a posicao, e o Joao corrige se errar.
    PROGRESSAO (Joao, 08/12/2026 — 'tem coisas no mapa que voce tem
    que interagir'): alavancas, selos, altares, portais e waypoints
    usam o MESMO prompt verde A — a IA interage com QUALQUER prompt
    quando seguro, sem distinguir loot de progressao (sem OCR nao
    da para ler o texto do prompt). O que muda para progressao: se
    o A abrir um PAINEL/DIALOGO (waypoint/NPC), conta como ABERTO
    (nao como falha) — o prompt do mundo some so quando o painel
    fecha. Licao do waypoint (verificado ao vivo 08/12/2026): o A
    acerta o prompt MAIS PROXIMO — com Cantaro/Talisma por perto, o
    prompt do waypoint so aparece colado na pedra, pelo lado oeste
    (~100 px); a IA anda ate o prompt antes de apertar A."""

    def __init__(self, cfg=None):
        cfg = cfg or {}
        self.hp_min = float(cfg.get("hp_min", 0.50))
        self.max_tentativas = int(cfg.get("max_tentativas", 3))
        self.tempo_aproximar_s = float(cfg.get("tempo_aproximar_s", 8.0))
        self.max_ciclos_falhos = int(cfg.get("max_ciclos_falhos", 2))
        self.abertos = 0
        self.tentativas = 0
        self.alvo = None  # celula (x//120, y//120) do objeto atual
        self.ult_visto = None  # (x, y, tempo) — exige 2a confirmacao
        self.aguardando = None  # (x, y, tempo do A)
        self.pontos_bloqueados = set()
        self.ult_a = 0.0
        # APROXIMACAO COM PRAZO (Joao, 07/12/2026 22:45): sessao de
        # aproximacao ao prompt. aprox_desde so zera quando o prompt
        # some, quando chega perto (dist <= 300) ou quando o A e
        # tentado — a celula pode mudar com a camera sem zerar o
        # prazo (o frasco atras da pedra mudava de celula e o
        # relogio nunca estourava). falhas_aprox conta os ciclos
        # falhos por celula; aprox_ignorado ignora a celula por 30 s
        # apos o 1o ciclo falho (mesmo padrao do Lich).
        self.aprox_desde = None
        self.aprox_cel = None
        self.falhas_aprox = {}
        self.aprox_ignorado = {}

    def passo(self, v, agora_t, mov, ini, hp, tomando_dano):
        """Um passo de interacao. Devolve (rotulo, estado, dur) ou None.
        Seguro = hp >= hp_min, sem dano agora, sem hostil/chefe
        (o decidir() ja garante os dois ultimos antes de chamar)."""
        prompt = v.get("prompt_interagir")
        # --- confirmacao: prompt sumiu por 2 s apos o A? ---
        if self.aguardando is not None:
            ax, ay, at = self.aguardando
            if prompt is None and (agora_t - at) > 2.0:
                self.aguardando = None
                self.abertos += 1
                _cel_aberto = (int(ax) // 120, int(ay) // 120)
                self.falhas_aprox.pop(_cel_aberto, None)
                self.aprox_ignorado.pop(_cel_aberto, None)
                self.aprox_desde = None
                log(f"OBJETO ABERTO: prompt sumiu apos o A "
                    f"(total na rodada: {self.abertos}) — coletando o que caiu")
            elif prompt is not None and (agora_t - at) > 2.0:
                if v.get("dialogo"):
                    # PROGRESSAO (Joao, 08/12/2026): o A abriu um
                    # PAINEL (waypoint/NPC) — o prompt do mundo
                    # continua la atras do painel; conta como ABERTO,
                    # nao como falha (a maquina de waypoint/NPC assume).
                    self.aguardando = None
                    self.abertos += 1
                    self.aprox_desde = None
                    log("OBJETO ABERTO: painel/dialogo apos o A "
                        "(waypoint/NPC) — nao conta como falha")
                else:
                    # prompt continua la: o A nao abriu (ainda longe, ou
                    # nao era objeto) — libera para tentar de novo.
                    self.aguardando = None
        if prompt is None:
            self.aprox_desde = None
            return None
        if hp < self.hp_min or tomando_dano:
            return None
        cel = (int(prompt["x"]) // 120, int(prompt["y"]) // 120)
        if cel in self.pontos_bloqueados:
            return None
        # celula ignorada apos 1o ciclo falho de aproximacao: nao
        # volta antes dos 30 s (senao o loop recomeça na hora).
        if cel in self.aprox_ignorado:
            if agora_t < self.aprox_ignorado[cel]:
                return None
            del self.aprox_ignorado[cel]
        # exige 2a confirmacao no mesmo lugar (< 60 px, < 2 s):
        # 1 frame com circulo verde isolado nao abre nada.
        if self.ult_visto is not None:
            ux, uy, ut = self.ult_visto
            if not (abs(prompt["x"] - ux) < 60
                    and abs(prompt["y"] - uy) < 60
                    and (agora_t - ut) < 2.0):
                self.ult_visto = (prompt["x"], prompt["y"], agora_t)
                return None
        else:
            self.ult_visto = (prompt["x"], prompt["y"], agora_t)
            return None
        # prompt longe do centro (> 300 px): andar ate ele primeiro
        # (o prompt so aparece perto, mas a camera pode ter andado).
        if prompt.get("dist", 0) > 300:
            # PRAZO DE APROXIMACAO (Joao, 07/12/2026 22:45): sem
            # prazo a IA andava para sempre atras de um objeto
            # inalcançavel (frasco atras da pedra do checkpoint:
            # 134 s, 0 ataques). A sessao comeca no 1o tick de
            # aproximacao e so zera ao chegar perto / prompt sumir;
            # a celula pode mudar com a camera sem zerar o relogio.
            if self.aprox_desde is None:
                self.aprox_desde = agora_t
                self.aprox_cel = cel
            elif cel != self.aprox_cel:
                self.aprox_cel = cel
            if (agora_t - self.aprox_desde) > self.tempo_aproximar_s:
                self.aprox_desde = None
                falhas = self.falhas_aprox.get(cel, 0) + 1
                self.falhas_aprox[cel] = falhas
                if falhas >= self.max_ciclos_falhos:
                    self.pontos_bloqueados.add(cel)
                    log(f"OBJETO: ponto bloqueado na rodada "
                        f"(sem chegar perto em {self.tempo_aproximar_s:.0f}s, "
                        f"{falhas} ciclos falhos na celula {cel})")
                else:
                    self.aprox_ignorado[cel] = agora_t + 30.0
                    log(f"OBJETO: sem chegar perto em "
                        f"{self.tempo_aproximar_s:.0f}s — ignorando a "
                        f"celula {cel} por 30 s (ciclo falho "
                        f"{falhas}/{self.max_ciclos_falhos})")
                return None
            lx, ly, rx, ry, _ = mov.aproximar(
                {"x": prompt["x"], "y": prompt["y"],
                 "dist": prompt["dist"]}, agora_t)
            return ("INTERAGIR — indo ate o objeto",
                    (lx, ly, rx, ry, 0, 0, 0), 100)
        # chegou perto: a sessao de aproximacao acabou (o A assume).
        self.aprox_desde = None
        if (agora_t - self.ult_a) <= 3.0:
            return ("INTERAGIR — aguardando", (0, 0, 0, 0, 0, 0, 0), 100)
        self.ult_a = agora_t
        if self.alvo == cel:
            self.tentativas += 1
        else:
            self.alvo = cel
            self.tentativas = 1
        if self.tentativas >= self.max_tentativas:
            self.pontos_bloqueados.add(cel)
            self.tentativas = 0
            self.aguardando = None
            log(f"OBJETO: ponto bloqueado na rodada "
                f"({self.max_tentativas} tentativas sem abrir na celula {cel})")
            return None
        log(f"OBJETO interagivel ({prompt['x']:.0f},{prompt['y']:.0f}) — "
            f"abrindo com A (tentativa {self.tentativas}/{self.max_tentativas})")
        self.aguardando = (prompt["x"], prompt["y"], agora_t)
        return ("INTERAGIR bau/objeto (A)",
                (0, 0, 0, 0, A, 0, 0), 300)


class ViagemWaypoint:
    """VIAGEM POR WAYPOINT (Joao, 07/12/2026 19:04; foco 23:44):
    algumas missoes so chegam viajando pelo waypoint (Mapa do
    Deserto). O que a maquina faz:
      - ATIVAR: andar perto do waypoint + A (classe Interagiveis)
        ja ativa — o painel de viagem abre em seguida;
      - REGISTRAR: quando um dialogo/painel abre ate 5 s depois de
        um A de interacao, registra o waypoint como ATIVADO
        (persistido em ia-visual-waypoints.json) e segura o painel
        10 s (modo historia) para o print de calibracao;
      - NAVEGAR (desde 23:47; verificado ao vivo 08/12/2026): no
        painel, D-pad CIMA move a selecao entre os pins (LB/RB nao
        ciclam visivelmente); o painel NAO mostra o nome da zona —
        o destino e escolhido pela posicao relativa e a chegada e
        verificada por confirmar_viagem. Com o pin do destino
        CALIBRADO (config waypoint.pins), clica no pin com o mouse
        virtual (NAO verificado neste painel — o hover nao mostrou
        tooltip nem trocou o modo); se o clique nao viajar em 5 s,
        tenta D-pad + A (cursor sai do pin da zona atual em direcao
        ao pin do destino); se falhar, fecha com B. Sem pin
        calibrado, NAO viaja no escuro — fecha com B.
      - CONFIRMAR: a chegada e confirmada pela IA (confirmar_viagem)
        quando o painel fecha + vem a tela de carregamento — ai o
        passo da missao avanca para a zona do destino."""

    def __init__(self, modo_historia=False, cfg=None):
        self.ativados = []  # zonas com waypoint ativado
        self.ult_painel = 0.0
        self.painel_fechado = False
        # MODO HISTORIA (Joao, 07/12/2026 22:49): com o painel do
        # Mapa do Deserto aberto, NAO fechar com B na hora — segurar
        # ate 10 s para o print de calibracao sair (o destino — pin
        # de Keth — so e navegavel com o layout calibrado). Sem modo
        # historia, fecha como antes.
        self.modo_historia = bool(modo_historia)
        self.painel_segurar_ate = 0.0
        # NAVEGAR (Joao, 07/12/2026 23:44): pins calibrados com
        # print real (config waypoint.pins) e destino (waypoint.destino).
        _w = (cfg or {}).get("waypoint", {}) if isinstance(cfg, dict) else {}
        self.pins = dict(_w.get("pins", {}) or {})
        self.destino = str(_w.get("destino", "Keth") or "Keth")
        self.navegar_mouse = bool(_w.get("navegar_mouse", True))
        self.zona_atual = None  # zona do painel aberto (painel_aberto)
        self.navegando = None  # {"destino","etapa","desde","tentativas"}
        self.viagem_aguardando = None  # destino aguardando confirmacao
        self.viagem_desde = 0.0
        # MAPA DO DESERTO (08/12/2026 — frente 1): Keth NAO e pin de
        # waypoint — o caminho e painel -> Caravana (pin a OESTE, fora
        # da vista inicial) -> mesa do Mapa do Deserto NA Caravana ->
        # Keth. na_caravana = ja chegou na Caravana (o painel que abre
        # la e o Mapa do Deserto, nao o de waypoints). calibrando_oeste
        # = estado do pan com D-pad ESQUERDA para revelar o pin da
        # Caravana. pins_mapa = pins detectados no Mapa do Deserto.
        self.na_caravana = False
        self.calibrando_oeste = None
        self.pins_mapa = {}
        self._carregar()

    def _arquivo(self):
        return MUSE / "ia-visual-poe2" / "ia-visual-waypoints.json"

    def _carregar(self):
        for caminho in (self._arquivo(),
                        Path(__file__).resolve().parent / "ia-visual-waypoints.json"):
            try:
                if caminho.exists():
                    dados = json.loads(caminho.read_text(encoding="utf-8"))
                    self.ativados = list(dados.get("ativados", []))
                    break
            except Exception:
                pass

    def _salvar(self):
        try:
            self._arquivo().write_text(json.dumps(
                {"ativados": self.ativados}, ensure_ascii=False, indent=2),
                encoding="utf-8")
        except Exception:
            pass

    def painel_aberto(self, zona, agora_t):
        """Um painel abriu logo apos um A de interacao: waypoint
        ativado (ou santuario/altar). Registra e pede para fechar."""
        # FIX 08/12/2026 (rodadas 3-4: o painel abria e fechava sem
        # viajar): a seguranca de 10 s era REARMADA a cada tick (a
        # funcao roda todo tick com o painel aberto), entao a
        # calibracao nunca terminava e o B generico fechava o painel.
        # Agora so arma quando a abertura e nova (gap > 3 s desde a
        # ultima abertura registrada).
        anterior = self.ult_painel
        self.ult_painel = agora_t
        self.painel_fechado = False
        self.zona_atual = zona
        if self.modo_historia and (agora_t - anterior) > 3.0:
            # FIX 08/12/2026 (rodada 17): com o pin da Caravana ja
            # calibrado, 3 s de seguranca bastam (3 prints) — 10 s
            # parado no checkpoint e tempo demais com o chefe rondando.
            # Sem pin calibrado, os 10 s seguem (calibracao precisa).
            _seg = (3.0 if self.pins.get("Caravana Ardura") is not None
                    else 10.0)
            self.painel_segurar_ate = agora_t + _seg
            log(f"WAYPOINT: painel aberto — segurando {_seg:.0f} s para o print "
                "de calibracao do Mapa do Deserto (pin de Keth)")
        if zona and zona not in self.ativados:
            self.ativados.append(zona)
            self._salvar()
            log(f"WAYPOINT ATIVADO: {zona} (painel abriu apos o A) — "
                "viagem com destino ainda nao calibrada (falta print do Mapa do Deserto)")

    def _salvar_pin(self, zona, pin):
        """Salva um pin calibrado (config + memoria): a proxima rodada
        ja viaja sem recalibrar. Devolve True se salvou."""
        try:
            self.pins[zona] = [int(pin[0]), int(pin[1])]
            try:
                CONFIG["waypoint"]["pins"][zona] = [int(pin[0]),
                                                    int(pin[1])]
                salvar_config()
            except Exception:
                pass
            log(f"WAYPOINT: pin de {zona} calibrado em "
                f"({pin[0]},{pin[1]}) — salvo no config")
            return True
        except Exception:
            return False

    def _calibrar_oeste_passo(self, v, agora_t, mouse=None):
        """Pan com D-pad ESQUERDA no painel para revelar o pin da
        Caravana (fica a OESTE, fora da vista inicial). A cada tick
        com o painel aberto a Visao ja detectou os pins azuis
        (v['pins_painel']): se aparecer um pin a oeste do pin da zona
        atual, salva e viaja. Senao, mais um toque de D-pad ESQ.
        Max 4 toques — depois fecha com B (recalibrar manual)."""
        cal = self.calibrando_oeste
        if cal is None:
            cal = {"toques": 0, "desde": agora_t, "aguardando_ate": 0.0}
            self.calibrando_oeste = cal
            log("WAYPOINT: calibrando pin da Caravana — paneando o "
                "mapa para o oeste com D-pad ESQUERDA")
        atual = self.pins.get(self.zona_atual or "")
        pins = list(v.get("pins_painel") or [])
        if atual is not None and pins:
            oeste = escolher_pin_oeste(pins, atual)
            if oeste is not None:
                self._salvar_pin("Caravana Ardura", oeste)
                self.calibrando_oeste = None
                self.navegando = {"destino": "Caravana Ardura",
                                  "etapa": "mouse", "desde": agora_t,
                                  "tentativas": 0}
                return self._navegar_passo(v, agora_t, mouse)
        if cal["toques"] >= 4:
            self.calibrando_oeste = None
            self.painel_fechado = True
            log("WAYPOINT: pin da Caravana NAO apareceu apos 4 panes "
                "para o oeste — fechando (recalibrar no print manual)")
            return ("WAYPOINT painel — fechando (Caravana nao achada)",
                    (0, 0, 0, 0, B, 0, 0), 350)
        if agora_t < cal["aguardando_ate"]:
            return ("WAYPOINT calibrando — aguardando o pan",
                    (0, 0, 0, 0, 0, 0, 0), 400)
        cal["toques"] += 1
        cal["aguardando_ate"] = agora_t + 1.2
        return ("WAYPOINT calibrando — D-pad ESQUERDA (pan oeste)",
                (0, 0, 0, 0, DPAD_ESQ, 0, 0), 400)

    def _mapa_deserto_passo(self, v, agora_t, mouse=None):
        """Painel do Mapa do Deserto (na Caravana): escolhe Keth como
        o pin mais a LESTE do pin atual (o mais proximo do centro do
        painel — o mapa abre centrado onde o personagem esta). Viaja
        com a mesma maquina (mouse -> D-pad + A). Sem pin a leste,
        fecha com B."""
        pins = list(v.get("pins_painel") or [])
        if not pins:
            return ("MAPA DESERTO — aguardando pins",
                    (0, 0, 0, 0, 0, 0, 0), 500)
        atual = min(pins, key=lambda p: (p[0] - 720) ** 2
                    + (p[1] - 450) ** 2)
        leste = escolher_pin_leste(pins, atual)
        if leste is None:
            self.painel_fechado = True
            log("MAPA DESERTO: nenhum pin a leste do atual — Keth "
                "nao identificado; fechando (verificar no print)")
            return ("MAPA DESERTO — fechando (Keth nao achado)",
                    (0, 0, 0, 0, B, 0, 0), 350)
        self.pins_mapa["Keth"] = [int(leste[0]), int(leste[1])]
        log(f"MAPA DESERTO: pin de Keth a leste em {leste} "
            f"(atual {atual}) — viajando")
        if self.navegando is None:
            self.navegando = {"destino": "Keth", "etapa": "mouse",
                              "desde": agora_t, "tentativas": 0,
                              "pins": dict(self.pins_mapa),
                              "atual": list(atual)}
        return self._navegar_passo(v, agora_t, mouse)

    def passo(self, v, agora_t, mouse=None):
        """Com o painel aberto: segura (calibracao), viaja se o pin
        do destino estiver calibrado, senao fecha com B.
        Devolve (rotulo, estado, dur) ou None."""
        if not v.get("dialogo"):
            return None
        if self.painel_fechado:
            return None
        # MAPA DO DESERTO (na Caravana): o painel que abre la nao e o
        # de waypoints — e a mesa do Mapa do Deserto; Keth e o pin a
        # leste do atual.
        if self.na_caravana:
            return self._mapa_deserto_passo(v, agora_t, mouse)
        if self.modo_historia and agora_t < self.painel_segurar_ate:
            # CALIBRAR DURANTE A SEGURADA (a seguranca de 10 s e
            # renovada a cada tick enquanto o painel esta aberto, por
            # isso a calibracao acontece AQUI, nao depois): se o pin
            # da Caravana ja estiver na vista, registra na hora.
            if self.destino == "Keth" \
                    and self.pins.get("Caravana Ardura") is None:
                _atual = self.pins.get(self.zona_atual or "")
                _pins = list(v.get("pins_painel") or [])
                if _atual is not None and _pins:
                    _oeste = escolher_pin_oeste(_pins, _atual)
                    if _oeste is not None:
                        self._salvar_pin("Caravana Ardura", _oeste)
            return ("WAYPOINT painel — aguardando calibracao",
                    (0, 0, 0, 0, 0, 0, 0), 500)
        # NAVEGAR: pin do destino calibrado? Viaja (mouse primeiro).
        # Keth NAO e pin de waypoint: primeiro vai para a Caravana
        # (calibrando o pin a oeste se preciso) e la usa o Mapa do
        # Deserto.
        if self.destino == "Keth" \
                and self.pins.get("Caravana Ardura") is None:
            return self._calibrar_oeste_passo(v, agora_t, mouse)
        if self.destino == "Keth" \
                and self.pins.get("Caravana Ardura") is not None \
                and self.navegando is None:
            self.navegando = {"destino": "Caravana Ardura",
                              "etapa": "mouse", "desde": agora_t,
                              "tentativas": 0}
        if self.navegando is None and self.pins.get(self.destino) is not None:
            self.navegando = {"destino": self.destino, "etapa": "mouse",
                              "desde": agora_t, "tentativas": 0}
        if self.navegando is not None:
            return self._navegar_passo(v, agora_t, mouse)
        self.painel_fechado = True
        return ("WAYPOINT painel — fechando (destino nao calibrado)",
                (0, 0, 0, 0, B, 0, 0), 350)

    def _navegar_passo(self, v, agora_t, mouse=None):
        """Maquina de navegacao do painel: mouse -> D-pad + A -> B.
        nav pode trazer "pins" proprio (Mapa do Deserto) e "atual"
        (pin de partida no Mapa do Deserto)."""
        nav = self.navegando
        _pins = nav.get("pins") or self.pins
        pin = _pins.get(nav["destino"])
        if pin is None:
            self.navegando = None
            self.painel_fechado = True
            return ("WAYPOINT painel — fechando (pin sumiu)",
                    (0, 0, 0, 0, B, 0, 0), 350)
        if nav["etapa"] == "mouse":
            if self.navegar_mouse and mouse is not None \
                    and getattr(mouse, "ativo", False):
                mouse.mover(pin[0], pin[1])
                mouse.clicar()
                nav["etapa"] = "aguardar"
                nav["desde"] = agora_t
                nav["tentativas"] += 1
                log(f"WAYPOINT: clicando no pin de {nav['destino']} "
                    f"({pin[0]},{pin[1]}) com o mouse "
                    f"(tentativa {nav['tentativas']})")
                return ("WAYPOINT viajar (mouse) — clicando no pin",
                        (0, 0, 0, 0, 0, 0, 0), 800)
            nav["etapa"] = "dpad"
            nav["desde"] = agora_t
            return self._navegar_passo(v, agora_t, mouse)
        if nav["etapa"] == "aguardar":
            # o clique viajou? O painel fecha e vem a tela de loading.
            # FIX 08/12/2026: o clique em (172,736) NAO viajou sozinho
            # — o clique so SELECIONA o pin. Se apos 1,5 s o painel
            # continua aberto, confirma a selecao com A; se apos 5 s
            # (contados do A) o painel continua aberto, o clique nao
            # viajou e cai para o D-pad.
            if not nav.get("confirmou_mouse") \
                    and (agora_t - nav["desde"]) > 1.5:
                nav["confirmou_mouse"] = True
                nav["desde"] = agora_t
                log(f"WAYPOINT: clique selecionou o pin de "
                    f"{nav['destino']} — confirmando com A")
                return ("WAYPOINT viajar (mouse) — confirmando com A",
                        (0, 0, 0, 0, A, 0, 0), 400)
            if (agora_t - nav["desde"]) > 5.0:
                nav["etapa"] = "dpad"
                nav["desde"] = agora_t
                log("WAYPOINT: clique no pin nao viajou em 5 s — "
                    "tentando D-pad + A")
            return ("WAYPOINT viajar — aguardando confirmacao",
                    (0, 0, 0, 0, 0, 0, 0), 500)
        if nav["etapa"] == "dpad":
            # o cursor comeca no pin da zona atual; vai em direcao ao
            # pin do destino e confirma com A. Sem pin da zona atual,
            # nao da para mirar — fecha com B. No Mapa do Deserto o
            # pin atual vem em nav["atual"] (o mais proximo do centro).
            atual = nav.get("atual") or _pins.get(self.zona_atual or "")
            if atual is None:
                log("WAYPOINT: sem pin da zona atual — nao da para "
                    "mirar com D-pad; fechando com B")
                self.navegando = None
                self.painel_fechado = True
                return ("WAYPOINT painel — fechando (sem pin da zona atual)",
                        (0, 0, 0, 0, B, 0, 0), 350)
            # FIX 08/12/2026: o ANALOGICO nao move a selecao do painel
            # (o stick em (172,736) nao viajou) — o que funcionou antes
            # (Vale norte->sul) foi o BOTAO do D-pad + A. Um toque na
            # direcao dominante (oeste, para a Caravana).
            dx, dy = pin[0] - atual[0], pin[1] - atual[1]
            if abs(dx) >= abs(dy):
                _botao = DPAD_ESQ if dx < 0 else DPAD_DIR
                _dir = "ESQUERDA" if dx < 0 else "DIREITA"
            else:
                _botao = DPAD_CIMA if dy < 0 else DPAD_BAIXO
                _dir = "CIMA" if dy < 0 else "BAIXO"
            nav["etapa"] = "confirmar"
            nav["desde"] = agora_t
            return (f"WAYPOINT viajar (D-pad {_dir}) — indo ao pin",
                    (0, 0, 0, 0, _botao, 0, 0), 400)
        if nav["etapa"] == "confirmar":
            nav["tentativas"] += 1
            nav["etapa"] = "aguardar_dpad"
            nav["desde"] = agora_t
            return ("WAYPOINT viajar (D-pad) — confirmando com A",
                    (0, 0, 0, 0, A, 0, 0), 400)
        if nav["etapa"] == "aguardar_dpad":
            if (agora_t - nav["desde"]) > 5.0:
                self.navegando = None
                self.painel_fechado = True
                log(f"WAYPOINT: D-pad + A nao viajou para {nav['destino']} — "
                    "fechando com B (recalibrar pins no print)")
                return ("WAYPOINT painel — fechando (viagem falhou)",
                        (0, 0, 0, 0, B, 0, 0), 350)
            return ("WAYPOINT viajar — aguardando confirmacao",
                    (0, 0, 0, 0, 0, 0, 0), 500)
        self.navegando = None
        self.painel_fechado = True
        return ("WAYPOINT painel — fechando (etapa desconhecida)",
                (0, 0, 0, 0, B, 0, 0), 350)


class MouseVirtual:
    """MOUSE VIRTUAL (Joao, 07/12/2026 16:59): alem do controle ViGEm,
    um mouse de verdade (pynput) com movimento humano em curva — mesmo
    principio do mouse-virtual.py do projeto (curva com easing, sem
    teletransporte do cursor). SO para menus e inventario: nunca move
    o personagem no mundo (isso e so o controle analogico). Cada
    comando pode ser ligado/desligado na config (mouse.comandos).
    Mover o mouse troca o modo de entrada do jogo para teclado/mouse;
    o proximo input do controle volta para o modo Controle — por isso
    o mouse so e usado com o inventario/menu aberto, nunca em luta."""

    def __init__(self, cfg):
        m = (cfg or {}).get("mouse", {}) if isinstance(cfg, dict) else {}
        self.cfg_mouse = m if isinstance(m, dict) else {}
        self.comandos = self.cfg_mouse.get("comandos", {}) or {}
        self.mover_ms = int(self.cfg_mouse.get("mover_ms", 400) or 400)
        self.ativo = False
        self.mouse = None
        try:
            if self.cfg_mouse.get("ativado", True):
                from pynput.mouse import Controller as MC, Button as MB
                self.mouse = MC()
                self.Button = MB
                self.ativo = True
        except Exception:
            self.ativo = False

    def _permitido(self, cmd):
        return bool(self.ativo and self.comandos.get(cmd, False))

    def mover(self, x, y):
        """Move o cursor em curva suave ate (x, y). Devolve True/False."""
        if not self._permitido("mover"):
            return False
        try:
            x = max(0, min(1440, int(x)))
            y = max(0, min(900, int(y)))
            x0, y0 = self.mouse.position
            passos = max(1, int(self.mover_ms / 1000.0 * 60))
            for i in range(passos + 1):
                t = i / passos
                # easing suave no inicio e no fim (mesma ideia do
                # mover_com_aceleracao do mouse-virtual.py)
                p = (math.sin((t - 0.5) * math.pi) + 1) / 2
                self.mouse.position = (int(x0 + (x - x0) * p),
                                       int(y0 + (y - y0) * p))
                time.sleep(1 / 60)
            self.mouse.position = (x, y)
            return True
        except Exception:
            return False

    def clicar(self, botao="esquerdo"):
        cmd = "botao_direito" if botao == "direito" else "clicar"
        if not self._permitido(cmd):
            return False
        try:
            b = self.Button.right if botao == "direito" else self.Button.left
            self.mouse.click(b)
            return True
        except Exception:
            return False

    def duplo_clique(self):
        if not self._permitido("duplo_clique"):
            return False
        try:
            self.mouse.click(self.Button.left, 2)
            return True
        except Exception:
            return False

    def botao_direito(self):
        """Clique direito — no inventario do PoE 2, equipa o item."""
        return self.clicar("direito")

    def rolar(self, linhas=3):
        if not self._permitido("rolar"):
            return False
        try:
            self.mouse.scroll(0, int(linhas))
            return True
        except Exception:
            return False


# ---------------------------------------------------------------- equipamento
class Equipamento:
    """Leitura de equipamentos e talentos (sem OCR — por cor e layout).

    O QUE ELA LE NA TELA:
      - item unico no chao: nome em laranja/dourado (magico=azul, raro=
        amarelo, normal=branco) -> prioriza chegar perto e pegar com A.
      - requisito em vermelho no tooltip: nivel/FOR/DES que o Darkmaister
        nao cumpre -> NAO equipa (so registra; nunca equipa no escuro).
      - painel do personagem (C) e arvore de passivas (P) abertos.
      - pontos passivos disponiveis (brilho dourado na barra inferior).

    O QUE ELA DECIDE (sabedoria-poe2.json: unicos_ato2 + leitura):
      - unicos procurados: Goldrim (resolve o raio 1%), Astramentis
        (+50-100 atributos), Hrimnor's Hymn (Aftershock p/ slam),
        Horns of Bynden (+1 Furia), Wanderlust (velocidade), Titanrot,
        Brain Rattler, Blackheart, Infernoclasp, Defiance of Destiny.
      - prioridade de afixos: vida > resistencias > FOR > armadura.
      - NUNCA trocar o Pecado Original (equipado) sem o Joao pedir.
      - TALENTOS: a IA LE e RECOMENDA, mas NAO aloca ponto sozinha —
        sem OCR ela nao le o nome do no com certeza, e um ponto errado
        custa ouro para respeitar. Quando ha ponto disponivel, avisa no
        status/log com a recomendacao (nos de Forca, Esmagamento Brutal,
        Metal Robusto, Implacavel, Esmagador de Cranios, Dividir a Terra).
    EQUIPAR (Joao, 07/12/2026 16:35): equipamento MELHOR tem que
    equipar. Sem OCR a IA nao le o nome nem os numeros do item — a
    comparacao e por TIER (unico > raro > magico > normal) + GRUPO de
    tamanho na grade do inventario (2x2 = elmo/botas/luvas, 2x3 =
    peito/escudo, 1x2 = cinto) + requisito em vermelho. NUNCA equipa:
    anel (1x1 pode ser anel — Pecado Original e anel, e o 2o slot e
    decisao do Joao), arma 2M (DPS nao verificavel sem OCR) e item com
    requisito em vermelho. So 1 tentativa por rodada, so sem inimigo
    e com HP >= 70%; aborta em qualquer duvida e registra no log.
    """

    # tiers de item (por cor do nome): unico > raro > magico > normal
    TIERS = {"unico": 4, "raro": 3, "magico": 2, "normal": 1}
    # grupos de tamanho que PODEM equipar (ver Visao.item_unico_inventario)
    GRUPOS_EQUIPAVEIS = ("medio_2x2", "grande_2x3", "cinto_1x2")

    @staticmethod
    def comparar(candidato_tier, equipado_tier, grupo, requisito_vermelho):
        """Comparacao pura (testavel): devolve (equipar, motivo)."""
        if requisito_vermelho:
            return (False, "requisito em vermelho — nao cumpre")
        if grupo == "pequeno_1x1":
            return (False, "1x1 = amuleto ou anel — anel protegido "
                           "(Pecado Original), nao equipar as cegas")
        if grupo == "arma_2x4":
            return (False, "arma 2M — DPS nao verificavel sem OCR, "
                           "guardar no inventario (Joao decide)")
        if grupo not in Equipamento.GRUPOS_EQUIPAVEIS:
            return (False, f"grupo {grupo} — slot nao identificado, "
                           "nao equipar as cegas")
        if candidato_tier <= equipado_tier:
            return (False, f"tier {candidato_tier} <= equipado "
                           f"{equipado_tier} — nao e melhor")
        return (True, f"unico (tier {candidato_tier}) > equipado "
                      f"(tier {equipado_tier}) no grupo {grupo}")

    def __init__(self, sabedoria):
        self.sabedoria = sabedoria or {}
        self.unicos = {u.get("nome", ""): u
                       for u in self.sabedoria.get("unicos_ato2", [])}
        self.leitura = self.sabedoria.get("equipamento_leitura", {})
        self.ult_pegar = 0.0
        self.ult_aviso_talentos = 0.0
        self.ult_aviso_requisito = 0.0
        self.ult_unico_visto = None  # (x, y, tempo) — exige 2a confirmacao
        # ACAO 4 (Joao, 07/12/2026 — PEGAR ITEM UNICO): apos 3 tentativas
        # sem pegar no mesmo lugar, ignora o ponto por 30 s (evita ficar
        # apertando A num falso positivo ou num item inalcançavel).
        self.tentativas_pegar = 0
        self.alvo_pegar = None  # celula (x//120, y//120) do item atual
        self.unico_ignorado = None  # (x, y, ate)
        # PONTO BLOQUEADO (Joao, 07/12/2026 18:42): o "unico" da
        # rodada 18:38 era o monstro Lich Ressecado (etiqueta laranja
        # de monstro preso por essencias, nao item no chao) — 3
        # tentativas falhavam, o ponto era ignorado so 30 s e a IA
        # voltava a persegui-lo para sempre (207 s, 0 ataques, 4
        # "coletados" falsos). Agora: 2 ciclos de 3 falhas na mesma
        # celula bloqueiam o ponto ate o fim da rodada.
        self.falhas_ponto = {}  # celula (x//120, y//120) -> nº de ciclos falhos
        self.pontos_bloqueados = set()  # celulas bloqueadas ate o fim da rodada
        # ROTULOS OCR (08/12/2026 — frente 3): celula (x//120, y//120)
        # -> texto lido pelo tesseract no rotulo do item no chao. A IA
        # (rodar) preenche; avaliar_item usa para re-tierar "unico"
        # para "runa" quando o nome diz Runa/Rune (a cor nao separa).
        self.rotulos_ocr = {}
        # CONFIRMACAO DE PICKUP (07/12/2026 16:47): o A sozinho nao
        # prova que o item foi pego — a gema ficou no chao e o A foi
        # apertado 4x ("tentativa 1/3" sempre, a celula 60 px mudava
        # a cada tick e o contador zerava). So marca unico_para_equipar
        # quando o item SOME da visao por 2 s apos um A.
        self.aguardando_pickup = None  # (x, y, tempo do A)
        # FANTASMA (Joao, 08/12/2026 01:24): coletas "confirmadas" para
        # detectar se o item reaparece — item de verdade some para
        # sempre; se voltar, era decoracao/monstro e a contagem e
        # desfeita. Lista de (tier, x, y, tempo do A).
        self.coletas = []
        # EQUIPAR (Joao, 07/12/2026 16:35): maquina de estados para
        # equipar um unico melhor que acabou de ser pego.
        self.unico_para_equipar = False  # setado quando pega um unico
        self.equipar_tentado = False  # max N tentativas por rodada (config)
        self.equipar_abortos = 0  # abortos contam como tentativa (config)
        self.equipar_tentou_teclado = False  # ja tentou abrir com a tecla I
        self.equipar_via_mouse = False  # inventario aberto com I (modo mouse)
        self.equipar_mouse_falhou = False  # mouse falhou -> cai para o A
        self.equipar_teclado_passo = None  # sub-passo de abrir_teclado
        self.equipar_alvo_xy = None  # (x, y) do item na grade (1440x900)
        self.equipar_estado = None  # abrir|confirmar|abrir_teclado|navegar|verificar|equipar|fechar
        self.equipar_desde = 0.0
        self.equipar_alvo = None  # (col, row, grupo) do item na grade
        self.equipar_passos = []  # fila de D-pad para chegar na celula
        self.equipar_tentativas_abrir = 0
        self.n_equipar_tentativas = 0
        self.equipar_pendente = ""  # motivo registrado no status/resumo
        # COLETAR MATERIAIS (Joao, 07/12/2026 18:03): contagem do que
        # foi pego nesta rodada, por tier (ver sabedoria: materiais).
        self.coletados = {t: 0 for t in PRIORIDADE_TIER}
        self.ult_aviso_magico = 0.0
        # INVENTARIO (Joao, 07/12/2026 18:03): resumo da ultima leitura
        # da grade + quantos itens sobrando para vender no NPC.
        self._inv_ult_chave = None
        self._inv_chave_pendente = None
        self._inv_ult_t = 0.0
        self.inventario_resumo = ""
        self.vender_pendente = 0
        # TALENTOS: recomendacao pendente de aprovacao do Joao
        # (texto, setado por aviso_talentos quando ha ponto livre).
        self.talentos_pendente = ""
        self.recomendacao = "; ".join(
            self.leitura.get("talentos_prioridade", [])) or "nos de Forca"

    def inventariar(self, v, agora_t):
        """Le o inventario aberto (grade por cor/tier) e registra no log
        o que tem dentro: quantos de cada tier, qual o melhor, e quantos
        sobrando para vender no NPC. So log — nao equipa nem vende nada
        aqui (equipar e a maquina equipar_passo; vender e recomendacao
        para o NPC, nunca automatico). Devolve None sempre."""
        itens = v.get("inventario_itens") or []
        if not v.get("inventario_aberto") or not itens:
            return None
        # CORRECAO 2 (07/12/2026 18:14): o gate anterior (unico_para_equipar)
        # nao bastou — ele fica True a rodada inteira apos o 1o pickup, e
        # a tela escura do Vale dos Titas continua parecendo inventario,
        # com o terreno virando "7-9 itens" no log. Agora so registra
        # quando a maquina equipar_passo esta NO MEIO do fluxo (ja abriu
        # o inventario de proposito e esta confirmando/navegando nele).
        # Fora do equipar, inventario_aberto sozinho nao vale nada.
        if self.equipar_estado not in ("confirmar", "navegar",
                                       "verificar", "equipar"):
            return None
        chave = tuple((it["tier"], it["cols"], it["rows"], it["col"], it["row"])
                      for it in itens)
        # CORRECAO 2 (07/12/2026 18:16): so registra quando a leitura se
        # REPETE igual em 2 ticks seguidos (inventario estavel, parado).
        # Durante a abertura/fechamento a tela anima e a leitura muda a
        # cada tick — registrar cada uma virou 12 linhas de "INVENTARIO"
        # por segundo no log da rodada 18:14.
        if chave != self._inv_chave_pendente:
            self._inv_chave_pendente = chave
            return None
        if chave == self._inv_ult_chave and (agora_t - self._inv_ult_t) < 30.0:
            return None
        self._inv_ult_chave = chave
        self._inv_ult_t = agora_t
        cont = {}
        for it in itens:
            cont[it["tier"]] = cont.get(it["tier"], 0) + 1
        resumo = ", ".join(
            f"{TIER_NOME[t]} {n}" for t, n in sorted(
                cont.items(), key=lambda kv: PRIORIDADE_TIER[kv[0]]))
        melhor = itens[0]
        vender = sum(n for t, n in cont.items() if t in ("magico", "raro"))
        if melhor["tier"] in ("magico", "raro"):
            vender -= 1
        self.inventario_resumo = resumo
        self.vender_pendente = max(0, vender)
        log(f"INVENTARIO: {len(itens)} itens — {resumo} | melhor: "
            f"{TIER_NOME[melhor['tier']]} {melhor['cols']}x{melhor['rows']} "
            f"({melhor['grupo']}) | vender no NPC: {self.vender_pendente} "
            f"itens (magico/raro sobrando; Hooded One identifica gratis)")
        return None

    def avaliar_item(self, v):
        """Devolve (tier, detalhe) do melhor item no chao, ou
        (situacao, detalhe). Nunca equipa nada sozinha.
        RUNA VIA OCR (08/12/2026): um "unico" por cor cujo rotulo OCR
        diz Runa/Rune vira tier "runa" (prioridade maxima — a Runa da
        Tempestade Menor e +10% resistencia a raio)."""
        if v.get("item_chao") is not None:
            _tier = v["item_chao"]["tier"]
            _det = v["item_chao"]
            if _tier == "unico":
                _cel = (int(_det["x"]) // 120, int(_det["y"]) // 120)
                _txt = self.rotulos_ocr.get(_cel)
                if _txt and eh_runa(_txt):
                    return ("runa", _det)
            return (_tier, _det)
        if v.get("item_unico") is not None:
            return ("unico", v["item_unico"])
        if v.get("requisito_vermelho"):
            return ("NAO_EQUIPAVEL", "requisito em vermelho no tooltip")
        return ("SEM_INFO", "")

    # TALENTOS (Joao, 07/12/2026 18:58): a IA LE a arvore e
    # RECOMENDA — NUNCA aloca ponto sozinha. Ordem pensada para o
    # Darkmaister (Nv. 27, raio 1%, 14 mortes no dia): vida primeiro
    # (cada no de vida vale mais que dano quando a rajada tira 73%
    # num tick), depois resistencia a raio, depois dano com maca,
    # depois armadura; soquete de joia so depois dos de vida. O
    # Livro de Especializacao ja foi usado (+2 pontos de conjunto de
    # armas) — os pontos aqui sao os passivos normais de level.
    # NENHUM caminho de codigo aperta A na arvore de passivas: o
    # aviso_talentos so LOGA + registra talentos_pendente, e o
    # status/resumo expoem a recomendacao para o Joao aprovar.
    TALENTOS_ORDEM = [
        ("Vida maxima", "nos de vida primeiro — sobreviver a rajada de -73% vale mais que dano"),
        ("Resistencia a raio", "segundo: raio em 1% e o ponto fraco (vida efetiva contra raio so 774)"),
        ("Forca / dano fisico com maca", "nos de Forca, Esmagamento Brutal, Esmagador de Cranios, Dividir a Terra"),
        ("Armadura", "Metal Robusto, Implacavel — armadura 48% hoje"),
        ("Soquete de joia", "so depois dos nos de vida"),
    ]

    def recomendar_talentos(self):
        return self.recomendacao

    def recomendar_distribuicao(self):
        """Ordem recomendada de distribuicao dos pontos passivos
        (lista de (prioridade, motivo)). So recomendacao — a
        aplicacao depende da aprovacao do Joao."""
        return list(self.TALENTOS_ORDEM)

    def passo(self, v, agora_t, mov, ini):
        """Um passo de equipamento. Devolve (rotulo, estado, dur) ou None.
        So age quando nao ha inimigo de verdade por perto."""
        if ini is not None and ini.get("fonte") == "barra":
            return None
        situacao, detalhe = self.avaliar_item(v)
        # --- confirmacao de pickup: item sumiu por 2 s apos um A? ---
        if self.aguardando_pickup is not None:
            ax, ay, at, tier_pickup = self.aguardando_pickup
            sumiu = (situacao not in PRIORIDADE_TIER
                     or abs(detalhe["x"] - ax) > 120
                     or abs(detalhe["y"] - ay) > 120)
            if sumiu and (agora_t - at) > 2.0:
                self.aguardando_pickup = None
                self.coletados[tier_pickup] = self.coletados.get(tier_pickup, 0) + 1
                # registra a coleta para o teste do FANTASMA (abaixo):
                # se o mesmo "unico" reaparecer na celula, nao era item.
                self.coletas.append((tier_pickup, ax, ay, at))
                if tier_pickup == "unico":
                    self.unico_para_equipar = True
                    log("ITEM UNICO: sumiu apos o A — pickup confirmado, "
                        "equipar quando seguro")
                elif tier_pickup == "runa":
                    # runa NAO vai para o equipar (nao e equipamento —
                    # encaixa numa armadura com soquete, manual): so
                    # registra; o encaixe e feito na Caravana, com o
                    # Joao (o Pecado Original nunca e tocado).
                    log("ITEM RUNA coletado — encaixar numa armadura "
                        "com soquete (manual, na Caravana)")
                else:
                    log(f"ITEM {TIER_NOME[tier_pickup]} coletado "
                        f"(total na rodada: {self.coletados[tier_pickup]})")
            elif not sumiu and (agora_t - at) > 2.0:
                self.aguardando_pickup = None
        # MAGICO no chao: ignorado (equipamento magico do chao quase
        # nunca vale o tempo — o que vale e unico/raro/gema/moeda; o
        # magico que ja esta no inventario aparece no INVENTARIO).
        if situacao == "magico":
            if (agora_t - self.ult_aviso_magico) > 30.0:
                self.ult_aviso_magico = agora_t
                log("ITEM MAGICO no chao — ignorado (so vale unico/raro/gema/moeda)")
            return None
        if situacao in PRIORIDADE_TIER:
            tier_nome = TIER_NOME[situacao]
            # FANTASMA (Joao, 08/12/2026 01:24): "item unico — indo ate
            # ele" TODA HORA. Na rodada 01:18 foram 8 "unicos" coletados
            # e 0 reais: o rotulo "sumia" 2 s apos o A porque a camera /
            # a deteccao tremia, nao porque foi pego — e voltava. Item
            # de verdade some PARA SEMPRE: se um "unico" reaparecer na
            # mesma celula ate 120 s depois de uma coleta, era fantasma
            # (potes/cristais do checkpoint, etiqueta do Lich) — desfaz
            # a contagem, limpa o unico_para_equipar e bloqueia a celula
            # na rodada. Vale para "unico" E "runa": um 2o item de
            # outro tier cair na mesma celula e possivel; 2o unico ou
            # 2a runa no mesmo lugar, nao (a runa do chao tambem some
            # para sempre quando pega de verdade).
            if situacao in ("unico", "runa"):
                self.coletas = [c for c in self.coletas
                                if agora_t - c[3] < 180.0]
                for _ct, _cx, _cy, _ctempo in list(self.coletas):
                    if (_ct == situacao and (agora_t - _ctempo) < 120.0
                            and (detalhe["x"] // 120, detalhe["y"] // 120)
                            == (_cx // 120, _cy // 120)):
                        self.coletas.remove((_ct, _cx, _cy, _ctempo))
                        self.coletados[situacao] = max(
                            0, self.coletados.get(situacao, 0) - 1)
                        self.unico_para_equipar = False
                        _cel = (detalhe["x"] // 120, detalhe["y"] // 120)
                        self.pontos_bloqueados.add(_cel)
                        log(f"ITEM {TIER_NOME[situacao]} FANTASMA: "
                            f"reapareceu na celula {_cel} apos coleta "
                            f"— nao era item (potes/cristais do "
                            f"checkpoint); bloqueado na rodada")
                        return None
            # ponto bloqueado nesta rodada (2 ciclos falhos — ex.: o
            # Lich Ressecado): nao persegue mais, mesmo que a etiqueta
            # se mova com o monstro dentro da celula.
            if (detalhe["x"] // 120, detalhe["y"] // 120) in self.pontos_bloqueados:
                return None
            # exige 2a confirmacao no mesmo lugar (< 40 px, < 2 s): o
            # exige 2a confirmacao no mesmo lugar (< 40 px, < 2 s): o
            # telhado dourado da caravana parecia um unico em 11:37
            if self.ult_unico_visto is not None:
                ux, uy, ut = self.ult_unico_visto
                perto = (abs(detalhe["x"] - ux) < 60
                         and abs(detalhe["y"] - uy) < 60)
                if not (perto and (agora_t - ut) < 2.0):
                    self.ult_unico_visto = (detalhe["x"], detalhe["y"], agora_t)
                    return None
            else:
                self.ult_unico_visto = (detalhe["x"], detalhe["y"], agora_t)
                return None
            dist = detalhe["dist"]
            # ponto ignorado (3 tentativas sem pegar)? nao insiste.
            if self.unico_ignorado is not None:
                ix, iy, iate = self.unico_ignorado
                if agora_t < iate and abs(detalhe["x"] - ix) < 60 \
                        and abs(detalhe["y"] - iy) < 60:
                    return None
                if agora_t >= iate:
                    self.unico_ignorado = None
            if dist <= 120 and (agora_t - self.ult_pegar) > 3.0:
                self.ult_pegar = agora_t
                # celula de 120 px (antes 60 px): a posicao do item na
                # tela se move com a camera e a celula mudava a cada
                # tick, zerando o contador — "tentativa 1/3" para sempre.
                cel = (detalhe["x"] // 120, detalhe["y"] // 120)
                if self.alvo_pegar == cel:
                    self.tentativas_pegar += 1
                else:
                    self.alvo_pegar = cel
                    self.tentativas_pegar = 1
                if self.tentativas_pegar >= 3:
                    falhas = self.falhas_ponto.get(cel, 0) + 1
                    self.falhas_ponto[cel] = falhas
                    self.tentativas_pegar = 0
                    if falhas >= 2:
                        # 2 ciclos falhos no mesmo ponto = nao e item
                        # pegavel (ex.: Lich Ressecado) — bloqueia a
                        # CELULA ate o fim da rodada (o monstro anda,
                        # entao o bloqueio por posicao exata nao basta).
                        self.pontos_bloqueados.add(cel)
                        self.unico_ignorado = (detalhe["x"], detalhe["y"],
                                               agora_t + 3600.0)
                        log(f"ITEM {tier_nome}: ponto bloqueado na rodada "
                            f"(2 ciclos falhos na celula {cel})")
                    else:
                        self.unico_ignorado = (detalhe["x"], detalhe["y"],
                                               agora_t + 30.0)
                        log(f"ITEM {tier_nome}: 3 tentativas sem pegar — "
                            "ignorando o ponto por 30 s")
                    return None
                log(f"ITEM {tier_nome} no chao — pegando com A "
                    f"(tentativa {self.tentativas_pegar}/3)")
                # EQUIPAR: nao marca como pego aqui — o A sozinho nao
                # prova nada; a confirmacao vem quando o item sumir
                # (aguardando_pickup, 2 s sem ver o item no lugar).
                self.aguardando_pickup = (detalhe["x"], detalhe["y"], agora_t, situacao)
                return (f"ITEM {tier_nome} — pegando",
                        (0, 0, 0, 0, A, 0, 0), 300)
            lx, ly, rx, ry, _ = mov.aproximar(
                {"x": detalhe["x"], "y": detalhe["y"], "dist": dist}, agora_t)
            return (f"ITEM {tier_nome} — indo até ele",
                    (lx, ly, rx, ry, 0, 0, 0), 100)
        if situacao == "NAO_EQUIPAVEL":
            if (agora_t - self.ult_aviso_requisito) > 30.0:
                self.ult_aviso_requisito = agora_t
                log("EQUIPAMENTO: requisito em vermelho — nao equipa")
            return None
        return None

    def equipar_passo(self, v, agora_t, mov, ini, ia=None):
        """Maquina de estados EQUIPAR (unico melhor -> equipar).

        So roda quando: um unico foi pego nesta rodada, sem tentativa
        ainda, sem inimigo de verdade por perto, HP >= 70%, sem chefe.
        Passos: abrir (View segurado) -> confirmar (inventario aberto
        na visao) -> navegar (D-pad ate a celula laranja) -> verificar
        (comparar() + requisito) -> equipar (A ou botao direito do
        mouse) -> fechar (B).
        ABRIR (Joao, 07/12/2026 16:59): se a View abrir o MAPA (tela
        pausa) em vez do inventario, tenta de novo com a tecla I do
        teclado (confirmado no config do jogo: open_inventory_panel)
        — o inventario abre em modo mouse, e o equipar usa o MOUSE
        VIRTUAL (botao direito no item) em vez do A do controle.
        Qualquer duvida aborta com B e registra o motivo — nunca equipa
        as cegas. Devolve (rotulo, estado, dur) ou None.
        """
        if not self.unico_para_equipar or self.equipar_tentado:
            return None
        if ini is not None and ini.get("fonte") == "barra":
            return None  # inimigo por perto — equipar depois
        if v.get("chefe"):
            return None
        # FIX 08/12/2026 (rodada 17): NAO comecar a equipar com painel
        # aberto — o View abriu o inventario NO MESMO tick em que o
        # painel de viagem abriu e o inventario sequestrou a viagem:
        # falso positivo de painel + HP 0 + parada por tela escura.
        # A viagem tem prioridade: o equipar espera o painel fechar
        # (o guarda de dialogo no meio do fluxo ja existia; faltava
        # o guarda ANTES de comecar). Painel aberto ha < 30 s tambem
        # bloqueia (a viagem pode estar entre a abertura e a navegacao).
        # So vale antes de comecar (estado None): no meio do fluxo o
        # aborto com registro abaixo continua valendo.
        if self.equipar_estado is None and v.get("dialogo"):
            return None
        if (self.equipar_estado is None and ia is not None
                and getattr(ia, "viagem", None) is not None):
            _vg = ia.viagem
            if _vg.navegando is not None:
                return None
            if (agora_t - (_vg.ult_painel or 0.0)) < 30.0:
                return None
        hp_min_eq = (ia.cfg["equipar"]["hp_min_equipar"]
                     if ia is not None else 0.70)
        if v.get("hp", 1.0) < hp_min_eq:
            return None
        if v.get("hp", 1.0) <= 0.02:
            return None
        # DIALOGO/INSTANCIA no meio do equipar (visto 07/12/2026
        # 16:42:32): aborta a maquina — nao navegar numa tela que
        # nao e o inventario.
        if self.equipar_estado is not None and (
                v.get("dialogo") or v.get("instancia")):
            return self._equipar_abortar(
                agora_t, "dialogo/instancia abriu no meio — equipar depois", ia=ia)
        estado = self.equipar_estado
        if estado is None:
            self.equipar_estado = "abrir"
            self.equipar_desde = agora_t
            self.equipar_tentativas_abrir = 0
            self.equipar_tentou_teclado = False
            self.equipar_via_mouse = False
            self.equipar_mouse_falhou = False
            self.equipar_teclado_passo = None
            self.equipar_alvo_xy = None
            log("EQUIPAR: unico pego — abrindo inventario (View)")
            return ("EQUIPAR abrir inventario",
                    (0, 0, 0, 0, VIEW, 0, 0), 700)
        if agora_t - self.equipar_desde > 25.0:
            return self._equipar_abortar(agora_t, "timeout na maquina de equipar", ia=ia)
        if estado == "abrir":
            # View solto: o inventario deve estar aberto agora
            self.equipar_estado = "confirmar"
            self.equipar_desde = agora_t
            return ("EQUIPAR confirmar inventario",
                    (0, 0, 0, 0, 0, 0, 0), 400)
        if estado == "abrir_teclado":
            # Passo 1: B ja fechou o mapa (acao do tick anterior).
            # Passo 2: tecla I abre o inventario de verdade (modo
            # mouse). O teclado e pynput (self.teclado da IA).
            if self.equipar_teclado_passo is None:
                self.equipar_teclado_passo = "i"
                return ("EQUIPAR abrir com tecla I",
                        (0, 0, 0, 0, 0, 0, 0), 100)
            try:
                if ia is not None and getattr(ia, "teclado", None) is not None:
                    ia.teclado.press("i")
                    ia.teclado.release("i")
            except Exception:
                pass
            self.equipar_via_mouse = True
            self.equipar_estado = "confirmar"
            self.equipar_desde = agora_t
            log("EQUIPAR: tecla I pressionada — confirmando inventario")
            return ("EQUIPAR confirmar inventario (tecla I)",
                    (0, 0, 0, 0, 0, 0, 0), 400)
        if estado == "confirmar":
            # VIEW ABRIU MAPA, NAO INVENTARIO (07/12/2026 16:42:39,
            # print provou: "JOGO PAUSADO" + mapa aberto, HP 97%):
            # o botao de inventario do gamepad nao esta confirmado.
            # MOUSE/TECLADO (Joao, 07/12/2026 16:59): tenta 1x abrir
            # com a tecla I (open_inventory_panel=73, confirmado no
            # config do jogo) — o inventario abre em modo mouse e o
            # equipar usa o mouse virtual. Se ja tentou, aborta.
            if v.get("tela_pausa"):
                if not self.equipar_tentou_teclado and ia is not None \
                        and getattr(ia, "tecla_ok", False):
                    self.equipar_tentou_teclado = True
                    self.equipar_estado = "abrir_teclado"
                    self.equipar_desde = agora_t
                    self.equipar_teclado_passo = None
                    log("EQUIPAR: View abriu mapa — tentando abrir "
                        "inventario com a tecla I (mouse virtual)")
                    return ("EQUIPAR fechar mapa (B)",
                            (0, 0, 0, 0, B, 0, 0), 300)
                return self._equipar_abortar(
                    agora_t, "View abriu mapa/pausa (JOGO PAUSADO) — "
                             "botao de inventario nao confirmado", ia=ia)
            if not v.get("inventario_aberto"):
                self.equipar_tentativas_abrir += 1
                if self.equipar_tentativas_abrir >= 2:
                    return self._equipar_abortar(
                        agora_t, "inventario nao abriu (2 tentativas)", ia=ia)
                self.equipar_estado = "abrir"
                self.equipar_desde = agora_t
                log("EQUIPAR: inventario nao abriu — tentando View de novo")
                return ("EQUIPAR abrir inventario",
                        (0, 0, 0, 0, VIEW, 0, 0), 700)
            cel = v.get("item_unico_inventario")
            if cel is None:
                return self._equipar_abortar(
                    agora_t, "inventario aberto, mas item unico nao achado "
                             "na grade — nao equipar as cegas", ia=ia)
            self.equipar_alvo = (cel["col"], cel["row"], cel["grupo"])
            self.equipar_alvo_xy = (cel["x"], cel["y"])
            # vai para a origem (canto superior esquerdo) e depois ate
            # a celula: 4x cima + 4x esquerda, depois col x direita e
            # row x baixo (pulsos de 150 ms, um por decidir()).
            self.equipar_passos = ([DPAD_CIMA] * 4 + [DPAD_ESQ] * 4
                                   + [DPAD_DIR] * cel["col"]
                                   + [DPAD_BAIXO] * cel["row"])
            self.equipar_estado = "navegar"
            self.equipar_desde = agora_t
            log(f"EQUIPAR: item unico na grade col={cel['col']} "
                f"row={cel['row']} grupo={cel['grupo']}")
            return ("EQUIPAR indo ate o item",
                    (0, 0, 0, 0, 0, 0, 0), 200)
        if estado == "navegar":
            if self.equipar_passos:
                botao = self.equipar_passos.pop(0)
                return ("EQUIPAR indo ate o item",
                        (0, 0, 0, 0, botao, 0, 0), 150)
            self.equipar_estado = "verificar"
            self.equipar_desde = agora_t
            return ("EQUIPAR verificar item",
                    (0, 0, 0, 0, 0, 0, 0), 400)
        if estado == "verificar":
            cel = v.get("item_unico_inventario")
            _col, _row, grupo = self.equipar_alvo
            if cel is not None:
                grupo = cel["grupo"]
            equipar, motivo = self.comparar(
                self.TIERS["unico"], 0, grupo, bool(v.get("requisito_vermelho")))
            if not equipar:
                return self._equipar_abortar(agora_t, motivo, ia=ia)
            log(f"EQUIPAR: comparacao OK — {motivo}")
            self.equipar_estado = "equipar"
            self.equipar_desde = agora_t
            # MOUSE VIRTUAL: inventario aberto com a tecla I — o equipar
            # usa o botao direito do mouse no proximo passo; NAO aperta
            # o A aqui (o A do controle trocaria o modo de entrada).
            if self.equipar_via_mouse and ia is not None \
                    and getattr(ia, "mouse", None) is not None \
                    and ia.mouse.ativo:
                return ("EQUIPAR equipando (mouse)",
                        (0, 0, 0, 0, 0, 0, 0), 400)
            return ("EQUIPAR equipando (A)",
                    (0, 0, 0, 0, A, 0, 0), 300)
        if estado == "equipar":
            # MOUSE VIRTUAL: mover ate a celula e botao direito (o PoE 2
            # equipa com clique direito no inventario). Se o mouse
            # falhar, cai para o A do controle (1x) e depois fecha.
            if self.equipar_via_mouse and not self.equipar_mouse_falhou:
                ok = False
                if ia is not None and getattr(ia, "mouse", None) is not None \
                        and ia.mouse.ativo and self.equipar_alvo_xy is not None:
                    _mx, _my = self.equipar_alvo_xy
                    if ia.mouse.mover(_mx, _my) and ia.mouse.botao_direito():
                        ok = True
                        log("EQUIPAR: botao direito no item (mouse virtual) "
                            f"em ({_mx}, {_my})")
                if ok:
                    self.n_equipar_tentativas += 1
                    self.equipar_estado = "fechar"
                    self.equipar_desde = agora_t
                    return ("EQUIPAR fechar inventario",
                            (0, 0, 0, 0, B, 0, 0), 300)
                self.equipar_mouse_falhou = True
                log("EQUIPAR: mouse falhou — usando A do controle")
                return ("EQUIPAR equipando (A)",
                        (0, 0, 0, 0, A, 0, 0), 300)
            self.n_equipar_tentativas += 1
            self.equipar_estado = "fechar"
            self.equipar_desde = agora_t
            log("EQUIPAR: A pressionado no item — fechando inventario "
                "para confirmar no print depois")
            return ("EQUIPAR fechar inventario",
                    (0, 0, 0, 0, B, 0, 0), 300)
        if estado == "fechar":
            self.unico_para_equipar = False
            self.equipar_estado = None
            self.equipar_pendente = ("equipado (tentativa feita — "
                                     "confirmar no print antes/depois)")
            log("EQUIPAR: tentativa feita — ver print-equipar-*.jpg "
                "para confirmar se equipou")
            self._equipar_contar_tentativa(ia)
            return ("EQUIPAR feito — verificar print",
                    (0, 0, 0, 0, 0, 0, 0), 200)
        return self._equipar_abortar(agora_t, f"estado desconhecido {estado}", ia=ia)

    def _equipar_max_tentativas(self, ia):
        try:
            return int(ia.cfg["equipar"]["tentativas_por_rodada"])
        except Exception:
            return 1

    def _equipar_contar_tentativa(self, ia):
        """Conta 1 tentativa; bloqueia novas quando chega ao maximo
        da config (equipar.tentativas_por_rodada)."""
        total = self.n_equipar_tentativas + self.equipar_abortos
        if total >= self._equipar_max_tentativas(ia):
            self.equipar_tentado = True

    def _equipar_abortar(self, agora_t, motivo, ia=None):
        """Aborta a maquina de equipar com seguranca (fecha com B)."""
        self.equipar_abortos += 1
        self.unico_para_equipar = False
        self.equipar_estado = None
        self.equipar_pendente = f"nao equipado: {motivo}"
        log(f"EQUIPAR abortado: {motivo}")
        self._equipar_contar_tentativa(ia)
        return ("EQUIPAR abortado",
                (0, 0, 0, 0, B, 0, 0), 300)

    def aviso_talentos(self, v, agora_t):
        """Avisa (no log) quando ha ponto passivo disponivel."""
        if v.get("pontos_passivos") and (agora_t - self.ult_aviso_talentos) > 60.0:
            self.ult_aviso_talentos = agora_t
            ordem = "; ".join(f"{i + 1}. {nome}" for i, (nome, _) in
                              enumerate(self.TALENTOS_ORDEM))
            self.talentos_pendente = (
                f"PONTO PASSIVO disponivel — ordem recomendada: {ordem}. "
                "NAO aplicado sozinho: aguardando aprovacao do Joao.")
            log(f"TALENTOS: ponto passivo disponivel — {self.talentos_pendente}")
            return True
        return False


# ---------------------------------------------------------------- IA
class IAVisual:
    def __init__(self, modo, duracao, rumo, npc_nome=None, npc_acao="conversar"):
        self.modo = modo
        self.duracao = duracao
        self.rumo_base = rumo
        # CONFIG EDITAVEL (Joao, 07/12/2026 16:55): lida no inicio de
        # cada rodada de ia-config.json (ao lado do script). O Joao
        # edita os numeros e a proxima rodada ja usa — sem codigo.
        global CONFIG
        self.cfg, _cfg_origem, _cfg_alt = carregar_config()
        CONFIG = self.cfg
        log(f"CONFIG {_cfg_origem}: ia-config.json"
            + (f" — alterados: {', '.join(_cfg_alt)}" if _cfg_alt
               else " (valores padrao)"))
        self.rand = random.Random()
        self.visao = Visao()
        self.overlay = Overlay()
        # --- sabedoria (guias + wiki + videos) e movimentacao dedicada ---
        self.sabedoria = carregar_sabedoria()
        self.regra = "sabedoria carregada"
        # MISSAO (Joao, 07/12/2026 18:01): o rumo do explorar segue a
        # missao principal (o --rumo da linha de comando so vale se a
        # missao nao tiver rumo). O passo vem do arquivo salvo, salvo
        # se o Joao corrigiu em ia-config.json (missao.passo != 0).
        _passo_cfg = self.cfg.get("missao", {}).get("passo", 0)
        self.missao = Missao(passo_inicial=_passo_cfg if _passo_cfg else None)
        _rumo_missao = RUMOS.get(self.missao.rumo())
        if _rumo_missao is not None:
            rumo = _rumo_missao
            self.rumo_base = rumo
        log(f"MISSÃO: {self.missao.texto()} — {self.missao.atual()['detalhe']}")
        self.mov = Movimentacao(rumo)
        # Contadores por rodada (Joao, 07/12/2026 14:52): o Movimentacao
        # carrega os acumulados do JSON — o overlay mostrava desv=307
        # numa rodada de 43 s e parecia que eram todos na rodada. Zerar
        # aqui; o aprendizado (lado do desvio, setores punidos) fica no
        # arquivo e nao depende dos contadores.
        self.mov.n_desvios = 0
        self.mov.n_saltos = 0
        self.mov.n_recuos = 0
        # --- NPC (so quando --npc e passado; padrao desligado) ---
        self.npc = DialogoNPC(npc_nome, npc_acao) if npc_nome else None
        # --- equipamento/talentos (leitura por cor; nao equipa sozinho) ---
        self.equip = Equipamento(self.sabedoria)
        # --- MODO HISTORIA (Joao, 07/12/2026 22:49): historia acima
        # de farm. Quando ligado, a IA segue o marcador da missao e
        # nao para para item comum no caminho (so unico/gema).
        self.modo_historia = bool(self.cfg.get("geral", {}).get(
            "modo_historia", True))
        _hist = self.missao.progresso_historia()
        log(f"HISTÓRIA: {_hist['pct']}% (Ato {_hist['ato']} "
            f"{_hist['ato_pct']}% — passo {_hist['passo']}/{_hist['total_passos']}) "
            "— modo historia: farm so no caminho")
        # --- interagiveis: baus/objetos/waypoint (Joao, 07/12/2026 18:57) ---
        self.interag = Interagiveis(self.cfg.get("interagiveis", {}))
        # --- viagem por waypoint (Joao, 07/12/2026 19:04; foco 23:44) ---
        self.viagem = ViagemWaypoint(modo_historia=self.modo_historia,
                                     cfg=self.cfg)
        # MAPA DO DESERTO (08/12/2026): se a missao salva diz que ele
        # ja esta na Caravana, a viagem ja sabe que o painel de la e
        # o Mapa do Deserto (mesa), nao o de waypoints.
        self.viagem.na_caravana = bool(self.missao.na_caravana)
        # OCR (08/12/2026 — frente 3): tesseract fora do tick; a IA
        # enfileira pedidos e colhe resultados em _ocr_tick (rodar).
        self.ocr = OCR(ativo=bool(
            self.cfg.get("ocr", {}).get("ativado", True)))
        self._ult_ocr_missao = 0.0
        self._pedir_ocr_zona = False
        if self.ocr.disponivel:
            log(f"OCR ativo: tesseract em {self.ocr.bin} — rotulo de "
                "item (runa x unico), rastreador de missoes e banner "
                "da zona, fora do tick")
        else:
            log("OCR indisponivel (tesseract nao instalado) — jogando "
                "so por cor; instalar: winget install "
                "UB-Mannheim.TesseractOCR")
        # --- autoavaliacao: resumo da rodada anterior (base de comparacao) ---
        self.resumo_anterior = None
        try:
            if RESUMO.exists():
                self.resumo_anterior = json.loads(
                    RESUMO.read_text(encoding="utf-8"))
        except Exception:
            self.resumo_anterior = None
        self.ult_morte_info = {}
        self.n_tela_escura_60 = 0
        # --- missoes secundarias: a do mapa atual e a prioridade ---
        # (Vale dos Titas = A Crown of Stone; Joao, 07/12/2026 18:59:
        # terminar a missao desse mapa logo para ir para a proxima).
        self.secundaria = self.missao.secundaria_ativa()
        log(f"SECUNDARIA: {self.missao.texto_secundaria()}")
        log("WAYPOINT: sabe reviver no checkpoint (feeder externo), "
            "entrar zona nova (instancia A), abrir painel do waypoint "
            "(prompt A), andar ate o waypoint (marcador AZUL) e viajar "
            "para o destino com pin calibrado (mouse/D-pad); sem pin "
            "calibrado, abre e fecha com B")
        # MOUSE VIRTUAL (Joao, 07/12/2026 16:59): ativo na rodada para
        # menus/inventario; comandos editaveis em ia-config.json.
        self.mouse = MouseVirtual(self.cfg)
        if self.mouse.ativo:
            _cmds = [c for c, v in self.mouse.comandos.items() if v]
            log(f"MOUSE VIRTUAL ativo: {', '.join(_cmds) or 'nenhum comando'} "
                "— menus/inventario (nunca move o personagem)")
        else:
            log("MOUSE VIRTUAL desativado (config ou pynput indisponivel)")
        self.combo_passo = 0
        self.combo_inimigo_desde = 0.0
        self.recuo_ate = 0.0
        self.menu_desde = None
        self.menu_aviso = False
        self.menu_fechou = False
        self.hp_ant_raw = 1.0
        self.primeira_leitura = True
        self.cont_dano_leve = 0
        self.cont_queda = 0
        # --- hostilidade (Joao: inimigo e quem ataca) ---
        self.ult_mov_pos = None
        self.aproximacao_agressiva = False
        self.ult_dano_leve = 0.0
        self.ult_inimigo_real_visto = 0.0
        try:
            from pynput.keyboard import Controller as KB
            self.teclado = KB()
            self.tecla_ok = True
        except Exception:
            self.teclado = None
            self.tecla_ok = False
        self.inicio = time.time()
        # SAIR DO CHECKPOINT (Joao, 07/12/2026 22:45): toda rodada
        # comeca no checkpoint (revive/login) e o chefe (gigante de
        # fogo) ronda ali — as mortes 15 e 16 do dia foram reviver e
        # ficar farmando no mesmo lugar. O prazo e armado no rodar()
        # (saida_checkpoint_s da config, padrao 20 s); enquanto vale,
        # o decidir() pula bau/item/equipar e so anda no rumo da
        # missao. Combate, frasco e fuga continuam ativos.
        self.sair_checkpoint_ate = 0.0
        self._saida_checkpoint_logada = False
        # ATUALIZACAO 3 MIN (Joao, 07/12/2026 22:52)
        self.ult_atualizacao = 0.0
        self._snap_3min = None
        self._forcar_reavaliar = False
        self.hp_suave = 1.0
        self.hp_ant = 1.0
        self.ult_dano = 0.0
        self.frasco_suprimido_ate = 0.0
        self.frasco_hp_antes = None
        self.frasco_sem_efeito = 0
        self.frasco_aguardando_efeito_ate = 0.0
        # Guarda de eficacia do frasco de MANA (Joao, 07/12/2026 16:15):
        # a de vida ja tinha (3x sem efeito -> suprime 60 s); a de mana
        # NAO tinha — na rodada das 16:08 ele bebeu mana a cada 2,5 s
        # por ~2 min com a mana travada em 0% (frasco vazio/sem carga),
        # sem nunca subir. Mesma guarda: 3x sem efeito -> suprime 60 s.
        self.frasco_mana_antes = None
        self.frasco_mana_sem_efeito = 0
        self.frasco_mana_aguardando_efeito_ate = 0.0
        self.frasco_mana_suprimido_ate = 0.0
        self.ult_frasco_vida = 0.0
        self.ult_frasco_mana = 0.0
        self.cont_vida_baixa = 0
        self.cont_mana_baixa = 0
        self.hp_zero_ticks = 0
        self.travado_desde = None
        self.desviar_ate = 0.0
        self.dir_desvio = (0, 0)
        self.ult_veer = 0.0  # desvio antecipado de parede (45°)
        # PRECISAO (Joao, 07/12/2026 16:54): o desvio antecipado
        # disparava num UNICO frame com parede/aviso — 1 frame ruidoso
        # ja desviava. Exige 2 leituras seguidas com parede/aviso.
        self.cont_parede = 0
        # --- 3 acoes novas (Joao, 07/12/2026): DESVIAR ANTECIPADO,
        # SAIR DO CANTO, PARAR E REAVALIAR ---
        self.reavaliando = False
        self.dir_reavaliar = (0, 0)
        self.ult_veers = []
        # ANTI-REPETICAO (08/12/2026 — 53 travadas em 532 s): o
        # reavaliar sempre pegava a melhor abertura — e na mesma
        # posicao travada a abertura e a mesma, entao repetia o eixo
        # (0,19000) <-> (0,-19000). Guarda as ultimas direcoes
        # tentadas (dir, quando) e pula as parecidas (<90°) por 120 s.
        self.ultimos_reavaliar = []
        self.veer_ativo = False
        self.veer_ate = 0.0
        self.sair_canto = False
        self.lado_desvio = 1
        self.travadas = 0
        self.ult_foco = 0.0
        self.ult_salto = 0.0
        self.ult_sweep = 0.0
        self.ult_inimigo_visto = 0.0
        # --- EXPLORAR x ATACAR (Joao, 07/12/2026 14:23): maquina de estados
        # explicita dentro do JOGAR. Em EXPLORAR ele SO anda/explora e NAO
        # ataca nada, nem inimigo aparente. So sai de EXPLORAR para ATACAR
        # com inimigo CONFIRMADO (barra vermelha, dano no HP, aproximacao
        # agressiva); sem hostil, volta para EXPLORAR na hora, sem carencia.
        self.em_explorar = True
        self.ult_hostil_visto = 0.0
        # --- ESTABILIZACAO DO SENSOR DE INIMIGOS (Joao, 07/12/2026 16:12):
        # A barra vermelha some/aparece entre frames (inimigo se move,
        # ataca, some atras de efeito/parede, ou sai do tamanho esperado
        # 8-90 x 2-9 px) e o overlay piscava SIM/NAO a cada tick (~65 ms).
        # Histerese/debounce: so liga com 2 leituras seguidas de barra
        # confirmada e so desliga depois de 2,5 s sem barra. Enquanto
        # travado, o overlay mostra a ultima posicao confirmada (nao
        # some no gap de 1 frame). So ataca com barra confirmada.
        self.inimigo_estavel = None
        self.cont_barra_seg = 0
        self.ult_barra_vista = 0.0
        self.n_trocas_inimigo = 0  # trocas SIM<->NAO por rodada (diagnostico)
        # PRECISAO (Joao, 07/12/2026 22:51): sinais visiveis mas nao
        # confirmados que o sensor rejeitou (barra que pulou, movimento
        # isolado). Junto com ataques_sem_inimigo forma a precisao.
        self.n_sensor_rejeitado = 0
        self._hostil_estavel_ant = False
        # --- BARRA ESTAVEL NA MESMA POSICAO (Joao, 07/12/2026 16:31) ---
        # Fragmento de pedra vermelha muda de lugar a cada frame (a
        # camera anda); barra de inimigo de verdade move-se devagar.
        # So conta para o latch se a barra estiver a <= 80 px da ultima
        # vista na mesma posicao; senao o contador recomeca do zero.
        self._barra_ult_pos = None
        self._barra_estavel_cont = 0
        # --- REVIDAR (Joao, 07/12/2026 16:31): apanhando de inimigo
        # confirmado, bate de volta (combo imediato, B4). So com HP>=50%.
        self.n_revidar = 0
        # --- FOCO NO COMBO (Joao, 07/12/2026 16:34): durante o combo
        # Y->RB->X a IA nao interrompe para explorar, desviar ou trocar
        # de alvo — foca so em atacar ate o combo terminar ou o inimigo
        # morrer/sumir. Excecao: rajada forte ou HP critico (sobrevivencia
        # acima de tudo) quebram o foco. _combo_lock_alvo guarda a posicao
        # do alvo travado (nao troca de alvo no meio do combo).
        self._combo_lock = False
        self._combo_lock_alvo = None
        # --- CHEFE (Joao, 07/12/2026 14:44): nao desviar do chefe,
        # aprimorar a batalha. Barra larga no topo = chefe ativo (latch
        # 3 s). Apos rajada, afastar 4 s sem atacar (nao voltar em 1,5 s
        # como antes — foi o que matou 3x). Janela de ataque curta: 1
        # ciclo de combo e respirar 2 s de lado com escudo.
        self.chefe_ativo = False
        self.chefe_visto_ate = 0.0
        self.ult_rajada = 0.0
        self.ult_rajada_pct = 0.0  # SENSORES: ultima rajada (% de HP num tick)
        # CONFIRMACAO BINARIA DE RAJADA (Joao, 08/12/2026 — "RAJ -81%"
        # suspeito): 1 tick sozinho pode ser leitura errada do orbe
        # (o orbe pisca e o HP le ~0 por 1 frame). A rajada so vira
        # SIM no tick SEGUINTE, se o HP continuar baixo. _rajada_
        # suspeita = (hp_antes_da_queda, queda, quando) ou None.
        self._rajada_suspeita = None
        self.n_rajada_falsa = 0  # leituras falsas descartadas (metrica)
        self.afastar_chefe_ate = 0.0
        self.frasco_urgente = False
        # --- ATAQUE SEM PARAR (Joao, 07/12/2026 14:52): pausa entre
        # combos (0,8 s) e contadores de diagnostico por fonte do combo.
        self.prox_combo_ate = 0.0
        self.ult_ciclo_fim = 0.0  # fim do ultimo ciclo Y->RB->X (janela de ataque)
        self.multi_ativo = False  # >= 2 inimigos confirmados perto (AoE)
        self.n_inimigos = 0  # barras validas perto neste tick (visao)
        self.n_multi = 0  # ciclos de combo em modo multi-inimigo
        self.b5_passo = 0  # ciclo B5: 0=rolar, 1=Y, 2=RB
        self.n_b5 = 0  # ciclos B5 (rolar+atacar) completos
        self.n_combo_barra = 0
        self.n_combo_mov = 0
        # --- RECUPERAR LONGE (Joao, 07/12/2026 14:56): HP < 35% foge
        # para longe e so volta com HP >= 70% e 4 s sem dano.
        self.recuperar_desde = None
        self.ult_jitter = 0.0
        self.jitter = (0, 0)
        self.dir_atual = rumo
        self.acao = ("INICIANDO", (0, 0, 0, 0, 0, 0, 0), 0.0)
        self.acao_fim = 0.0
        self.fila_ataque = []
        self.tempos = []
        self._ms_p95_cache = 0.0
        self._ult_p95 = 0.0
        self.n_decisoes = 0
        self.n_ataques = 0
        # EQUILIBRIO ATAQUE x DEFESA (Joao, 07/12/2026 17:55 — "defende
        # mais do que ataca"): conta os ticks gastos em cada estado,
        # para medir a proporcao ao vivo (status.json/resumo).
        self.n_tick_ataque = 0  # ticks em passo de combo (Y/RB/X, B5)
        self.n_tick_afastar = 0  # ticks afastado com escudo (RT)
        self.n_tick_explorar = 0  # ticks andando/explorando sem lutar
        # GUIA DE MOVIMENTACAO (Joao, 07/12/2026 18:11): desviar de
        # projetil (passo lateral com dano a distancia) e passos laterais
        # entre combos (padrao ataca -> move -> ataca).
        self.n_desviar_projetil = 0
        self.n_passos_laterais = 0
        self.n_rolar_atraves = 0  # rajadas com chefe colado: rolou de lado (flanco)
        # EXECUCAO HUMANA (guia IA jogos complexos, 08/12/2026): rng
        # proprio (seedavel nos testes); reacao = espera antes do 1o
        # golpe num inimigo novo; epoca = volta completa de treino
        # (1 rodada = 1 epoca — o "treino" e jogar + ajustar).
        self._rng = random.Random()
        self._reacao_ate = 0.0
        # CORRECOES BINARIAS (08/12/2026): os 9 SIM/NAO do tick
        # (ver decisoes_binarias) — calculado em decidir() a cada
        # tick; aqui so o valor inicial (tudo NAO).
        self.binario = {"inimigo": False, "chefe": False, "perigo": False,
                        "critico": False, "pode_interagir": False,
                        "travado": False, "chefe_colado": False,
                        "pode_atacar": False, "deve_fugir": False}
        self._seq_var = []  # sequencia variavel atual (aproximar/atacar/recuar)
        self._seq_var_idx = 0
        self.epoca = 0
        # CONFIANCA (glossario IA + confianca-06.py): deteccoes
        # confirmadas (para a precisao de deteccao) e a confianca
        # da deteccao atual (vai para o overlay, linha Sensores).
        self.n_deteccao_confirmada = 0
        self.confianca_atual = 0.0
        self.n_ataques_sem_inimigo = 0  # tentativas de ataque sem inimigo confirmado (tem que ficar 0)
        self.n_frascos = 0
        self.n_recuos = 0
        self.n_desvios = 0
        self.mortes = 0
        self.hp_min = 1.0
        self.ult_log = 0.0
        self.ult_status = 0.0
        self.parou = ""
        self.critico_desde = None
        self.pausado_desde = None
        self.despausou = False
        self.escuro_desde = None
        self._escuro_painel_desde = None  # FIX 08/12/2026 (rodada 17):
        # inicio do episodio escuro com painel aberto (cap de 120 s)
        self._viagem_escuro_desde = None  # loading apos viagem por waypoint
        self._viagem_loading = False  # FIX 08/12/2026: algum frame
        # escuro da viagem foi escuro de verdade (loading, nao orbes)
        self.ult_despausar = 0.0
        self.dialogo_desde = None
        self.fechou_dialogo = False
        # --- Gerenciador de Instancia (saida de zona): entrar com A ---
        # O dialogo NAO aceita input enquanto uma janela powershell
        # (de tarefa agendada) segura o primeiro plano — por isso o A
        # das 12:41:32 nao entrou. A IA refoca o jogo (trazer_jogo)
        # imediatamente antes de apertar A.
        # CORRECAO (07/12/2026 14:10): o limite de 3 tentativas travava
        # a IA para sempre em "INSTANCIA — entrar" sem apertar nada
        # (rodada das 13:45: 3x A sem entrar + loop infinito). Agora
        # tenta A a cada 5 s SEM limite enquanto o dialogo persistir
        # (ele fecha sozinho ao entrar), com trava de 3 s cobrindo
        # piscadas do detector entre INSTANCIA e LEITURA invalida.
        self.instancia_desde = None
        self.tentativas_instancia = 0
        self.ult_tentativa_instancia = 0.0
        self.instancia_latch_ate = 0.0
        # cooldown anti-loop: apos fechar um dialogo, ignora deteccao por
        # 10 s (o detector pisca perto do vagao/praca e travava o jogo)
        self.ult_fechou_dialogo = 0.0
        self.ult_reconectar = 0.0

    # -- APRENDIZADO POS-MORTE (Joao, 07/12/2026 19:05 + 19:06) --
    # A cada morte a IA identifica o erro EXATO (onde errou, qual
    # decisao) e corrige os comandos na hora, dentro de limites:
    #   rajada (>=10% num tick nos ultimos 10 s) -> afastar apos
    #     rajada +0,5 s ATE O TETO da defesa curta (2,5 s / 1,0 s —
    #     nunca acima: alem disso a defesa se renova sem fim) e
    #     frasco de vida contra chefe +2% (max 90% — 08/12/2026: o
    #     teto 95% fazia o frasco sair aos 94% HP, em spam);
    #   chefe ativo -> limiar de RECUPERAR LONGE contra chefe +5%;
    #   canto/travado (>=3 travadas) -> setor punido x2 e lado da
    #     parede invertido (abracar o outro lado);
    #   dano acumulado -> nada muda (nao ha erro de comando claro).
    # O registro vai para ia-visual-aprendizado-mortes.json (max 20
    # mortes) e para o resumo da rodada. A pontuacao PySC2 ja pune
    # a morte com -10 — aqui a IA APRENDE com ela, nao so conta.
    def _avancar_rotacao_chefe(self):
        """Avanca a rotacao contra o chefe (T1->T2->T3->T1) e devolve
        o texto do ajuste para o log/historico de mortes."""
        _c = self.cfg["combo"]
        _novo = (int(_c.get("indice_chefe", 0) or 0) + 1) % len(
            self.SEQUENCIAS_CHEFE)
        _c["indice_chefe"] = _novo
        return (f" + rotacao chefe -> T{_novo + 1} "
                f"({' -> '.join(self.SEQUENCIAS_CHEFE[_novo])})")

    def registrar_morte(self, v, agora_t):
        # PERSISTIR (Joao, 07/12/2026 23:46 — "respostas atrasadas"):
        # o ajuste pos-morte morria com o processo (so memoria).
        # `mudou` marca os ramos que ajustaram a config — no fim,
        # salvar_config() grava no arquivo (vale na proxima rodada).
        mudou = False
        if (agora_t - self.ult_rajada) < 10.0 and self.ult_rajada_pct >= 0.10:
            causa = (f"rajada -{self.ult_rajada_pct * 100:.0f}% num tick "
                     f"({'chefe' if self.chefe_ativo else 'fora da tela'})")
            erro = "voltou a atacar cedo demais apos a rajada / frasco tardio"
            # TAXA DE APRENDIZADO (glossario IA, 08/12/2026): o passo
            # do ajuste e multiplicado pela taxa (1.0 = passo atual:
            # afastar +0,5 s, frasco +2%). Taxa alta demais oscila e
            # nao aprende bem; baixa demais aprende devagar.
            _tx = float(self.cfg.get("aprendizado", {}).get(
                "taxa", 1.0) or 1.0)
            _s = self.cfg["sobrevivencia"]
            # TETO DA DEFESA CURTA (Joao, 08/12/2026 — "deixar o
            # projeto excelente"): o teto antigo (5,0 s / 3,0 s)
            # deixava o aprendizado empurrar o afastar para cima a
            # cada morte — o config chegou a 3,0 s / 1,5 s e quebrou
            # os 2 testes de defesa curta. Pior: acima de 2,5 s /
            # 1,0 s volta o problema da rodada das 18:27 (07/12): o
            # chefe da rajada a cada 2-3 s, a defesa se renova sem
            # parar e o ataque quase nao acontece (43 ataques em
            # 225 s). O teto agora e o valor afinado da defesa curta
            # (2,5 s / 1,0 s); a alavanca de sobrevivencia apos
            # rajada e o frasco (abaixo, +2% ate 90%), nao recuar
            # mais tempo.
            _s["afastar_chefe_s"] = min(2.5, _s["afastar_chefe_s"] + 0.5 * _tx)
            _s["afastar_chefe_hp_alto_s"] = min(
                1.0, _s["afastar_chefe_hp_alto_s"] + 0.5 * _tx)
            _f = self.cfg["frascos"]
            _f["hp_vida_chefe"] = min(0.90, _f["hp_vida_chefe"] + 0.02 * _tx)
            ajuste = (f"afastar apos rajada {_s['afastar_chefe_s']:.1f}s, "
                      f"frasco vida chefe {_f['hp_vida_chefe'] * 100:.0f}%")
            # ROTACAO CONTRA CHEFE (Joao, 08/12/2026): morreu para o
            # chefe — a proxima tentativa usa outra rotacao (T1->T2->T3).
            if self.chefe_ativo:
                ajuste += self._avancar_rotacao_chefe()
            mudou = True
        elif self.chefe_ativo:
            causa = "chefe (sem rajada registrada nos ultimos 10 s)"
            erro = "re-engajou o chefe com HP/mana baixos"
            _tx = float(self.cfg.get("aprendizado", {}).get(
                "taxa", 1.0) or 1.0)
            _s = self.cfg["sobrevivencia"]
            _s["hp_recuperar_chefe"] = min(0.80, _s["hp_recuperar_chefe"] + 0.05 * _tx)
            ajuste = (f"RECUPERAR LONGE contra chefe "
                      f"{_s['hp_recuperar_chefe'] * 100:.0f}%")
            ajuste += self._avancar_rotacao_chefe()
            mudou = True
        elif self.travadas >= 3:
            causa = f"canto/travado ({self.travadas} travadas na rodada)"
            erro = "ficou batendo na mesma parede/canto"
            _m = self.cfg["movimento"]
            _m["setor_punido_s"] = min(300, _m["setor_punido_s"] * 2)
            self.mov.lado_parede = -self.mov.lado_parede
            ajuste = (f"setor punido {_m['setor_punido_s']}s, "
                      "lado da parede invertido")
            mudou = True
        else:
            causa = "dano acumulado / fora da tela (sem rajada nem chefe)"
            erro = "sem erro de comando claro — ponto fraco raio 1%"
            ajuste = "nenhum (manter config; prioridade: resistencia a raio)"
        info = {"hora": agora(), "causa": causa, "erro": erro,
                "ajuste": ajuste, "hp_min_pct": round(self.hp_min * 100, 1),
                "travadas": self.travadas,
                "chefe": bool(self.chefe_ativo),
                "zona": self.missao.atual()["zona"],
                "missao": self.missao.texto(),
                "secundaria": self.missao.texto_secundaria(),
                "acao": self.acao[0] if isinstance(self.acao, tuple) else str(self.acao)}
        self.ult_morte_info = info
        log(f"APRENDIZADO POS-MORTE: {causa} — erro: {erro} — ajuste: {ajuste}")
        try:
            _arq = MUSE / "ia-visual-poe2" / "ia-visual-aprendizado-mortes.json"
            _hist = []
            if _arq.exists():
                _hist = json.loads(_arq.read_text(encoding="utf-8"))
            _hist.append(info)
            _arq.write_text(json.dumps(_hist[-20:], ensure_ascii=False, indent=2),
                            encoding="utf-8")
        except Exception:
            pass
        if mudou:
            if salvar_config(self.cfg):
                log("APRENDIZADO PERSISTIDO: ia-config.json atualizado "
                    "com o ajuste pos-morte (vale na proxima rodada)")

    # -- AUTOAVALIACAO (Joao, 07/12/2026 19:06) --
    # A cada melhoria a IA se avalia: compara ESTA rodada com a
    # anterior (resumo salvo) em ataques/min, mortes, travadas,
    # ataques sem inimigo, HP minimo e pontos PySC2. So considera
    # a melhoria VALIDA se os pontos subiram E as mortes nao
    # subiram; se piorou, o veredito diz e o ajuste fica registrado
    # para a proxima rodada (a IA nao reverte codigo sozinha — a
    # reversao e decisao do Joao/agente, com os numeros na mao).
    def avaliar_rodada(self):
        ant = self.resumo_anterior or {}
        dur_min = max(0.1, (time.time() - self.inicio) / 60.0)
        cur = {"ataques_por_min": round(self.n_ataques / dur_min, 1),
               "mortes": self.mortes, "travadas": self.travadas,
               "ataques_sem_inimigo": self.n_ataques_sem_inimigo,
               "hp_min_pct": round(self.hp_min * 100, 1),
               "pontos": self.calcular_pontos()}
        if not ant:
            return {"veredito_geral": "PRIMEIRA RODADA (sem base de comparacao)",
                    "metricas": cur}
        def _cmp(nome, antes, depois, maior_melhor):
            if antes == depois:
                return "igual"
            melhor = (depois > antes) if maior_melhor else (depois < antes)
            return "melhorou" if melhor else "piorou"
        aval = {
            "ataques_por_min": {"antes": ant.get("ataques_por_min"),
                                "depois": cur["ataques_por_min"],
                                "veredito": _cmp("apm", ant.get("ataques_por_min", 0),
                                                 cur["ataques_por_min"], True)},
            "mortes": {"antes": ant.get("mortes"),
                       "depois": cur["mortes"],
                       "veredito": _cmp("mortes", ant.get("mortes", 0),
                                        cur["mortes"], False)},
            "travadas": {"antes": ant.get("travadas"),
                         "depois": cur["travadas"],
                         "veredito": _cmp("travadas", ant.get("travadas", 0),
                                          cur["travadas"], False)},
            "ataques_sem_inimigo": {"antes": ant.get("ataques_sem_inimigo"),
                                    "depois": cur["ataques_sem_inimigo"],
                                    "veredito": _cmp("asi", ant.get("ataques_sem_inimigo", 0),
                                                     cur["ataques_sem_inimigo"], False)},
            "hp_min_pct": {"antes": ant.get("hp_min_pct"),
                           "depois": cur["hp_min_pct"],
                           "veredito": _cmp("hpmin", ant.get("hp_min_pct", 0),
                                            cur["hp_min_pct"], True)},
            "pontos": {"antes": ant.get("pontos"),
                       "depois": cur["pontos"],
                       "veredito": _cmp("pontos", ant.get("pontos", 0),
                                        cur["pontos"], True)},
        }
        if (cur["pontos"] > (ant.get("pontos") or 0)
                and cur["mortes"] <= (ant.get("mortes") or 0)):
            geral = "MELHORIA VALIDA (pontos subiram, mortes nao subiram)"
        elif cur["pontos"] < (ant.get("pontos") or 0):
            geral = "PIOROU (pontos cairam) — revisar o ultimo ajuste"
        else:
            geral = "SEM MELHORA (pontos iguais/parecidos)"
        log(f"AUTOAVALIACAO: {geral} — ataques/min {ant.get('ataques_por_min')}->"
            f"{cur['ataques_por_min']}, mortes {ant.get('mortes')}->"
            f"{cur['mortes']}, travadas {ant.get('travadas')}->"
            f"{cur['travadas']}, pontos {ant.get('pontos')}->{cur['pontos']}")
        return {"veredito_geral": geral, "metricas": aval,
                "ataques_por_min": cur["ataques_por_min"]}

    def _ocr_tick(self, img, v, agora_t):
        """OCR fora do tick: colhe resultados prontos e enfileira novos
        pedidos (rotulo do item, rastreador de missoes, banner da zona).
        Nunca bloqueia — o tesseract roda na thread do OCR; o tick
        continua a 60-80 ms. Sem tesseract, nao faz nada (avisa 1x)."""
        try:
            ocr = getattr(self, "ocr", None)
            if ocr is None or not ocr.disponivel:
                if ocr is not None and not ocr._avisado:
                    ocr._avisado = True
                    log("OCR indisponivel (tesseract nao instalado) — "
                        "jogando so por cor (runa = unico ate instalar)")
                return
            for chave, texto in ocr.coletar():
                if chave.startswith("item:"):
                    try:
                        _cx, _cy = chave[5:].split(",")
                        _cel = (int(_cx), int(_cy))
                    except Exception:
                        continue
                    if texto:
                        self.equip.rotulos_ocr[_cel] = texto
                        log(f"OCR rotulo {_cel}: {texto!r}")
                elif chave == "missao":
                    if texto:
                        log("OCR MISSAO (rastreador): "
                            f"{texto[:200]!r}")
                elif chave == "zona":
                    if texto:
                        log(f"OCR ZONA (banner): {texto[:80]!r}")
            _item = v.get("item_chao")
            if _item is not None and _item.get("tier") == "unico":
                _cel = (int(_item["x"]) // 120, int(_item["y"]) // 120)
                if _cel not in self.equip.rotulos_ocr:
                    x0 = max(0, int(_item["x"]) - 110)
                    x1 = min(1440, int(_item["x"]) + 110)
                    y0 = max(0, int(_item["y"]) - 16)
                    y1 = min(900, int(_item["y"]) + 16)
                    ocr.solicitar(f"item:{_cel[0]},{_cel[1]}",
                                  img[y0:y1, x0:x1])
            if (agora_t - self._ult_ocr_missao) >= float(
                    self.cfg.get("ocr", {}).get("intervalo_missao_s",
                                                180) or 180):
                self._ult_ocr_missao = agora_t
                ocr.solicitar("missao", img[230:570, 1100:1440], psm=6)
            if getattr(self, "_pedir_ocr_zona", False):
                self._pedir_ocr_zona = False
                ocr.solicitar("zona", img[125:175, 590:860])
        except Exception:
            pass

    def confirmar_viagem(self, v, agora_t):
        """Confirma viagem por waypoint: o painel fechou apos o
        clique/A de navegacao (viagem_aguardando) + veio a tela de
        carregamento (escura >= 2 s) + um frame vivo de novo
        (HP > 50%) = chegou no destino. Avanca o passo da missao
        para a zona do destino. Sem confirmacao em 60 s, desiste sem
        avancar (o agente verifica no print). A tela de loading nao
        e confundida com morte: morte tem HP ~0 COM mana; loading
        tem HP e mana ~0 juntos (ver decidir, "leitura invalida")."""
        vg = self.viagem
        if vg.navegando is not None and not v.get("dialogo"):
            # painel fechou no meio da navegacao: o clique/A viajou
            # (ou o painel fechou sozinho) — aguardar o loading.
            vg.viagem_aguardando = vg.navegando["destino"]
            vg.viagem_desde = agora_t
            vg.navegando = None
            log(f"VIAGEM: painel fechou apos navegar para "
                f"{vg.viagem_aguardando} — aguardando tela de carregamento")
        if vg.viagem_aguardando is None:
            return
        hp = v.get("hp", 1.0)
        mana = v.get("mana", 1.0)
        if hp <= 0.02 and mana <= 0.05:
            if self._viagem_escuro_desde is None:
                self._viagem_escuro_desde = agora_t
            # FIX 08/12/2026 (rodadas 9 e 17): orbes escuros NAO sao
            # loading — painel/inventario tambem escurece os orbes com
            # o mundo claro. Loading de verdade e a tela quase preta
            # (media_geral < 55). So marca loading se algum frame
            # escuro for escuro de verdade; sem isso a chegada NAO
            # confirma (verificar no print).
            if (v.get("media_geral") is not None
                    and v["media_geral"] < 55):
                self._viagem_loading = True
            return
        if hp > 0.5 and self._viagem_escuro_desde is not None:
            escuro_s = agora_t - self._viagem_escuro_desde
            _loading = bool(getattr(self, "_viagem_loading", False))
            self._viagem_loading = False
            self._viagem_escuro_desde = None
            destino = vg.viagem_aguardando
            vg.viagem_aguardando = None
            if escuro_s >= 2.0 and _loading:
                if destino == "Caravana Ardura":
                    # a Caravana nao e passo da missao: marca que o
                    # painel daqui e o Mapa do Deserto (mesa) e o
                    # proximo destino e Keth por ele.
                    self.missao.chegar_caravana()
                    vg.na_caravana = True
                    log(f"VIAGEM: chegou na Caravana Ardura (loading "
                        f"{escuro_s:.0f}s) — procurar a mesa do Mapa "
                        f"do Deserto para Keth")
                    self._pedir_ocr_zona = True
                else:
                    novo = self.missao.avancar_para_zona(destino)
                    if destino == "Keth":
                        vg.na_caravana = False
                    log(f"VIAGEM: chegou em {destino} (loading {escuro_s:.0f}s) — "
                        f"{novo or 'passo da missao nao mudou'}")
                    self._pedir_ocr_zona = True
            else:
                log(f"VIAGEM: painel fechou mas sem loading real "
                    f"({escuro_s:.1f}s, tela_escura={_loading}) — chegada em "
                    f"{destino} NAO confirmada (verificar no print)")
            return
        if (agora_t - vg.viagem_desde) > 60.0:
            log(f"VIAGEM: sem confirmacao em 60 s para "
                f"{vg.viagem_aguardando} — passo da missao nao avancado "
                "(verificar no print)")
            vg.viagem_aguardando = None
            self._viagem_escuro_desde = None
            self._viagem_loading = False

    # -- acoes com duracao --
    def definir_acao(self, rotulo, estado, dur_ms):
        self.acao = (rotulo, estado, dur_ms)
        self.acao_fim = time.time() + dur_ms / 1000.0

    # beber() por teclado foi removido (13:40): a tecla "1" troca o
    # modo de entrada para teclado e o analogico para de andar. Os
    # frascos agora vao pelo D-pad (cima = vida, direita = mana),
    # direto no estado do controle, sem teclado.

    def parar(self, motivo):
        self.parou = motivo
        log(f"PARANDO: {motivo}")
        zerar()

    def _iniciar_reavaliar(self, v, agora_t, motivo):
        """PARAR E REAVALIAR: para 2 s, le as 4 direcoes (abertura) e
        escolhe a mais livre como rumo novo por 20 s, em vez de andar
        sem rumo. Retorna a acao de parada ou None (sem dado)."""
        abert = v.get("abertura") or []
        if not abert:
            return None
        # ANTI-REPETICAO: pula direcoes parecidas (<90°) com as
        # tentadas ha <120 s (o bolso e o mesmo — a melhor abertura
        # repetida nao tirou de la). Se todas foram tentadas, pega a
        # PIOR (eixo diferente) em vez de repetir a melhor.
        recentes = [(d, t) for (d, t) in self.ultimos_reavaliar
                    if (agora_t - t) < 120.0]
        self.ultimos_reavaliar = recentes
        escolha = None
        for _score, _dir in abert:
            _ok = True
            for _d, _t in recentes:
                _a1 = math.atan2(_dir[1], _dir[0])
                _a2 = math.atan2(_d[1], _d[0])
                _dif = abs((_a1 - _a2 + math.pi) % (2 * math.pi) - math.pi)
                if _dif < math.pi / 2:
                    _ok = False
                    break
            if _ok:
                escolha = (_score, _dir)
                break
        if escolha is None:
            escolha = abert[-1]
        score, (alx, aly) = escolha
        self.ultimos_reavaliar.append(((alx, aly), agora_t))
        self.ultimos_reavaliar = self.ultimos_reavaliar[-4:]
        self.reavaliando = True
        self.dir_reavaliar = (alx, aly)
        self.mov.travadas_seguidas = 0
        self.ult_veers = []
        self.travado_desde = None
        self.regra = "PARAR E REAVALIAR — parou, leu as direcoes"
        log(f"PARAR E REAVALIAR ({motivo}): novo rumo {(alx, aly)} "
            f"(abertura={score:.0f})")
        return ("PARAR E REAVALIAR", (0, 0, 0, 0, 0, 0, 0), 2000)

    def sensores_texto(self, v, agora_t):
        """SENSORES (Joao, 07/12/2026 16:56): leitura clara do que a IA
        esta percebendo — vai para o overlay (linha Sensores) e para o
        log a cada 15 s, para evoluir o projeto vendo o que ela ve.
        INI = inimigo perto (hostil confirmado); RAJ = ultima rajada
        (queda de HP num tick, ultimos 10 s); PAR = parede/canto a
        frente ou travado; ITM = item unico no chao (distancia);
        HP/MN = baixo ou ok; CHF = chefe ativo. CF = confianca da
        deteccao (0.0-1.0, limiar 0.6 — ver confianca_inimigo)."""
        ini = v.get("inimigo")
        ini_txt = "nao"
        if v.get("hostil") and ini is not None:
            ini_txt = (f"SIM {ini.get('dist', 0):.0f}px "
                       f"CF{self.confianca_atual:.1f}")
        elif v.get("hostil"):
            ini_txt = f"SIM CF{self.confianca_atual:.1f}"
        raj = "—"
        if self.ult_rajada_pct > 0 and (agora_t - self.ult_rajada) <= 10.0:
            raj = f"-{self.ult_rajada_pct * 100:.0f}%"
        parede = "SIM" if (v.get("parede_frente")
                           or self.travado_desde is not None
                           or agora_t < self.desviar_ate) else "nao"
        item = v.get("item_unico")
        item_txt = f"{item['dist']:.0f}px" if item else "nao"
        hp_txt = ("BAIXO" if v["hp"] < self.cfg["sobrevivencia"]["hp_recuperar"]
                  else "ok")
        mn_txt = ("BAIXA" if v["mana"] < self.cfg["frascos"]["hp_mana"]
                  else "ok")
        chf_txt = "SIM" if self.chefe_ativo else "nao"
        mul_txt = f" | MUL {self.n_inimigos}" if self.multi_ativo else ""
        obj_txt = "SIM" if v.get("prompt_interagir") else "nao"
        return (f"INI {ini_txt} | RAJ {raj} | PAR {parede} | ITM {item_txt} | "
                f"HP {hp_txt} | MN {mn_txt} | CHF {chf_txt}{mul_txt} | OBJ {obj_txt}")

    def binario_texto(self):
        """CORRECOES BINARIAS (08/12/2026): os 9 SIM/NAO do tick em
        forma compacta para a linha BIN do overlay — I=inimigo,
        P=perigo (rajada), C=critico, A=pode atacar, F=deve fugir
        (S=SIM, N=NAO). A linha propria evita cortar a linha de
        sensores (o overlay tem largura fixa)."""
        _b = getattr(self, "binario", {}) or {}
        _sn = lambda k: "S" if _b.get(k) else "N"
        return (f"I{_sn('inimigo')} P{_sn('perigo')} C{_sn('critico')} "
                f"A{_sn('pode_atacar')} F{_sn('deve_fugir')}")

    # Rotacao de poderes (Joao, 07/12/2026 18:32): A = ataque basico,
    # B = Investida com Escudo, X = Golpe com Maca, Y = Pancada
    # Giratoria, RB = Esmaga-Ossos, LB = Salto Impactante (fuga/
    # aproximacao, nao entra na rotacao), RT = Erguer Escudo (defesa).
    COMBO_BOTOES = {"Y": (Y, "Y Pancada"), "RB": (RB, "RB Esmaga"),
                    "X": (X, "X Golpe"), "A": (A, "A Ataque"),
                    "B": (B, "B Investida"), "LB": (LB, "LB Salto")}
    # ROTACOES CONTRA CHEFE (Joao, 08/12/2026): T1 padrao, T2 abre
    # com Salto, T3 abre com Investida. A usada e
    # SEQUENCIAS_CHEFE[indice_chefe]; morte para o chefe avanca o
    # indice (registrar_morte) — cada tentativa usa outra rotacao.
    SEQUENCIAS_CHEFE = (["Y", "RB", "X", "A", "B"],
                        ["LB", "Y", "X", "RB", "B"],
                        ["B", "Y", "RB", "X", "A"])
    COMBO_REGRAS = {
        "Y": "combo: Pancada prepara atordoamento",
        "RB": "combo: Esmaga detona o atordoamento",
        "X": "combo: Golpe limpa o resto (maior DPS)",
        "A": "combo: ataque basico rapido, sem custo de mana",
        "B": "combo: Investida com Escudo fecha o ciclo",
        "LB": "combo: Salto Impactante",
    }

    def _combo(self, lx, ly, rx, ry, prefix, ini):
        """Um passo da rotacao de poderes (config combo.sequencia,
        padrao Y -> RB -> X -> A -> B). O passo avanca a cada chamada;
        cada inimigo novo comeca no Y. Usado pelo combate normal
        ("ATACAR COMBO") e pelo REVIDAR ("REVIDAR COMBO") — mesmo
        combo, rotulo diferente. O ultimo passo fecha o ciclo: pausa
        curta pos-ciclo + respiro de chefe (se houver) e destrava.
        WIKI FEXTRALIFE (07/12/2026): Y so 1x por ciclo e RB no passo
        seguinte JA cancela o 2o golpe lento da Pancada — e o combo
        certo dos guias de Guerreiro; nao mudar para Y 2x seguidas."""
        self.n_ataques += 1
        self.n_tick_ataque += 1
        seq = list(self.cfg["combo"].get("sequencia")
                   or ["Y", "RB", "X", "A", "B"])
        # CONTRA CHEFE usa a rotacao da tentativa atual (T1/T2/T3) —
        # a padrao ja perdeu varias vezes; cada morte troca a rotacao.
        if getattr(self, "chefe_ativo", False):
            _idx = int(self.cfg["combo"].get("indice_chefe", 0) or 0)
            seq = list(self.SEQUENCIAS_CHEFE[_idx % len(self.SEQUENCIAS_CHEFE)])
        seq = [s for s in seq if s in self.COMBO_BOTOES] or ["Y", "RB", "X"]
        passo = self.combo_passo % len(seq)
        self.combo_passo += 1
        nome = seq[passo]
        botao, rotulo_passo = self.COMBO_BOTOES[nome]
        dur = int(self.cfg["combo"].get("passo_ms", 170))
        # FOCO NO COMBO (Joao, 07/12/2026 16:34): o ciclo comeca no Y —
        # trava o alvo e o foco; o ciclo termina no ultimo passo (B) —
        # destrava. O foco tambem limpa qualquer desvio pendente (nao
        # desviar no meio do combo). Rajada/critico/recuperar quebram
        # o foco (ver decidir).
        if passo == 0:
            self._combo_lock = True
            self._combo_lock_alvo = dict(ini)
            self.desviar_ate = 0.0
            self.veer_ativo = False
            if ini.get("fonte") == "barra":
                self.n_combo_barra += 1
            else:
                self.n_combo_mov += 1
        self.regra = self.COMBO_REGRAS.get(nome, "combo")
        if passo < len(seq) - 1:
            return (f"{prefix} {rotulo_passo}",
                    (lx, ly, rx, ry, botao, 0, 0), dur)
        # Ultimo passo do ciclo: pausa pos-ciclo curta (MULTI-INIMIGO:
        # 0,2 s — com varios inimigos em volta, a pressao AoE continua;
        # a pausa longa deixava o grupo bater de graca entre os ciclos).
        pausa = (self.cfg["combo"]["pausa_multi_s"] if self.multi_ativo
                 else self.cfg["combo"]["pausa_entre_combos_s"])
        self.prox_combo_ate = time.time() + pausa
        self.ult_ciclo_fim = time.time()
        if self.multi_ativo:
            self.n_multi += 1
        # FOCO NO COMBO: ciclo terminou no ultimo passo — destrava.
        self._combo_lock = False
        self._combo_lock_alvo = None
        # MODO CHEFE: janela de ataque curta — 1 ciclo de combo e
        # respirar de lado com escudo. DEFESA CURTA (Joao, 07/12/2026
        # 18:33): com HP >= 70% o respiro e 0,4 s (config
        # respiro_chefe_hp_alto_s); com HP < 70% e 1,2 s. Antes era
        # 0,8 s / 2,0 s — o escudo a cada ciclo era metade do tempo
        # de luta contra chefe. E ult_rajada NAO e mais sobrescrita
        # aqui: ela so marca RAJADA de verdade (ver o bloco de
        # rajada).
        if self.chefe_ativo:
            respiro = (self.cfg["combo"]["respiro_chefe_hp_alto_s"]
                       if getattr(self, "hp_atual", 1.0) >= 0.70
                       else self.cfg["combo"]["respiro_chefe_s"])
            self.afastar_chefe_ate = time.time() + respiro
            log(f"CHEFE: ciclo de combo completo — respirar {respiro:.1f} s")
        return (f"{prefix} {rotulo_passo}",
                (lx, ly, rx, ry, botao, 0, 0), dur)

    def _b5_passo(self, lx, ly, rx, ry, ini):
        """Um passo do ciclo B5 ROLAR E ATACAR (Joao, 07/12/2026 17:32):
        ROLAR -> Y Pancada -> RB Esmaga -> ROLAR... Com 3+ inimigos
        confirmados, a IA nao fica parada no meio do grupo focando um
        so: rola (reposiciona de lado — a esquiva que o controle tem;
        o Salto LB fica para a fuga, nao para o ciclo) e bate em area
        (Y/RB) no centro do grupo, rola de novo. O ciclo usa a mesma
        trava de foco do combo (_combo_lock) para nao ser interrompido
        no meio; rajada/critico/recuperar (acima, no decidir) quebram.
        Nao usa combo_passo — nao desalinha o combo normal."""
        passo = self.b5_passo
        if passo == 0:
            self._combo_lock = True
            self._combo_lock_alvo = dict(ini)
            self.b5_passo = 1
            dx, dy = self.mov.reposicionar()
            self.regra = "B5: rolar para reposicionar antes do AoE"
            return ("B5 ROLAR reposicionar", (dx, dy, 0, 0, 0, 0, 0), 100)
        self.n_ataques += 1
        self.n_tick_ataque += 1
        if passo == 1:
            self.b5_passo = 2
            self.regra = "B5: Pancada Giratoria em area no grupo"
            return ("B5 ATACAR Y Pancada", (lx, ly, rx, ry, Y, 0, 0), 220)
        # passo == 2: RB fecha o ciclo; pausa curta (multi) e destrava.
        self.b5_passo = 0
        self.prox_combo_ate = time.time() + self.cfg["combo"]["pausa_multi_s"]
        self.ult_ciclo_fim = time.time()
        self.n_b5 += 1
        self._combo_lock = False
        self._combo_lock_alvo = None
        self.regra = "B5: Esmaga-Ossos em area no grupo"
        return ("B5 ATACAR RB Esmaga", (lx, ly, rx, ry, RB, 0, 0), 220)

    def _aguardar_reacao(self, agora_t, tomando_dano):
        """REACAO HUMANA (guia movimentos humanos, 08/12/2026): nos
        primeiros 180-450 ms (aleatorios) apos ver um inimigo NOVO,
        a IA so se aproxima — nao da o 1o golpe. Nunca atrasa
        defesa: rajada, critico, revidar (tomando dano), chefe ou
        HP < 70% reagem na hora. Desligado com execucao.humano=False
        ou tempo_reacao_max_ms=0."""
        if not self.cfg.get("execucao", {}).get("humano", True):
            return False
        _r = float(self.cfg.get("execucao", {}).get(
            "tempo_reacao_max_ms", 0) or 0)
        return bool(_r > 0 and agora_t < self._reacao_ate
                    and not tomando_dano and not self.chefe_ativo
                    and getattr(self, "hp_atual", 1.0) >= 0.70)

    def _combate_ou_explorar(self, v, agora_t, hp, mana, ini, dist,
                                 tomando_dano_confirmado):
        """Combate + explorar (extraido do fim de decidir()).

        FOCO NO COMBO (Joao, 07/12/2026 16:34): decidir() pode
        chamar este metodo direto pelo atalho de foco, pulando
        recuo/ritmo/NPC/item/desvio/travado no meio do combo.
        Devolve (rotulo, estado, dur_ms) — sempre retorna.
        """
        # --- combate (so no modo jogar, so no estado ATACAR) ---
        # Em EXPLORAR este bloco nem e alcancado: ele so anda/explora.
        if (self.modo == "jogar" and ini is not None and dist is not None
                and not self.em_explorar):
            # se um salto foi usado, conferir se ele aproximou (aprendizado)
            if self.mov.salto_pendente:
                self.mov.registrar_salto(dist)
                self.mov.salto_pendente = False
            dx, dy = ini["x"] - CX, ini["y"] - CY
            dd = max(1.0, dist)
            # DESVIO HUMANO (guia movimentos humanos, 08/12/2026):
            # de longe (> 180 px) o alvo desvia +-12 px do centro
            # do inimigo — a mira e o caminho nunca sao perfeitos.
            # De perto a precisao nao pode falhar (sem desvio). O
            # mesmo desvio vale para a aproximacao de longe (abaixo,
            # via ini_dev).
            _dv = int(self.cfg.get("execucao", {}).get(
                "desvio_alvo_px", 0) or 0)
            _ox = _oy = 0
            if (_dv and dist is not None and dist > 180
                    and self.cfg.get("execucao", {}).get(
                        "humano", True)):
                _ox = self._rng.randint(-_dv, _dv)
                _oy = self._rng.randint(-_dv, _dv)
                dx += _ox
                dy += _oy
            rx, ry = int(dx / dd * 20000), int(dy / dd * 20000)
            lx, ly = int(dx / dd * 18000), int(dy / dd * 18000)
            # SABEDORIA (Joao): so e inimigo quem ATACA — barra vermelha
            # visivel (ou, contra chefe, movimento perto com a barra do
            # topo). Movimento sem barra NAO e inimigo: nao ataca e nem
            # anda atras — ignora e explora. (O portao real esta no
            # calculo de v["hostil"] acima; aqui so reforcado.)
            hostil = bool(v.get("hostil"))
            # B5 ROLAR E ATACAR (Joao, 07/12/2026 17:32): com 3+ inimigos
            # confirmados, o ciclo e rolar->Y->RB->rolar... em vez do
            # combo normal. Se o ciclo B5 ja esta no meio (b5_passo != 0),
            # continua ele (o Y/RB do B5 JA e a resposta ao dano — nao
            # troca para o REVIDAR no meio do ciclo). So comeca um ciclo
            # novo sem combo normal em andamento (sem _combo_lock).
            if self.b5_passo != 0:
                return self._b5_passo(lx, ly, rx, ry, ini)
            if (self.multi_ativo
                    and self.n_inimigos >= self.cfg["combo"]["b5_min_inimigos"]
                    and hostil and not self._combo_lock):
                return self._b5_passo(lx, ly, rx, ry, ini)
            if ini.get("fonte") == "dano":
                # SIM por dano sem inimigo visivel: NAO ataca no vazio
                # (nao ha direcao para bater) — cai para o explorar
                # abaixo; o recuo/frasco acima ja cuidou da defesa.
                self.regra = "dano sem inimigo visivel — sem atacar no vazio"
            elif self.chefe_ativo and (hp < 0.70 or mana < 0.30):
                # CHEFE, regra ensinada (guia: "nunca entrar no chefe
                # com frascos pela metade"): sem vida (>= 70%) ou sem
                # mana (>= 30%, o Salto LB de fuga custa 30) NAO
                # re-engaja o chefe — cai para o explorar/recuperar e
                # deixa a mana/frascos voltarem antes de voltar a luta.
                self.regra = ("chefe: sem vida/mana p/ lutar "
                              f"(HP={hp*100:.0f}% mana={mana*100:.0f}%) "
                              "— recuando para recuperar")
            elif ini.get("fonte") == "movimento" and not hostil:
                self.regra = "movimento sem ataque — nao e inimigo, ignora"
                # cai para o explorar abaixo (nao retorna aqui)
            elif (tomando_dano_confirmado and hostil and hp >= self.cfg["combo"]["revidar_hp_min"]
                    and mana >= self.cfg["combo"]["revidar_mana_min"]
                    and ini.get("fonte") in ("barra", "movimento")):
                # REVIDAR (Joao, 07/12/2026 16:31): apanhando de inimigo
                # CONFIRMADO (barra estavel perto ou movimento de chefe)
                # — vira para ele (lx/ly/rx/ry ja miram nele) e bate de
                # volta com o combo Y→RB→X NA HORA, sem esperar a pausa
                # entre combos. So com HP >= 50% e mana >= 15%: com
                # HP < 50% o RECUPERAR LONGE acima ja assumiu (fugir
                # primeiro); sem mana nao ha combo para dar. Dano sem
                # inimigo visivel (fonte "dano") NAO revida — nao ha
                # direcao para bater (cai no explorar, defesa ja feita).
                self.n_revidar += 1
                self.regra = ("REVIDAR: apanhando de inimigo confirmado "
                              "— batendo de volta")
                log(f"REVIDAR sob ataque (HP={hp*100:.0f}% "
                    f"mana={mana*100:.0f}%) — combo imediato")
                return self._combo(lx, ly, rx, ry, "REVIDAR COMBO", ini)
            elif dist <= (250 if self.multi_ativo else 180):
                # MULTI-INIMIGO (Joao, 07/12/2026 17:21): com >= 2
                # inimigos confirmados, o primeiro Y (Pancada Giratoria,
                # em area) pode sair ate 250 px — nao precisa andar ate
                # 180 px enquanto o grupo bate. O Y/RB sao em area e
                # pegam o grupo; andar para perto so atrasa o AoE.
                # TRAVA (Joao, 07/12/2026 14:22): sem hostil confirmado
                # (barra vermelha) NAO ataca — conta como tentativa
                # bloqueada e cai no explorar.
                if not hostil:
                    self.n_ataques_sem_inimigo += 1
                    log("ATAQUE BLOQUEADO sem inimigo confirmado "
                        f"(fonte={ini.get('fonte')})")
                elif dist <= self.cfg["combo"]["dist_muito_proximo_px"]:
                    # MUITO PROXIMO (Joao, 07/12/2026 17:36): inimigo
                    # colado (<= 150 px) — ataca NA HORA, sem esperar a
                    # pausa entre combos (o gate prox_combo_ate e
                    # pulado aqui). O rotulo explicito aparece na B4
                    # do overlay: "ATACAR INIMIGO MUITO PRÓXIMO".
                    # (A reacao humana de 200-400 ms vale tambem aqui:
                    # ver o inimigo colado e bater no mesmo tick nao
                    # e humano — o gate so atrasa o 1o golpe.)
                    if self._aguardar_reacao(agora_t,
                                             tomando_dano_confirmado):
                        self.regra = ("reacao humana — aproximando "
                                      "antes do 1o golpe")
                        return ("ATACAR APROXIMAR andar",
                                (lx, ly, rx, ry, 0, 0, 0), 100)
                    return self._combo(lx, ly, rx, ry,
                                       "ATACAR INIMIGO MUITO PRÓXIMO", ini)
                elif agora_t < self.prox_combo_ate:
                    # PAUSA ENTRE COMBOS (Joao, 07/12/2026 14:52): apos
                    # 1 ciclo Y->RB->X, 0,8 s sem atacar — reposiciona
                    # de lado. Sem isso o combo repetia sem parar
                    # (1,7 ataque/s com "Inimigo: nao" no overlay).
                    # Contra chefe a pausa e maior (respiro 2 s, ver X).
                    # GUIA DE MOVIMENTACAO (Joao, 07/12/2026 18:11):
                    # "Sempre se mova entre ataques — parado = alvo
                    # facil" / "Ataca -> Move -> Ataca": o passo lateral
                    # aqui e o MOVE do padrao (contado no status).
                    dx2, dy2 = self.mov.reposicionar()
                    self.n_passos_laterais += 1
                    # GUARDA NA PAUSA (Joao, 07/12/2026 23:46 — defesa
                    # no momento certo): contra chefe, a pausa entre
                    # combos e quando ele contra-ataca — reposiciona
                    # de lado COM o escudo levantado (RT).
                    _rt = 255 if (self.chefe_ativo and self.cfg["combo"].get(
                        "guarda_pausa_chefe", True)) else 0
                    self.regra = "pausa entre combos — reposicionando"
                    return ("ATACAR pausa entre combos",
                            (dx2, dy2, 0, 0, 0, 0, _rt), 100)
                else:
                    # REACAO HUMANA (guia IA jogos complexos): 200-400 ms
                    # entre ver o inimigo novo e o 1o golpe — aproximar
                    # em vez de bater na hora (nunca em rajada/critico/
                    # revidar/chefe — ver _aguardar_reacao).
                    if self._aguardar_reacao(agora_t,
                                             tomando_dano_confirmado):
                        self.regra = ("reacao humana — aproximando "
                                      "antes do 1o golpe")
                        return ("ATACAR APROXIMAR andar",
                                (lx, ly, rx, ry, 0, 0, 0), 100)
                    # HESITACAO (guia movimentos humanos, 08/12/2026):
                    # 12% das vezes a IA hesita 1 pausa ALEATORIA
                    # (0,25-0,6 s) antes de comecar o combo (so no 1o
                    # passo, HP >= 70%, sem chefe, sem dano). Nunca no
                    # meio do combo nem colado.
                    if (not self._combo_lock and self.combo_passo == 0
                            and self.cfg.get("execucao", {}).get(
                                "humano", True)
                            and self._rng.random() < float(
                                self.cfg.get("execucao", {}).get(
                                    "hesitacao_prob", 0) or 0)
                            and hp >= 0.70 and not self.chefe_ativo
                            and not tomando_dano_confirmado):
                        _h_min = int(self.cfg.get("execucao", {}).get(
                            "hesitacao_min_ms", 250) or 250)
                        _h_max = int(self.cfg.get("execucao", {}).get(
                            "hesitacao_max_ms", 600) or 600)
                        _h = int(self._rng.uniform(_h_min, _h_max))
                        self.regra = "hesitacao humana — 1 pausa antes do combo"
                        return ("ATACAR hesitar",
                                (0, 0, 0, 0, 0, 0, 0), _h)
                    # SEQUENCIA VARIAVEL (guia movimentos humanos,
                    # 08/12/2026): no inicio de um engajamento seguro
                    # (HP >= 70%, sem chefe, sem dano, sem rajada) a
                    # abertura varia — aproximar/atacar/recuar em
                    # ordens diferentes, sorteadas por engajamento.
                    # "atacar" comeca o combo e o resto da sequencia
                    # e descartado (o combo assume a luta). Nunca em
                    # rajada/critico/revidar/chefe (o gate acima ja
                    # exclui esses casos: a sequencia so roda aqui).
                    if (self.cfg.get("execucao", {}).get(
                            "sequencias_variaveis", True)
                            and self.cfg.get("execucao", {}).get(
                                "humano", True)
                            and not self._combo_lock
                            and self.combo_passo == 0
                            and hp >= 0.70 and not self.chefe_ativo
                            and not tomando_dano_confirmado):
                        if not self._seq_var:
                            self._seq_var = list(self._rng.choice(
                                SEQUENCIAS_VARIAVEIS))
                            self._seq_var_idx = 0
                        if self._seq_var_idx < len(self._seq_var):
                            _fase = self._seq_var[self._seq_var_idx]
                            self._seq_var_idx += 1
                            if _fase == "aproximar":
                                self.regra = ("sequencia variavel — "
                                              "aproximar antes de atacar")
                                return ("ATACAR APROXIMAR andar",
                                        (lx, ly, rx, ry, 0, 0, 0), 100)
                            if _fase == "recuar":
                                self.regra = ("sequencia variavel — "
                                              "recuar antes de atacar")
                                return ("ATACAR RECUAR andar",
                                        (-lx, -ly, rx, ry, 0, 0, 0), 100)
                            self._seq_var = []
                            self._seq_var_idx = 0
                    # combo Y -> RB -> X com estado: cada novo inimigo comeca
                    # no Y (Pancada prepara o atordoamento, Esmaga detona).
                    return self._combo(lx, ly, rx, ry, "ATACAR COMBO", ini)
            else:
                # inimigo hostil longe: aproximar (salto se > 350px)
                # — com o mesmo desvio humano de +-12 px no alvo.
                _ini_dev = dict(ini)
                _ini_dev["x"] = ini["x"] + _ox
                _ini_dev["y"] = ini["y"] + _oy
                lx, ly, rx, ry, salto = self.mov.aproximar(_ini_dev,
                                                           agora_t)
                # VARIACAO NATURAL (guia IA jogos complexos): de longe
                # (> 180 px — fora do alcance do combo, mas com o
                # inimigo confirmado) a aproximacao erra o angulo em
                # alguns graus — nunca perfeitamente reta. De perto a
                # precisao nao pode falhar (sem variacao). O limite
                # e 180, nao 250: o sensor so confirma barras ate
                # 250 px, entao um inimigo a mais de 250 px nunca
                # chega a aproximacao com a posicao atualizada.
                _vg = int(self.cfg.get("execucao", {}).get(
                    "variacao_aproximar_graus", 0) or 0)
                if (_vg and dist is not None and dist > 180
                        and self.cfg.get("execucao", {}).get(
                            "humano", True)):
                    lx, ly = self.mov.variar_direcao(lx, ly, _vg,
                                                     self._rng)
                # FLANCO (Joao, 07/12/2026 23:46 — posicionar certo):
                # contra chefe, nao entra de frente para o golpe
                # frontal — aproxima em angulo (flanco); a mira
                # (rx, ry) continua no chefe, so o movimento gira.
                _flanco = int(self.cfg["combo"].get(
                    "flanco_chefe_graus", 0) or 0)
                if self.chefe_ativo and _flanco:
                    lx, ly = self.mov.flanquear(lx, ly, _flanco)
                if salto:
                    self.mov.salto_pendente = True
                    self.regra = "aproximar com Salto Impactante (LB)"
                    return ("ATACAR APROXIMAR LB salto", (lx, ly, rx, ry, LB, 0, 0), 350)
                self.dir_atual = (lx, ly)
                return ("ATACAR APROXIMAR andar", (lx, ly, rx, ry, 0, 0, 0), 100)

        # --- explorar: andar no rumo (modulo de movimentacao, aprende) ---
        # LOCOMOCAO PELO MINIMAPA (Joao, 07/12/2026 19:04): com o
        # marcador vermelho visivel (objetivo/saida) e sem inimigo,
        # segue ELE por 10 s — e o rumo certo para a missao
        # (ex.: selos da Crown of Stone / saida da zona), em vez do
        # rumo fixo OSO. Sem marcador, o explorar normal continua
        # (rumo base + setores punidos + abracar a parede).
        # ATUALIZACAO 3 MIN: reavaliacao forcada (0 ataques +
        # travadas subindo) — novo rumo antes de continuar andando.
        if self._forcar_reavaliar:
            self._forcar_reavaliar = False
            _r = self._iniciar_reavaliar(v, agora_t, "3 min sem ataque + travadas")
            if _r is not None:
                return _r
        # WAYPOINT (Joao, 07/12/2026 23:44 — "foque em melhorar o
        # waypoint"): com o passo da missao pedindo VIAGEM (passo 0:
        # Vale -> Keth) e o marcador AZUL do waypoint visivel, segue
        # ELE — e o caminho ate o waypoint/painel de viagem. Sem
        # marcador azul (ou fora do passo de viagem), segue o vermelho
        # da missao como antes.
        _mm_azul = v.get("minimapa_waypoint")
        _viajando = bool(self.modo_historia and self.missao.passo == 0
                         and self.cfg.get("waypoint", {}).get(
                             "seguir_marcador_azul", True))
        # CHEGOU NO WAYPOINT (08/12/2026 — 53 travadas em 532 s): com
        # o azul a <45 px o personagem ja esta colado na pedra — NAO
        # seguir o rumo azul (empurra para dentro da estrutura). Limpa
        # o rumo do minimapa e procura o prompt: o prompt verde do
        # waypoint so aparece colado na pedra.
        # FIX 08/12/2026 (rodadas 9-12 + busca manual): o "passo para
        # o oeste" cego estava ERRADO — a pedra fica a LESTE-SUL daqui
        # (o rumo do marcador aponta para ela) e o passo para o oeste
        # empurrava o personagem para dentro da parede do bolso, onde
        # ele ficava oscilando sem nunca ver o prompt. Agora, sem
        # prompt, a IA CONTINUA seguindo o rumo do marcador (a
        # janela de 10 s se renova a cada tick e o explorar usa esse
        # rumo), em vez de andar para o oeste. O desvio de parede e o
        # PARAR E REAVALIAR continuam valendo para contornar os
        # cristais do Lich no caminho.
        _chegou_wp = bool(_viajando and _mm_azul is not None
                          and chegou_waypoint(
                              _mm_azul["dist_px"],
                              self.cfg.get("waypoint", {}).get(
                                  "dist_chegada_px", 45)))
        if _chegou_wp:
            if (agora_t - getattr(self, "_ult_log_wp_chegou", 0.0)) > 30.0:
                self._ult_log_wp_chegou = agora_t
                log(f"WAYPOINT: chegou no waypoint (azul a "
                    f"{_mm_azul['dist_px']:.0f}px) — procurando o "
                    f"prompt do painel (seguindo o rumo do marcador)")
                self.regra = "waypoint: chegou — procurando o prompt"
            if v.get("prompt_interagir") is None and not v.get("hostil"):
                self.mov.seguir_minimapa(_mm_azul["rumo"], agora_t, 10.0)
        if _mm_azul is not None and not v.get("hostil") and _viajando \
                and not _chegou_wp:
            self.mov.seguir_minimapa(_mm_azul["rumo"], agora_t, 10.0)
            if (agora_t - getattr(self, "_ult_log_minimapa", 0.0)) > 30.0:
                self._ult_log_minimapa = agora_t
                log(f"MINIMAPA: waypoint AZUL a {_mm_azul['dist_px']:.0f}px — "
                    f"seguindo (viagem para "
                    f"{self.cfg.get('waypoint', {}).get('destino', 'Keth')})")
                self.regra = "minimapa: seguindo waypoint azul"
        _mm = v.get("minimapa_marcador")
        if _mm is not None and not v.get("hostil") and not (
                _mm_azul is not None and _viajando):
            self.mov.seguir_minimapa(_mm["rumo"], agora_t, 10.0)
            if (agora_t - getattr(self, "_ult_log_minimapa", 0.0)) > 30.0:
                self._ult_log_minimapa = agora_t
                log(f"MINIMAPA: marcador vermelho a "
                    f"{_mm['dist_px']:.0f}px — seguindo (rumo da missao/saida)")
                self.regra = "minimapa: seguindo marcador vermelho"
        self.n_tick_explorar += 1
        lx, ly = self.mov.explorar(agora_t)
        self.dir_atual = (lx, ly)
        # SEM VARREDURA (Joao, 07/12/2026 14:22): atacar SO com inimigo
        # de verdade — barra vermelha, dano confirmado no HP, ou
        # aproximacao agressiva. A varredura Y enquanto andava (ate 3 s
        # depois de ver um inimigo, ja sem ninguem na tela) gastava mana
        # e batia no vazio — removida. Andar/explorar continua, atacar nao.
        return ("EXPLORAR andar", (lx, ly, 0, 0, 0, 0, 0), 100)

    def decidir(self, v):
        """Maestro: recebe a visao, devolve (rotulo, estado, dur_ms)."""
        agora_t = time.time()
        hp, mana = v["hp"], v["mana"]
        hp_raw = v.get("hp_raw", hp)
        ini = v.get("inimigo")
        dist = ini["dist"] if ini else None
        # (nao zerar o combo aqui: a barra bruta some 1 frame e o combo
        # recomecaria do zero a cada piscada — o reset so acontece no
        # bloco estabilizado abaixo, quando o sensor ESTAVEL desliga.)
        # hp_min ignora leitura 0 (frame escuro/menu no inicio da
        # rodada — 07/12/2026 16:47: hp_min ficou 0.0% com HP em 97%).
        if hp > 0.02:
            self.hp_min = min(self.hp_min, hp)
        # HP atual do tick (o _combo usa para o respiro curto vs chefe).
        self.hp_atual = hp

        # --- SABEDORIA: menu do jogo aberto — ESPERAR sem apertar nada ---
        # Outro agente (ex.: relog) ou o Joao pode estar usando o menu.
        # Espera 60 s; se o menu continuar aberto (agente travado), fecha
        # com B (VOLTAR AO JOGO) para o jogo continuar — nunca ficar parado.
        if v.get("menu_aberto"):
            if self.menu_desde is None:
                self.menu_desde = agora_t
                log("MENU DO JOGO aberto — aguardando sem tocar")
            if (agora_t - self.menu_desde) > 60.0 and not self.menu_fechou:
                self.menu_fechou = True
                log("MENU DO JOGO aberto ha 60s — fechando com B")
                return ("FECHAR MENU B", (0, 0, 0, 0, B, 0, 0), 350)
            self.regra = "menu aberto — aguardando"
            return ("MENU ABERTO — aguardando", (0, 0, 0, 0, 0, 0, 0), 500)
        self.menu_desde = None
        self.menu_fechou = False

        # --- SABEDORIA (Joao): so e inimigo quem ATACA o Darkmaister ---
        # NPCs da vila, outros jogadores, aves e objetos NUNCA sao inimigos.
        # Hostilidade = barra de vida vermelha, OU dano no HP, OU
        # aproximacao agressiva (fechando rapido enquanto a gente nao anda
        # na direcao dele). Sem isso, nao ataca — so explora.
        self.aproximacao_agressiva = False
        if ini is not None and ini.get("fonte") == "movimento" \
                and dist is not None:
            if self.ult_mov_pos is not None:
                px, py, pd, pt = self.ult_mov_pos
                dt = agora_t - pt
                if 0.05 < dt < 1.0 and (pd - dist) > 40:
                    # a distancia caiu — fomos nos ou foi ele? Se o nosso
                    # analogico aponta PARA ele, fomos nos; senao, e ele.
                    tx, ty = ini["x"] - CX, ini["y"] - CY
                    nd = math.hypot(tx, ty) or 1.0
                    md = math.hypot(*self.mov.dir_atual) or 1.0
                    alinhado = ((self.mov.dir_atual[0] / md) * (tx / nd)
                                + (self.mov.dir_atual[1] / md) * (ty / nd))
                    if alinhado < 0.5:
                        self.aproximacao_agressiva = True
            self.ult_mov_pos = (ini["x"], ini["y"], dist, agora_t)
        elif ini is None or ini.get("fonte") != "movimento":
            self.ult_mov_pos = None

        # --- controle perdido: pressionar A para reconectar ---
        if v.get("sem_controle"):
            if (agora_t - self.ult_reconectar) > 3.0:
                self.ult_reconectar = agora_t
                log("controle perdido -> pressionando A para reconectar")
                return ("RECONECTAR A", (0, 0, 0, 0, A, 0, 0), 400)
            return ("SEM CONTROLE", (0, 0, 0, 0, 0, 0, 0), 200)

        # --- dialogo de instancia/zona: fechar com B (nao entrar na caravana) ---
        # Se a maquina de NPC esta num estado de dialogo, o dialogo e do NPC —
        # nao fechar: a maquina assume a partir daqui.
        npc_em_dialogo = (self.npc is not None and self.npc.ativo
                          and self.npc.estado in ("AGUARDAR", "LER_OPCOES",
                                                  "NAVEGAR", "NA_OPCAO", "FECHAR"))
        # --- GERENCIADOR DE INSTANCIA (saida de zona): ENTRAR com A ---
        # Quando o Darkmaister chega na saida da Caravana o jogo abre o
        # Gerenciador ("VOCE ESTA PRESTES A ENTRAR EM VALE DOS TITAS")
        # e PAUSA. O codigo antigo fechava com B — ele ficava preso na
        # saida para sempre (foi o que travou a rodada das 12:20). Agora:
        # detecta a linha NOVA INSTANCIA, refoca o jogo e aperta A
        # (uma vez a cada 5 s, SEM limite) para entrar na zona nova
        # (farm/XP a caminho de Keth). Sem a linha, e falso positivo
        # de cenario — nao faz nada (cai no dialogo generico).
        # Trava de 3 s: o detector pisca e a IA caia em "LEITURA
        # invalida" no meio do dialogo; com a trava ela continua no
        # Gerenciador ate o dialogo sumir de verdade.
        instancia = bool(v.get("instancia"))
        if instancia:
            self.instancia_latch_ate = agora_t + 3.0
        elif agora_t < self.instancia_latch_ate:
            instancia = True
        if instancia and not npc_em_dialogo:
            if self.instancia_desde is None:
                self.instancia_desde = agora_t
                self.tentativas_instancia = 0
            if ((agora_t - self.ult_tentativa_instancia) > 5.0
                    and (agora_t - self.instancia_desde) > 1.0):
                self.tentativas_instancia += 1
                self.ult_tentativa_instancia = agora_t
                trazer_jogo()
                log("GERENCIADOR DE INSTANCIA: entrando com A "
                    f"(tentativa {self.tentativas_instancia})")
                # MISSAO (Joao, 07/12/2026 18:01): entrando numa zona
                # nova seguindo o rumo da missao — avanca um passo
                # (so na 1a tentativa do dialogo, nao a cada A).
                if self.tentativas_instancia == 1:
                    _novo = self.missao.ao_entrar_instancia()
                    if _novo:
                        log(f"MISSÃO: entrou em zona nova — {_novo}")
                if self.tentativas_instancia % 10 == 0:
                    log("INSTANCIA persiste apos "
                        f"{self.tentativas_instancia} tentativas — "
                        "se continuar, o jogo pode estar travado (relog)")
                return ("ENTRAR instancia A", (0, 0, 0, 0, A, 0, 0), 400)
            return ("INSTANCIA — entrar", (0, 0, 0, 0, 0, 0, 0), 200)
        if not instancia:
            self.instancia_desde = None
            self.tentativas_instancia = 0
            self.instancia_latch_ate = 0.0
        # WAYPOINT: painel abriu logo apos um A de interacao
        # (ate 30 s)? E o painel de viagem/santuario — registra o
        # waypoint ativado e navega (a janela era 8 s e a seguranca
        # de calibracao e 10 s: a navegacao nunca comecava e o B
        # generico fechava o painel — visto 08/12/2026, rodadas 3-4).
        if (v.get("dialogo") and not npc_em_dialogo and not instancia
                and self.interag.aguardando is None
                and self.interag.abertos > 0
                and (agora_t - self.interag.ult_a) < 30.0
                and not self.viagem.painel_fechado
                # FIX 08/12/2026 (rodadas 17/19/20): o ramo so reivindica
                # o painel de viagem de verdade (dialogo_painel: titulo
                # dourado + barra inferior). Sem isso, o inventario
                # (detector de NPC) e o mundo perto da pedra sequestram
                # a viagem e a IA "segura, clica e confirma" no mundo.
                and v.get("dialogo_painel")
                # FIX 08/12/2026 (rodada 19): PAINEL FANTASMA — com a
                # barra do chefe na tela, o "dialogo" dispara sobre o
                # MUNDO (o detector de painel/NPC ve a pedra do waypoint
                # + o brilho do fogo como painel) e a viagem "segura 3 s,
                # clica no pin, confirma com A" no mundo, sem viajar
                # (prints 10:34:55 e 10:35:08 provam: mundo + chefe, sem
                # painel). O painel REAL e tela cheia: a barra do chefe
                # NAO pode estar visivel com ele aberto. Com chefe, o
                # ramo nem reivindica o painel — a IA segue lutando.
                and not v.get("chefe")):
            self.viagem.painel_aberto(self.missao.atual()["zona"], agora_t)
            res_v = self.viagem.passo(v, agora_t, self.mouse)
            if res_v is not None:
                # FIX 08/12/2026 (rodada 13, painel 09:58 e 10:01):
                # o timer do B generico era ARMADO nos 1os ticks do
                # painel (aguardando bloqueia este ramo) e NUNCA zerado
                # enquanto este ramo roda — o early return pula o reset
                # no fim do ramo generico. Um unico tick sem este ramo
                # depois disparava o B no ato, fechando o painel antes
                # da navegacao (a seguranca de 10 s nunca terminava).
                # Zera o timer a cada tick com o painel sob a viagem.
                self.dialogo_desde = None
                self.fechou_dialogo = False
                return res_v
        # FIX 08/12/2026 (rodada 8, tentativa 1): com o painel de
        # viagem aberto e a navegacao em andamento (viagem.navegando
        # ativo), este ramo fechava o painel com B ~2-3 s depois do
        # clique no pin — antes do confirmar-A viajar. Enquanto
        # navegando estiver ativo, NAO fechar: a maquina de viagem
        # decide sozinha (ela mesma fecha com B quando desiste). O
        # timer e zerado a cada tick suprimido, entao ao fim da
        # viagem o B generico volta a valer com o atraso cheio de 2 s.
        # FIX 08/12/2026 (rodada 13): a mesma protecao vale para a
        # JANELA DE SEGURANCA (10 s apos o painel abrir, antes de
        # navegando existir): painel recem-aberto apos um A (abertos
        # > 0, A ha < 15 s, painel nao fechado) pertence a maquina
        # de viagem — um tick sem o ramo do waypoint nao pode fechar
        # o painel. 15 s cobre a seguranca (10 s) + o inicio da
        # navegacao; depois disso navegando ja esta ativo (guarda
        # acima) e um dialogo de instancia de verdade, 15 s apos o
        # A, volta a ser fechado com B normalmente.
        if v.get("dialogo") and not npc_em_dialogo \
                and not instancia \
                and self.viagem.navegando is None \
                and not (self.interag.abertos > 0
                         and (agora_t - self.interag.ult_a) < 15.0
                         and not self.viagem.painel_fechado) \
                and (agora_t - self.ult_fechou_dialogo) > 10.0:
            if self.dialogo_desde is None:
                self.dialogo_desde = agora_t
            if not self.fechou_dialogo and (agora_t - self.dialogo_desde) > 2.0:
                self.fechou_dialogo = True
                self.ult_fechou_dialogo = agora_t
                log("dialogo de instancia detectado -> fechando com B")
                return ("FECHAR dialogo", (0, 0, 0, 0, B, 0, 0), 350)
            return ("DIALOGO instancia", (0, 0, 0, 0, 0, 0, 0), 200)
        self.dialogo_desde = None
        self.fechou_dialogo = False

        # --- pausado: nao faz nada (despausa uma vez no comeco) ---
        if v["pausado"]:
            if self.pausado_desde is None:
                self.pausado_desde = agora_t
            if not self.despausou and (agora_t - self.pausado_desde) > 2.0:
                self.despausou = True
                log("jogo pausado -> despausando com B")
                return ("DESPAUSAR", (0, 0, 0, 0, B, 0, 0), 350)
            return ("PAUSADO", (0, 0, 0, 0, 0, 0, 0), 200)
        self.pausado_desde = None

        # --- PARAR E REAVALIAR: a pausa de 2 s terminou, assume o novo rumo ---
        if self.reavaliando:
            self.mov.rumo_fuga = self.dir_reavaliar
            self.mov.rumo_fuga_ate = agora_t + 20.0
            self.mov.travadas_seguidas = 0
            self.reavaliando = False
            log(f"REAVALIADO: novo rumo {self.dir_reavaliar} por 20 s")

        # --- SABEDORIA: leitura invalida (menu/login/loading escurece tudo) ---
        # HP e mana zerados AO MESMO TEMPO nao e morte: na morte real a mana
        # fica; com a tela escura os dois orbes leem ~0. Esperar, nao parar.
        if hp <= 0.02 and mana <= 0.05:
            self.hp_zero_ticks = 0
            if self.escuro_desde is None:
                self.escuro_desde = agora_t
            # FIX 08/12/2026 (rodada 17): com o INVENTARIO aberto os
            # orbes somem e HP/mana leem 0 — nao e tela escura nem
            # morte. Fechar com B e zerar o timer (volta ao jogo).
            if v.get("inventario_aberto"):
                self.escuro_desde = None
                log("inventario aberto com leitura invalida -> fechando com B")
                return ("FECHAR inventario (leitura invalida)",
                        (0, 0, 0, 0, B, 0, 0), 350)
            # FIX 08/12/2026 (rodada 17): com um PAINEL aberto (viagem/
            # dialogo) os orbes tambem somem — o inventario aberto da
            # falso positivo de painel e zerava o HP. Enquanto houver
            # painel, a tela escura NAO conta (a maquina do painel
            # decide sozinha quando fechar). Cap de 120 s: painel
            # aberto para sempre nao pode segurar a rodada infinita —
            # passado isso, o timer volta a contar e a rodada para
            # (login/desconectado de verdade).
            if v.get("dialogo"):
                if self._escuro_painel_desde is None:
                    self._escuro_painel_desde = agora_t
                if (agora_t - self._escuro_painel_desde) < 120.0:
                    self.escuro_desde = agora_t
                    self.regra = ("leitura invalida (painel aberto) — "
                                  "aguardando")
                    return ("LEITURA invalida (painel) — aguardando",
                            (0, 0, 0, 0, 0, 0, 0), 500)
            else:
                self._escuro_painel_desde = None
            # PAUSA PROVAVEL (Vale dos Titas, 13:38): com o jogo PAUSADO
            # (auto-pausa por perda de foco) os orbes leem 0% e a IA
            # ficava em "LEITURA invalida" para sempre. Tela escura por
            # mais de 8 s sem dialogo, instancia ou menu = pausa: B
            # despausa (e no loading o B e ignorado, sem risco).
            # Tenta de novo a cada 8 s.
            # BUG 19:02 (07/12/2026 — APRENDIZADO POS-ERRO): o jogo
            # estava na TELA DE LOGIN (desconectado, "CONECTAR"),
            # com HP 0 E mana 0 — a IA ficou 4 min em "LEITURA
            # invalida" + B em loop, sem nunca parar nem morrer.
            # Tela escura por mais de 60 s = nao e pausa nem loading:
            # e login/desconectado (ou morte sem leitura). PARA a
            # rodada para nao ficar em loop — o relog/revive e externo.
            if (agora_t - self.escuro_desde) > 60.0:
                self.n_tela_escura_60 += 1
                log("TELA ESCURA 60 s (login/desconectado?) — parando a "
                    "rodada para nao ficar em loop (verificar o jogo)")
                self.parar("TELA ESCURA 60 s (login/desconectado?)")
                return ("TELA ESCURA 60 s — parando",
                        (0, 0, 0, 0, 0, 0, 0), 0)
            if (agora_t - self.escuro_desde) > 8.0 \
                    and (agora_t - self.ult_despausar) > 8.0 \
                    and not v.get("instancia") and not v.get("dialogo") \
                    and not v.get("menu_aberto"):
                self.ult_despausar = agora_t
                log("tela escura 8 s (pausa provavel) -> despausando com B")
                return ("DESPAUSAR (tela escura)", (0, 0, 0, 0, B, 0, 0), 350)
            self.regra = "leitura invalida (tela escura) — aguardando"
            return ("LEITURA invalida — aguardando", (0, 0, 0, 0, 0, 0, 0), 500)
        self.escuro_desde = None

        # --- morto? ---
        if hp <= 0.02:
            self.hp_zero_ticks += 1
            if self.hp_zero_ticks >= 3:
                self.mortes += 1
                # APRENDIZADO POS-MORTE (Joao, 07/12/2026 19:05):
                # registra a causa e AJUSTA os comandos/config
                # (limitado, so nesta sessao) para nao repetir o erro.
                self.registrar_morte(v, agora_t)
                self.parar("MORTO (HP zerado)")
                return ("MORTO", (0, 0, 0, 0, 0, 0, 0), 0)
        else:
            self.hp_zero_ticks = 0

        # --- dano: queda brusca de HP (usa HP bruto, sem suavizacao) ---
        # Na primeira leitura nao ha base: calibra sem detectar queda.
        if self.primeira_leitura:
            self.primeira_leitura = False
            self.hp_ant = hp
            self.hp_ant_raw = hp_raw
            queda = 0.0
        else:
            queda = self.hp_ant_raw - hp_raw
        if hp < self.hp_ant - 0.05:
            self.ult_dano = agora_t
            self.cont_queda += 1
        else:
            self.cont_queda = 0
        # dano leve (>= 2% num tick): so vale com 2 leituras seguidas —
        # 1 leitura isolada e ruido do orbe (ex.: na transicao do menu),
        # e ruido nao pode criar um "inimigo" falso nem um ataque.
        if hp_raw < self.hp_ant_raw - 0.02:
            self.cont_dano_leve += 1
        else:
            self.cont_dano_leve = 0
        if self.cont_dano_leve >= 2:
            self.ult_dano_leve = agora_t
        self.hp_ant = hp
        self.hp_ant_raw = hp_raw
        tomando_dano = ((agora_t - self.ult_dano) < 1.5
                        or (agora_t - self.ult_dano_leve) < 1.0)
        # dano CONFIRMADO (para dizer que alguem esta atacando): queda de
        # >= 5% em 2 leituras seguidas, ou queda >= 10% de uma vez com
        # mana valida. 1 leitura isolada so vale para recuar/beber frasco
        # (sobrevivencia), nunca para marcar inimigo e atacar.
        tomando_dano_confirmado = bool(
            self.cont_queda >= 2 or (queda >= 0.10 and mana > 0.05)
            or (agora_t - self.ult_dano_leve) < 1.0)

        # leitura invalida (transicao menu/loading): queda enorme de HP
        # COM mana zerada ao mesmo tempo nao e dano de verdade — o orbe
        # escurece e os dois leem ~0. Nao cria hostilidade nem recuo.
        if queda >= 0.20 and mana <= 0.05:
            self.hp_zero_ticks = 0
            self.cont_dano_leve = 0
            self.cont_queda = 0
            self.regra = "leitura invalida (queda + mana zero) — aguardando"
            return ("LEITURA invalida — aguardando", (0, 0, 0, 0, 0, 0, 0), 500)

        # frame anomalo: avisar 1x por episodio (throttle) — o mundo
        # sumiu (azul solido), a IA ignora inimigos nesse tick.
        if v.get("frame_anomalo"):
            if not getattr(self, "_aviso_anomalo", False):
                self._aviso_anomalo = True
                log("FRAME ANOMALO: mundo azul/uniforme — sem inimigo nesse tick")
        else:
            self._aviso_anomalo = False

        # --- MODO CHEFE: barra larga no topo = chefe (latch 3 s) ---
        # O latch fica ANTES do calculo de hostilidade: contra chefe,
        # movimento perto tambem vale como inimigo para ATACAR.
        if v.get("chefe"):
            if not self.chefe_ativo:
                _idx = int(self.cfg["combo"].get("indice_chefe", 0) or 0)
                _idx %= len(self.SEQUENCIAS_CHEFE)
                log(f"CHEFE: rotacao T{_idx + 1} "
                    f"({' -> '.join(self.SEQUENCIAS_CHEFE[_idx])}) — "
                    f"tentativa contra o chefe")
            self.chefe_ativo = True
            self.chefe_visto_ate = agora_t
        elif agora_t - self.chefe_visto_ate > 3.0:
            self.chefe_ativo = False

        # hostilidade PARA O SENSOR (Joao, 07/12/2026 16:18 — regra
        # final): SIM = barra vermelha PERTO (<= 250 px) OU dano
        # confirmado. O dano sozinho NAO dispara ataque no vazio: se
        # nao ha barra/movimento visivel, o sensor fica SIM com fonte
        # "dano" e o bloco de combate abaixo NAO ataca (cai para o
        # explorar) — o dano serve para ligar o sensor e para a defesa
        # (recuo/frasco), nunca para bater no vazio. O auto-alimentacao
        # antiga (69 ataques em 43 s com "Inimigo: nao") era movimento
        # do proprio golpe + ruido do orbe de HP marcando "dano" — por
        # isso o dano aqui exige 2 leituras seguidas (ver
        # tomando_dano_confirmado acima), nunca 1 leitura isolada.
        v["ameaca"] = bool(tomando_dano_confirmado
                           or self.aproximacao_agressiva)
        # BARRA ESTAVEL NA MESMA POSICAO (Joao, 07/12/2026 16:31): a
        # pedra vermelha muda de lugar a cada frame; barra de verdade
        # move-se devagar. So vale como barra se estiver a <= 80 px da
        # ultima barra vista; senao o contador recomeca (fragmento
        # isolado nunca chega a 2 leituras na mesma posicao).
        barra_perto_bruto = bool(
            ini is not None and ini.get("fonte") == "barra"
            and dist is not None and dist <= self.cfg["sensor"]["distancia_max_px"])
        if barra_perto_bruto:
            # MESMA DETECCAO (IoU em forma de distancia — ver
            # mesma_deteccao): a barra de verdade move-se devagar;
            # a pedra vermelha pula de lugar e recomeca o contador.
            if (self._barra_ult_pos is not None
                    and mesma_deteccao(
                        ini, {"x": self._barra_ult_pos[0],
                              "y": self._barra_ult_pos[1]},
                        self.cfg["sensor"]["estabilidade_px"])):
                self._barra_estavel_cont += 1
            else:
                self._barra_estavel_cont = 1
            self._barra_ult_pos = (ini["x"], ini["y"])
        else:
            self._barra_estavel_cont = 0
            self._barra_ult_pos = None
        barra_estavel = bool(barra_perto_bruto
                             and self._barra_estavel_cont >= self.cfg["sensor"]["leituras_confirmar"])
        # O latch abaixo exige cont_barra_seg >= 2: as 2 leituras
        # estaveis ja contam (senao seriam 3 leituras ate travar).
        if barra_perto_bruto:
            self.cont_barra_seg = self._barra_estavel_cont
        hostil_bruto = bool(
            barra_estavel
            or (self.chefe_ativo and ini is not None
                and ini.get("fonte") == "movimento"
                and dist is not None and dist <= self.cfg["sensor"]["distancia_max_px"])
            or tomando_dano_confirmado)
        barra_vista = bool(ini is not None
                           and ini.get("fonte") == "barra")
        barra_perto = bool(barra_vista and dist is not None
                           and dist <= self.cfg["sensor"]["distancia_max_px"])
        mov_chefe_perto = bool(
            self.chefe_ativo and ini is not None
            and ini.get("fonte") == "movimento"
            and dist is not None and dist <= self.cfg["sensor"]["distancia_max_px"])
        # --- SENSOR ESTAVEL v2 (Joao, 07/12/2026 16:12 + 16:18):
        # Regra final do SIM: (barra vermelha PERTO, <= 250 px) OU
        # (dano confirmado no HP). Barra longe entra e sai do campo de
        # visao e fazia o sensor piscar SIM/NAO sem parar; dano quer
        # dizer que tem inimigo atacando, mesmo sem barra perto.
        # Histerese: so liga com 2 leituras seguidas confirmadas e so
        # desliga depois de 2,5 s sem nenhuma confirmacao. Enquanto
        # ligado, v["inimigo"] fica na ultima posicao confirmada.
        if hostil_bruto:
            self.cont_barra_seg += 1
            self.ult_barra_vista = agora_t
            if ini is not None and (barra_perto or mov_chefe_perto):
                pos = dict(ini)
            elif ini is not None and ini.get("fonte") == "movimento":
                pos = dict(ini)  # dano + movimento: posicao do atacante
            else:
                pos = None  # dano sem nada visivel: SIM sem posicao
            if self.inimigo_estavel is None:
                # PRECISAO (Joao, 07/12/2026 22:51 — "deixa a IA mais
                # precisa"): barra vermelha valida = 2 leituras (como
                # antes); MOVIMENTO sozinho (sem barra, sem chefe) = 3
                # leituras — o movimento e o sinal mais ruidoso (o
                # proprio golpe da IA criava "movimento" no anel de
                # visao e o sensor travava num falso inimigo). Dano
                # sem posicao continua sem atacar no vazio.
                _mov_sozinho = bool(pos is not None
                                    and pos.get("fonte") == "movimento"
                                    and not barra_perto and not mov_chefe_perto)
                _leituras_necessarias = (
                    self.cfg["sensor"]["leituras_confirmar"] + 1
                    if _mov_sozinho
                    else self.cfg["sensor"]["leituras_confirmar"])
                # CONFIANCA (glossario IA + confianca-06.py, 08/12/2026):
                # alem das leituras, a deteccao precisa de confianca
                # >= 0.6. A formula reproduz as regras acima (barra 2
                # leituras = 0.7; movimento sozinho 2 = 0.5, rejeitado;
                # movimento + chefe 2 = 0.7) — o limiar vira 1 numero
                # configuravel em vez de 2 regras separadas.
                _conf = confianca_inimigo(
                    (pos or {}).get("fonte", "dano"), self.cont_barra_seg,
                    tomando_dano_confirmado, mov_chefe_perto,
                    fontes=self.cfg.get("binario"))
                self.confianca_atual = _conf
                _conf_min = float(self.cfg["sensor"].get(
                    "confianca_min", 0.6) or 0.6)
                if (self.cont_barra_seg >= _leituras_necessarias
                        and _conf >= _conf_min):
                    self.inimigo_estavel = (
                        pos if pos is not None else
                        {"x": CX, "y": CY, "dist": 0.0, "fonte": "dano"})
                    self.inimigo_estavel["rotulo"] = rotulo_inimigo(
                        self.inimigo_estavel, self.chefe_ativo)
                    self.n_deteccao_confirmada += 1
                    log("INIMIGO CONFIRMADO "
                        f"({_leituras_necessarias} leituras seguidas, "
                        f"confianca {_conf:.2f} >= {_conf_min:.2f}) — "
                        "sensor travado em SIM "
                        f"({self.inimigo_estavel['fonte']})")
            elif pos is not None:
                self.inimigo_estavel = pos
                self.inimigo_estavel["rotulo"] = rotulo_inimigo(
                    self.inimigo_estavel, self.chefe_ativo)
            # se pos None, mantem a ultima posicao travada
        else:
            self.cont_barra_seg = 0
            # PRECISAO: algo visivel mas NAO confirmado (barra que
            # pulou de lugar, movimento isolado, dano de 1 leitura)
            # conta como rejeicao do sensor — a metrica de precisao
            # da rodada usa isso + ataques sem inimigo.
            if ini is not None:
                self.n_sensor_rejeitado += 1
            if (self.inimigo_estavel is not None
                    and agora_t - self.ult_barra_vista > self.cfg["sensor"]["tempo_sem_confirmacao_s"]):
                self.inimigo_estavel = None
                log(f"INIMIGO: sem confirmacao ha {self.cfg['sensor']['tempo_sem_confirmacao_s']} s — sensor volta para NAO")
        hostil_estavel = self.inimigo_estavel is not None
        if hostil_estavel != self._hostil_estavel_ant:
            self.n_trocas_inimigo += 1
            self._hostil_estavel_ant = hostil_estavel
            if hostil_estavel:
                # REACAO HUMANA (guia movimentos humanos, 08/12/2026):
                # 180-450 ms ALEATORIOS entre ver o inimigo e o 1o
                # golpe — um humano nao reage sempre no mesmo tempo.
                # So vale para o 1o golpe num inimigo NOVO (nunca em
                # rajada, critico, revidar ou chefe — ver o gate no
                # _combate_ou_explorar).
                _r_min = float(self.cfg.get("execucao", {}).get(
                    "tempo_reacao_min_ms", 180) or 0)
                _r_max = float(self.cfg.get("execucao", {}).get(
                    "tempo_reacao_max_ms", 450) or 0)
                if _r_max <= 0:
                    _r_ms = 0
                elif _r_max > _r_min:
                    _r_ms = self._rng.uniform(_r_min, _r_max)
                else:
                    _r_ms = _r_min
                self._reacao_ate = agora_t + _r_ms / 1000.0
        v["hostil"] = hostil_estavel
        # CORRECOES BINARIAS (08/12/2026): os 9 SIM/NAO do tick,
        # calculados de uma vez (ver decisoes_binarias) — o combate
        # e o overlay leem estes booleanos em vez de recomparar
        # numeros. travado_s = tempo sem se mover (0 se andando).
        _trav_s = (agora_t - self.travado_desde
                   if self.travado_desde is not None else 0.0)
        self.binario = decisoes_binarias(
            self.cfg, confianca=getattr(self, "confianca_atual", None),
            chefe=self.chefe_ativo, rajada_pct=self.ult_rajada_pct,
            rajada_idade_s=agora_t - self.ult_rajada, hp=hp, mana=mana,
            tomando_dano=tomando_dano_confirmado, travado_s=_trav_s,
            chefe_dist_px=dist)
        # MULTI-INIMIGO (Joao, 07/12/2026 17:21): >= 2 barras validas
        # perto (a visao ja contou em v["n_barras"]) com o sensor hostil
        # travado = grupo confirmado. Nao precisa de trava extra: o
        # latch de 2 leituras do hostil ja protege contra flicker.
        # Mira no CENTRO do grupo (v["grupo_xy"]): o Y (Pancada) e o
        # RB (Esmaga) sao em area e pegam varios de uma vez — mirar no
        # inimigo mais proximo sozinho desperdica o AoE.
        self.n_inimigos = int(v.get("n_barras", 0) or 0) if hostil_estavel else 0
        self.multi_ativo = bool(hostil_estavel and self.n_inimigos >= 2)
        alvo_combate = ini
        dist_combate = dist
        if self.multi_ativo and v.get("grupo_xy") is not None:
            gx, gy = v["grupo_xy"]
            alvo_combate = {"x": gx, "y": gy,
                            "dist": math.hypot(gx - CX, gy - CY),
                            "fonte": "barra"}
            dist_combate = alvo_combate["dist"]
        if hostil_estavel:
            v["inimigo"] = self.inimigo_estavel
            ini = self.inimigo_estavel
            dist = ini["dist"]
        else:
            v["inimigo"] = None
            ini = None
            dist = None
        # EXPLORAR x ATACAR: hostil ESTAVEL -> ATACAR; senao EXPLORAR
        # (so anda, nao ataca). Sem carencia no bruto: perdeu o hostil
        # estavel, volta ja. E o combo recomeca do zero (Y) no proximo
        # inimigo.
        if v["hostil"]:
            self.ult_hostil_visto = agora_t
            self.em_explorar = False
        else:
            self.em_explorar = True
            self.combo_passo = 0
            self._seq_var = []
            self._seq_var_idx = 0
            # inimigo morreu/sumiu (sensor estavel desligou) — o foco no
            # combo acaba junto: nao atacar o ultimo lugar conhecido.
            self._combo_lock = False
            self._combo_lock_alvo = None
        # varredura Y so depois de um inimigo DE VERDADE (hostil) — nunca
        # atras de movimento nao hostil (NPC/ave na vila).
        if v["hostil"]:
            self.ult_inimigo_visto = agora_t

        # inimigo de verdade: SO barra vermelha (a varredura Y foi
        # removida, mas o registro fica coerente com o portao de ataque).
        if barra_vista:
            self.ult_inimigo_real_visto = agora_t

        # --- SABEDORIA: rajada de chefe (Kabala mergulho / Azarian) ---
        # Queda >= 10% num so tick: recuar na hora com LB+RT (modulo de
        # movimentacao escolhe a direcao) e depois reposicionar 1,5 s.
        # --- rajada: confirmacao binaria em 2 ticks (Joao, 08/12/2026) ---
        # "RAJ -81%" suspeito: 1 tick sozinho pode ser leitura errada
        # do orbe (o orbe pisca e o HP le ~0 por 1 frame) — a rajada
        # so vira SIM no tick SEGUINTE, se o HP continuar baixo (nao
        # voltou mais da metade da queda). Se voltou = leitura falsa:
        # ignora e conta (n_rajada_falsa). A resposta (recuo + frasco
        # urgente) sai so quando confirmar — 1 tick de atraso (~80 ms)
        # nao muda a sobrevivencia e mata os falsos positivos.
        _queda_resp = None
        if self._rajada_suspeita is not None:
            _hp_antes, _q_susp, _t_susp = self._rajada_suspeita
            if hp_raw <= _hp_antes - _q_susp * 0.5:
                _queda_resp = _hp_antes - hp_raw
                self._rajada_suspeita = None
            elif agora_t - _t_susp >= 0.5:
                self._rajada_suspeita = None
                self.n_rajada_falsa += 1
                log(f"RAJADA FALSA (leitura do orbe): -{_q_susp * 100:.0f}% "
                    f"sumiu no tick seguinte — ignorada (n={self.n_rajada_falsa})")
        if _queda_resp is None and queda >= self.cfg["sobrevivencia"]["rajada_min"] \
                and (agora_t - self.inicio) >= 5.0:
            if self._rajada_suspeita is None:
                # hp_antes = hp atual + queda (hp_ant_raw ja foi atualizado)
                self._rajada_suspeita = (hp_raw + queda, queda, agora_t)
                log(f"RAJADA SUSPEITA: -{queda * 100:.0f}% num tick — "
                    "confirmando no proximo tick")
            else:
                _hp_antes, _q_susp, _t_susp = self._rajada_suspeita
                self._rajada_suspeita = (_hp_antes, _hp_antes - hp_raw, _t_susp)
        # Aquecimento (5 s): a leitura pode ser transitoria (a tela
        # escurece ao abrir um dialogo) — ignorar rajadas nesse periodo.
        # MODO CHEFE (07/12/2026 14:44, 3 mortes p/ Maraketh): o erro
        # era voltar a atacar 1,5-2 s depois da rajada (log 14:43:34
        # -37% -> 14:43:36 ATACAR COMBO X -> 14:43:37 -93% -> morto).
        # Agora: afastar 4 s SEM atacar + frasco urgente; so re-engajar
        # com HP >= 70% (o bloco CHEFE-afastar abaixo faz cumprir isso).
        if _queda_resp is not None:
            queda = _queda_resp
            if self.npc is not None and self.npc.ativo:
                self.npc.abortar("rajada de chefe — sobrevivencia primeiro")
            dx, dy = self.mov.recuar(agora_t)
            self.recuo_ate = agora_t + 1.0
            self.ult_rajada = agora_t
            # SENSORES (Joao, 07/12/2026 16:56): guarda a ultima rajada
            # para mostrar no overlay/log (sensor de dano/rajada).
            self.ult_rajada_pct = queda
            # EQUILIBRIO (Joao, 07/12/2026 17:55): com HP >= 70% o
            # afastar apos a rajada e curto (2 s, config
            # afastar_chefe_hp_alto_s) — a rajada ja passou, nao precisa
            # ficar 4 s de escudo com a vida cheia. Com HP < 70%
            # continua 4 s (defesa forte so quando a vida esta baixa).
            afastar_s = (self.cfg["sobrevivencia"]["afastar_chefe_hp_alto_s"]
                         if hp >= 0.70
                         else self.cfg["sobrevivencia"]["afastar_chefe_s"])
            self.afastar_chefe_ate = agora_t + afastar_s
            self.frasco_urgente = True
            # GUIA DE MOVIMENTACAO (Joao, 07/12/2026 18:11): "desviar de
            # projetil — ESPACO + direcao lateral, cruze a linha de fogo".
            # Dano que vem de LONGE (sem inimigo perto, dist > 250 px ou
            # sem barra visivel) e projetil/rajada a distancia: em vez de
            # recuar para tras em linha reta (o projetil acompanha), da
            # um PASSO LATERAL (90 graus, reposicionar) com escudo (RT).
            # De perto (chefe colado) mantem o recuo LB+RT de sempre.
            if dist is None or dist > 250:
                dx2, dy2 = self.mov.reposicionar()
                self.n_desviar_projetil += 1
                self.regra = ("DESVIAR PROJÉTIL: dano à distância — "
                              "passo lateral + escudo")
                log(f"DESVIAR PROJÉTIL: -{queda*100:.0f}% de longe — "
                    f"passo lateral + RT (n={self.n_desviar_projetil})")
                self._combo_lock = False
                self._combo_lock_alvo = None
                return ("DESVIAR PROJÉTIL",
                        (dx2, dy2, 0, 0, 0, 0, 255), 300)
            self.regra = "rajada de chefe (>=10% num tick) — LB+RT"
            log(f"RAJADA CHEFE: -{queda*100:.0f}% num tick — recuando LB+RT "
                f"(afastado ate +{afastar_s:.0f} s, frasco urgente)")
            # FOCO NO COMBO: rajada forte QUEBRA o foco (sobrevivencia).
            self._combo_lock = False
            self._combo_lock_alvo = None
            # ROLAR ATRAVES (Joao, 07/12/2026 23:46 — corpo a corpo):
            # com o chefe COLADO, recuar em linha reta fica no cone
            # frontal do proximo golpe — rola DE LADO (passo lateral
            # + LB + RT), atravessando o flanco dele. dx, dy ja vem
            # de recuar(); aqui viram o passo lateral.
            if (self.chefe_ativo and dist is not None
                    and dist <= self.cfg["sobrevivencia"].get(
                        "rolar_atraves_dist_px", 200)
                    and self.cfg["sobrevivencia"].get(
                        "rolar_atraves_chefe", True)):
                dx2, dy2 = self.mov.reposicionar()
                if dx2 or dy2:
                    dx, dy = dx2, dy2
                    self.n_rolar_atraves += 1
                    log(f"ROLAR ATRAVES: chefe colado ({dist:.0f}px) — "
                        f"rolando de lado (n={self.n_rolar_atraves})")
            return ("RAJADA CHEFE recuar", (dx, dy, 0, 0, LB, 0, 255), 300)

        # --- critico: HP < 25% -> recuo + bloqueio; fugir, nao parar ---
        # MODO CHEFE (07/12/2026 14:44): o "CRITICO parar" antigo
        # desligava a IA com HP < 30% por 5 s e deixava o Darkmaister
        # PARADO no meio do chefe — morte certa. Agora ele continua
        # fugindo (LB p/ tras + RT escudo + frasco D-pad cima no mesmo
        # estado) ate recuperar; so para se HP < 12% por mais de 10 s
        # (travado de verdade, sem recuperacao nenhuma).
        if hp < 0.25:
            # FOCO NO COMBO: HP critico QUEBRA o foco (sobrevivencia).
            self._combo_lock = False
            self._combo_lock_alvo = None
            if (agora_t - self.inicio) < 5.0:
                # aquecimento: a leitura pode ser transitoria (a tela
                # escurece ao abrir um dialogo — foi o "CRITICO HP=24%"
                # falso ao reiniciar em 12:30:12) — so levanta o escudo,
                # sem pulo de fuga e sem contagem de parada.
                return ("CRITICO bloquear", (0, 0, 0, 0, 0, 0, 255), 300)
            if self.critico_desde is None:
                self.critico_desde = agora_t
                if self.npc is not None and self.npc.ativo:
                    self.npc.abortar("HP critico — sobrevivencia primeiro")
                log(f"CRITICO HP={hp*100:.0f}%: LB para tras + RT + frasco")
                dx, dy = -self.mov.dir_atual[0], -self.mov.dir_atual[1]
                return ("CRITICO recuar", (dx, dy, 0, 0, LB | DPAD_CIMA, 0, 255), 300)
            if hp < 0.12 and (agora_t - self.critico_desde) > 10.0:
                self.parar(f"CRITICO sem recuperar (HP={hp*100:.0f}%)")
                return ("CRITICO parar", (0, 0, 0, 0, 0, 0, 255), 500)
            # FUGA DE VERDADE (Joao, 07/12/2026 14:56): o 1o tick ja deu
            # o salto LB; ficar pulando LB todo tick nao afasta (o salto
            # sem mira cai no lugar). Agora CORRE para tras com o escudo
            # levantado + frasco — distancia de verdade do chefe.
            dx, dy = -self.mov.dir_atual[0], -self.mov.dir_atual[1]
            log(f"CRITICO fugir HP={hp*100:.0f}%: correndo p/ tras + RT + frasco")
            return ("CRITICO fugir", (dx, dy, 0, 0, DPAD_CIMA, 0, 255), 300)
        self.critico_desde = None

        # --- frascos (2 leituras seguidas; cooldown 3,0 s vida / 5,0 s mana,
        # 1,0 s / 2,5 s em critico) ---
        # usa HP bruto (sem suavizacao): o HP suavizado atrasa e o frasco
        # saia tarde (ex.: 70% em vez de 85% na rodada observar)
        # GUARDA CONTRA SPAM (Vale dos Titas, 13:14): o HP ficou parado
        # em 83-84% e o frasco disparou 69x em 198 s sem curar — cada
        # "1" de teclado troca o modo de entrada (controle -> teclado)
        # e o analogico para de andar. Se 3 frascos seguidos nao subirem
        # o HP em >=2% em 5 s, suprime o frasco por 60 s (frasco vazio,
        # tecla nao chegando, ou leitura do orbe errada).
        if self.frasco_aguardando_efeito_ate > 0.0 \
                and agora_t > self.frasco_aguardando_efeito_ate:
            self.frasco_aguardando_efeito_ate = 0.0
            # PRECISAO (Joao, 08/12/2026): antes, qualquer HP que nao
            # subisse >=2% contava como "sem efeito" — inclusive HP
            # CAINDO por dano do chefe (a cura existia, o dano era
            # maior). Na rodada 8 o HP ficou parado em 81% e o frasco
            # foi suprimido 3x sem estar vazio. Agora so conta como
            # sem efeito o HP PARADO (nem sobe nem cai): se caiu >1%
            # e dano superando a cura — inconclusivo, nao conta.
            if hp_raw >= (self.frasco_hp_antes or 0.0) + 0.02:
                self.frasco_sem_efeito = 0
            elif hp_raw >= (self.frasco_hp_antes or 0.0) - 0.01:
                self.frasco_sem_efeito += 1
                if self.frasco_sem_efeito >= 3:
                    self.frasco_sem_efeito = 0
                    self.frasco_suprimido_ate = agora_t + 60.0
                    log("FRASCO sem efeito 3x (HP nao subiu) — "
                        "suprimido por 60 s")
        # MODO CHEFE: contra chefe (ou hostil perto) o frasco de vida
        # sai mais cedo, aos 90% em vez de 85% — contra rajadas de
        # -15/-22% por tick, esperar 85% e tarde demais. E em emergencia
        # (HP < 50%) a supressao por "3x sem efeito" e ignorada: morrer
        # por nao beber e pior que o spam (que ja nao existe mais — o
        # frasco agora e D-pad, nao tecla "1").
        limiar_vida = (self.cfg["frascos"]["hp_vida_chefe"] if (self.chefe_ativo
                               or (v.get("hostil") and dist is not None
                                   and dist <= 180)) else self.cfg["frascos"]["hp_vida"])
        if hp_raw >= limiar_vida:
            self.frasco_urgente = False
        if hp_raw < limiar_vida:
            self.cont_vida_baixa += 1
        else:
            self.cont_vida_baixa = 0
        if mana < self.cfg["frascos"]["hp_mana"]:
            self.cont_mana_baixa += 1
        else:
            self.cont_mana_baixa = 0
        # PRECISAO (Joao, 07/12/2026 16:54): frasco cura AO LONGO de
        # 2-3 s — beber a cada 1,0 s gasta carga sem curar mais (o
        # log da morte das 16:51 mostra frasco de vida a cada 1-2 s
        # com HP subindo devagar). Cooldown 3,0 s p/ vida e 5,0 s
        # p/ mana quando NAO e critico; em critico (HP < 25% / mana
        # < 10%) mantem 1,0 s / 2,5 s — morrer por nao beber e pior.
        cooldown_vida = (self.cfg["frascos"]["cooldown_vida_critico_s"]
                         if hp_raw < self.cfg["frascos"]["hp_critico"]
                         else self.cfg["frascos"]["cooldown_vida_s"])
        cooldown_mana = (self.cfg["frascos"]["cooldown_mana_critico_s"]
                         if mana < self.cfg["frascos"]["mana_critico"]
                         else self.cfg["frascos"]["cooldown_mana_s"])
        # GUARDA ANTI-SPAM FORA DE COMBATE (Joao, 08/12/2026 — "frasco
        # de vida em spam com HP em 81% sem inimigo"): sem inimigo,
        # sem chefe e sem rajada recente, beber com HP >= 60% e
        # desperdicio (as cargas so voltam matando; o HP regenera
        # sozinho). Fora de combate o frasco de vida so sai com HP
        # < 60%. Em combate (hostil/chefe/perigo) os limiares normais
        # valem. Usa os SIM/NAO binarios (decisoes_binarias).
        _fora_combate = (not v.get("hostil") and not self.chefe_ativo
                         and not self.binario.get("perigo"))
        _frasco_bloqueado = bool(_fora_combate and hp_raw >= 0.60)
        if (self.cont_vida_baixa >= 2
                or (self.frasco_urgente and hp_raw < limiar_vida)) \
                and (agora_t - self.ult_frasco_vida) > cooldown_vida \
                and (agora_t >= self.frasco_suprimido_ate
                     or hp_raw < 0.50) \
                and not _frasco_bloqueado:
            self.ult_frasco_vida = agora_t
            self.cont_vida_baixa = 0
            # nao reinicia a janela de avaliacao se ja houver uma
            # pendente: o intervalo entre frascos (2,5 s) e menor que a
            # janela (5 s), e reiniciando a avaliacao nunca dispara —
            # foi o bug das 13:19 (frasco continuou em spam).
            if self.frasco_aguardando_efeito_ate <= 0.0:
                self.frasco_hp_antes = hp_raw
                self.frasco_aguardando_efeito_ate = agora_t + 5.0
            # FRASCO VIA D-PAD (controle): a tecla "1" de teclado troca
            # o modo de entrada (controle -> teclado) e o analogico para
            # de andar — foi o que travou o Darkmaister no Vale dos
            # Titas (13:23). No modo Controle os frascos sao no D-pad:
            # cima = slot 1 (vida), direita = slot 2 (mana). 300 ms
            # para o jogo registrar. A guarda de eficacia (3x sem
            # efeito -> suprime 60 s) continua valendo.
            self.n_frascos += 1
            log(f"frasco de vida HP={hp*100:.0f}% (D-pad cima)")
            return ("FRASCO vida", (0, 0, 0, 0, DPAD_CIMA, 0, 0), 300)
        if self.cont_mana_baixa >= 2 and (agora_t - self.ult_frasco_mana) > cooldown_mana \
                and agora_t >= self.frasco_mana_suprimido_ate:
            self.ult_frasco_mana = agora_t
            self.cont_mana_baixa = 0
            self.n_frascos += 1
            if self.frasco_mana_aguardando_efeito_ate <= 0.0:
                self.frasco_mana_antes = mana
                self.frasco_mana_aguardando_efeito_ate = agora_t + 5.0
            log("frasco de mana (D-pad direita)")
            return ("FRASCO mana", (0, 0, 0, 0, DPAD_DIR, 0, 0), 300)
        # Guarda de eficacia do frasco de MANA (espelho da de vida):
        # se 3 frascos seguidos nao subirem a mana em >= 5% em 5 s,
        # o frasco esta vazio — suprime por 60 s em vez de beber no
        # vazio a cada 2,5 s (foi o spam das 16:13-16:15 com mana 0%).
        if self.frasco_mana_aguardando_efeito_ate > 0.0 \
                and agora_t > self.frasco_mana_aguardando_efeito_ate:
            self.frasco_mana_aguardando_efeito_ate = 0.0
            # Mesmo criterio da de vida (08/12/2026): so conta como
            # sem efeito a mana PARADA; mana caindo = gasto maior que
            # a reposicao, nao frasco vazio.
            if mana >= (self.frasco_mana_antes or 0.0) + 0.05:
                self.frasco_mana_sem_efeito = 0
            elif mana >= (self.frasco_mana_antes or 0.0) - 0.01:
                self.frasco_mana_sem_efeito += 1
                if self.frasco_mana_sem_efeito >= 3:
                    self.frasco_mana_sem_efeito = 0
                    self.frasco_mana_suprimido_ate = agora_t + 60.0
                    log("FRASCO DE MANA sem efeito 3x (mana nao subiu) — "
                        "suprimido por 60 s (frasco vazio)")

        # --- RECUPERAR LONGE (Joao, 07/12/2026 14:56 + 16:15): HP baixo ---
        # Causa da 4a morte (14:53): 20 s lutando com HP 13-30% — o
        # frasco curava (28% -> 54%) mas o dano voltava, e ele ficou
        # no canto trocando golpe ate a rajada final. Agora: HP baixo
        # CORRE para longe do inimigo (escudo levantado, frasco, SEM
        # atacar) e so volta com HP >= 70% E 4 s sem dano. O frasco
        # (bloco acima) continua podendo sair durante a fuga.
        # Contra CHEFE o limiar e 60% (nao 35%): a 6a morte (16:15) foi
        # uma rajada de -48% com HP 45% — a 35% ele ja estava morto
        # antes de fugir. Rajada de chefe mata com HP < 60%.
        limiar_recuperar = (self.cfg["sobrevivencia"]["hp_recuperar_chefe"]
                            if self.chefe_ativo else self.cfg["sobrevivencia"]["hp_recuperar"])
        if self.recuperar_desde is None and hp < limiar_recuperar:
            self.recuperar_desde = agora_t
            log(f"RECUPERAR LONGE: HP={hp*100:.0f}% — fugindo para recuperar")
        if self.recuperar_desde is not None:
            if hp >= self.cfg["sobrevivencia"]["hp_voltar_luta"] and (agora_t - self.ult_dano) > 4.0:
                log(f"RECUPERADO: HP={hp*100:.0f}% — voltando a luta")
                self.recuperar_desde = None
            else:
                if ini is not None:
                    edx, edy = CX - ini["x"], CY - ini["y"]
                else:
                    edx, edy = -self.mov.dir_atual[0], -self.mov.dir_atual[1]
                mag = math.hypot(edx, edy) or 1.0
                sx, sy = edx / mag, edy / mag
                lx = int((sx - sy) / 2 * 18000)
                ly = int((sx + sy) / 2 * 18000)
                lx = max(-20000, min(20000, lx))
                ly = max(-20000, min(20000, ly))
                self.mov.dir_atual = (lx, ly)
                self.regra = "HP baixo — fugindo para recuperar (sem atacar)"
                # FOCO NO COMBO: fugir para recuperar QUEBRA o foco.
                self._combo_lock = False
                self._combo_lock_alvo = None
                return ("RECUPERAR LONGE fugir", (lx, ly, 0, 0, DPAD_CIMA, 0, 255), 300)

        # --- MODO CHEFE: afastado apos rajada — sem atacar ---
        # Apos uma rajada (>= 10% num tick) a IA ficava so 1,5 s
        # reposicionando e voltava a atacar — o chefe batia de novo e
        # matava (14:43: -37% -> ATACAR -> -93% -> morto). Agora fica
        # 4 s afastado, de lado com o escudo levantado (RT), sem atacar.
        # So volta a lutar com HP >= 70%; se o HP nao recuperar, o
        # afastamento se estende (max. 20 s desde a rajada — depois
        # disso, se HP >= 50%, re-engaja com cautela; abaixo de 35% o
        # RECUPERAR LONGE assume).
        # O frasco (bloco acima) continua podendo sair durante o
        # afastamento — ele tem prioridade e retorna antes daqui.
        if agora_t < self.afastar_chefe_ate \
                and (agora_t - self.ult_rajada) <= 20.0:
            if hp < 0.70 and self.chefe_ativo:
                self.afastar_chefe_ate = max(self.afastar_chefe_ate,
                                             agora_t + 1.0)
            # JANELA DE ATAQUE (Joao, 07/12/2026 17:21 + 17:55):
            # EQUILIBRIO (17:55): a janela NUNCA abria na rodada
            # 17:52 (0x em 116 s) — 2 motivos: (1) o _combo marcava
            # ult_rajada a cada ciclo, entao o guarda ">= 1,5 s desde
            # a rajada" e ">= 2 s desde o fim do ciclo" so se
            # cumpriam no instante exato em que o afastar expirava
            # (2,0 s); (2) o hostil_estavel piscava (o chefe e visto
            # por movimento, sem barra) e a janela exigia o latch.
            # Agora: ult_rajada so marca rajada de verdade; o respiro
            # exigido e o mesmo respiro curto (0,8 s com HP >= 70%);
            # a distancia aceita ate 250 px (alcance do sensor); e
            # contra chefe vale tambem o alvo por movimento (a barra
            # do topo confirma o chefe — nao e ataque no vazio). Com
            # HP < 70% a janela nao abre — defesa forte continua.
            respiro_janela = (self.cfg["combo"]["respiro_chefe_hp_alto_s"]
                              if hp >= 0.70
                              else self.cfg["combo"]["respiro_chefe_s"])
            alvo_janela = (hostil_estavel
                           or (self.chefe_ativo and ini is not None
                               and ini.get("fonte") == "movimento"))
            if (hp >= self.cfg["sobrevivencia"]["hp_voltar_luta"]
                    and mana >= 0.30 and alvo_janela and ini is not None
                    and dist_combate is not None and dist_combate <= 250
                    and (agora_t - self.ult_rajada)
                    >= self.cfg["sobrevivencia"]["janela_ataque_s"]
                    and (agora_t - self.ult_ciclo_fim)
                    >= respiro_janela):
                log(f"JANELA DE ATAQUE vs chefe (HP={hp*100:.0f}%) — 1 ciclo")
                return self._combate_ou_explorar(
                    v, agora_t, hp, mana, alvo_combate, dist_combate,
                    tomando_dano_confirmado)
            if hp < 0.50:
                dx, dy = self.mov.recuar(agora_t)
            else:
                dx, dy = self.mov.reposicionar()
            self.regra = "chefe: afastado apos rajada — escudo, sem atacar"
            # FOCO NO COMBO: afastar de chefe QUEBRA o foco.
            self._combo_lock = False
            self._combo_lock_alvo = None
            self.n_tick_afastar += 1
            return ("CHEFE afastar RT", (dx, dy, 0, 0, 0, 0, 255), 300)

        # --- FOCO NO COMBO (Joao, 07/12/2026 16:34) ---
        # Durante o combo (trava ativa) e com o inimigo ainda hostil, a
        # IA vai DIRETO para o combate no alvo travado — pula recuo,
        # ritmo, escudo parado, NPC, item unico, desvio antecipado e
        # travado/desviar. Nao troca de alvo no meio do combo: mira na
        # posicao travada, nao no inimigo mais proximo do frame atual.
        # Rajada, critico, frasco, recuperar e afastar de chefe estao
        # ACIMA daqui — sobrevivencia continua podendo interromper.
        if self._combo_lock and v.get("hostil") and ini is not None:
            alvo = dict(self._combo_lock_alvo) if self._combo_lock_alvo else dict(ini)
            alvo["dist"] = math.hypot(alvo["x"] - CX, alvo["y"] - CY)
            alvo.setdefault("fonte", "barra")
            return self._combate_ou_explorar(v, agora_t, hp, mana, alvo,
                                             alvo["dist"],
                                             tomando_dano_confirmado)

        # --- recuo: dano sem inimigo visivel (rajada de fora da tela) ---
        if tomando_dano and (ini is None or (dist is not None and dist > 420)):
            self.n_recuos += 1
            if self.npc is not None and self.npc.ativo:
                self.npc.abortar("tomando dano — sobrevivencia primeiro")
            dx, dy = self.mov.recuar(agora_t)
            self.recuo_ate = agora_t + 1.0
            self.regra = "rajada de fora da tela — LB+RT e reposicionar"
            log(f"RECUO: dano sem inimigo visivel (HP={hp*100:.0f}%)")
            return ("RECUO LB+RT", (dx, dy, 0, 0, LB, 0, 255), 500)

        # --- SABEDORIA: ritmo de combate (Mano Imp) — apos recuar, ---
        # reposicionar 1,5 s para o lado antes de atacar de novo.
        if agora_t < self.recuo_ate:
            dx, dy = self.mov.reposicionar()
            self.regra = "ritmo: reposicionar apos desvio antes de atacar"
            return ("RITMO reposicionar", (dx, dy, 0, 0, 0, 0, 0), 100)

        # --- SABEDORIA: escudo de energia recarrega parado ---
        # HP < 65% e 4 s sem dano: ficar parado (recarrega o escudo) em vez
        # de andar/atacar; so quando nao ha inimigo perto.
        if hp < 0.65 and (agora_t - self.ult_dano) > 4.0 \
                and (ini is None or (dist is not None and dist > 180)):
            self.regra = "escudo recarregando parado (4s sem dano)"
            return ("RECUPERAR escudo", (0, 0, 0, 0, 0, 0, 0), 1000)

        # --- NPCs: conversar com Zarka/Shambrin (so sem inimigo de verdade) ---
        # A maquina de NPC so anda quando nao ha barra vermelha por perto;
        # com inimigo, o combate abaixo assume.
        if self.npc is not None and self.npc.ativo:
            if ini is not None and ini.get("fonte") == "barra":
                self.npc.abortar("inimigo com barra vermelha por perto")
            else:
                res = self.npc.passo(v, agora_t, self.mov,
                                     tomando_dano=tomando_dano)
                if res is not None:
                    self.regra = self.npc.regra
                    return res

        # --- SAIR DO CHECKPOINT (Joao, 07/12/2026 22:45) ---
        # Nos primeiros segundos da rodada (revive/login no
        # checkpoint, chefe rondando ali) NAO parar para bau/item:
        # andar no rumo da missao ate sair da area. Combate, frasco
        # e fuga ja passaram acima e continuam ativos.
        em_saida_checkpoint = agora_t < self.sair_checkpoint_ate
        if em_saida_checkpoint and not self._saida_checkpoint_logada:
            self._saida_checkpoint_logada = True
            log(f"SAIR DO CHECKPOINT: {self.sair_checkpoint_ate - agora_t:.0f}s "
                "sem parar para bau/item — rumo da missao (chefe ronda aqui)")
        elif not em_saida_checkpoint and self._saida_checkpoint_logada \
                and getattr(self, "_saida_checkpoint_fim_logada", False) is False:
            self._saida_checkpoint_fim_logada = True
            log("SAIR DO CHECKPOINT: prazo acabou — bau/item liberados")

        # --- interagiveis: bau/objeto/waypoint (Joao, 07/12/2026 18:57) ---
        # So quando seguro (sem hostil, sem chefe, HP ok, sem dano) —
        # a maquina de NPC ja passou acima (NPC ativo manda); o
        # dialogo/instancia/pausa ja foram tratados antes. Abrir o
        # bau vem ANTES de pegar item no chao: o que cair do bau so
        # aparece depois de abrir. Depois de abrir, o Equipamento
        # coleta o loot nos ticks seguintes.
        # CORRECAO POS-MORTE 17 (07/12/2026 22:59): a saida do
        # checkpoint bloqueava o prompt do WAYPOINT — justo a saida
        # para Keth pelo Mapa do Deserto. O prompt verde e o mesmo
        # para bau e waypoint (sem OCR nao da para distinguir), mas
        # 1 A no prompt ao nascer nao e farmar parado: o perigo era
        # ficar lutando/coletando ali. Na saida, bau/waypoint LIBERADO
        # (o prazo de aproximacao ja bloqueia objeto inalcançavel),
        # item/equipar continuam bloqueados (ver abaixo).
        res_int = (None if (self.chefe_ativo or v.get("hostil"))
                   else self.interag.passo(v, agora_t, self.mov, ini,
                                           hp, tomando_dano))
        if res_int is not None:
            self.regra = "bau/objeto — interagir com A (so quando seguro)"
            return res_int

        # --- equipamentos: itens no chao -> priorizar pegar ---
        # So quando nao ha inimigo de verdade por perto; nunca equipa nada
        # sozinho (so registra requisito em vermelho e recomenda talentos).
        # EQUILIBRIO (Joao, 07/12/2026 17:55): contra chefe o item NAO
        # interrompe a luta — na rodada 17:52 foram 11 tentativas de
        # pickup no meio da luta com o chefe, roubando tempo de ataque.
        # O item fica no chao e e pego quando o chefe morrer/sumir.
        self.equip.aviso_talentos(v, agora_t)
        # INVENTARIO (Joao, 07/12/2026 18:03): com o inventario aberto,
        # le a grade inteira por tier e registra no log (so log).
        self.equip.inventariar(v, agora_t)
        # ATAQUE NAO ESPERA ITEM (Joao, 07/12/2026 18:42): antes o
        # item/equipar so era bloqueado contra chefe — contra inimigo
        # normal (movimento/barra) o pickup roubava o tick do combate.
        # Na rodada 18:38 foram 207 s com 0 ataques perseguindo um
        # "unico" que era o monstro Lich Ressecado. Com inimigo
        # confirmado (hostil) o item fica no chao e a luta vem primeiro.
        # MODO HISTORIA (Joao, 07/12/2026 22:49): com o marcador
        # vermelho da missao visivel, item comum (raro/moeda/magico)
        # fica no chao — so unico/gema valem a parada. Farm so no
        # caminho, nunca desviando da missao.
        _tier_item = ((v.get("item_chao") or v.get("item_unico") or {})
                      .get("tier"))
        _pular_item_historia = bool(
            self.modo_historia and v.get("minimapa_marcador") is not None
            and _tier_item not in ("unico", "gema_quest", "runa"))
        res_eq = (None if (self.chefe_ativo or v.get("hostil")
                            or em_saida_checkpoint or _pular_item_historia)
                  else self.equip.passo(v, agora_t, self.mov, ini))
        if res_eq is not None:
            self.regra = "item no chao — priorizar pegar"
            return res_eq
        # EQUIPAR (Joao, 07/12/2026 16:35): unico ja pego e melhor que
        # o equipado -> equipar (maquina de estados, com guardas).
        res_eq = (None if (self.chefe_ativo or v.get("hostil")
                            or em_saida_checkpoint)
                  else self.equip.equipar_passo(v, agora_t, self.mov, ini, ia=self))
        if res_eq is not None:
            self.regra = "equipar item unico melhor (comparado)"
            return res_eq

        # --- DESVIO ANTECIPADO (Joao): parede ANTES de bater ---
        # Se a regiao a frente e parede (escura/uniforme) ou as bordas
        # estao parando (faixa de aviso 5-12), desvia 45° para o lado
        # mais aberto por 1,5 s — sem esperar os 2 s de travado e sem
        # empurrar parede. So explorando (sem inimigo hostil).
        bd = v.get("borda_diff")
        if (ini is None or not v.get("hostil")) and agora_t > self.desviar_ate \
                and (agora_t - self.ult_veer) > 2.5:
            parede = bool(v.get("parede_frente"))
            aviso = bd is not None and 5.0 <= bd < 12.0
            # PRECISAO: 2 leituras seguidas (ver cont_parede) — 1 frame
            # ruidoso nao desvia mais; sem parede/aviso o contador zera.
            if parede or aviso:
                self.cont_parede += 1
            else:
                self.cont_parede = 0
            if (parede or aviso) and self.cont_parede >= 2:
                be = v.get("borda_esq")
                bdif = v.get("borda_dir")
                if be is not None and bdif is not None:
                    esquerda = be >= bdif
                else:
                    esquerda = self.mov.lado_desvio > 0
                dx, dy = self.mov.dir_atual
                mag = math.hypot(dx, dy) or 19000.0
                sx, sy = (dx + dy) / mag, (dy - dx) / mag
                # perpendicular esquerda na tela (y para baixo): (sy, -sx)
                px, py = (sy, -sx) if esquerda else (-sy, sx)
                c = 0.7071
                nsx, nsy = sx * c + px * c, sy * c + py * c
                nm = math.hypot(nsx, nsy) or 1.0
                nsx, nsy = nsx / nm, nsy / nm
                nlx = int((nsx - nsy) / 2 * 19000)
                nly = int((nsx + nsy) / 2 * 19000)
                nlx = max(-20000, min(20000, nlx))
                nly = max(-20000, min(20000, nly))
                self.dir_desvio = (nlx, nly)
                self.desviar_ate = agora_t + 1.5
                self.ult_veer = agora_t
                self.veer_ativo = True
                self.veer_ate = agora_t + 1.5
                # PAREDE DE VERDADE (Joao, 07/12/2026 14:56): o desvio
                # so durava 1,5 s e o explorar voltava para o rumo base
                # (OSO) — direto na mesma parede, em loop (o overlay
                # mostrava desvios sem sair do lugar). Agora o rumo
                # desviado vale por 6 s: o explorar continua nele em
                # vez de voltar para a parede. E NAO zera mais o
                # travado_desde aqui: se o desvio nao resolver, o
                # contador de travado continua e escala p/ REAVALIAR.
                self.mov.rumo_fuga = (nlx, nly)
                self.mov.rumo_fuga_ate = agora_t + 6.0
                self.mov.n_desvios += 1
                self.regra = ("parede a frente — desvio antecipado 45° "
                              f"({'esquerda' if esquerda else 'direita'})")
                log(f"parede a frente (bd={bd}, parede={parede}) — "
                    f"desvio antecipado 45° "
                    f"{'esquerda' if esquerda else 'direita'}")
                # perdido? 4 desvios antecipados em 15 s = sem rumo:
                # PARA E REAVALIA em vez de ficar ziguezagueando — MAS
                # nunca parado no meio de luta ou com HP baixo (a
                # pausa de 2 s parado matou na 4a morte: reavaliou no
                # canto com HP 28%). Sem condicao, so desvia.
                self.ult_veers.append(agora_t)
                self.ult_veers = [t for t in self.ult_veers
                                  if agora_t - t < 15.0]
                if len(self.ult_veers) >= 4 and hp >= 0.50 \
                        and not self.chefe_ativo and not v.get("hostil"):
                    r = self._iniciar_reavaliar(
                        v, agora_t, "4 desvios antecipados em 15 s")
                    if r is not None:
                        return r

        # --- travado numa parede (bordas paradas ha 1,2s andando) ---
        # Modulo de movimentacao: desvia 90 graus e APRENDE (setor punido,
        # lado invertido se o desvio anterior falhou).
        if bd is not None and bd < 5.0:
            if self.travado_desde is None:
                self.travado_desde = agora_t
            elif (agora_t - self.travado_desde) > self.cfg["movimento"]["tempo_travado_s"] and agora_t > self.desviar_ate:
                self.travadas += 1
                if agora_t < self.recuo_ate:
                    self.mov.registrar_recuo_bloqueado()
                self.mov.registrar_travada(self.mov.dir_atual, agora_t)
                # 3a travada seguida = canto sem saida: PARAR E REAVALIAR
                # (para, le as direcoes, escolhe rumo novo) em vez de so
                # girar o rumo e bater de novo — MAS nunca com HP baixo
                # ou em luta (a pausa de 2 s parado no canto matou na
                # 4a morte). Sem condicao, desvia 90°/180° e segue.
                if self.mov.travadas_seguidas >= 2 and hp >= 0.50 \
                        and not self.chefe_ativo and not v.get("hostil"):
                    r = self._iniciar_reavaliar(
                        v, agora_t, "3a travada seguida no canto")
                    if r is not None:
                        return r
                direcao, ate, rotulo = self.mov.desviar(
                    agora_t, self.mov.dir_atual)
                self.dir_desvio = direcao
                self.desviar_ate = ate
                self.travado_desde = None
                self.veer_ativo = False
                self.sair_canto = ("volta" in rotulo
                                   or "nova direcao" in rotulo)
                self.regra = f"parede — {rotulo} (fuga de canto)"
                log(f"travado (borda_diff={bd:.1f}), {rotulo}")
        elif bd is not None and bd >= 8.0:
            self.travado_desde = None

        # --- desviar de parede em andamento ---
        if agora_t < self.desviar_ate:
            dx, dy = self.dir_desvio
            self.mov.dir_atual = (dx, dy)
            if bd is not None and bd < 5.0:
                self.mov.registrar_desvio_falhou(agora_t)
            # SAIR DO CANTO com salto (Joao, 07/12/2026 16:31): na 2a/3a
            # travada o desvio escalado sai com LB (Salto Impactante) no
            # 1o tick da fuga — um salto so, consumido aqui.
            lb_fuga = 0
            if self.mov.salto_fuga_pendente:
                lb_fuga = LB
                self.mov.salto_fuga_pendente = False
                self.mov.n_saltos += 1
                log("SAIR DO CANTO: salto LB na fuga")
            if self.veer_ativo and agora_t < self.veer_ate:
                rot = "DESVIAR ANTECIPADO"
            elif self.sair_canto:
                rot = "SAIR DO CANTO"
            else:
                rot = "DESVIAR parede"
            return (rot, (dx, dy, 0, 0, lb_fuga, 0, 0), 200)

        # --- combate / explorar (ver _combate_ou_explorar) ---
        # MULTI-INIMIGO: mira no centro do grupo (alvo_combate), nao no
        # inimigo mais proximo sozinho — o Y/RB em area pegam o grupo.
        return self._combate_ou_explorar(v, agora_t, hp, mana, alvo_combate,
                                         dist_combate, tomando_dano_confirmado)

    def rodar(self):
        # SAIR DO CHECKPOINT: armado aqui (nao no __init__, que roda
        # antes do jogo abrir) — vale do inicio da rodada.
        _saida_s = float(self.cfg.get("geral", {}).get(
            "saida_checkpoint_s", 20) or 0)
        self.sair_checkpoint_ate = time.time() + _saida_s
        self._saida_checkpoint_logada = False
        self._saida_checkpoint_fim_logada = False
        self._n_overlay = 0
        # EPOCA (glossario IA, 08/12/2026): 1 rodada = 1 epoca — uma
        # volta completa de "treino" (jogar + ajustar). Mais epocas
        # = mais aprendizado, ate um limite (os ajustes sao limitados
        # e a taxa de aprendizado e 1.0 — ver aprendizado.taxa).
        self.epoca += 1
        log(f"IA VISUAL iniciada modo={self.modo} duracao={self.duracao}s rumo={self.rumo_base}")
        log(f"EPOCA {self.epoca} — volta completa de treino (rodada {self.epoca} do dia)")
        log("SEM VARREDURA: ataques SO com barra vermelha PERTO "
            "(<= 250 px) ou movimento perto de chefe; dano confirmado "
            "liga o sensor mas NAO ataca no vazio (sem posicao)")
        log("EXPLORAR x ATACAR: em EXPLORAR ele so anda, nao ataca nada; "
            "so sai para ATACAR com inimigo confirmado (2 leituras "
            "seguidas, trava 2,5 s); pausa 0,4 s entre combos; "
            "HP < 35% foge para recuperar (60% contra chefe)")
        trazer_jogo()
        try:
            while True:
                t0 = time.perf_counter()
                agora_t = time.time()
                decorrido = agora_t - self.inicio

                # parada por tempo / controle externo
                if decorrido > self.duracao:
                    self.parar(f"tempo maximo ({self.duracao}s)")
                    break
                try:
                    # utf-8-sig: o PowerShell grava PARAR com BOM e o
                    # utf-8 puro nao tira o BOM — o PARAR era ignorado
                    # (foi o que aconteceu em 07/12/2026 13:53).
                    if CONTROLE.exists() and CONTROLE.read_text(encoding="utf-8-sig").strip().upper() == "PARAR":
                        self.parar("controle externo PARAR")
                        break
                except Exception:
                    pass
                if self.parou:
                    break

                # foco do jogo a cada 10s (sem foco o controle virtual e ignorado)
                # RESPOSTA (Joao, 07/12/2026 22:45): trazer_jogo()
                # dorme 0,3 s (e ate 1 s + schtasks se falhar) — antes
                # era chamado a cada 10 s MESMO com o jogo ja em foco,
                # travando um tick inteiro. Agora so chama quando o
                # jogo NAO esta em foco (_jogo_em_foco e barato).
                if agora_t - self.ult_foco > 10:
                    self.ult_foco = agora_t
                    if not _jogo_em_foco():
                        trazer_jogo()

                # --- captura + visao ---
                # a visao precisa da direcao do movimento para medir a
                # parede A FRENTE (desvio antecipado, antes de bater)
                self.visao.dir_mov = self.mov.dir_atual
                img = self.visao.capturar()
                v = self.visao.analisar(img)
                # OCR (fora do tick): colhe resultados e enfileira
                # pedidos — rotulo do item, rastreador, banner da zona.
                self._ocr_tick(img, v, agora_t)
                # VIAGEM: confirmar chegada apos viajar por waypoint.
                self.confirmar_viagem(v, agora_t)
                # MAPA (Joao, 07/12/2026 16:57): direcao mais aberta da
                # tela (abertura) alimenta o explorar quando o rumo
                # base esta bloqueado por setores punidos.
                _abert = v.get("abertura") or []
                if _abert:
                    self.mov.rumo_abertura = _abert[0][1]
                hp_raw = v["hp"]
                v["hp_raw"] = hp_raw
                self.hp_suave = 0.7 * self.hp_suave + 0.3 * hp_raw
                v["hp"] = self.hp_suave

                # --- decisao (se a acao atual ainda nao venceu, mantem) ---
                if agora_t < self.acao_fim:
                    rotulo, estado, _ = self.acao
                else:
                    rotulo, estado, dur = self.decidir(v)
                    self.definir_acao(rotulo, estado, dur)
                    if self.parou:
                        break
                escrever_estado(*estado)

                # --- tempos ---
                ms = (time.perf_counter() - t0) * 1000.0
                # EQUIPAR: print antes/depois (Joao, 07/12/2026 16:35) —
                # a confirmacao de que equipou e visual: salva o frame
                # de cada passo EQUIPAR para comparar depois.
                if rotulo.startswith("EQUIPAR"):
                    try:
                        arq = (MUSE / "ia-visual-poe2"
                               / f"print-equipar-{agora_t:.0f}.jpg")
                        arq.parent.mkdir(parents=True, exist_ok=True)
                        cv2.imwrite(str(arq), img)
                    except Exception:
                        pass
                # WAYPOINT (modo historia): print do painel aberto
                # para calibrar o pin de Keth no Mapa do Deserto.
                if rotulo.startswith("WAYPOINT"):
                    try:
                        arq = (MUSE / "ia-visual-poe2"
                               / f"print-waypoint-{agora_t:.0f}.jpg")
                        arq.parent.mkdir(parents=True, exist_ok=True)
                        cv2.imwrite(str(arq), img)
                    except Exception:
                        pass
                # ATUALIZACAO 3 MIN (Joao, 07/12/2026 22:52)
                if agora_t - self.ult_atualizacao >= 180.0:
                    self.ult_atualizacao = agora_t
                    self.atualizacao_3min(v, agora_t)
                self.tempos.append(ms)
                if len(self.tempos) > 10000:
                    self.tempos = self.tempos[-5000:]
                self.n_decisoes += 1
                ult50 = self.tempos[-50:]
                ms_media = sum(ult50) / len(ult50)
                # VELOCIDADE (Joao, 08/12/2026): ordenar ate 10 mil
                # tempos A CADA tick so para o p95 custava ~1-3 ms por
                # tick (~15 s de CPU por rodada de 600 s). O p95 so
                # aparece no overlay/status (1 s) — recalcula no
                # maximo 1x por segundo e reusa o cache no resto.
                if agora_t - self._ult_p95 >= 1.0:
                    self._ult_p95 = agora_t
                    srt = sorted(self.tempos)
                    self._ms_p95_cache = (srt[int(len(srt) * 0.95)]
                                          if srt else 0.0)
                ms_p95 = self._ms_p95_cache

                # --- overlay + status ---
                # So mostra "inimigo" quando for hostil (barra/dano/agressao).
                # Movimento sem ataque (NPC/ave/jogador) aparece como "nao"
                # — era o falso positivo do overlay que o Joao fotografou.
                ini = v.get("inimigo")
                ini_mostrar = ini if v.get("hostil") else None
                extra = (f"atq={self.n_ataques} fr={self.n_frascos} "
                         f"rec={self.n_recuos} desv={self.mov.n_desvios} "
                         f"saltos={self.mov.n_saltos}")
                if v.get("pausado"):
                    extra += " | PAUSADO"
                if v.get("menu_aberto"):
                    extra += " | MENU ABERTO"
                # RESPOSTA (Joao, 07/12/2026 22:45): o overlay
                # (tkinter update() a cada tick) custava parte dos
                # ~120 ms do tick ao vivo. Atualiza 1 tick sim, 1 nao
                # — a tela continua fluida (~5-8 fps de overlay) e o
                # tick fica mais rapido. O status.json (1 s) nao muda.
                self._n_overlay += 1
                if self._n_overlay % 2 == 0:
                    self.overlay.atualizar({
                        "hp": v["hp"], "mana": v["mana"], "inimigo": ini_mostrar,
                        "acao": rotulo, "ms": ms, "ms_media": ms_media,
                        "ms_p95": ms_p95, "modo": self.modo.upper(),
                        "tempo": decorrido, "extra": extra,
                        "sabedoria": self.regra,
                        "sensores": self.sensores_texto(v, agora_t),
                        "binario": self.binario_texto(),
                        "estado_acao": ("EXPLORAR" if self.em_explorar
                                        else "ATACAR"),
                    })
                if agora_t - self.ult_status > 1.0:
                    self.ult_status = agora_t
                    try:
                        STATUS.write_text(json.dumps({
                            "modo": self.modo, "tempo_s": round(decorrido, 1),
                            "hp": round(v["hp"] * 100, 1), "mana": round(v["mana"] * 100, 1),
                            "inimigo": ({k: (round(x, 1) if isinstance(x, float) else x)
                                         for k, x in ini_mostrar.items()} if ini_mostrar else None),
                            "acao": rotulo, "ms": round(ms, 1),
                            "ms_media": round(ms_media, 1), "ms_p95": round(ms_p95, 1),
                            "pausado": bool(v.get("pausado")),
                            "menu_aberto": bool(v.get("menu_aberto")),
                            "sabedoria": self.regra,
                            "npc": ({"nome": self.npc.nome,
                                     "acao": self.npc.acao,
                                     "estado": self.npc.estado,
                                     "ativo": self.npc.ativo,
                                     "relatorio": self.npc.relatorio}
                                    if self.npc is not None else None),
                            "equipamento": {
                                "item_unico": v.get("item_unico"),
                                "item_chao": v.get("item_chao"),
                                "itens_chao": v.get("itens_chao"),
                                "coletados": dict(self.equip.coletados),
                                "inventario": self.equip.inventario_resumo,
                                "vender_pendente": self.equip.vender_pendente,
                                "equipar": {"tentativas": self.equip.n_equipar_tentativas,
                                            "pendente": self.equip.equipar_pendente},
                                "requisito_vermelho": bool(v.get("requisito_vermelho")),
                                "painel_personagem": bool(v.get("painel_personagem")),
                                "arvore_passiva": bool(v.get("arvore_passiva")),
                                "pontos_passivos": bool(v.get("pontos_passivos")),
                                "recomendacao_talentos": self.equip.recomendar_talentos(),
                                "unicos_procurados": [u.get("nome") for u in
                                                      self.sabedoria.get("unicos_ato2", [])
                                                      if u.get("status") == "procurar"],
                            },
                            "movimento": {"desvios": self.mov.n_desvios,
                                          "saltos": self.mov.n_saltos,
                                          "recuos": self.mov.n_recuos},
                            "ataques": self.n_ataques, "frascos": self.n_frascos,
                            # EQUILIBRIO (Joao, 07/12/2026 17:55): ticks
                            # em ataque vs afastado de escudo vs explorar.
                            "ticks_ataque": self.n_tick_ataque,
                            "ticks_afastar": self.n_tick_afastar,
                            "ticks_explorar": self.n_tick_explorar,
                            # MISSAO (Joao, 07/12/2026 18:01): passo atual
                            # da missao principal + rumo do explorar.
                            "missao": {"nome": MISSAO_NOME,
                                       "passo": self.missao.passo + 1,
                                       "total_passos": len(PASSOS_MISSAO),
                                       "zona": self.missao.atual()["zona"],
                                       "objetivo": self.missao.atual()["objetivo"],
                                       "rumo": self.missao.rumo()},
                            "historia": self.missao.progresso_historia(),
                            "missoes_ato2": [{"nome": m["nome"], "tipo": m["tipo"],
                                              "status": m["status"]}
                                             for m in self.missao.lista_ato2()],
                            "precisao": {"precisao_pct": self.precisao_pct(),
                                         "precisao_deteccao_pct": self.precisao_deteccao_pct(),
                                         "deteccoes_confirmadas": self.n_deteccao_confirmada,
                                         "sensor_rejeitado": self.n_sensor_rejeitado,
                                         "trocas_inimigo": self.n_trocas_inimigo},
                            "secundaria": ({"nome": self.secundaria["nome"],
                                            "objetivo": self.secundaria["objetivo"],
                                            "recompensa": self.secundaria["recompensa"]}
                                           if self.secundaria else None),
                            "interagiveis": {"abertos": self.interag.abertos,
                                             "prompt": bool(v.get("prompt_interagir"))},
                            "viagem_waypoint": {"ativados": list(self.viagem.ativados),
                                                "destino_calibrado": False},
                            "minimapa": v.get("minimapa_marcador"),
                            "waypoint": WAYPOINT_SABE,
                            "talentos": {"pontos_disponiveis": bool(v.get("pontos_passivos")),
                                         "recomendacao": self.equip.recomendar_talentos(),
                                         "ordem": [n for n, _ in self.equip.TALENTOS_ORDEM],
                                         "pendente": self.equip.talentos_pendente,
                                         "aplicado_sozinho": False,
                                         "aguardando_aprovacao_joao": True},
                            "gpu_opencl": bool(self.visao.usar_gpu),
                            "mouse_virtual": bool(getattr(self, "mouse", None)
                                                 and self.mouse.ativo),
                            "sensores": self.sensores_texto(v, agora_t),
                            "ataques_sem_inimigo": self.n_ataques_sem_inimigo,
                            "revidar": self.n_revidar,
                            "multi": self.n_inimigos,
                            "ciclos_multi": self.n_multi,
                            "ciclos_b5": self.n_b5,
                "desviar_projetil": self.n_desviar_projetil,
                "passos_laterais": self.n_passos_laterais,
                            "desviar_projetil": self.n_desviar_projetil,
                            "passos_laterais": self.n_passos_laterais,
                            "trocas_inimigo": self.n_trocas_inimigo,
                            "pontos": self.calcular_pontos(),
                            "combo_barra": self.n_combo_barra,
                            "combo_movimento": self.n_combo_mov,
                            "estado_acao": ("EXPLORAR" if self.em_explorar
                                            else "ATACAR"),
                            "recuos": self.n_recuos, "desvios": self.mov.n_desvios,
                            "travadas": self.travadas, "mortes": self.mortes,
                            "hp_min": round(self.hp_min * 100, 1),
                            "parou": self.parou,
                        }, ensure_ascii=False), encoding="utf-8")
                    except Exception:
                        pass

                if agora_t - self.ult_log > 15:
                    self.ult_log = agora_t
                    ini_log = (ini_mostrar if ini_mostrar is not None
                               else ("IGNORADO(movimento sem ataque)"
                                     if ini is not None else None))
                    log(f"estado HP={v['hp']*100:.0f}% mana={v['mana']*100:.0f}% "
                        f"acao={rotulo} ini={ini_log} ms={ms:.0f} media={ms_media:.0f} "
                        f"sabedoria=[{self.regra}] "
                        f"sensores=[{self.sensores_texto(v, agora_t)}]")

                # --- ritmo: meta ~100ms por decisao ---
                # RESPOSTA (Joao, 07/12/2026 22:45): meta do tick
                # editavel (geral.tick_ms, padrao 60 ms — era 100 ms
                # fixo). Quando a visao demora ~110 ms o sleep ja e
                # 0; quando ela e mais rapida o loop nao espera 100 ms
                # a toa. O decidir() puro mede 0,01 ms, entao o ganho
                # vem do tick + dos holds de movimento (100 ms).
                gasto = (time.perf_counter() - t0)
                _tick = float(self.cfg.get("geral", {}).get(
                    "tick_ms", 60) or 60) / 1000.0
                espera = _tick - gasto
                if espera > 0:
                    time.sleep(espera)
        except Exception:
            log("ERRO: " + traceback.format_exc())
            self.parou = self.parou or "ERRO"
        finally:
            zerar()
            self.overlay.fechar()
            # PRINT DE FIM DE RODADA (07/12/2026 16:47): evidencia
            # visual do estado final — o print por SSH sai preto, e
            # o print-equipar so existe quando o EQUIPAR roda.
            try:
                if "img" in dir() and img is not None:
                    cv2.imwrite(
                        f"C:\\Users\\SEU_USUARIO\\Muse\\ia-visual-poe2\\"
                        f"print-ia-fim-{int(time.time())}.jpg", img)
            except Exception:
                pass
            self.salvar_resumo()
            log("IA VISUAL encerrada: " + (self.parou or "ok"))

    def calcular_pontos(self):
        """Pontuacao estilo PySC2 (mini-games): so avaliacao, nao decide
        nada. +1/golpe confirmado, -10/morte, -5/ataque sem inimigo
        (fora da mascara), -1/travada, +10 se terminar sem morrer."""
        pts = (self.n_ataques * 1 - self.mortes * 10
               - self.n_ataques_sem_inimigo * 5 - self.travadas * 1
               + (10 if self.mortes == 0 else 0))
        return pts

    # PRECISAO (Joao, 07/12/2026 22:51): % de ataques com inimigo
    # confirmado. 100% = nenhum ataque sem inimigo. Junto com o
    # contador de rejeicoes do sensor, e a medida antes/depois.
    def precisao_pct(self):
        total = max(1, self.n_ataques)
        return round(100.0 * (1.0 - self.n_ataques_sem_inimigo / total), 1)

    def precisao_deteccao_pct(self):
        """PRECISAO DE DETECCAO (glossario IA, 08/12/2026): acertos
        vs erros do SENSOR — deteccoes confirmadas / (confirmadas +
        rejeitadas). Diferente da precisao de ataque (que mede os
        golpes): esta mede se o sensor ve inimigo onde ha inimigo.
        100% = toda deteccao virou inimigo confirmado, nenhuma
        rejeitada."""
        total = max(1, self.n_deteccao_confirmada + self.n_sensor_rejeitado)
        return round(100.0 * self.n_deteccao_confirmada / total, 1)

    # ATUALIZACAO DE 3 MIN (Joao, 07/12/2026 22:52 — "a cada 3
    # minutos a IA se atualize"): a cada 180 s a IA reavalia HP,
    # missao, inimigos, travadas e ataques, LOGA o estado e AJUSTA
    # o rumo/decisoes: 0 ataques + travadas subindo = forca um
    # PARAR E REAVALIAR (novo rumo); sem inimigo e sem marcador =
    # gira o rumo 90 graus por 20 s; HP < 50% = registra alerta.
    # Devolve o dicionario da atualizacao (testavel).
    def atualizacao_3min(self, v, agora_t):
        snap = {"ataques": self.n_ataques, "travadas": self.travadas,
                "trocas_inimigo": self.n_trocas_inimigo,
                "mortes": self.mortes,
                "rajadas_falsas": self.n_rajada_falsa,
                "frascos": self.n_frascos,
                "hp_min_pct": round(self.hp_min * 100, 1),
                "sensor_rejeitado": self.n_sensor_rejeitado,
                "precisao_pct": self.precisao_pct(),
                "precisao_deteccao_pct": self.precisao_deteccao_pct(),
                "epoca": self.epoca,
                "historia_pct": self.missao.progresso_historia()["pct"],
                "missao": self.missao.texto(),
                "hp_pct": round(v.get("hp", 0) * 100, 1),
                "hostil": bool(v.get("hostil")),
                "minimapa": v.get("minimapa_marcador")}
        ant = self._snap_3min
        self._snap_3min = snap
        ajustes = []
        if ant is not None:
            d_atq = snap["ataques"] - ant["ataques"]
            d_trav = snap["travadas"] - ant["travadas"]
            if d_atq == 0 and d_trav >= 2:
                self._forcar_reavaliar = True
                ajustes.append("0 ataques + travadas subindo — forcar PARAR E REAVALIAR")
            if snap["hostil"] is False and snap["minimapa"] is None and d_atq == 0:
                _gx, _gy = self.rumo_base
                self.mov.rumo_fuga = (_gy, -_gx)
                self.mov.rumo_fuga_ate = agora_t + 20.0
                ajustes.append("sem inimigo/marcador e sem ataque — rumo girado 90 graus por 20 s")
            if snap["mortes"] > ant["mortes"]:
                ajustes.append("morte nos ultimos 3 min — aprendizado pos-morte ja aplicado")
        if snap["hp_pct"] < 50:
            ajustes.append(f"HP {snap['hp_pct']}% — alerta (recuperar antes de avancar)")
        log(f"ATUALIZACAO 3 MIN: HP {snap['hp_pct']}% (min {snap['hp_min_pct']}%) | "
            f"ataques {snap['ataques']} | travadas {snap['travadas']} | "
            f"mortes {snap['mortes']} | precisao {snap['precisao_pct']}% | "
            f"historia {snap['historia_pct']}% | missao [{snap['missao']}]"
            + (f" | AJUSTES: {'; '.join(ajustes)}" if ajustes else " | sem ajustes"))
        snap["ajustes"] = ajustes
        return snap

    def salvar_resumo(self):
        try:
            srt = sorted(self.tempos)
            n = len(srt)
            # --- PGX (07/12/2026): terminated x truncated. Episodio que
            # termina por morte = terminated; por tempo esgotado =
            # truncated; por PARAR/erro = parado. So avaliacao, nao
            # muda nenhuma decisao (o +10 de sobreviver ja existia).
            if self.mortes > 0:
                termino = "terminated"  # morte
            elif "tempo maximo" in (self.parou or ""):
                termino = "truncated"  # 600 s esgotados, vivo
            else:
                termino = "parado"
            resumo = {
                "modo": self.modo,
                "duracao_s": round(time.time() - self.inicio, 1),
                "termino": termino,
                "parou": self.parou,
                "decisoes": self.n_decisoes,
                "ms_media": round(sum(srt) / n, 1) if n else 0,
                "ms_p50": round(srt[n // 2], 1) if n else 0,
                "ms_p95": round(srt[int(n * 0.95)], 1) if n else 0,
                "ms_max": round(srt[-1], 1) if n else 0,
                "ataques": self.n_ataques,
                "ticks_ataque": self.n_tick_ataque,
                "ticks_afastar": self.n_tick_afastar,
                "ticks_explorar": self.n_tick_explorar,
                "ataques_sem_inimigo": self.n_ataques_sem_inimigo,
                "revidar": self.n_revidar,
                "multi": self.n_inimigos,
                "ciclos_multi": self.n_multi,
                "ciclos_b5": self.n_b5,
                "equipar_tentativas": self.equip.n_equipar_tentativas,
                "equipar_pendente": self.equip.equipar_pendente,
                # MISSAO + ITENS (Joao, 07/12/2026 18:01/18:03).
                "missao": {"nome": MISSAO_NOME,
                           "passo": self.missao.passo + 1,
                           "total_passos": len(PASSOS_MISSAO),
                           "objetivo": self.missao.atual()["objetivo"]},
                "historia": self.missao.progresso_historia(),
                "missoes_ato2": [{"nome": m["nome"], "status": m["status"]}
                                 for m in self.missao.lista_ato2()],
                "precisao": {"precisao_pct": self.precisao_pct(),
                             "precisao_deteccao_pct": self.precisao_deteccao_pct(),
                             "deteccoes_confirmadas": self.n_deteccao_confirmada,
                             "sensor_rejeitado": self.n_sensor_rejeitado},
                "secundaria": ({"nome": self.secundaria["nome"],
                                "objetivo": self.secundaria["objetivo"],
                                "recompensa": self.secundaria["recompensa"]}
                               if self.secundaria else None),
                "interagiveis_abertos": self.interag.abertos,
                "viagem_waypoint": {"ativados": list(self.viagem.ativados),
                                    "destino_calibrado": False},
                "aprendizado_morte": self.ult_morte_info,
                "tela_escura_60s": self.n_tela_escura_60,
                "autoavaliacao": self.avaliar_rodada(),
                "ataques_por_min": round(self.n_ataques / max(0.1, (time.time() - self.inicio) / 60.0), 1),
                "waypoint": WAYPOINT_SABE,
                "talentos": {"pontos_disponiveis": self.equip.talentos_pendente != "",
                             "recomendacao": self.equip.recomendar_talentos(),
                             "ordem": [n for n, _ in self.equip.TALENTOS_ORDEM],
                             "aplicado_sozinho": False},
                "coletados": dict(self.equip.coletados),
                "inventario": self.equip.inventario_resumo,
                "vender_pendente": self.equip.vender_pendente,
                "pontos": self.calcular_pontos(),
                "combo_barra": self.n_combo_barra,
                "combo_movimento": self.n_combo_mov,
                "estado_acao": ("EXPLORAR" if self.em_explorar else "ATACAR"),
                "frascos": self.n_frascos,
                "recuos": self.n_recuos,
                "desvios": self.mov.n_desvios,
                "saltos": self.mov.n_saltos,
                "recuos_movimento": self.mov.n_recuos,
                "travadas": self.travadas,
                "mortes": self.mortes,
                "hp_min_pct": round(self.hp_min * 100, 1),
                "sabedoria_versao": self.sabedoria.get("versao"),
                "sabedoria_ultima_regra": self.regra,
            }
            RESUMO.write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--modo", choices=["observar", "jogar"], default="observar")
    ap.add_argument("--duracao", type=int, default=None,
                    help="segundos da rodada (padrao: config geral.duracao_s)")
    ap.add_argument("--rumo", default=None,
                    help="rumo (ex.: OSO) ou 'x,y' (padrao: config geral.rumo)")
    ap.add_argument("--npc", default=None,
                    help="NPC para conversar (ex.: Zarka, Shambrin)")
    ap.add_argument("--npc-acao", choices=["conversar", "loja", "missao"],
                    default="conversar")
    args = ap.parse_args()
    # CONFIG (Joao, 07/12/2026 16:55): rumo/duracao da config quando a
    # linha de comando nao passa — a tarefa agendada passa --rumo OSO
    # e --duracao 600, entao a CLI continua ganhando na pratica.
    _cfg, _orig, _alt = carregar_config()
    rumo_txt = args.rumo or _cfg["geral"].get("rumo", "OSO")
    rumo = RUMOS.get(str(rumo_txt).upper())
    if rumo is None:
        try:
            lx, ly = str(rumo_txt).split(",")
            rumo = (int(lx), int(ly))
        except Exception:
            rumo = RUMOS["OSO"]
    duracao = args.duracao or int(_cfg["geral"].get("duracao_s", 600))
    try:
        CONTROLE.write_text("RODANDO", encoding="utf-8")
    except Exception:
        pass
    ia = IAVisual(args.modo, duracao, rumo,
                  npc_nome=args.npc, npc_acao=args.npc_acao)
    ia.rodar()


if __name__ == "__main__":
    main()
