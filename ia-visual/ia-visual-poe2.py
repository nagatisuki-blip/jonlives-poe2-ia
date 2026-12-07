#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IA VISUAL — Path of Exile 2 (Darkmaister, Guerreiro Nv.26, Keth)
===============================================================
Ve a tela do jogo em tempo real (mss + OpenCV), decide o que fazer e
controla o Darkmaister pelo controle virtual ViGEm (via o feeder
persistente MuseControlePersistente, que aplica o estado de
C:\\Users\\joaoluiz\\Muse\\controle-estado.txt a cada ~100ms).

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
  confirmada (nunca NPCs da vila). A regra ativa aparece no overlay e no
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

Parada: escrever PARAR em C:\\Users\\joaoluiz\\Muse\\ia-visual-controle.txt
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
MUSE = Path(r"C:\Users\joaoluiz\Muse")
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
        "combo_grupo": {"sequencia": ["Y", "RB", "X"]},
        "escudo_recarrega": {},
        "rajada_chefe": {},
        "ritmo_combate": {},
        "so_atacar_com_certeza": {},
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


# ------------------------------------------------- config editavel (Joao)
# Arquivo ia-config.json ao lado deste script (no PC:
# C:\Users\joaoluiz\Muse\ia-visual-poe2\ia-config.json). O Joao edita
# os numeros e a proxima rodada ja usa — sem mexer no codigo. Lido
# no inicio de cada rodada (IAVisual.__init__); arquivo ausente ou
# invalido = valores padrao abaixo + aviso no log. Valores fora do
# limite sao ajustados para o limite mais proximo (nunca quebram a IA).
CONFIG_ARQUIVO = Path(__file__).resolve().parent / "ia-config.json"
CONFIG_PADRAO = {
    "geral": {"modo": "jogar", "duracao_s": 600, "rumo": "OSO"},
    "sensor": {"barra_w_min": 16, "barra_w_max": 90, "barra_h_min": 2,
               "barra_h_max": 6, "barra_area_min": 20, "barra_area_max": 600,
               "barra_fill_min": 0.55, "barra_aspecto_min": 4.0,
               "distancia_max_px": 250, "estabilidade_px": 80,
               "leituras_confirmar": 2, "tempo_sem_confirmacao_s": 2.5},
    "frascos": {"hp_vida": 0.85, "hp_vida_chefe": 0.90, "hp_mana": 0.30,
                "hp_critico": 0.25, "mana_critico": 0.10,
                "cooldown_vida_s": 3.0, "cooldown_vida_critico_s": 1.0,
                "cooldown_mana_s": 5.0, "cooldown_mana_critico_s": 2.5},
    "sobrevivencia": {"rajada_min": 0.10, "afastar_chefe_s": 4.0,
                      "hp_recuperar": 0.35, "hp_recuperar_chefe": 0.60,
                      "hp_voltar_luta": 0.70, "janela_ataque_s": 1.5},
    "combo": {"pausa_entre_combos_s": 0.8, "respiro_chefe_s": 2.0,
              "revidar_hp_min": 0.50, "revidar_mana_min": 0.15,
              "pausa_multi_s": 0.3, "b5_min_inimigos": 3,
              "dist_muito_proximo_px": 150},
    "movimento": {"tempo_travado_s": 1.2, "janela_travadas_s": 60,
                  "fuga_3a_s": 60, "setor_punido_s": 60},
    "equipar": {"hp_min_equipar": 0.70, "tentativas_por_rodada": 1},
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
}
# (secao, chave) -> (min, max): fora disso, ajusta para o limite.
CONFIG_LIMITES = {
    ("sensor", "barra_w_min"): (4, 40), ("sensor", "barra_w_max"): (20, 200),
    ("sensor", "barra_h_min"): (1, 4), ("sensor", "barra_h_max"): (3, 12),
    ("sensor", "barra_area_min"): (5, 200), ("sensor", "barra_area_max"): (100, 2000),
    ("sensor", "barra_fill_min"): (0.2, 0.9), ("sensor", "barra_aspecto_min"): (2.0, 8.0),
    ("sensor", "distancia_max_px"): (100, 600), ("sensor", "estabilidade_px"): (20, 200),
    ("sensor", "leituras_confirmar"): (1, 5), ("sensor", "tempo_sem_confirmacao_s"): (0.5, 10.0),
    ("frascos", "hp_vida"): (0.5, 0.98), ("frascos", "hp_vida_chefe"): (0.5, 0.98),
    ("frascos", "hp_mana"): (0.1, 0.9), ("frascos", "hp_critico"): (0.1, 0.5),
    ("frascos", "mana_critico"): (0.0, 0.5),
    ("frascos", "cooldown_vida_s"): (0.5, 10.0), ("frascos", "cooldown_vida_critico_s"): (0.5, 5.0),
    ("frascos", "cooldown_mana_s"): (0.5, 15.0), ("frascos", "cooldown_mana_critico_s"): (0.5, 10.0),
    ("sobrevivencia", "rajada_min"): (0.03, 0.5), ("sobrevivencia", "afastar_chefe_s"): (1.0, 20.0),
    ("sobrevivencia", "hp_recuperar"): (0.15, 0.8), ("sobrevivencia", "hp_recuperar_chefe"): (0.3, 0.9),
    ("sobrevivencia", "hp_voltar_luta"): (0.5, 0.95),
    ("sobrevivencia", "janela_ataque_s"): (0.5, 3.0),
    ("combo", "pausa_entre_combos_s"): (0.0, 3.0), ("combo", "respiro_chefe_s"): (0.0, 5.0),
    ("combo", "pausa_multi_s"): (0.1, 0.8),
    ("combo", "b5_min_inimigos"): (2, 5),
    ("combo", "dist_muito_proximo_px"): (80, 250),
    ("combo", "revidar_hp_min"): (0.2, 0.9), ("combo", "revidar_mana_min"): (0.0, 0.6),
    ("movimento", "tempo_travado_s"): (0.5, 5.0), ("movimento", "janela_travadas_s"): (10, 300),
    ("movimento", "fuga_3a_s"): (10, 180), ("movimento", "setor_punido_s"): (10, 300),
    ("equipar", "hp_min_equipar"): (0.5, 0.95), ("equipar", "tentativas_por_rodada"): (1, 3),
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


def _hwnd_jogo():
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
    return found[0] if found else None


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
        """Retorna dict com tudo que a IA ve neste frame."""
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
            b, g, r = hp_crop[:, :, 0].astype(int), hp_crop[:, :, 1].astype(int), hp_crop[:, :, 2].astype(int)
            frac_v = float(np.mean((r > 120) & (g < 90) & (b < 90)))
            out["hp"] = max(0.0, min(1.0, (frac_v - 0.016) / 0.164))
            mn_crop = img[690:860:3, 1225:1385:3]
            b2, g2, r2 = mn_crop[:, :, 0].astype(int), mn_crop[:, :, 1].astype(int), mn_crop[:, :, 2].astype(int)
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
        bt, gt, rt = titulo[:, :, 0].astype(int), titulo[:, :, 1].astype(int), titulo[:, :, 2].astype(int)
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
                bl, gl, rl = (linha[:, :, 0].astype(int),
                              linha[:, :, 1].astype(int),
                              linha[:, :, 2].astype(int))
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

        # --- NPC: prompt "Falar" (circulo verde do botao A flutuando) ---
        # Validado nos prints: perto do Shambrin, dialogo fechado, ha um
        # circulo verde (~18 px) em (849,311); com o dialogo aberto, zero.
        # Varre o campo (fora do minimapa e da barra de habilidades).
        out["prompt_falar"] = False
        try:
            campo_p = img[180:500, 300:1100]
            bp, gp, rp = (campo_p[:, :, 0].astype(int),
                          campo_p[:, :, 1].astype(int),
                          campo_p[:, :, 2].astype(int))
            masc_p = ((gp > 150) & (rp < 130) & (bp < 130)).astype(np.uint8)
            n_p, _lp, st_p, _cp = cv2.connectedComponentsWithStats(
                masc_p, connectivity=8)
            for i in range(1, n_p):
                _x, _y, w, h, area = st_p[i]
                if 10 <= area <= 150 and 5 <= w <= 20 and 5 <= h <= 20:
                    out["prompt_falar"] = True
                    break
        except Exception:
            pass
        if out["dialogo"]:
            out["prompt_falar"] = False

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
        bf, gf, rf = faixa[:, :, 0].astype(int), faixa[:, :, 1].astype(int), faixa[:, :, 2].astype(int)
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
        bb, gb, rb = (banner[:, :, 0].astype(int), banner[:, :, 1].astype(int),
                      banner[:, :, 2].astype(int))
        out["menu_aberto"] = bool(
            np.mean((rb > 150) & (gb > 110) & (bb < 90)) > 0.04
            and out["hp"] < 0.5)

        # --- controle perdido? (tela toda escura + texto branco central) ---
        # O jogo mostra "CONECTE UM CONTROLE OU PRESSIONE A..." quando o
        # ViGEm cai; a tela escurece muito e o texto branco atravessa o meio.
        media_geral = float(np.mean(gray))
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
            bf, gf, rf = (campo_f[:, :, 0].astype(int),
                          campo_f[:, :, 1].astype(int),
                          campo_f[:, :, 2].astype(int))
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
            bc, gc, rc = campo[:, :, 0].astype(int), campo[:, :, 1].astype(int), campo[:, :, 2].astype(int)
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
                barras_perto.append((cxp, cyp, d))
            if melhor is None or d < melhor[2]:
                melhor = (cxp, cyp, d, w, h)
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
            bt, gt, rt = (topo[:, :, 0].astype(int), topo[:, :, 1].astype(int),
                          topo[:, :, 2].astype(int))
            masc_chefe = (rt > 90) & (rt > gt + 30) & (rt > bt + 30)
            out["chefe"] = bool(max_corrida_horizontal(masc_chefe) >= 150)
        except Exception:
            pass
        # Frame anomalo: sem mundo, sem inimigo e sem chefe nesse tick.
        if out["frame_anomalo"]:
            out["inimigo"] = None
            out["chefe"] = False

        # --- equipamentos: item unico no chao (nome laranja/dourado) ---
        # Unico = texto bege/laranja (magico e azul, raro e amarelo). Se
        # aparecer, a IA prioriza chegar perto e pegar.
        # O campo EXCLUI a coluna da direita (x > 1100): a lista de missoes
        # em dourado ("A Trilha da Corrupcao" etc.) disparava falso
        # positivo em 11:48-11:49 — nao e item, e texto da interface.
        out["item_unico"] = None
        try:
            campo_u = img[80:700, 60:1100]
            bc, gc, rc = campo_u[:, :, 0].astype(int), campo_u[:, :, 1].astype(int), campo_u[:, :, 2].astype(int)
            masc_u = ((rc > 140) & (gc > 90) & (gc < 180) & (bc < 110)
                      & (rc > gc + 20)).astype(np.uint8)
            masc_u = cv2.resize(masc_u, (520, 310), interpolation=cv2.INTER_NEAREST)
            n_u, _l, st_u, ce_u = cv2.connectedComponentsWithStats(masc_u, connectivity=8)
            melhor_u = None
            for i in range(1, n_u):
                x, y, w, h, area = st_u[i]
                # etiqueta de item e texto fino de 1 linha; brilho do
                # portal/decoracao e maior e mais alto (falso positivo)
                if 20 <= area <= 600 and 8 <= w <= 120 and 2 <= h <= 12:
                    cxp = (x + w / 2) * 2 + 60
                    cyp = (y + h / 2) * 2 + 80
                    d = math.hypot(cxp - CX, cyp - CY)
                    if melhor_u is None or d < melhor_u[2]:
                        melhor_u = (cxp, cyp, d)
            if melhor_u is not None:
                # so vale item no CHAO perto (y > 420): o telhado dourado
                # da caravana (y ~359) disparava falso positivo em 11:37
                if melhor_u[1] > 420 and melhor_u[2] < 300:
                    out["item_unico"] = {"x": melhor_u[0], "y": melhor_u[1],
                                         "dist": melhor_u[2]}
        except Exception:
            pass
        if out["frame_anomalo"]:
            out["item_unico"] = None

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
                bg, gg, rg = (grade[:, :, 0].astype(int),
                              grade[:, :, 1].astype(int),
                              grade[:, :, 2].astype(int))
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

        # --- equipamentos: requisito em vermelho no tooltip ---
        # No tooltip, requisito (nivel/FOR/DES) em vermelho = nao cumpre.
        tt = img[250:650, 700:1250]
        bt, gt, rt = tt[:, :, 0].astype(int), tt[:, :, 1].astype(int), tt[:, :, 2].astype(int)
        out["requisito_vermelho"] = bool(
            float(np.mean((rt > 150) & (gt < 90) & (bt < 90))) > 0.008)

        # --- equipamentos: painel do personagem / arvore de passivas ---
        painel = gray[100:800, 60:500]
        tit_p = img[100:150, 150:450]
        bp, gp, rp = tit_p[:, :, 0].astype(int), tit_p[:, :, 1].astype(int), tit_p[:, :, 2].astype(int)
        out["painel_personagem"] = bool(
            float(np.mean(painel)) < 60
            and float(np.mean((rp > 150) & (gp > 110) & (bp < 90))) > 0.02)
        out["arvore_passiva"] = False
        try:
            mini = cv2.resize(gray, (720, 450), interpolation=cv2.INTER_AREA)
            _, thr = cv2.threshold(mini, 90, 255, cv2.THRESH_BINARY)
            cnts, _ = cv2.findContours(thr, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            n_nos = sum(1 for c in cnts if 15 <= cv2.contourArea(c) <= 150)
            # a arvore e uma tela bem escura; na vila os detalhes dourados
            # disparavam falso positivo em 11:37 — exige tela escura
            out["arvore_passiva"] = bool(n_nos > 80 and media_geral < 60)
        except Exception:
            pass
        # pontos passivos disponiveis: brilho dourado na barra inferior
        barra_inf = img[830:890, 620:820]
        bi, gi, ri = (barra_inf[:, :, 0].astype(int), barra_inf[:, :, 1].astype(int),
                      barra_inf[:, :, 2].astype(int))
        out["pontos_passivos"] = bool(
            float(np.mean((ri > 150) & (gi > 110) & (bi < 90))) > 0.03)

        # --- NPC: opcao "Comprar ou Vender Itens" (botao X, lado direito) ---
        # Validado no print do Shambrin: texto claro 0,039 com o dialogo
        # aberto vs 0,001 fechado (ouro nao funciona — o texto e claro).
        out["opcao_loja"] = False
        if out["dialogo"]:
            area_loja = img[625:665, 740:1000]
            out["opcao_loja"] = bool(
                float(np.mean(area_loja.mean(axis=2) > 170)) > 0.02)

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
        self.n_desvios = 0
        self.n_saltos = 0
        self.n_recuos = 0
        # MAPA (Joao, 07/12/2026 16:57): direcao mais aberta lida na
        # tela (abertura, 4 diagonais) — o explorar usa quando todos
        # os jitters caem em setor punido. Atualizado a cada tick.
        self.rumo_abertura = None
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
                "n_desvios": self.n_desvios,
                "n_saltos": self.n_saltos,
                "n_recuos": self.n_recuos,
            }, ensure_ascii=False), encoding="utf-8")
        except Exception:
            pass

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
                # forca o rumo OPOSTO ao rumo base (180°) em vez de
                # insistir na parede.
                if self.rumo_abertura is not None:
                    jx, jy = self.rumo_abertura
                else:
                    jx, jy = -gx, -gy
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
            self.travadas_seguidas = 0
        self.n_desvios += 1
        self.dir_atual = direcao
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
            return ("NPC APROXIMAR", (lx, ly, rx, ry, 0, 0, 0), 200)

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
        # CONFIRMACAO DE PICKUP (07/12/2026 16:47): o A sozinho nao
        # prova que o item foi pego — a gema ficou no chao e o A foi
        # apertado 4x ("tentativa 1/3" sempre, a celula 60 px mudava
        # a cada tick e o contador zerava). So marca unico_para_equipar
        # quando o item SOME da visao por 2 s apos um A.
        self.aguardando_pickup = None  # (x, y, tempo do A)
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
        self.recomendacao = "; ".join(
            self.leitura.get("talentos_prioridade", [])) or "nos de Forca"

    def avaliar_item(self, v):
        """Devolve (situacao, detalhe). Nunca equipa nada sozinha."""
        if v.get("item_unico") is not None:
            return ("UNICO", v["item_unico"])
        if v.get("requisito_vermelho"):
            return ("NAO_EQUIPAVEL", "requisito em vermelho no tooltip")
        return ("SEM_INFO", "")

    def recomendar_talentos(self):
        return self.recomendacao

    def passo(self, v, agora_t, mov, ini):
        """Um passo de equipamento. Devolve (rotulo, estado, dur) ou None.
        So age quando nao ha inimigo de verdade por perto."""
        if ini is not None and ini.get("fonte") == "barra":
            return None
        situacao, detalhe = self.avaliar_item(v)
        # --- confirmacao de pickup: item sumiu por 2 s apos um A? ---
        if self.aguardando_pickup is not None:
            ax, ay, at = self.aguardando_pickup
            sumiu = (situacao != "UNICO"
                     or abs(detalhe["x"] - ax) > 120
                     or abs(detalhe["y"] - ay) > 120)
            if sumiu and (agora_t - at) > 2.0:
                self.aguardando_pickup = None
                self.unico_para_equipar = True
                log("ITEM UNICO: sumiu apos o A — pickup confirmado, "
                    "equipar quando seguro")
            elif not sumiu and (agora_t - at) > 2.0:
                self.aguardando_pickup = None
        if situacao == "UNICO":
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
                    self.unico_ignorado = (detalhe["x"], detalhe["y"],
                                           agora_t + 30.0)
                    self.tentativas_pegar = 0
                    log("ITEM UNICO: 3 tentativas sem pegar — "
                        "ignorando o ponto por 30 s")
                    return None
                log(f"ITEM UNICO no chao — pegando com A "
                    f"(tentativa {self.tentativas_pegar}/3)")
                # EQUIPAR: nao marca como pego aqui — o A sozinho nao
                # prova nada; a confirmacao vem quando o item sumir
                # (aguardando_pickup, 2 s sem ver o item no lugar).
                self.aguardando_pickup = (detalhe["x"], detalhe["y"], agora_t)
                return ("ITEM ÚNICO — pegando",
                        (0, 0, 0, 0, A, 0, 0), 300)
            lx, ly, rx, ry, _ = mov.aproximar(
                {"x": detalhe["x"], "y": detalhe["y"], "dist": dist}, agora_t)
            return ("ITEM ÚNICO — indo até ele",
                    (lx, ly, rx, ry, 0, 0, 0), 200)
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
            log(f"TALENTOS: ponto passivo disponivel — recomendado: {self.recomendacao}")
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
        self.n_decisoes = 0
        self.n_ataques = 0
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
        score, (alx, aly) = abert[0]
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
        HP/MN = baixo ou ok; CHF = chefe ativo."""
        ini = v.get("inimigo")
        ini_txt = "nao"
        if v.get("hostil") and ini is not None:
            ini_txt = f"SIM {ini.get('dist', 0):.0f}px"
        elif v.get("hostil"):
            ini_txt = "SIM"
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
        return (f"INI {ini_txt} | RAJ {raj} | PAR {parede} | ITM {item_txt} | "
                f"HP {hp_txt} | MN {mn_txt} | CHF {chf_txt}{mul_txt}")

    def _combo(self, lx, ly, rx, ry, prefix, ini):
        """Um passo do combo Y -> RB -> X (Pancada prepara, Esmaga detona,
        Golpe limpa). O passo avanca a cada chamada; cada inimigo novo
        comeca no Y. Usado pelo combate normal ("ATACAR COMBO") e pelo
        REVIDAR ("REVIDAR COMBO") — mesmo combo, rotulo diferente."""
        self.n_ataques += 1
        passo = self.combo_passo % 3
        self.combo_passo += 1
        # FOCO NO COMBO (Joao, 07/12/2026 16:34): o ciclo comeca no Y —
        # trava o alvo e o foco; o ciclo termina no X — destrava. O foco
        # tambem limpa qualquer desvio pendente (nao desviar no meio do
        # combo). Rajada/critico/recuperar quebram o foco (ver decidir).
        if passo == 0:
            self._combo_lock = True
            self._combo_lock_alvo = dict(ini)
            self.desviar_ate = 0.0
            self.veer_ativo = False
        if passo == 0:
            if ini.get("fonte") == "barra":
                self.n_combo_barra += 1
            else:
                self.n_combo_mov += 1
            self.regra = "combo Y→RB: Pancada prepara atordoamento"
            return (f"{prefix} Y Pancada", (lx, ly, rx, ry, Y, 0, 0), 220)
        if passo == 1:
            self.regra = "combo Y→RB: Esmaga detona o atordoamento"
            return (f"{prefix} RB Esmaga", (lx, ly, rx, ry, RB, 0, 0), 220)
        self.regra = "combo Y→RB→X: Golpe limpa o resto"
        # Pausa pos-ciclo: 0,8 s sem atacar (MULTI-INIMIGO: 0,3 s — com
        # varios inimigos em volta, a pressao AoE continua; a pausa
        # longa deixava o grupo bater de graca entre os ciclos).
        pausa = (self.cfg["combo"]["pausa_multi_s"] if self.multi_ativo
                 else self.cfg["combo"]["pausa_entre_combos_s"])
        self.prox_combo_ate = time.time() + pausa
        self.ult_ciclo_fim = time.time()
        if self.multi_ativo:
            self.n_multi += 1
        # FOCO NO COMBO: ciclo terminou no X — destrava o foco.
        self._combo_lock = False
        self._combo_lock_alvo = None
        # MODO CHEFE: janela de ataque curta — 1 ciclo de combo e
        # respirar 2 s de lado com escudo.
        if self.chefe_ativo:
            self.afastar_chefe_ate = time.time() + self.cfg["combo"]["respiro_chefe_s"]
            self.ult_rajada = time.time()
            log("CHEFE: ciclo de combo completo — respirar 2 s")
        return (f"{prefix} X Golpe", (lx, ly, rx, ry, X, 0, 0), 220)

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
            return ("B5 ROLAR reposicionar", (dx, dy, 0, 0, 0, 0, 0), 200)
        self.n_ataques += 1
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
                    return self._combo(lx, ly, rx, ry,
                                       "ATACAR INIMIGO MUITO PRÓXIMO", ini)
                elif agora_t < self.prox_combo_ate:
                    # PAUSA ENTRE COMBOS (Joao, 07/12/2026 14:52): apos
                    # 1 ciclo Y->RB->X, 0,8 s sem atacar — reposiciona
                    # de lado. Sem isso o combo repetia sem parar
                    # (1,7 ataque/s com "Inimigo: nao" no overlay).
                    # Contra chefe a pausa e maior (respiro 2 s, ver X).
                    dx2, dy2 = self.mov.reposicionar()
                    self.regra = "pausa entre combos — reposicionando"
                    return ("ATACAR pausa entre combos",
                            (dx2, dy2, 0, 0, 0, 0, 0), 200)
                else:
                    # combo Y -> RB -> X com estado: cada novo inimigo comeca
                    # no Y (Pancada prepara o atordoamento, Esmaga detona).
                    return self._combo(lx, ly, rx, ry, "ATACAR COMBO", ini)
            else:
                # inimigo hostil longe: aproximar (salto se > 350px)
                lx, ly, rx, ry, salto = self.mov.aproximar(ini, agora_t)
                if salto:
                    self.mov.salto_pendente = True
                    self.regra = "aproximar com Salto Impactante (LB)"
                    return ("ATACAR APROXIMAR LB salto", (lx, ly, rx, ry, LB, 0, 0), 350)
                self.dir_atual = (lx, ly)
                return ("ATACAR APROXIMAR andar", (lx, ly, rx, ry, 0, 0, 0), 200)

        # --- explorar: andar no rumo (modulo de movimentacao, aprende) ---
        lx, ly = self.mov.explorar(agora_t)
        self.dir_atual = (lx, ly)
        # SEM VARREDURA (Joao, 07/12/2026 14:22): atacar SO com inimigo
        # de verdade — barra vermelha, dano confirmado no HP, ou
        # aproximacao agressiva. A varredura Y enquanto andava (ate 3 s
        # depois de ver um inimigo, ja sem ninguem na tela) gastava mana
        # e batia no vazio — removida. Andar/explorar continua, atacar nao.
        return ("EXPLORAR andar", (lx, ly, 0, 0, 0, 0, 0), 200)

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
        if v.get("dialogo") and not npc_em_dialogo \
                and not instancia \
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
            # PAUSA PROVAVEL (Vale dos Titas, 13:38): com o jogo PAUSADO
            # (auto-pausa por perda de foco) os orbes leem 0% e a IA
            # ficava em "LEITURA invalida" para sempre. Tela escura por
            # mais de 8 s sem dialogo, instancia ou menu = pausa: B
            # despausa (e no loading o B e ignorado, sem risco).
            # Tenta de novo a cada 8 s.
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
            if (self._barra_ult_pos is not None
                    and math.hypot(ini["x"] - self._barra_ult_pos[0],
                                   ini["y"] - self._barra_ult_pos[1]) <= self.cfg["sensor"]["estabilidade_px"]):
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
                if self.cont_barra_seg >= self.cfg["sensor"]["leituras_confirmar"]:
                    self.inimigo_estavel = (
                        pos if pos is not None else
                        {"x": CX, "y": CY, "dist": 0.0, "fonte": "dano"})
                    log("INIMIGO CONFIRMADO "
                        f"({self.cfg['sensor']['leituras_confirmar']} leituras seguidas) — "
                        "sensor travado em SIM "
                        f"({self.inimigo_estavel['fonte']})")
            elif pos is not None:
                self.inimigo_estavel = pos
            # se pos None, mantem a ultima posicao travada
        else:
            self.cont_barra_seg = 0
            if (self.inimigo_estavel is not None
                    and agora_t - self.ult_barra_vista > self.cfg["sensor"]["tempo_sem_confirmacao_s"]):
                self.inimigo_estavel = None
                log(f"INIMIGO: sem confirmacao ha {self.cfg['sensor']['tempo_sem_confirmacao_s']} s — sensor volta para NAO")
        hostil_estavel = self.inimigo_estavel is not None
        if hostil_estavel != self._hostil_estavel_ant:
            self.n_trocas_inimigo += 1
            self._hostil_estavel_ant = hostil_estavel
        v["hostil"] = hostil_estavel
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
        # Aquecimento (5 s): a leitura pode ser transitoria (a tela
        # escurece ao abrir um dialogo) — ignorar rajadas nesse periodo.
        # MODO CHEFE (07/12/2026 14:44, 3 mortes p/ Maraketh): o erro
        # era voltar a atacar 1,5-2 s depois da rajada (log 14:43:34
        # -37% -> 14:43:36 ATACAR COMBO X -> 14:43:37 -93% -> morto).
        # Agora: afastar 4 s SEM atacar + frasco urgente; so re-engajar
        # com HP >= 70% (o bloco CHEFE-afastar abaixo faz cumprir isso).
        if queda >= self.cfg["sobrevivencia"]["rajada_min"] and (agora_t - self.inicio) >= 5.0:
            if self.npc is not None and self.npc.ativo:
                self.npc.abortar("rajada de chefe — sobrevivencia primeiro")
            dx, dy = self.mov.recuar(agora_t)
            self.recuo_ate = agora_t + 1.5
            self.ult_rajada = agora_t
            # SENSORES (Joao, 07/12/2026 16:56): guarda a ultima rajada
            # para mostrar no overlay/log (sensor de dano/rajada).
            self.ult_rajada_pct = queda
            self.afastar_chefe_ate = agora_t + self.cfg["sobrevivencia"]["afastar_chefe_s"]
            self.frasco_urgente = True
            self.regra = "rajada de chefe (>=10% num tick) — LB+RT"
            log(f"RAJADA CHEFE: -{queda*100:.0f}% num tick — recuando LB+RT "
                f"(afastado ate +4 s, frasco urgente)")
            # FOCO NO COMBO: rajada forte QUEBRA o foco (sobrevivencia).
            self._combo_lock = False
            self._combo_lock_alvo = None
            return ("RAJADA CHEFE recuar", (dx, dy, 0, 0, LB, 0, 255), 500)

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
                return ("CRITICO recuar", (dx, dy, 0, 0, LB | DPAD_CIMA, 0, 255), 400)
            if hp < 0.12 and (agora_t - self.critico_desde) > 10.0:
                self.parar(f"CRITICO sem recuperar (HP={hp*100:.0f}%)")
                return ("CRITICO parar", (0, 0, 0, 0, 0, 0, 255), 500)
            # FUGA DE VERDADE (Joao, 07/12/2026 14:56): o 1o tick ja deu
            # o salto LB; ficar pulando LB todo tick nao afasta (o salto
            # sem mira cai no lugar). Agora CORRE para tras com o escudo
            # levantado + frasco — distancia de verdade do chefe.
            dx, dy = -self.mov.dir_atual[0], -self.mov.dir_atual[1]
            log(f"CRITICO fugir HP={hp*100:.0f}%: correndo p/ tras + RT + frasco")
            return ("CRITICO fugir", (dx, dy, 0, 0, DPAD_CIMA, 0, 255), 400)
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
            if hp_raw >= (self.frasco_hp_antes or 0.0) + 0.02:
                self.frasco_sem_efeito = 0
            else:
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
        if (self.cont_vida_baixa >= 2
                or (self.frasco_urgente and hp_raw < limiar_vida)) \
                and (agora_t - self.ult_frasco_vida) > cooldown_vida \
                and (agora_t >= self.frasco_suprimido_ate
                     or hp_raw < 0.50):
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
            if mana >= (self.frasco_mana_antes or 0.0) + 0.05:
                self.frasco_mana_sem_efeito = 0
            else:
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
                                             agora_t + 2.0)
            # JANELA DE ATAQUE (Joao, 07/12/2026 17:21 — "por que demora
            # p/ atacar?"): MEDIDO — a trava de 2 leituras e rapida
            # (~140 ms a 70 ms/tick); o atraso real era este afastar de
            # 4 s renovado a cada rajada (rajadas a cada 1-2 s vs o
            # chefe) — 0 ataques em 2 rodadas (87 s + 81 s). Com HP >=
            # 70% (portao de re-engaje), mana >= 30%, hostil perto e
            # >= janela_ataque_s (1,5 s) desde a ultima rajada, abre UMA
            # janela: 1 ciclo Y->RB->X e volta a respirar 2 s (o _combo
            # poe afastar +2 s ao terminar o ciclo vs chefe; o guarda
            # ult_ciclo_fim impede 2 ciclos seguidos). Sem HP/mana,
            # segue afastado — sobrevivencia continua acima de tudo.
            if (hp >= self.cfg["sobrevivencia"]["hp_voltar_luta"]
                    and mana >= 0.30 and hostil_estavel and ini is not None
                    and dist_combate is not None and dist_combate <= 180
                    and (agora_t - self.ult_rajada)
                    >= self.cfg["sobrevivencia"]["janela_ataque_s"]
                    and (agora_t - self.ult_ciclo_fim)
                    >= self.cfg["combo"]["respiro_chefe_s"]):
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
            self.recuo_ate = agora_t + 1.5
            self.regra = "rajada de fora da tela — LB+RT e reposicionar"
            log(f"RECUO: dano sem inimigo visivel (HP={hp*100:.0f}%)")
            return ("RECUO LB+RT", (dx, dy, 0, 0, LB, 0, 255), 500)

        # --- SABEDORIA: ritmo de combate (Mano Imp) — apos recuar, ---
        # reposicionar 1,5 s para o lado antes de atacar de novo.
        if agora_t < self.recuo_ate:
            dx, dy = self.mov.reposicionar()
            self.regra = "ritmo: reposicionar apos desvio antes de atacar"
            return ("RITMO reposicionar", (dx, dy, 0, 0, 0, 0, 0), 200)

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

        # --- equipamentos: item unico no chao -> priorizar pegar ---
        # So quando nao ha inimigo de verdade por perto; nunca equipa nada
        # sozinho (so registra requisito em vermelho e recomenda talentos).
        self.equip.aviso_talentos(v, agora_t)
        res_eq = self.equip.passo(v, agora_t, self.mov, ini)
        if res_eq is not None:
            self.regra = "item unico no chao — priorizar pegar"
            return res_eq
        # EQUIPAR (Joao, 07/12/2026 16:35): unico ja pego e melhor que
        # o equipado -> equipar (maquina de estados, com guardas).
        res_eq = self.equip.equipar_passo(v, agora_t, self.mov, ini, ia=self)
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
        log(f"IA VISUAL iniciada modo={self.modo} duracao={self.duracao}s rumo={self.rumo_base}")
        log("SEM VARREDURA: ataques SO com barra vermelha PERTO "
            "(<= 250 px) ou movimento perto de chefe; dano confirmado "
            "liga o sensor mas NAO ataca no vazio (sem posicao)")
        log("EXPLORAR x ATACAR: em EXPLORAR ele so anda, nao ataca nada; "
            "so sai para ATACAR com inimigo confirmado (2 leituras "
            "seguidas, trava 2,5 s); pausa 0,8 s entre combos; "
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
                if agora_t - self.ult_foco > 10:
                    self.ult_foco = agora_t
                    trazer_jogo()

                # --- captura + visao ---
                # a visao precisa da direcao do movimento para medir a
                # parede A FRENTE (desvio antecipado, antes de bater)
                self.visao.dir_mov = self.mov.dir_atual
                img = self.visao.capturar()
                v = self.visao.analisar(img)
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
                self.tempos.append(ms)
                if len(self.tempos) > 10000:
                    self.tempos = self.tempos[-5000:]
                self.n_decisoes += 1
                ult50 = self.tempos[-50:]
                ms_media = sum(ult50) / len(ult50)
                srt = sorted(self.tempos)
                ms_p95 = srt[int(len(srt) * 0.95)] if srt else 0.0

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
                self.overlay.atualizar({
                    "hp": v["hp"], "mana": v["mana"], "inimigo": ini_mostrar,
                    "acao": rotulo, "ms": ms, "ms_media": ms_media,
                    "ms_p95": ms_p95, "modo": self.modo.upper(),
                    "tempo": decorrido, "extra": extra,
                    "sabedoria": self.regra,
                    "sensores": self.sensores_texto(v, agora_t),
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
                            "gpu_opencl": bool(self.visao.usar_gpu),
                            "mouse_virtual": bool(getattr(self, "mouse", None)
                                                 and self.mouse.ativo),
                            "sensores": self.sensores_texto(v, agora_t),
                            "ataques_sem_inimigo": self.n_ataques_sem_inimigo,
                            "revidar": self.n_revidar,
                            "multi": self.n_inimigos,
                            "ciclos_multi": self.n_multi,
                            "ciclos_b5": self.n_b5,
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
                gasto = (time.perf_counter() - t0)
                espera = 0.10 - gasto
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
                        f"C:\\Users\\joaoluiz\\Muse\\ia-visual-poe2\\"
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
                "ataques_sem_inimigo": self.n_ataques_sem_inimigo,
                "revidar": self.n_revidar,
                "multi": self.n_inimigos,
                "ciclos_multi": self.n_multi,
                "ciclos_b5": self.n_b5,
                "equipar_tentativas": self.equip.n_equipar_tentativas,
                "equipar_pendente": self.equip.equipar_pendente,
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
