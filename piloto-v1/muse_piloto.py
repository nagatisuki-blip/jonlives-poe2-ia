#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MusePilotoPoE2 — piloto do Path of Exile 2 que roda DIRETO no PC (Windows 11).
Sem SSH, sem print remoto: le a tela por GDI, controla o Darkmaister pelo
controle virtual ViGEmBus (Xbox 360) e reage em ~100 ms.

Regras (a pedido do Joao, 06/12/2026):
- So atacar com inimigo VISIVEL na tela (barra de vida vermelha no centro
  da tela) ou tomando dano recente. Nunca bater no nada nem gastar mana a toa.
- CORRECAO 06/12 ~23h: trava fora do jogo — sem PoE 2 em primeiro plano
  e sem orbes validos, NAO move, NAO ataca, NAO usa frasco (antes lia
  vida lixo no login/Explorador, gastava frascos e desligava em ~7 s).
- CORRECAO mira/distancia: deteccao devolve a POSICAO do inimigo
  (amostragem fina, 3 em 3 px); aproxima se longe (>220 px do centro),
  mira com o analogico direito, para de andar antes de atacar; so
  ataca de perto (alcance corpo a corpo).
- Mouse virtual humano do Joao (mouse-virtual.py, Win32 puro): curva,
  aceleracao, circular, aleatorio, clique e arrastar — para MENUS
  (no modo Controle o jogo ignora clique dentro do jogo).
- Caminhada aleatoria humana do Joao: 8 direcoes, forca/duracao variadas.
- Desviar rapido ao travar numa parede/ruina (bordas da tela paradas).
- Pocao de vida (tecla "1") quando a vida cai (<70%, 2 leituras seguidas);
  pocao de mana (tecla "2") quando a mana cai (<30%).
- Parar se a vida ficar critica (<15% / HP zerado varias vezes).
- Conferir a tela a cada tick (~100 ms).
- NAO mexe em menus, waypoint, itens, habilidades ou equipamentos.
  Anel "Pecado Original" equipado: nao trocar.

Uso:
  MusePilotoPoE2.exe            -> abre a janela (Ligar / Parar / log)
  MusePilotoPoE2.exe --selftest -> teste sem janela: pluga o controle,
                                   le a tela 3x, envia estado zero,
                                   despluga e sai (codigo 0 = ok)
  MusePilotoPoE2.exe --observar 30 -> so observa a tela por 30 s
                                   (nao move, nao ataca), imprime HP/mana
                                   e se ha inimigo visivel. Seguro p/ teste.
  MusePilotoPoE2.exe --rodar 150 -> roda o piloto de verdade por 150 s
                                   (modo ViGEm por padrao), sem janela,
                                   com log em piloto-cli-log.txt.
  MusePilotoPoE2.exe --modo mouse --rodar 60 -> mesmo, no modo
                                   mouse+teclado (alternativa, nao padrao).

CONHECIMENTO FIXO (07/12/2026, a pedido do Joao): Darkmaister, Guerreiro
Nv.26, Ato 2 Keth, missao "A Cidade das Sete Aguas"; rota Keth -> Cidade
Perdida (canto diagonalmente oposto ao Ponto de Rota, via Venom Pit /
Kabala) -> Buried Shrines -> Azarian -> Essencia da Agua -> Zarka;
barra LT/LB/A/X/Y/B/RB/RT (ver BARRA_COMBATE); Arauto Vulcanico Nv.5
LIGADO; anel "Pecado Original" equipado (NAO trocar); resistencias fogo
32% / gelo 11% / raio 1% (ponto fraco: serpentes dao dano de raio/veneno)
 / caos 49%. O perfil aprendido (quando existe) so refina limiares de
frasco, ritmo e ordem da rotacao — nunca sobrescreve o conhecimento fixo.
Sem perfil, o piloto usa o conhecimento fixo e avisa.

Requer: Windows 11, ViGEmBus instalado, PoE 2 em modo Controle
(Opcoes > Entrada > Metodo = Controle, Dispositivo = Xbox Controller #1)
e jogo em primeiro plano. Python 3.12 + PyInstaller para compilar.

Framework do Joao (framework-poe2.py, integrado 06/12/2026):
Captura (mss) -> Visao (OpenCV, cor/barra de vida) -> Decisao ->
Controle (pyautogui/pynput). Modo "mouse" do piloto usa esse
framework: mira com o cursor no inimigo detectado e clica/tecla.
F12 = parada de emergencia (para tudo). No modo controle o jogo
ignora mouse na interface; no modo mouse/teclado o input LOCAL
via pyautogui/pynput pode funcionar — testado no jogo em 06/12.
"""
import argparse
import ctypes
import json
import math
import os
import random
import struct
import subprocess
import sys
import threading
import time
from ctypes import wintypes

# Framework do Joao — dependencias opcionais (se faltar alguma, o
# piloto continua no modo controle virtual, so com Win32/GDI).
try:
    import cv2
    import numpy as np
    from mss import mss as _mss
    import pyautogui as _pyautogui
    from pynput.keyboard import Controller as _Kb, Key as _Key
    from pynput.mouse import Controller as _MouseCtl, Button as _Btn
    FRAMEWORK_OK = True
except Exception:
    cv2 = np = _mss = _pyautogui = _Kb = _Key = _MouseCtl = _Btn = None
    FRAMEWORK_OK = False

# --------------------------------------------------------------------------
# Win32 (ctypes, so biblioteca padrao)
# --------------------------------------------------------------------------
user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32
kernel32 = ctypes.windll.kernel32
setupapi = ctypes.windll.setupapi

SRCCOPY = 0x00CC0020
DIB_RGB_COLORS = 0
BI_RGB = 0

# Prototipos Win32: sem restype/argtypes o ctypes trunca handles de 64 bits
# para int de 32 bits e as chamadas SetupDi/CreateFile falham.
HANDLE = wintypes.HANDLE
setupapi.SetupDiGetClassDevsW.restype = HANDLE
setupapi.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p,
                                          ctypes.c_void_p, wintypes.DWORD]
setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [HANDLE, ctypes.c_void_p,
                                                 ctypes.c_void_p, wintypes.DWORD,
                                                 ctypes.c_void_p]
setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [HANDLE, ctypes.c_void_p,
                                                      ctypes.c_void_p, wintypes.DWORD,
                                                      ctypes.POINTER(wintypes.DWORD),
                                                      ctypes.c_void_p]
setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [HANDLE]
kernel32.CreateFileW.restype = HANDLE
kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, wintypes.DWORD, wintypes.DWORD,
                                 ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                 ctypes.c_void_p]
kernel32.DeviceIoControl.restype = wintypes.BOOL
kernel32.DeviceIoControl.argtypes = [HANDLE, wintypes.DWORD, ctypes.c_void_p,
                                     wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                     ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
kernel32.CloseHandle.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [HANDLE]
kernel32.CreateToolhelp32Snapshot.restype = HANDLE
kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
kernel32.Process32FirstW.restype = wintypes.BOOL
kernel32.Process32FirstW.argtypes = [HANDLE, ctypes.c_void_p]
kernel32.Process32NextW.restype = wintypes.BOOL
kernel32.Process32NextW.argtypes = [HANDLE, ctypes.c_void_p]
user32.GetDC.restype = ctypes.c_void_p
user32.GetDC.argtypes = [ctypes.c_void_p]
user32.ReleaseDC.restype = wintypes.INT
user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
gdi32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, wintypes.INT, wintypes.INT]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.BitBlt.restype = wintypes.BOOL
gdi32.BitBlt.argtypes = [ctypes.c_void_p, wintypes.INT, wintypes.INT, wintypes.INT,
                         wintypes.INT, ctypes.c_void_p, wintypes.INT, wintypes.INT,
                         wintypes.DWORD]
gdi32.GetDIBits.restype = wintypes.INT
gdi32.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT,
                            wintypes.UINT, ctypes.c_void_p, ctypes.c_void_p,
                            wintypes.UINT]
gdi32.DeleteObject.restype = wintypes.BOOL
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
gdi32.DeleteDC.restype = wintypes.BOOL
gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
user32.SendInput.restype = wintypes.UINT
user32.SendInput.argtypes = [wintypes.UINT, ctypes.c_void_p, wintypes.INT]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
user32.ShowWindow.restype = wintypes.BOOL
user32.ShowWindow.argtypes = [ctypes.c_void_p, wintypes.INT]
user32.IsWindowVisible.restype = wintypes.BOOL
user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
user32.EnumWindows.restype = wintypes.BOOL
user32.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p,
                                            ctypes.POINTER(wintypes.DWORD)]
user32.GetForegroundWindow.restype = ctypes.c_void_p
user32.GetForegroundWindow.argtypes = []
user32.GetWindowTextW.restype = wintypes.INT
user32.GetWindowTextW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR, wintypes.INT]
user32.GetCursorPos.restype = wintypes.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.SetCursorPos.restype = wintypes.BOOL
user32.SetCursorPos.argtypes = [wintypes.INT, wintypes.INT]
INVALID_HANDLE = 0xFFFFFFFFFFFFFFFF

# --------------------------------------------------------------------------
# ViGEmBus — controle virtual Xbox 360 (mesmos IOCTLs do feeder PowerShell)
# --------------------------------------------------------------------------
VIGEM_GUID = "{96E42B22-F5E9-42F8-B043-ED0F932F014F}"
IOCTL_PLUGIN = 0x2AA004
IOCTL_UNPLUG = 0x2AA008
IOCTL_CHECK_VERSION = 0x2AA00C
IOCTL_WAIT_READY = 0x2AA010
IOCTL_XUSB_SUBMIT = 0x2AA808

# Botoes XUSB
B_A = 4096
B_B = 8192
B_X = 16384
B_Y = 32768
B_LB = 256
B_RB = 512


# --------------------------------------------------------------------------
# CONHECIMENTO FIXO do Darkmaister (07/12/2026, a pedido do Joao)
# Base do piloto: NUNCA e sobrescrito pelo perfil aprendido. O perfil
# (quando existe) so refina limiares de frasco, ritmo e ordem da rotacao.
# --------------------------------------------------------------------------
PERSONAGEM = {
    "nome": "Darkmaister", "classe": "Guerreiro", "nivel": 26,
    "ato": 2, "zona": "Keth", "missao": "A Cidade das Sete Aguas",
    "vida_max": 640, "escudo_max": 126, "mana_max": 184,
}
# Resistencias (06/12/2026). RAIO em 1% e o ponto fraco: serpentes dao
# dano de raio/veneno — o piloto reage a dano em rajada (queda brusca
# de HP) com bloqueio + recuo imediato.
RESISTENCIAS = {"fogo": 0.32, "gelo": 0.11, "raio": 0.01, "caos": 0.49}
META_RESISTENCIA = 0.75  # guia: meta de resistencias elementais 75%
# Barra de combate (ordem da esquerda p/ a direita no HUD do controle).
BARRA_COMBATE = [
    (0, 255, 0, "LT redemoinho"),
    (256, 0, 0, "LB Salto Impactante Nv.7"),
    (B_A, 0, 0, "A ataque basico"),
    (B_X, 0, 0, "X Golpe com Maca Nv.8 (principal)"),
    (B_Y, 0, 0, "Y Pancada Giratoria Nv.6 (AoE)"),
    (B_B, 0, 0, "B Investida com Escudo Nv.5"),
    (B_RB, 0, 0, "RB Esmaga-Ossos Nv.6"),
    (0, 0, 255, "RT Erguer Escudo Nv.1 (segurar p/ bloquear)"),
]
# Rotacao de ataque (ordem afinada nos testes de 06/12/2026): varredura
# de AoE (Y), atordoar (RB), principal (X, 2x), atordoar, investida,
# salto, basico, redemoinho. RT (bloqueio) nao entra na rotacao.
# Tupla: (botoes XUSB, LT, nome).
ROTACAO_COMBATE = [
    (B_Y, 0, "Y Pancada Giratoria Nv.6"),
    (B_RB, 0, "RB Esmaga-Ossos Nv.6"),
    (B_X, 0, "X Golpe com Maca Nv.8"),
    (B_X, 0, "X Golpe com Maca Nv.8"),
    (B_RB, 0, "RB Esmaga-Ossos Nv.6"),
    (B_B, 0, "B Investida com Escudo Nv.5"),
    (256, 0, "LB Salto Impactante Nv.7"),
    (B_A, 0, "A ataque basico"),
    (0, 255, "LT redemoinho"),
]
BOTAO_POR_NOME = {"X": (B_X, 0), "Y": (B_Y, 0), "RB": (B_RB, 0),
                  "B": (B_B, 0), "LB": (256, 0), "A": (B_A, 0),
                  "LT": (0, 255)}
# Correspondencia teclado -> controle pela ORDEM DOS SLOTS da barra
# (config do jogo: slots 1-8 do teclado = LMB, MMB, RMB, Q, W, E, R, T;
# no controle, na mesma ordem: LT, LB, A, X, Y, B, RB, RT).
MAPA_TECLA_CONTROLE = {"q": "X", "w": "Y", "e": "B", "r": "RB", "t": "RT"}
# Frascos (fixo): vida tecla "1" < 85%, mana "2" < 30%, 2 leituras seguidas.
# MODO SOBREVIVENCIA (07/12/2026 ~07:07, a pedido do Joao: "nao morre
# mais, por favor" — prioridade maxima e SOBREVIVER, nao avancar):
# frasco de vida ja aos 85% (antes 70%), parada critica aos 25%
# (antes 15%), rajada reage a -5% (antes -8%), escudo recarrega
# parado abaixo de 80% (antes 65%) e fuga p/ o Ponto de Rota
# abaixo de 28% (antes 18%).
LIMIAR_VIDA_FIXO = 0.85
LIMIAR_MANA_FIXO = 0.30
HP_PARADA_CRITICA = 0.25  # parar se HP < 25% (modo sobrevivencia)
# Rota da missao "A Cidade das Sete Aguas" (guias, 06/12/2026):
# Keth: do Ponto de Rota, seguir pela borda externa ate o canto
# DIAGONALMENTE OPOSTO -> entrada da Cidade Perdida (passando pelo
# Venom Pit / Kabala no terco do meio; chefe opcional = Livro de
# Especializacao, 2 pontos passivos de arma). Depois: Cidade Perdida ->
# Buried Shrines (entrada diretamente oposta a entrada da Cidade
# Perdida) -> Azarian, the Forsaken Son -> Essencia da Agua -> falar
# com Zarka na caravana.
ROTA_KETH = [
    "Keth: Ponto de Rota -> borda externa -> canto oposto (Cidade Perdida)",
    "Venom Pit / Kabala no terco do meio (chefe opcional, Livro de Especializacao)",
    "Cidade Perdida -> Buried Shrines (entrada oposta a entrada da Cidade Perdida)",
    "Azarian, the Forsaken Son -> Essencia da Agua -> Zarka na caravana",
]
# Rumo da rota em Keth (direcao do analogico): o piloto ja usava o rumo
# (-20000, 10000) p/ sair do bolso de ruinas perto do Ponto de Rota —
# e a direcao do canto oposto (sudoeste na tela).
ROTA_RUMO = (-20000, 10000)
# Guia aprendido: escudo recarrega sozinho sem tomar dano por alguns
# segundos; pocoes recarregam ao matar; dano da habilidade importa mais
# que o da arma. Arauto Vulcanico Nv.5 LIGADO (30 espirito, resta 70/100).
# Anel unico "Pecado Original" EQUIPADO — NAO trocar.
# GUIA BASICO DE INICIANTES — video Professor Lih, 07/12/2026
# (https://youtu.be/uU8zZfqNvUM — ver guia-aprendizado.md):
# - Nao mudar de build no meio (PoE 2 pune); manter Guerreiro de Maca.
# - Gema de habilidade so sobe com Uncut Gem de nivel maior (nao ganha
#   XP matando); suporte: usar "All valid", nao so Recommended.
# - Mapa: priorizar icones com "+" (bonus permanente) — fazer 100%.
# - Ouro so serve p/ NPCs; troca entre jogadores e com orbes: Exalted
#   = barata (comprar item quando travar), Chaos e Divine GUARDAR,
#   Mirror of Kalandra = guardar com a vida; craft barato:
#   Transmutation + Augmentation + Regal.
# - Espirito: Arauto Vulcanico ligado (30/100); nao ligar outra aura
#   sem checar o espirito restante. Ritmo: nao correr, explorar calmo.
GUIA_INICIANTE = {
    "nao_mudar_build": True,
    "mapa_prioridade": "icones com '+' (bonus permanente)",
    "craft": "Transmutation + Augmentation + Regal",
    "guardar": "Chaos, Divine, Mirror of Kalandra",
    "espirito_usado": 30, "espirito_total": 100,
}
# VIDEO MANO IMP — guia de iniciantes, 07/12/2026
# (https://youtu.be/Y8oW6ENGrCk — ver guia-aprendizado.md):
# - Ritmo de combate: a melhor janela de ataque e DEPOIS de desviar
#   do ataque do inimigo. Chefe com ataque telegrafado (animacao,
#   circulo vermelho no chao): desviar p/ o lado PRIMEIRO, atacar
#   DEPOIS. Nao bater durante a animacao do chefe.
# - Esquiva (Espaco no modo teclado) e o reposicionamento rapido
#   contra cones e mergulhos, antes de bloquear com Erguer Escudo.
# - Softcore: morrer faz parte do aprendizado dos sinais do chefe;
#   o piloto para sozinho em HP < 15% p/ nao morrer a toa.
# - Respeitar passivas com ouro: se um no da arvore atrapalhar, da
#   p/ remover com ouro — nao precisa refazer o personagem.
# - Desencantar o que nao serve (magico -> fragmentos de Transmutacao,
#   raro -> Regal, unico -> Alquimia; 10 fragmentos = 1 orbe) e salvar
#   itens com qualidade/soquete (Pedra de Amolar, Sucata, Artifice).
# - Vaal Orb NAO usar: aposta que pode quebrar o item.
# - Trocar equipamento sem apego quando aparecer peca melhor.
# - Espirito: Arauto Vulcanico ligado (30/100); nao ligar outra aura
#   sem checar o restante (70 livres).
VIDEO_MANOIMP = {
    "ritmo": "desviar primeiro (ataque telegrafado), atacar depois",
    "esquiva": "Espaco no modo teclado; reposicionar contra cones/mergulhos",
    "desencantar": "magico->Transmutacao, raro->Regal, unico->Alquimia (10 frag=1 orbe)",
    "salvar": "qualidade->Pedra de Amolar/Sucata; soquete->Artifice",
    "nao_usar": "Vaal Orb (pode quebrar o item)",
    "respec": "remover pontos passivos com ouro",
    "espirito_usado": 30, "espirito_total": 100,
}
# Regra de ritmo (video Mano Imp): apos desviar de um ataque
# telegrafado, a janela de ataque abre — a rotacao Y -> RB -> X
# rende mais nesse momento do que batendo sem parar.
RITMO_COMBATE = "desviar-do-ataque-inimigo -> atacar-na-janela-depois"
# VIDEO MANO IMP EP01 — guia definitivo Ep. 01, 07/12/2026
# (https://youtu.be/OlFVn4AAvH4 — ver guia-aprendizado.md):
# - Guerreiro = tanque, maca de 2 maos, bloqueio ativo, bater de frente.
# - Chefe vermelho = golpe critico telegrafado: desviar, decorar o timing.
# - Barra de Stagger: bater enche; cheia = chefe atordoado e recebe mais
#   dano; estunar de novo fica mais dificil. RB enche o stagger; X rende
#   mais na janela de atordoamento — nunca comecar pelo X no chefe.
# - Efeito PRIMEIRO, explosao DEPOIS: RB (atordoar) -> X (principal).
# - Desencantar > vender: magico->lasca Transmutacao, raro->lasca Regia;
#   10 lascas = 1 orbe; Transmutacao (branco->magico), Ampliacao
#   (magico +1 afixo), Regia (magico->raro), Exaltado (raro +1 afixo,
#   max 6 afixos = 3 prefixos + 3 sufixos). Dano fisico adicionado
#   melhora o dano base da arma -> dano da habilidade.
# - Passivas: seguir as TAGS da habilidade (Alt+clique fixa o filtro);
#   so nos com tags de slam / corpo a corpo / area / fisico.
# - Subir PRIMEIRO a gema principal de dano (Golpe com Maca) com a
#   Uncut Gem de nivel maior; gemas nao ganham XP matando bicho.
# - Conjunto de armas: X troca o conjunto — X FORA da rotacao, o piloto
#   nunca troca de conjunto sem querer.
# - Fazer todas as quests; explorar o mapa inteiro (minimapa); chefes
#   opcionais dao bonus permanentes do elemento deles.
VIDEO_MANOIMP_EP01 = {
    "classe": "Guerreiro tanque, maca de 2 maos, bloqueio ativo, bater de frente",
    "chefe_vermelho": "golpe critico telegrafado: desviar e decorar o timing",
    "stagger": "RB enche a barra de atordoamento; X rende mais na janela de atordoamento",
    "combo": "efeito PRIMEIRO (RB atordoar), explosao DEPOIS (X principal)",
    "desencantar": "magico->lasca Transmutacao, raro->lasca Regia, 10 lascas=1 orbe",
    "craft": "Transmutacao (branco->magico), Ampliacao (+1 afixo), Regia (magico->raro), Exaltado (raro +1 afixo, max 6)",
    "passivas": "seguir as TAGS da habilidade (Alt+clique); so nos de slam/corpo a corpo/area/fisico",
    "gema_principal": "subir PRIMEIRO o Golpe com Maca (X) com Uncut Gem de nivel maior",
    "conjunto_armas": "X troca o conjunto — X FORA da rotacao, nunca trocar sem querer",
    "quests": "fazer todas as quests; explorar o mapa inteiro; chefes opcionais = bonus permanente",
}
# VIDEO IA APRENDENDO BOXE — Universo Programado, 07/12/2026
# (https://youtu.be/leehJmA7_e8 — ver guia-aprendizado.md):
# - Arquitetura em 2 partes: decodificador (COMO mover — Mixture of
#   Experts, 8 especialistas, responsabilidade emerge no treino) +
#   codificador (O QUE fazer — maestro que pesa cada especialista).
# - Estado em 2 partes: BT (proprio corpo: vida/mana/posicao) e GT
#   (ambiente: posicao do inimigo, paredes/bordas).
# - Treino em 2 fases: (1) IMITACAO de dados humanos primeiro — as
#   sessoes gravadas do Joao (aprendizado-ia.py, S/T) sao o nosso
#   equivalente a captura de movimento: dao a "malemolencia" humana;
#   sem elas o movimento fica robotico. (2) Refino por regras/testes.
# - Treino em etapas: ficar em pe/andar sem travar -> encarar ->
#   acertar de perto -> desviar/bloquear -> estrategia (bater e recuar).
# - Recompensa soma zero: dano dado - dano tomado; bater muito e
#   tomar muito dano NAO e melhora.
# - Limite honesto: pesquisadores usaram 24 CPUs por 6 dias (1 dia
#   imitacao + 5 dias competicao, +500 mil partidas). Num PC so, o
#   caminho e imitacao + regras, nao RL massivo do zero.
VIDEO_BOXE_IA = {
    "arquitetura": "decodificador (COMO — Mixture of Experts) + codificador (O QUE — maestro)",
    "estado": "BT (proprio: vida/mana) + GT (ambiente: inimigo, paredes)",
    "fase1_imitacao": "sessoes gravadas do Joao (S/T) = captura de movimento humana",
    "fase2_refino": "regras testadas + etapas: andar -> encarar -> acertar -> desviar -> estrategia",
    "recompensa": "dano dado - dano tomado (soma zero)",
    "especialistas": "aproximar, atacar de perto, recuar/desviar, sair de parede",
}
# VIDEO IA POKEMON — Peter Whidden, aprendizado por reforco, 07/12/2026
# (https://youtu.be/pjjWiuTmGmg — ver guia-aprendizado.md):
# - Mesmo desenho do nosso piloto: tela -> decisao -> botao (PPO,
#   Stable Baselines 3, emulador PyBoy; 40 jogos em paralelo, 2h cada;
#   20 mil jogos, 50 mil horas simuladas ate o 1o ginasio).
# - Recompensa de novidade/curiosidade: tela nova no registro = recompensa.
#   ARMADILHA: animacao (agua/grama/NPC andando) gerava "novidade" sem
#   parar e a IA ficou apreciando a paisagem em Pallet Town. Correcao:
#   LIMIAR ALTO (diferenca de varias centenas de pixels). Nosso
#   equivalente: detector de travado mede mudanca SO nas bordas, longe
#   dos efeitos de ataque no centro; inimigo so vale se a barra for
#   horizontal e larga (nao qualquer pixel vermelho).
# - Recompensa SO NO AUMENTO: a recompensa era a soma dos niveis; ao
#   depositar um Pokemon Nv.13 a IA perdeu 13 pontos de uma vez e
#   nunca mais voltou ao Centro Pokemon. Nosso equivalente: o limiar
#   de frasco so e aprendido com 3+ amostras (mediana) — 1 evento
#   extremo isolado nao vira regra.
# - Punicao por derrota NAO pode travar o jogo: subtrair recompensa ao
#   perder fez a IA se recusar a apertar o botao e entrar em impasse.
#   Morte do Darkmaister = reviver (D-pad cima + A) e voltar, nao parar.
# - Se a habilidade principal esgota/falha, TROCAR p/ a proxima: a IA
#   so venceu Brock quando o movimento principal zerou e ela foi
#   forcada a usar Bubble (super efetivo). Rotacao Y -> RB -> X: se X
#   nao acerta / mana acabou, ir p/ Y ou RB, nao insistir no mesmo botao.
# - Medir PROGRESSO NA MISSAO, nao so kills: medir so por kills vira
#   exploit (a IA comprou 10 mil Magikarps so p/ subir o nivel total).
#   Meta: chegar na Cidade Perdida -> Buried Shrines -> Azarian.
# - Area uniforme trava a exploracao (Monte Lua): Keth tem areia aberta
#   uniforme — usar posicao no minimapa; se nao avanca, desviar 90 graus.
# - Curriculo de recompensas: andar -> aproximar -> acertar -> desviar
#   -> estrategia -> completar a missao. Nao pular etapas.
VIDEO_IA_POKEMON = {
    "metodo": "PPO (Stable Baselines 3), tela -> decisao -> botao, 40 jogos em paralelo",
    "novidade_limiar_alto": "animacao nao conta como novo; detector de travado so olha bordas",
    "recompensa_so_no_aumento": "limiar de frasco so com 3+ amostras (mediana); 1 evento nao vira regra",
    "morte_nao_trava": "reviver (D-pad cima + A) e voltar; morte = ajustar, nao parar",
    "trocar_se_principal_falha": "rotacao Y -> RB -> X; se X nao acerta/mana acabou, trocar",
    "medida_certa": "progresso na missao (Cidade Perdida -> Buried Shrines -> Azarian), nao so kills",
    "area_uniforme": "usar minimapa; se posicao nao muda, desviar 90 graus",
    "curriculo": "andar -> aproximar -> acertar -> desviar -> estrategia -> missao",
}
# MOVIMENTO — melhorias 07/12/2026 ~01h (a pedido do Joao: "melhorar a
# movimentacao dele" — mais humano e preciso):
# - Andar em varios angulos: rumo da rota 40% / direcoes do perfil 30% /
#   8 direcoes aleatorias 30% (antes 50/30/20 — andava demais p/ sudoeste).
# - Variar direcao/forca/duracao: forca 14000-20000, passo 0,4-1,2 s,
#   pausas ocasionais (ja existia; mantido).
# - Parar antes de atacar: pad.zero() + 0,05 s antes de cada golpe.
# - Desviar de parede com deteccao nas bordas: reage em 1,2 s (antes 2 s)
#   e CONTORNA em rajadas curtas de 1,2 s (antes desvio fixo de 4 s):
#   alterna o lado perpendicular; a cada 3 travadas seguidas tenta o rumo
#   da rota com +-45 graus. Enquanto contorna, NAO ataca nem aproxima.
# - Recuar/pular p/ tras quando a vida cai: dano em rajada (>8% de HP,
#   antes >10%) e HP <30% recuam PARA LONGE do inimigo (quando visivel)
#   com LB (Salto Impactante) + bloqueio RT; antes o recuo era p/ um
#   canto fixo. Aproximacao em rajada de 0,15 s (antes 0,25 s) e golpe
#   segurado por no maximo 0,30 s (ritmo do perfil 0,477 s e lento
#   demais p/ correcoes rapidas).
# - Deteccao automatica do metodo de entrada LIGADA em 07/12/2026 ~01h
#   (Opcoes > Entrada): o jogo troca sozinho p/ Controle quando o
#   controle virtual e usado (auto_input_method_switching=true).
# VIDEO DUELISTA — Gameplay Ato 1+ (Gamescom 2026, Kondyss), 07/12/2026
# (https://youtu.be/4GVKw5rnREo — ver guia-aprendizado.md):
# ATENCAO: nao e gameplay do Guerreiro nem de Keth — e a previa da
# classe NOVA Duelista (FOR+DES, espada/escudo, areia/sangue/raio),
# que so sai no patch 1.0 em 11/12/2026; na previa os drops de gemas
# estavam desativados e nao dava p/ trocar habilidades/passivas.
# O Darkmaister NAO copia as habilidades nem a build do Duelista —
# so o JEITO de lutar corpo a corpo, que e transferivel:
# - Combo preparar -> detonar: Earthrend prepara o chao, Blade
#   Conduit eletrifica, Blade Plunge explode. Equivalente do
#   Guerreiro: Pancada Giratoria (Y, 1 golpe) prepara o atordoamento
#   pesado -> Esmaga-Ossos (RB) detona. NAO gastar o 2o golpe da
#   Pancada a toa; nao spammar o mesmo botao — fluir Y -> RB -> X.
# - Ready Stance (postura pronta): a abertura modifica o proximo
#   ataque. No Guerreiro: depois do Salto Impactante (LB) o inimigo
#   esta com a barra de atordoamento cheia — o proximo golpe (RB)
#   vale mais. Rotacao de chefe LB -> RB -> X.
# - Fechar a distancia e ditar o ritmo: nao esperar o inimigo vir —
#   Investida com Escudo (B) ou Salto Impactante (LB) p/ fechar em
#   arqueiros/magos e grupos de serpentes; bater nos prioritarios
#   e passar p/ o proximo.
# - Parry = Erguer Escudo (RT) + punicao: segurar RT no ataque
#   telegrafado, soltar p/ Pancada com Escudo, entrar com Golpe
#   com Maca (X). Bloquear nao e ficar parado — e a abertura do
#   contra-ataque.
# - Chefe com giro de 360 graus (Thrax, Cyclops of Trarthus): sair
#   do raio do giro / desviar p/ o lado PRIMEIRO, atacar DEPOIS
#   que o giro terminar (janela). Mesma regra do mergulho da Kabala
#   e dos cones do Azarian.
# - Arena em chamas: Thrax incendeia a pedra na pira e a arena
#   passa a dar dano de fogo — sair da area de fogo e se
#   reposicionar, nao bater no meio do dano de area. Mesma regra
#   dos braseiros do Azarian e do veneno do Poco da Kabala.
# - Limpar zona por zona (capitulos do video: Hooded One ->
#   Cemetery -> Manor -> Count Geonor -> Ato 2 -> Trial of
#   Sekhemas): mesma disciplina no Ato 2 — Keth, Kabala, Cidade
#   Perdida, Buried Shrines, Azarian, sem correr nem pular zona.
# - Trial of Sekhemas (prova de Ascendencia) so depois do Ato 2:
#   o Darkmaister ainda nao fez a Ascendencia — passo futuro, nao agora.
VIDEO_DUELISTA = {
    "classe": "Duelista (FOR+DES, espada/escudo) — NAO e o Guerreiro; sai em 11/12/2026",
    "combo": "preparar -> detonar (Y 1 golpe prepara atordoamento -> RB detona); nao spammar X",
    "postura_pronta": "abertura (LB) modifica o proximo golpe (RB vale mais)",
    "fechar_distancia": "B ou LB p/ fechar em arqueiros/magos e grupos; alvos prioritarios primeiro",
    "parry": "RT segura no telegrafado -> solta Pancada com Escudo -> X",
    "giro_360": "sair do raio do giro primeiro, atacar na janela depois",
    "arena_fogo": "sair da area de fogo e reposicionar; nao bater no meio do dano",
    "rota": "limpar zona por zona; chefe no fim da zona; Ascendencia so depois do Ato 2",
}
MOVIMENTO_MELHORIAS = {
    "rumo_rota": 0.40, "rumo_perfil": 0.30, "rumo_aleatorio": 0.30,
    "reacao_travado_s": 1.2, "desvio_s": 1.2, "limiar_dano_rajada": 0.08,
    "aproximacao_s": 0.15, "golpe_max_s": 0.30,
    "auto_input_method_switching": True,
}
# (https://youtu.be/tEa147zSOzw — ver guia-aprendizado.md)
# ATENCAO: nao e sobre IA jogando; e sobre CRIAR jogos com IA
# (Codex/Claude Code no VS Code) usando "Skills" — manuais
# especializados que se dao a IA p/ um trabalho especifico.
# O metodo foi adaptado p/ o piloto como 6 skills:
# - piloto-arquitetura: decisao separada da execucao; UMA unica
#   fonte de verdade do estado (o bug do +30% que nao somava era
#   o cliente usando estado desatualizado; aqui o equivalente e
#   a leitura de vida fora do jogo lendo lixo 34%->24%->17% e
#   achando vida critica — fora do jogo, NAO move/ataque/frasco).
# - piloto-linguagem: regras do Python/ViGEm (relatorio XUSB 20
#   bytes, esperar ~1,5s apos plugar, botoes XUSB corretos).
# - piloto-depuracao: DETETIVE antes de mecanico — identificar a
#   causa (print + log + foco + controle + modo de entrada) antes
#   de mexer no codigo; consertar sem diagnostico cria problema
#   novo (ex.: detector de parede enganado pelos ataques no centro).
# - piloto-testes: nao confiar no "pronto" — selftest pode passar
#   (exit 0) e o piloto falhar no jogo (erro no log); sequencia:
#   selftest -> observar -> rodada curta com prints.
# - piloto-performance: ciclo rapido (~150ms); investigar o custo
#   por ciclo (captura, OpenCV, log) antes de otimizar no escuro.
# - piloto-auditoria: achar 10 melhorias por vez, SEM tocar no
#   codigo primeiro, corrigir uma por uma e pedir mais 10.
# Governanca: antes de decidir qualquer mudanca, consultar o
# guia-aprendizado.md (nosso GDD). IA nao e piloto automatico:
# o Joao decide, testa e corrige.
VIDEO_SKILLS_GODOT = {
    "skills": ["piloto-arquitetura", "piloto-linguagem",
               "piloto-depuracao", "piloto-testes",
               "piloto-performance", "piloto-auditoria"],
    "regra_ouro": "identificar a causa antes de modificar o codigo",
    "teste_falso_positivo": "exit 0 com erro no log NAO e teste passado",
    "auditoria": "10 melhorias por vez, sem tocar no codigo, corrigir uma por uma",
    "fonte_verdade": "uma unica leitura de estado (vida/orbes) — fora do jogo, nao agir",
}

# GAMEPLAY BRKSEDU — first look PoE 2, Guerreiro no controle, Ato 1 (07/12/2026)
# https://youtu.be/iSemAa_rxjQ — ver guia-aprendizado.md e
# transcricao-gameplay-brksedu.txt. Ele joga de Guerreiro no controle
# (analógico direito mira + RB ataca) e morre varias vezes no primeiro
# chefe — os erros dele viram regras do piloto.
GAMEPLAY_BRKSEDU = {
    # Mira: analogico direito mira, RB ataca; andar de costas com o
    # inimigo marcado (lock-on) mantem a mira ao recuar — recuar sem
    # virar as costas.
    "mira": "analogico direito mira + botao ataca; recuar de costas com lock-on",
    # Y (Pancada Giratoria) e o ABRIDOR de grupo: atordoa + empurra;
    # segurar o botao permite mudar de direcao no meio do movimento.
    # Nao spammar: custa mana (27 no Nv. 6) e a mana regenera sozinha.
    "abridor_y": "Y primeiro no grupo: atordoa + empurra; segurar p/ dirigir; nao spammar",
    # RB (Esmaga-Ossos) e o atordoamento INSTANTANEO p/ quando cercado.
    # Terremoto tem ATRASO na explosao e so vale com inimigos lentos
    # presos na area — nunca trocar de habilidade no meio da luta.
    "cercado_rb": "cercado -> RB (instantaneo); Terremoto so com inimigos lentos na area",
    # Nao segurar ataque no meio do grupo sem atordoar antes: os
    # bichos interrompem o ataque. Abrir com Y, depois bater com X.
    "ordem_ataque": "Y (atordoa) -> X (dano); nunca segurar X no meio do grupo sem atordoar",
    # Chefe: frascos CHEIOS antes de entrar (reabastecer no poco);
    # limpar os adds PRIMEIRO — ele morreu p/ os bichos pequenos
    # enquanto focava o chefe; nao lutar com frasco vazio.
    "chefe": "frascos cheios antes do chefe; limpar adds primeiro; nunca entrar sem cura",
    # Mana regenera sozinha com o tempo — frasco de mana so abaixo
    # de 30% e em combate.
    "mana": "mana regenera sozinha; frasco de mana so < 30% em combate",
    # Equipamento: comparar pelos NUMEROS (dano, critico, ataques/s);
    # armadura > evasao p/ Guerreiro; identificar com Pergaminho de
    # Sabedoria antes de descartar; slot vazio e pior que item simples.
    "equipamento": "comparar por numeros; armadura > evasao; identificar antes de descartar",
}

# LIVE PATIFE — Return of the Ancients, Monge Artista Marcial, 5h12 (07/12/2026)
# https://www.youtube.com/live/hqSwSfgl7IQ — ver guia-aprendizado.md e
# transcricao-live-patife.txt. NAO e Guerreiro nem Keth: ele joga de
# Monge de palmadas (desarmado, Sino Ilusorio). O que vale e o jeito
# de lutar corpo a corpo — e a morte dele vira regra.
VIDEO_LIVE_PATIFE = {
    # MORTE DELE (02:21:10): "Morri. Mosquei. Eu mergulhei pra frente.
    # Devia ter mergulhado para tras." Recuo e SEMPRE para tras, para
    # longe do inimigo — nunca mergulhar para frente com HP baixo ou
    # cercado. Direcao do recuo importa tanto quanto atacar.
    "recuo_para_tras": "HP baixo/cercado -> LB para TRAS, longe do inimigo; nunca avancar p/ dentro do grupo",
    # Esquiva/rolamento e o reposicionamento principal: "tem que
    # esquivar pro lugar certo" (03:08) — desviar do telegrafado
    # primeiro, atacar na janela depois (reforca RITMO_COMBATE).
    "esquiva": "desviar do ataque telegrafado primeiro; atacar na janela depois; Espaco/LB p/ reposicionar",
    # Acumular recurso antes do golpe forte: no Monge e combo (as
    # habilidades reforcadas PERDEM combo, 01:17); no Guerreiro e
    # atordoamento/Furia — nunca gastar RB sem Y preparar antes.
    "acumular_antes": "acumular combo/atordoamento primeiro; RB so com inimigo preparado por Y",
    # Planejar a build ANTES de jogar (ele decidiu 'monge de
    # palmadas' antes de criar o personagem) — Darkmaister ja tem a
    # build decidida (Guerreiro de Maca, slam); nao mudar no meio.
    "build_decidida": "build decidida antes: Guerreiro de Maca (slam); nao trocar no meio",
    # Morrer no inicio e normal (ele morria p/ todo minion, 02:59):
    # nao trocar de build por causa das mortes em Keth — corrigir
    # vida e resistencia a raio (1%).
    "morte_inicio": "morte no inicio e normal; nao trocar de build — corrigir vida + raio",
    # Controle: "o segredo e voce ja abrir o jogo com controle"
    # (00:47) — jogo em modo Controle antes de jogar (ViGEm plugado).
    "controle": "abrir o jogo ja com o controle (ViGEm) plugado, modo Controle em Opcoes > Entrada",
    # Frascos: conferir a aba e equipar (00:59/01:16); equipamento:
    # comparar pelos NUMEROS, vender o que nao serve, desmontar na
    # mesa, runas nos soquetes; armadura > evasao p/ Guerreiro.
    "frascos_equip": "frascos equipados nos slots; comparar item pelos numeros; armadura > evasao",
}

# LIVE CHIBA — "SSF - Treinando a campanha para a 1.0", ChibaTTV, 3h47 (07/12/2026)
# https://www.youtube.com/live/AipLcALxLMI — ver guia-aprendizado.md e
# transcricao-live-chiba-0-40.txt. ATENCAO: a live NAO e 3h47 de
# gameplay — ~40 min de campanha SSF, ~2h reagindo ao podcast
# Dropped Frames (Jonathan Rogers sobre a 1.0), bingo de previsoes
# do patch notes e planejamento (bau + guia de build no navegador).
# Classe/build dele NAO confirmada em 144p — NADA de build, gema ou
# equipamento foi copiado daqui. O que vale e o METODO de treino.
VIDEO_LIVE_CHIBA = {
    # Treino por repeticao: "ja treinei o ato um seis vezes, agora eu
    # quero fechar ate o quatro de novo" (36:49) — repetir a rota da
    # campanha como treino, sem pular zona.
    "treino_repeticao": "repetir a rota Keth -> Cidade Perdida -> Buried Shrines -> Azarian como treino; nao pular zona",
    # Ritmo proprio: "eu vou treinar aqui no meu ritmo" (36:17) e
    # "fazendo leve aqui so pra relembrar" (06:38) — nao correr.
    "ritmo_proprio": "treinar no proprio ritmo; nao correr; explorar com calma",
    # Ele joga no controle (16:02) — reforca: abrir o jogo ja com o
    # ViGEm plugado, modo Controle em Opcoes > Entrada.
    "controle": "streamer tambem joga no controle; abrir o jogo ja com ViGEm plugado, modo Controle",
    # Nao lutar muito abaixo do nivel da zona ("eu tava sete level
    # abaixo" e problema) — nao entrar no Ato 3 abaixo de ~28,5.
    "nivel_zona": "nunca lutar 7 niveis abaixo da zona; nao entrar no Ato 3 abaixo de ~28,5",
    # Mecanica da liga na campanha (Conquerors of Wraeclast: bau no
    # mapa, recrutar tropas, guerras) da XP e materiais — farmar,
    # mas sem travar o progresso da campanha por ela.
    "mecanica_liga": "farmar a mecanica da liga na campanha (XP/materiais), sem travar o progresso por ela",
    # Trial of Chaos faz parte do treino (Round 1/8, modificador por
    # round) — mas a Ascendencia do Darkmaister fica p/ depois do
    # Ato 2, nao agora.
    "trial_of_chaos": "Trial of Chaos e treino de campanha; Ascendencia so depois do Ato 2",
    # Patch notes da 1.0: quando sair, revisar primeiro as mudancas
    # de maca (Mace Rework) antes da liga; nao trocar de build.
    "patch_notes_1_0": "patch notes 1.0: revisar mudancas de maca primeiro; nao trocar de build",
    # Bingo NAO e fato: nerfs de ES/Twister/Ice Shot, Atlas
    # reformulado, filtro in-game, 2 portais — so valem quando o
    # patch notes oficial confirmar. Nao mudar o piloto por isso.
    "bingo_nao_e_fato": "previsoes do bingo so valem com o patch notes oficial; nao mudar nada por elas",
}



# VIDEO WgMXcS7EOjI — ATENCAO: NAO E GAMEPLAY DE POE 2 (07/12/2026).
# O link https://youtu.be/WgMXcS7EOjI e um video de "Mouse Jiggler"
# (2h30 de padroes na tela p/ manter o PC acordado, sem instalar
# programa). NAO tem personagem, luta, habilidade, rota, equipamento
# ou pocao — NADA de combate para copiar. Os padroes dele (onda,
# zigue-zague, tunel, circulos) sao p/ enganar o sensor do mouse e
# NAO sao movimento de jogo: nunca usar zigue-zague aleatorio para
# mover o Guerreiro. O PC do Joao ja esta configurado para nao
# dormir e o piloto ja traz o jogo p/ frente a cada 10 s — nao
# precisa de mouse jiggler. Nenhuma regra de combate nova aqui;
# este dicionario existe so para registrar que o video foi
# conferido e NAO gerou mudanca de comportamento.
VIDEO_MOUSE_JIGGLER = {
    "nao_e_gameplay": "link WgMXcS7EOjI = Mouse Jiggler 2h30, sem PoE 2; zero licoes de combate",
    "nao_copiar_padroes": "onda/zigue-zague/tunel sao anti-idle p/ sensor de mouse, NAO movimento de jogo",
    "pc_acordado": "PC ja nao dorme; piloto ja mantem o jogo em primeiro plano — sem jiggler",
}


# VIDEO tA-1_fN7umY — How to Do Abandoned Shrine in Keth (07/12/2026).
# Guia curto de LOCALIZACAO, nao gameplay de combate: nao ensina mira,
# distancia, rotacao ou pocao. O valor e o objetivo em Keth, direto
# para o Darkmaister (Nv. 26, missao "A Cidade das Sete Aguas").
VIDEO_ABANDONED_SHRINE = {
    # Onde: Shrine of Hotak, dentro de um PREDIO INTACTO em Keth,
    # entrando por uma PORTA; dentro, camara subterranea.
    "onde": "Abandoned Shrine (Shrine of Hotak) em Keth: predio intacto, entrar pela porta; camara subterranea",
    # Recompensa GARANTIDA: bau raro sempre dropa Amuleto Magico
    # (Normal e Cruel) + pilhas de ouro no chao.
    "recompensa": "bau raro = Amuleto Magico GARANTIDO + ouro; amuleto ambar ideal (forca > resistencias > vida)",
    # Emboscada: monstros escondidos debaixo da areia guardam o bau.
    # Limpar os adds PRIMEIRO; nunca abrir o bau cercado, nunca
    # entrar com frascos vazios ou HP baixo.
    "emboscada": "monstros surgem da areia na camara — limpar adds primeiro, depois abrir o bau; entrar com frascos cheios",
    # Rota: desvio PRIORITARIO em Keth, ANTES da Cidade Perdida
    # (entrada no canto oposto ao waypoint): waypoint -> Shrine
    # (amuleto + ouro) -> Kabala -> Cidade Perdida.
    "rota": "desvio prioritario em Keth antes da Cidade Perdida: Shrine -> Kabala -> entrada da Cidade Perdida",
    # Exploracao: predio intacto com porta NAO se ignora — marcar
    # como ponto de interesse ao seguir a borda externa de Keth.
    "exploracao": "predios intactos com porta sao ponto de interesse na rota de Keth; conferir ao passar",
    # Amuleto: comparar com o equipado e AVISAR o Joao — o piloto
    # NAO troca equipamento sozinho.
    "amuleto": "comparar amuleto novo com o equipado e avisar o Joao; nao equipar sozinho",
}


# VIDEO zRRb8EfptMU — Como achar a entrada de Keth / Cidade Perdida
# (07/12/2026). Guia curto de LOCALIZACAO da missao do Darkmaister
# ("A Cidade das Sete Aguas"): nao ensina mira/rotacao/pocao — o
# valor e a rota exata. Transcrição em
# ~/workspace/poe2/transcricao-video-keth-entrada.txt
VIDEO_KETH_ENTRADA = {
    # Direcao: apos o poco, ABRACAR O LADO LESTE (east side) de Keth
    # pela borda ate a entrada da Cidade Perdida. Refina a rota
    # antiga ("canto diagonalmente oposto"): o destino e o mesmo,
    # o rumo pratico e LESTE.
    "rumo": "leste pela borda externa de Keth apos o poco; checkpoint + escadas -> continuar p/ leste -> entrada da Cidade Perdida",
    # Marcos (o mapa e PROCEDURAL — muda a cada instancia; NUNCA
    # seguir coordenadas fixas): poco com grande depressao (divot)
    # = direcao certa; checkpoint + escadas = perto da entrada;
    # terreno areia -> pedra pavimentada perto da entrada; ponte
    # p/ plataforma na arena em forma de lagrima.
    "marcos": "poco (depressao grande) = direcao certa; checkpoint + escadas = perto; areia -> pedra = entrada perto; ponte/arena em lagrima = entrada",
    "mapa_procedural": "layout muda a cada instancia — navegar por marcos + borda + minimapa, nunca por coordenadas fixas; sem poco a vista, reorientar pela borda",
    # Densidade alta em Keth = otima area p/ farm de XP, mas NAO
    # puxar muitos de uma vez: matar devagar, grupo por grupo.
    # Com raio em 1%, multidao de serpentes = morte.
    "pull": "Keth tem densidade alta (bom p/ XP) — mas nao puxar muitos de uma vez; grupo visivel e perto (~220 px), matar devagar; se vier multidao, recuar com LB p/ tras",
    # Sala de chefe no caminho NAO e necessaria agora: passar
    # direto, fazer depois como objetivo separado. (Kabala/Venom
    # Pit continua valendo como desvio proprio: +2 pontos de arma.)
    "sala_chefe": "sala de chefe na rota p/ a entrada: PASSAR DIRETO, nao desviar; Kabala e excecao, como objetivo separado (+2 pontos de arma)",
    # Reliquia no chao em Keth: pegar (serve p/ o altar Ancient
    # Vows no Vale dos Titaos). Checkpoint = marco de progresso.
    "reliquia": "pegar reliquias caidas em Keth (altar Ancient Vows); checkpoint = marco de progresso, depois dele continuar p/ leste",
    "farm_xp": "se estiver com nivel baixo p/ a missao, ficar em Keth matando serpentes p/ subir de nivel antes de entrar na Cidade Perdida",
}

# STEAM INPUT BLOQUEANDO O VIGEM — resolvido 07/12/2026 (ver guia-aprendizado.md).
# A Steam interceptava o controle virtual (controller.txt: "adopting
# binding" p/ app 2694490 + controller_ui.txt carregando
# controller_base/empty.vdf = config vazio, input engolido) e o jogo
# nunca entrava em modo Controle. Correcao (SO p/ o PoE 2): fechar
# jogo+Steam, backup localconfig.vdf, inserir
# "UseSteamControllerConfig" "0" no bloco apps/"2694490" em
# Steam/userdata/SEU_STEAM_USER_ID/config/localconfig.vdf, e
# user_input_mode=gamepad no config do PoE 2 antes de abrir.
# Prova: A do ViGEm clicou CONECTAR, barra virou LT/LB/A/X/Y/B/RB/RT.
# O log da Steam continua registrando "adopting binding" ao plugar —
# e barulho interno, o jogo responde ao XInput direto. Se o modo
# Controle travar de novo, conferir PRIMEIRO o Steam Input.
STEAM_INPUT_FIX = {
    "causa": "Steam Input interceptava o ViGEm (empty.vdf) e o jogo nao entrava em modo Controle",
    "correcao": "UseSteamControllerConfig 0 no bloco apps/2694490 do localconfig.vdf + user_input_mode=gamepad antes de abrir o jogo",
    "prova": "A do ViGEm clicou CONECTAR em 07/12 ~01:47; barra de habilidades com LT/LB/A/X/Y/B/RB/RT",
    "licao_morte_keth": "rodada 150s pos-destrave: andou, lutou (inimigo 124 px), travadas=0, mas morreu apos dano em rajada -53% (98% -> 45%): bloquear+recuar curto nao bastou — beber frasco de vida ja em ~70% e recuar com LB p/ mais longe",
}

class VigemError(Exception):
    pass


class VigemPad:
    """Pluga um Xbox 360 virtual e envia relatorios XUSB de 20 bytes."""

    def __init__(self):
        self.handle = None

    def _ioctl(self, code, data):
        out = ctypes.c_uint32(0)
        buf = ctypes.create_string_buffer(bytes(data)) if data else None
        ok = kernel32.DeviceIoControl(
            self.handle, code, buf, len(data) if data else 0,
            None, 0, ctypes.byref(out), None)
        if not ok:
            raise VigemError("DeviceIoControl 0x%X falhou: erro %d"
                             % (code, kernel32.GetLastError()))
        return out.value

    def plug(self):
        # GUID via CLSIDFromString
        ole32 = ctypes.windll.ole32
        clsid = (ctypes.c_ubyte * 16)()
        hr = ole32.CLSIDFromString(VIGEM_GUID, ctypes.byref(clsid))
        if hr != 0:
            raise VigemError("CLSIDFromString falhou: %d" % hr)
        guid_bytes = bytes(clsid)

        class SP_DEVINFO_DATA(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD),
                        ("ClassGuid", ctypes.c_ubyte * 16),
                        ("DevInst", wintypes.DWORD),
                        ("Reserved", ctypes.c_void_p)]

        class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD),
                        ("InterfaceClassGuid", ctypes.c_ubyte * 16),
                        ("Flags", wintypes.DWORD),
                        ("Reserved", ctypes.c_void_p)]

        DIGCF_PRESENT = 0x2
        DIGCF_DEVICEINTERFACE = 0x10
        hdev = setupapi.SetupDiGetClassDevsW(
            guid_bytes, None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
        if hdev in (None, -1, INVALID_HANDLE):
            raise VigemError("SetupDiGetClassDevs falhou")
        try:
            data = SP_DEVICE_INTERFACE_DATA()
            data.cbSize = ctypes.sizeof(data)
            data.InterfaceClassGuid = (ctypes.c_ubyte * 16)(*guid_bytes)
            ok = setupapi.SetupDiEnumDeviceInterfaces(
                hdev, None, guid_bytes, 0, ctypes.byref(data))
            if not ok:
                raise VigemError("Nenhuma interface do ViGEmBus encontrada "
                                 "(driver instalado?)")
            req = wintypes.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(
                hdev, ctypes.byref(data), None, 0, ctypes.byref(req), None)
            buf = ctypes.create_string_buffer(req.value)
            ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0] = 8
            ok = setupapi.SetupDiGetDeviceInterfaceDetailW(
                hdev, ctypes.byref(data), buf, req, ctypes.byref(req), None)
            if not ok:
                raise VigemError("GetDeviceInterfaceDetail falhou")
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
        finally:
            setupapi.SetupDiDestroyDeviceInfoList(hdev)

        GENERIC = 0xC0000000
        self.handle = kernel32.CreateFileW(
            path, GENERIC, 3, None, 3, 0, None)
        if self.handle in (None, -1, INVALID_HANDLE):
            raise VigemError("CreateFile no bus falhou: erro %d"
                             % kernel32.GetLastError())
        # versao
        self._ioctl(IOCTL_CHECK_VERSION, struct.pack("<II", 8, 1))
        # despluga resto anterior e pluga
        self._ioctl(IOCTL_UNPLUG, struct.pack("<II", 8, 1))
        plug = struct.pack("<IIIHH", 16, 1, 0, 0x045E, 0x028E)
        self._ioctl(IOCTL_PLUGIN, plug)
        self._ioctl(IOCTL_WAIT_READY, struct.pack("<II", 8, 1))
        time.sleep(1.5)  # primeiro envio pode falhar (erro 259) sem essa pausa

    def submit(self, lx=0, ly=0, rx=0, ry=0, botoes=0, lt=0, rt=0):
        report = struct.pack(
            "<IIHBBhhhh", 20, 1, botoes & 0xFFFF,
            max(0, min(255, lt)), max(0, min(255, rt)),
            max(-32768, min(32767, lx)), max(-32768, min(32767, ly)),
            max(-32768, min(32767, rx)), max(-32768, min(32767, ry)))
        for _ in range(3):
            try:
                self._ioctl(IOCTL_XUSB_SUBMIT, report)
                return True
            except VigemError:
                time.sleep(0.15)
        return False

    def zero(self):
        try:
            self.submit(0, 0, 0, 0, 0, 0, 0)
        except Exception:
            pass

    def unplug(self):
        if self.handle and self.handle not in (-1, INVALID_HANDLE):
            try:
                self.zero()
                self._ioctl(IOCTL_UNPLUG, struct.pack("<II", 8, 1))
            except Exception:
                pass
            kernel32.CloseHandle(self.handle)
            self.handle = None


# --------------------------------------------------------------------------
# Leitura da tela por GDI (rapido, sem dependencias)
# --------------------------------------------------------------------------
class ScreenReader:
    def __init__(self):
        self.w = user32.GetSystemMetrics(0)
        self.h = user32.GetSystemMetrics(1)
        self.sx = self.w / 1440.0
        self.sy = self.h / 900.0
        self.buf = None

    def _xy(self, x, y):
        return int(x * self.sx), int(y * self.sy)

    def grab(self):
        """Captura a tela inteira em BGR 24bpp, retorna (bytes, stride)."""
        hdc = user32.GetDC(0)
        mem = gdi32.CreateCompatibleDC(hdc)
        bmp = gdi32.CreateCompatibleBitmap(hdc, self.w, self.h)
        old = gdi32.SelectObject(mem, bmp)
        gdi32.BitBlt(mem, 0, 0, self.w, self.h, hdc, 0, 0, SRCCOPY)

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD),
                        ("biWidth", wintypes.LONG),
                        ("biHeight", wintypes.LONG),
                        ("biPlanes", wintypes.WORD),
                        ("biBitCount", wintypes.WORD),
                        ("biCompression", wintypes.DWORD),
                        ("biSizeImage", wintypes.DWORD),
                        ("biXPelsPerMeter", wintypes.LONG),
                        ("biYPelsPerMeter", wintypes.LONG),
                        ("biClrUsed", wintypes.DWORD),
                        ("biClrImportant", wintypes.DWORD)]

        hdr = BITMAPINFOHEADER()
        hdr.biSize = ctypes.sizeof(hdr)
        hdr.biWidth = self.w
        hdr.biHeight = -self.h  # top-down
        hdr.biPlanes = 1
        hdr.biBitCount = 24
        hdr.biCompression = BI_RGB
        size = self.w * self.h * 3
        buf = ctypes.create_string_buffer(size)
        gdi32.GetDIBits(mem, bmp, 0, self.h, buf, ctypes.byref(hdr),
                        DIB_RGB_COLORS)
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(0, hdc)
        return bytes(buf), self.w * 3

    def _px(self, data, stride, x, y):
        i = y * stride + x * 3
        return data[i], data[i + 1], data[i + 2]  # B, G, R

    def ler_vida_mana(self, data, stride):
        """Orbes calibrados em prints reais (mesma calibracao do piloto .ps1).
        Retorna (hp, mana, frac_vermelho, frac_azul). As fracoes servem de
        validade: fora do jogo (login/menu/Explorador) os orbes nao estao
        la e as fracoes saem do padrao esperado."""
        cv = tv = 0
        for y in range(690, 860, 3):
            for x in range(60, 215, 3):
                xx, yy = self._xy(x, y)
                b, g, r = self._px(data, stride, xx, yy)
                tv += 1
                if r > 120 and g < 90 and b < 90:
                    cv += 1
        cm = tm = 0
        for y in range(690, 860, 3):
            for x in range(1225, 1385, 3):
                xx, yy = self._xy(x, y)
                b, g, r = self._px(data, stride, xx, yy)
                tm += 1
                if b > 110 and r < 100 and g < 150:
                    cm += 1
        fv = cv / max(tv, 1)
        fm = cm / max(tm, 1)
        hp = max(0.0, min(1.0, (fv - 0.016) / 0.164))
        mana = max(0.0, min(1.0, (fm - 0.016) / 0.27))
        return hp, mana, fv, fm

    def orbes_validos(self, fv, fm):
        """Orbes presentes? Fora do jogo as fracoes fogem deste intervalo."""
        return 0.008 <= fv <= 0.32 and 0.008 <= fm <= 0.36

    def detectar_inimigo(self, data, stride):
        """Deteccao fina de inimigo, com POSICAO (correcao 06/12/2026).
        Amostra a cada 3 px (antes: 6 em 6 px, perdia barrinha fina) na
        area central; agrupa os pixels vermelhos em celulas 40x40 e
        devolve o centroide da celula mais vermelha.
        Retorna (achou, cx, cy, dist_px, n_vermelhos) em coords 1440x900,
        cx/cy = posicao do inimigo, dist_px = distancia ao centro (720,450).
        Exige celula com >= 8 vermelhos e alongamento horizontal
        (barra de vida: mais larga que alta) para nao confundir com
        faísca/fogo isolado."""
        pts = []
        for y in range(150, 700, 3):
            for x in range(300, 1140, 3):
                xx, yy = self._xy(x, y)
                b, g, r = self._px(data, stride, xx, yy)
                if r > 140 and g < 90 and b < 90:
                    pts.append((x, y))
        if len(pts) < 8:
            return (False, 0, 0, 9999, len(pts))
        celulas = {}
        for (x, y) in pts:
            k = (x // 40, y // 40)
            celulas.setdefault(k, []).append((x, y))
        melhor = max(celulas.values(), key=len)
        if len(melhor) < 8:
            return (False, 0, 0, 9999, len(pts))
        xs = [p[0] for p in melhor]
        ys = [p[1] for p in melhor]
        # barra de vida eh horizontal: largura >> altura
        if (max(xs) - min(xs)) < 12 or (max(xs) - min(xs)) < (max(ys) - min(ys)) * 1.2:
            return (False, 0, 0, 9999, len(pts))
        cx = sum(xs) // len(xs)
        cy = sum(ys) // len(ys)
        dist = int(math.hypot(cx - 720, cy - 450))
        return (True, cx, cy, dist, len(pts))

    def inimigo_visivel(self, data, stride):
        achou, _, _, _, _ = self.detectar_inimigo(data, stride)
        return achou

    def borda_mini(self, data, stride):
        """Amostra de brilho SO das bordas (longe dos ataques no centro),
        para detectar se o personagem esta andando ou travado."""
        pts = []
        for x in range(0, 1101, 20):
            pts.append((x, 30))
        for y in range(100, 701, 20):
            pts.append((20, y))
        for y in range(300, 701, 20):
            pts.append((1420, y))
        out = []
        for (x, y) in pts:
            xx, yy = self._xy(x, y)
            b, g, r = self._px(data, stride, xx, yy)
            out.append((b + g + r) // 3)
        return out


# --------------------------------------------------------------------------
# Teclado (frascos) e foco do jogo
# --------------------------------------------------------------------------
def apertar_tecla(vk):
    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.c_void_p)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD),
                    ("ki", KEYBDINPUT)]

    KEYEVENTF_KEYUP = 0x0002
    for flags in (0, KEYEVENTF_KEYUP):
        inp = INPUT()
        inp.type = 1
        inp.ki.wVk = vk
        inp.ki.dwFlags = flags
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))
        time.sleep(0.05)


def focar_jogo():
    """Traz a janela do PathOfExileSteam para frente (senao o controle
    virtual e ignorado pelo jogo)."""
    try:
        pid = None
        snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
        if snap in (None, -1, INVALID_HANDLE):
            return False
        class PE(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD),
                        ("cntUsage", wintypes.DWORD),
                        ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_void_p),
                        ("th32ModuleID", wintypes.DWORD),
                        ("cntThreads", wintypes.DWORD),
                        ("th32ParentProcessID", wintypes.DWORD),
                        ("pcPriClassBase", wintypes.LONG),
                        ("dwFlags", wintypes.DWORD),
                        ("szExeFile", wintypes.WCHAR * 260)]
        pe = PE()
        pe.dwSize = ctypes.sizeof(pe)
        if kernel32.Process32FirstW(snap, ctypes.byref(pe)):
            while True:
                if pe.szExeFile.lower() == "pathofexilesteam.exe":
                    pid = pe.th32ProcessID
                    break
                if not kernel32.Process32NextW(snap, ctypes.byref(pe)):
                    break
        kernel32.CloseHandle(snap)
        if not pid:
            return False
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(hwnd, _):
            p = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
            if p.value == pid and user32.IsWindowVisible(hwnd):
                found.append(hwnd)
                return False
            return True
        user32.EnumWindows(cb, 0)
        if found:
            user32.ShowWindow(found[0], 9)
            user32.SetForegroundWindow(found[0])
            return True
    except Exception:
        pass
    return False


def carregar_perfil_aprendido():
    """Le o perfil gerado pelo aprendizado-ia.py (treino com as
    sessoes gravadas do Joao). Sem sessoes gravadas, retorna {} e o
    piloto usa os padroes padrao. Nunca grava nada sozinho: a
    gravacao so acontece quando o Joao joga e aperta S/T no
    aprendizado-ia.py."""
    candidatos = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "..", "dados_aprendizado", "perfil_aprendido.json"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     "dados_aprendizado", "perfil_aprendido.json"),
        r"C:\Users\SEU_USUARIO\Muse\dados_aprendizado\perfil_aprendido.json",
    ]
    for caminho in candidatos:
        try:
            with open(os.path.normpath(caminho), encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            continue
    return {}


def _limiar_perfil(perfil, chave, padrao, minimo, maximo):
    """Limiar de frasco vindo do perfil aprendido, dentro de limites
    seguros. Sem perfil, sem valor ou fora dos limites: usa o fixo."""
    try:
        v = float((perfil or {}).get(chave))
    except (TypeError, ValueError):
        return padrao
    if v is None or not (minimo <= v <= maximo):
        return padrao
    return v


def _rotacao_com_perfil(perfil):
    """Rotacao de combate: a ordem fixa da barra do Darkmaister, com os
    botoes que o perfil aprendido diz que o Joao mais usa na frente.
    O perfil nunca tira um botao da rotacao nem muda o que cada botao faz."""
    ordem = (perfil or {}).get("ordem_habilidades_controle") or []
    nomes = [n for n in ordem if n in BOTAO_POR_NOME and n != "RT"]
    if not nomes:
        return list(ROTACAO_COMBATE)
    nomes_rotacao = {}
    for (cod, lt, nome) in ROTACAO_COMBATE:
        nomes_rotacao[nome.split(" ")[0]] = (cod, lt, nome)
    frente = [nomes_rotacao[n] for n in nomes if n in nomes_rotacao]
    resto = [r for r in ROTACAO_COMBATE if r[2].split(" ")[0] not in nomes]
    return frente + resto


def jogo_pid():
    """PID do PathOfExileSteam.exe, ou None se o jogo nao esta rodando."""
    try:
        snap = kernel32.CreateToolhelp32Snapshot(0x2, 0)
        if snap in (None, -1, INVALID_HANDLE):
            return None
        class PE(ctypes.Structure):
            _fields_ = [("dwSize", wintypes.DWORD),
                        ("cntUsage", wintypes.DWORD),
                        ("th32ProcessID", wintypes.DWORD),
                        ("th32DefaultHeapID", ctypes.c_void_p),
                        ("th32ModuleID", wintypes.DWORD),
                        ("cntThreads", wintypes.DWORD),
                        ("th32ParentProcessID", wintypes.DWORD),
                        ("pcPriClassBase", wintypes.LONG),
                        ("dwFlags", wintypes.DWORD),
                        ("szExeFile", wintypes.WCHAR * 260)]
        pe = PE()
        pe.dwSize = ctypes.sizeof(pe)
        pid = None
        if kernel32.Process32FirstW(snap, ctypes.byref(pe)):
            while True:
                if pe.szExeFile.lower() == "pathofexilesteam.exe":
                    pid = pe.th32ProcessID
                    break
                if not kernel32.Process32NextW(snap, ctypes.byref(pe)):
                    break
        kernel32.CloseHandle(snap)
        return pid
    except Exception:
        return None


def jogo_em_primeiro_plano():
    """True se a janela em primeiro plano pertence ao PoE 2.
    Sem isso o piloto lia lixo na tela de login/Explorador e agia
    como se estivesse em jogo (frascos gastos, desligamento em ~7 s)."""
    pid = jogo_pid()
    if not pid:
        return False
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return False
        p = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        if p.value != pid:
            return False
        buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buf, 256)
        return "exile" in buf.value.lower() or "path" in buf.value.lower()
    except Exception:
        return False


# --------------------------------------------------------------------------
# Mouse virtual humano (scripts do Joao, integrados 06/12/2026)
# Fonte: ~/workspace/pc-access/mouse-virtual.py (pynput/pyautogui/numpy).
# Reimplementado aqui em Win32 puro (ctypes, sem dependencias) para
# caber no .exe: mover absoluto, curva (arco), aceleracao (devagar-
# rapido-devagar), circular, aleatorio, clique/duplo e arrastar.
# Centro da tela 1440x900 = (720, 450) — nao (960, 540).
# IMPORTANTE: no modo Controle o jogo IGNORA cliques do mouse dentro
# do jogo; o mouse virtual serve para MENUS (Conectar, Jogar, Opcoes)
# e para mirar/apontar na tela, nao para atacar em combate.
# --------------------------------------------------------------------------
class MouseVirtual:
    def __init__(self):
        self.w = user32.GetSystemMetrics(0)
        self.h = user32.GetSystemMetrics(1)

    def posicao_atual(self):
        pt = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        return (pt.x, pt.y)

    def _mover_para(self, x, y):
        # SendInput absoluto (igual ao pynput do script do Joao):
        # SetCursorPos falha com erro 5 quando o processo roda como
        # SYSTEM via PsExec; SendInput eh o caminho do mouse virtual.
        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                        ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_void_p)]
        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("mi", MOUSEINPUT)]
        inp = INPUT()
        inp.type = 0
        inp.mi.dx = int(max(0, min(self.w - 1, x)) * 65535 / max(1, self.w - 1))
        inp.mi.dy = int(max(0, min(self.h - 1, y)) * 65535 / max(1, self.h - 1))
        inp.mi.dwFlags = 0x8001  # MOVE | ABSOLUTE
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))

    def _enviar_clique(self, down_flag, up_flag):
        class MOUSEINPUT(ctypes.Structure):
            _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                        ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                        ("time", wintypes.DWORD),
                        ("dwExtraInfo", ctypes.c_void_p)]
        class INPUT(ctypes.Structure):
            _fields_ = [("type", wintypes.DWORD), ("mi", MOUSEINPUT)]
        for flag in (down_flag, up_flag):
            inp = INPUT()
            inp.type = 0
            inp.mi.dwFlags = flag
            user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))
            time.sleep(0.05)

    def mover_absoluto(self, x, y, suavidade=0.0):
        """Move para posicao EXATA; suavidade>0 = passos com easing."""
        if suavidade <= 0:
            self._mover_para(x, y)
            return
        ix, iy = self.posicao_atual()
        passos = max(1, int(suavidade * 60))
        for i in range(passos + 1):
            t = i / passos
            t = t * t  # suavidade quadratica (script do Joao)
            self._mover_para(ix + (x - ix) * t, iy + (y - iy) * t)
            time.sleep(1 / 60)
        self._mover_para(x, y)

    def mover_curva(self, x_alvo, y_alvo, altura_arco=100, duracao=0.5):
        """Arco (parabola) ate o alvo — o movimento do teste do Joao."""
        ix, iy = self.posicao_atual()
        passos = max(1, int(duracao * 60))
        for i in range(passos + 1):
            t = i / passos
            arco = altura_arco * 4 * (1 - t) * t
            self._mover_para(ix + (x_alvo - ix) * t,
                             iy + (y_alvo - iy) * t - arco)
            time.sleep(1 / 60)
        self._mover_para(x_alvo, y_alvo)

    def mover_com_aceleracao(self, x, y, tempo_total=1.0):
        """Devagar no inicio, rapido no meio, devagar no fim (seno)."""
        ix, iy = self.posicao_atual()
        passos = max(1, int(tempo_total * 60))
        for i in range(passos + 1):
            t = i / passos
            p = (math.sin((t - 0.5) * math.pi) + 1) / 2
            self._mover_para(ix + (x - ix) * p, iy + (y - iy) * p)
            time.sleep(1 / 60)
        self._mover_para(x, y)

    def mover_circular(self, cx, cy, raio, passos=60, duracao=1.0):
        for i in range(passos + 1):
            a = (i / passos) * 2 * math.pi
            self._mover_para(cx + raio * math.cos(a),
                             cy + raio * math.sin(a))
            time.sleep(duracao / passos)

    def mover_aleatorio(self, quantidade=10, alcance=300):
        for _ in range(quantidade):
            x, y = self.posicao_atual()
            self.mover_absoluto(x + random.randint(-alcance, alcance),
                                y + random.randint(-alcance, alcance), 0.15)
            time.sleep(random.uniform(0.05, 0.2))

    def clique(self, botao="esquerdo", duplo=False):
        if botao == "direito":
            down, up = 0x0008, 0x0010
        else:
            down, up = 0x0002, 0x0004
        self._enviar_clique(down, up)
        if duplo:
            time.sleep(0.08)
            self._enviar_clique(down, up)

    def arrastar(self, x, y, segurar=0.3):
        self._enviar_clique(0x0002, 0)  # press (down sem up)
        time.sleep(0.1)
        self.mover_absoluto(x, y, segurar)
        self._enviar_clique(0, 0x0004)  # release

    def teste_joao(self):
        """Teste do Joao: ir suave ao centro (720,450), arco ate um
        botao e clicar. Retorna a posicao final do mouse."""
        cx, cy = int(self.w / 2), int(self.h / 2)
        self.mover_com_aceleracao(cx, cy, 1.0)
        alvo_x, alvo_y = int(self.w * 0.7), cy
        self.mover_curva(alvo_x, alvo_y, altura_arco=100, duracao=0.5)
        self.clique("esquerdo")
        return self.posicao_atual()


# --------------------------------------------------------------------------
# Framework do Joao (framework-poe2.py) — diagrama dele:
# Captura (mss) -> Visao (OpenCV) -> Decisao -> Controle (pyautogui/pynput)
# Funcoes dele, adaptadas: mover_para, usar_habilidade, desviar_para,
# beber_pocao, girar_visao, capturar_tela, procurar_cor, ciclo_combate,
# patrulha. F12 = parada de emergencia.
# Teclas PoE 2 no modo mouse/teclado: 1=esq, 2=meio, 3=dir, 4=Q, 5=W,
# 6=E, 7=R, frascos 1-5, desvio=Espaco, pegar item=F.
# --------------------------------------------------------------------------
class Framework:
    def __init__(self, log_cb=None):
        if not FRAMEWORK_OK:
            raise RuntimeError("dependencias do framework nao instaladas "
                               "(pyautogui, pynput, opencv-python, numpy, mss)")
        self.log = log_cb or (lambda m: None)
        self.executando = True
        self.teclado = _Kb()
        self.mouse = _MouseCtl()
        self.w, self.h = _pyautogui.size()
        self.centro = (self.w // 2, self.h // 2)
        self._listener = None

    def _log(self, msg):
        try:
            self.log(msg)
        except Exception:
            pass

    # --- emergencia F12 ---
    def ligar_emergencia_f12(self):
        from pynput.keyboard import Listener as _Listener
        def _on_press(key):
            if key == _Key.f12:
                self.executando = False
                self._log("PARADA DE EMERGENCIA (F12)!")
        self._listener = _Listener(on_press=_on_press)
        self._listener.start()

    def parar_listener(self):
        if self._listener:
            try:
                self._listener.stop()
            except Exception:
                pass

    # --- captura + visao (OpenCV) ---
    def capturar_tela(self, regiao=None):
        with _mss() as sct:
            if regiao:
                return np.array(sct.grab(regiao))
            return np.array(sct.grab(sct.monitors[1]))

    def procurar_cor(self, frame=None):
        """Procura barra de vida vermelha (inimigo) com OpenCV.
        Vermelho em HSV tem 2 faixas (matiz 0-10 e 160-180).
        Retorna (cx, cy, area) em pixels da tela, ou None."""
        if frame is None:
            frame = self.capturar_tela()
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
        hsv = cv2.cvtColor(hsv, cv2.COLOR_BGR2HSV)
        baixo1 = np.array([0, 70, 80])
        alto1 = np.array([10, 255, 255])
        baixo2 = np.array([160, 70, 80])
        alto2 = np.array([180, 255, 255])
        mascara = cv2.inRange(hsv, baixo1, alto1) | cv2.inRange(hsv, baixo2, alto2)
        # so a area central (fora orbes/barra de skills)
        h, w = mascara.shape
        mascara[:int(h * 0.16), :] = 0
        mascara[int(h * 0.78):, :] = 0
        mascara[:, :int(w * 0.20)] = 0
        mascara[:, int(w * 0.80):] = 0
        contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL,
                                        cv2.CHAIN_APPROX_SIMPLE)
        # CORRECAO (teste 06/12 ~23h44): sem filtro de forma, o maior
        # contorno era texto vermelho da interface nas bordas da
        # mascara (y~149 / y~687) e o piloto andava ate a borda da
        # tela perseguindo a UI. Barra de vida de inimigo eh uma
        # faixa horizontal fina: largura >> altura, area limitada.
        candidatos = []
        for cont in contornos:
            area = cv2.contourArea(cont)
            if area < 15 or area > 1500:
                continue
            x, y, w, h = cv2.boundingRect(cont)
            if w < 25 or h < 2 or w < h * 2.5:
                continue
            m = cv2.moments(cont)
            if m["m00"] <= 0:
                continue
            candidatos.append((area, int(m["m10"] / m["m00"]),
                               int(m["m01"] / m["m00"])))
        if not candidatos:
            return None
        area, cx, cy = max(candidatos, key=lambda c: c[0])
        return (cx, cy, area)

    # --- controle (pyautogui/pynput) ---
    def mover_para(self, x, y, tempo=0.3):
        """Move o cursor suave e clica p/ andar (botao esq = mover/atacar)."""
        if not self.executando:
            return
        _pyautogui.moveTo(x, y, duration=tempo, tween=_pyautogui.easeOutQuad)
        time.sleep(random.uniform(0.02, 0.06))
        self.mouse.click(_Btn.left)
        self._log("movendo para (%d, %d)" % (x, y))

    def usar_habilidade(self, tecla, alvo_x=None, alvo_y=None, segurar=0.15):
        if not self.executando:
            return
        if alvo_x is not None and alvo_y is not None:
            _pyautogui.moveTo(alvo_x, alvo_y, duration=0.15)
            time.sleep(0.05)
        if isinstance(tecla, str):
            self.teclado.press(tecla)
            time.sleep(segurar)
            self.teclado.release(tecla)
        else:  # botao do mouse
            self.mouse.click(tecla)
        self._log("habilidade [%s]" % tecla)

    def desviar_para(self, direcao_x, direcao_y):
        if not self.executando:
            return
        _pyautogui.moveTo(direcao_x, direcao_y, duration=0.1)
        self.teclado.press(_Key.space)
        time.sleep(0.07)
        self.teclado.release(_Key.space)
        self.mouse.click(_Btn.left)
        self._log("desviou!")

    def beber_pocao(self, tipo="vida"):
        if not self.executando:
            return
        tecla = "1" if tipo == "vida" else "2"
        self.teclado.press(tecla)
        time.sleep(random.uniform(0.05, 0.1))
        self.teclado.release(tecla)
        self._log("bebeu pocao de %s" % tipo)

    def girar_visao(self, angulo_graus, passos=10):
        if not self.executando:
            return
        cx, cy = self.centro
        raio = 150
        for i in range(passos + 1):
            t = i / passos
            a = math.radians(angulo_graus * t)
            _pyautogui.moveTo(cx + raio * math.cos(a),
                              cy + raio * math.sin(a), duration=0.02)
        self._log("girou visao %d graus" % angulo_graus)

    def ciclo_combate(self, alvo_x, alvo_y):
        """Aproxima -> habilidade principal -> secundaria -> recua."""
        if not self.executando:
            return
        self._log("ciclo de combate em (%d, %d)" % (alvo_x, alvo_y))
        self.mover_para(alvo_x, alvo_y, tempo=0.4)
        time.sleep(0.3)
        self.usar_habilidade("q", alvo_x, alvo_y)
        time.sleep(0.5)
        self.usar_habilidade("w", alvo_x, alvo_y)
        time.sleep(0.4)
        self.mover_para(self.centro[0] - 100, self.centro[1] + 50, tempo=0.25)

    def patrulha(self, quantos_pontos=4):
        margem = 150
        for _ in range(quantos_pontos):
            if not self.executando:
                break
            self.mover_para(random.randint(margem, self.w - margem),
                            random.randint(margem, self.h - margem),
                            tempo=random.uniform(0.4, 0.8))
            time.sleep(random.uniform(0.5, 1.2))


# --------------------------------------------------------------------------
# Piloto
# --------------------------------------------------------------------------
class Piloto:
    def __init__(self, log_cb, status_cb, observar=False, modo="controle"):
        self.log = log_cb
        self.status = status_cb
        self.observar = observar
        self.modo = modo  # "controle" (ViGEm) ou "mouse" (framework do Joao)
        self.parar = threading.Event()
        self.pad = VigemPad()
        self.tela = ScreenReader()
        self.mouse = MouseVirtual()
        self.fw = None
        # ---- Conhecimento fixo + perfil aprendido (07/12/2026) ----
        # O CONHECIMENTO_FIXO (personagem, barra, rota, limiares, regras)
        # e a base e NUNCA e sobrescrito. O perfil aprendido (quando
        # existe) so REFINA: limiares de frasco, ritmo e ordem da rotacao.
        self.perfil = carregar_perfil_aprendido()
        self.ordem_habilidades = self.perfil.get("ordem_habilidades") or ["q", "w"]
        _rt = self.perfil.get("tempo_reacao_mediano_s")
        self.ritmo = min(0.5, max(0.12, _rt)) if _rt else 0.2
        # Frascos: fixo 70% vida / 30% mana; o perfil refina dentro de
        # limites seguros (vida 70-85%, mana 15-50%). Sem perfil ou fora
        # deles: usa o fixo. LICAO MORTE KETH 07/12: o perfil NUNCA pode
        # baixar o limiar de vida abaixo de 70% (antes o minimo era 50%
        # e o frasco chegava tarde demais apos dano em rajada).
        # dos limites, fica o fixo.
        self.limiar_vida = _limiar_perfil(
            self.perfil, "limiar_pocao_vida", LIMIAR_VIDA_FIXO, 0.85, 0.85)
        self.limiar_mana = _limiar_perfil(
            self.perfil, "limiar_pocao_mana", LIMIAR_MANA_FIXO, 0.15, 0.50)
        # Rotacao de combate: ordem fixa da barra, refinada pela ordem
        # aprendida (quando houver).
        self.rotacao = _rotacao_com_perfil(self.perfil)
        # Direcoes de movimento que ele repete (perfil: angulos em graus),
        # se houver.
        self.dirs_perfil = self.perfil.get("direcoes_movimento") or []
        self.rnd = random.Random()
        # Caminhada aleatoria humana (script do Joao, adaptado p/ controle):
        # 8 direcoes (0,45,...,315 graus), passo 0,4-1,2 s, variacao de
        # forca e pausas — em vez de rumo fixo para sempre.
        self.angulos = [0, 45, 90, 135, 180, 225, 270, 315]
        self.rumo_atual = (0, 0)
        self.rumo_ate = 0.0
        # Rumo SO (-20000, 10000): saida do bolso de ruinas perto do
        # Ponto de Rota de Keth (ajuste 06/12/2026 ~22h36).
        self.goal = (-20000, 10000)
        self.max_min = 30

    def _rumo_aleatorio_humano(self):
        """Novo rumo humano (caminhada do Joao): 8 direcoes, forca e
        duracao variadas, com pausa ocasional. Retorna (lx, ly).
        Com a rota de Keth (conhecimento fixo), 40% das vezes o rumo
        aponta p/ o canto oposto (entrada da Cidade Perdida); 30% das
        vezes usa as direcoes que o Joao repete (perfil, se houver);
        30% das vezes sorteia entre as 8 direcoes — anda em varios
        angulos, nao so sudoeste (melhoria 07/12/2026 ~01h)."""
        agora = time.time()
        if agora < self.rumo_ate and self.rumo_atual != (0, 0):
            return self.rumo_atual
        sorteio = self.rnd.random()
        if sorteio < 0.40:
            # rumo da rota: canto diagonalmente oposto ao Ponto de Rota
            base = math.degrees(math.atan2(ROTA_RUMO[1], ROTA_RUMO[0]))
            ang = math.radians(base + self.rnd.uniform(-40, 40))
        elif sorteio < 0.70 and self.dirs_perfil:
            ang = math.radians(self.rnd.choice(self.dirs_perfil))
        else:
            ang = math.radians(self.rnd.choice(self.angulos))
        mag = self.rnd.randint(14000, 20000)
        lx = int(mag * math.cos(ang))
        ly = int(mag * math.sin(ang))
        self.rumo_atual = (lx, ly)
        self.rumo_ate = agora + self.rnd.uniform(0.4, 1.2)
        return self.rumo_atual

    def _log(self, msg):
        try:
            self.log(msg)
        except Exception:
            pass

    def _rodar_mouse(self):
        """Modo framework do Joao: captura (mss) -> OpenCV -> decisao
        -> pyautogui/pynput. Requer o jogo em modo Mouse/Teclado
        (Opcoes > Entrada). Mira com o cursor no inimigo detectado.
        F12 para tudo (emergencia)."""
        inicio = time.time()
        try:
            self.fw = Framework(self._log)
            self.fw.ligar_emergencia_f12()
            self._log("framework ligado (mss+OpenCV+pyautogui/pynput)")
        except Exception as e:
            self._log("ERRO framework: %s" % e)
            self.status("ERRO framework", 0, 0, False)
            return
        hp_suave = 1.0
        cont_vida = cont_mana = 0
        ult_frasco_vida = ult_frasco_mana = 0.0
        ult_foco = 0.0
        fora_aviso = False
        try:
            while not self.parar.is_set() and self.fw.executando:
                if time.time() - inicio > self.max_min * 60:
                    self._log("tempo maximo (30 min), parando")
                    break
                agora = time.time()
                try:
                    data, stride = self.tela.grab()
                    hp, mana, fv, fm = self.tela.ler_vida_mana(data, stride)
                    alvo = self.fw.procurar_cor()
                except Exception as e:
                    self._log("erro ao ler tela: %s" % e)
                    time.sleep(0.3)
                    continue
                em_jogo = (jogo_em_primeiro_plano()
                           and self.tela.orbes_validos(fv, fm))
                if not em_jogo:
                    if not fora_aviso:
                        fora_aviso = True
                        self._log("FORA DO JOGO — aguardando, sem mover/atacar")
                    self.status("fora do jogo — aguardando", hp, mana, False)
                    if agora - ult_foco > 10:
                        ult_foco = agora
                        focar_jogo()
                    time.sleep(1.0)
                    continue
                fora_aviso = False
                hp_suave = 0.7 * hp_suave + 0.3 * hp
                if hp_suave < 0.15:
                    self._log("HP critico, parando")
                    break
                if agora - ult_foco > 10:
                    ult_foco = agora
                    focar_jogo()
                if hp_suave < self.limiar_vida:
                    cont_vida += 1
                else:
                    cont_vida = 0
                if mana < self.limiar_mana:
                    cont_mana += 1
                else:
                    cont_mana = 0
                if cont_vida >= 2 and agora - ult_frasco_vida > 2.5:
                    if not self.observar:
                        self.fw.beber_pocao("vida")
                    ult_frasco_vida = agora
                    cont_vida = 0
                if cont_mana >= 2 and agora - ult_frasco_mana > 2.5:
                    if not self.observar:
                        self.fw.beber_pocao("mana")
                    ult_frasco_mana = agora
                    cont_mana = 0
                if self.observar:
                    self.status("observando (framework, sem mover/atacar)",
                                hp, mana, bool(alvo))
                    time.sleep(0.3)
                    continue
                cx, cy = self.fw.centro
                if alvo:
                    ax, ay, area = alvo
                    dist = int(math.hypot(ax - cx, ay - cy))
                    if dist > 220:
                        self.status("aproximando do inimigo (%d px)" % dist,
                                    hp, mana, True)
                        self.fw.mover_para(ax, ay, tempo=0.4)
                    else:
                        self.status("lutando (inimigo a %d px)" % dist,
                                    hp, mana, True)
                        # Sequencia aprendida com o Joao (perfil), em
                        # vez da ordem fixa Q->W do framework original.
                        self.fw.mover_para(ax, ay, tempo=0.3)
                        for tecla in self.ordem_habilidades[:2]:
                            self.fw.usar_habilidade(tecla, ax, ay,
                                                    segurar=self.ritmo)
                            time.sleep(self.ritmo)
                    continue
                if hp_suave < 0.30:
                    self.status("CRITICO: desviando", hp, mana, False)
                    self.fw.desviar_para(cx - 100, cy + 100)
                    time.sleep(0.3)
                    continue
                # patrulha: 1 ponto aleatorio por vez (humano)
                self.status("patrulhando (framework)", hp, mana, False)
                self.fw.mover_para(
                    random.randint(150, self.fw.w - 150),
                    random.randint(150, self.fw.h - 150),
                    tempo=random.uniform(0.4, 0.8))
                time.sleep(random.uniform(0.3, 0.8))
        finally:
            try:
                self.fw.parar_listener()
            except Exception:
                pass
            self._log("piloto (framework) encerrado")
            self.status("parado", 0, 0, False)

    def rodar(self):
        # MODO SEM GRAVACAO (padrao, 07/12/2026 — o Joao NAO usa mais o
        # metodo S/T): o piloto joga com o conhecimento ja adquirido
        # (fixo + guias/videos) e NAO espera gravacao, NAO pede p/ ele
        # apertar S/T e NAO depende de sessao gravada. O perfil
        # aprendido, quando existe, e so um refinamento OPCIONAL
        # (limiares/ritmo/ordem) — sem ele, o piloto usa o fixo e avisa.
        # A gravacao (S/T) so existe no programa separado muse-jogador.py
        # / aprendizado-ia.py e nunca e chamada daqui.
        self._log("MODO SEM GRAVACAO (padrao): piloto ViGEm com o "
                  "conhecimento ja adquirido — sem S/T, sem sessao gravada")
        if self.perfil:
            self._log("perfil aprendido: %d sessoes, habilidades %s, "
                      "reacao %.2fs | frasco vida %.0f%% mana %.0f%% "
                      "(fixo 70%%/30%%) | rotacao %s"
                      % (self.perfil.get("sessoes", 0),
                         self.ordem_habilidades, self.ritmo,
                         self.limiar_vida * 100, self.limiar_mana * 100,
                         [r[2] for r in self.rotacao]))
        else:
            self._log("sem perfil aprendido — usando conhecimento fixo: "
                      "frasco vida 70%% mana 30%%, ritmo 0,20s, rota Keth "
                      "-> Cidade Perdida (canto oposto)")
        self._log("Darkmaister Nv.26, Keth, missao 'A Cidade das Sete Aguas' | "
                  "raio 1%% (cuidado com serpentes) | anel Pecado Original equipado")
        if self.modo == "mouse":
            return self._rodar_mouse()
        inicio = time.time()
        # Plug com retentativa (07/12/2026 ~02h10): o --rodar 1800 falhou
        # 1 min depois de um --observar 60 que plugou OK — erro 87
        # (IOCTL_PLUGIN) transitorio, provavel resto do plug anterior
        # ainda no driver. Tentar 3x com 3 s de intervalo antes de
        # desistir; sem controle nao ha jogo.
        # LICAO 07/12/2026 ~02h15 (causa raiz encontrada): o erro 87 NAO
        # era transitorio — o feeder persistente (MuseControlePersistente,
        # PID 9620 desde 01:52) segurava o pad serial 1 e o driver recusa
        # outro PLUGIN com o mesmo serial (o probe PowerShell falhou igual).
        # REGRA: ANTES de ligar o piloto, PARAR o MuseControlePersistente;
        # depois da rodada, REINICIAR o feeder (o jogo pausa sem controle
        # e despausa sozinho ao conectar). A retentativa abaixo continua
        # valendo p/ racas curtas (ex.: fim de um --observar).
        plug_ok = False
        for tentativa in (1, 2, 3):
            try:
                self.pad.plug()
                self._log("controle virtual plugado (Xbox 360)")
                plug_ok = True
                break
            except Exception as e:
                self._log("ERRO ao plugar controle (tentativa %d/3): %s"
                          % (tentativa, e))
                if tentativa < 3:
                    time.sleep(3)
        if not plug_ok:
            self.status("ERRO controle", 0, 0, False)
            return
        hp_suave = 1.0
        mana_suave = 1.0
        hp_ant = 1.0
        hp_suave_ant = 1.0
        ult_dano = time.time()
        ult_recuo_invisivel = 0.0
        ult_frasco_vida = 0.0
        ult_frasco_mana = 0.0
        ult_foco = 0.0
        mini_ant = None
        ult_mini = time.time()
        travado_desde = None
        desviar_ate = 0.0
        dir_desvio = (0, 0)
        lado = 1
        travadas = 0
        travadas_consec = 0
        cont_vida = 0
        cont_mana = 0
        mortes = 0
        ult_diff = 99
        talvez_travado = False
        rot = 0
        fora_jogo_desde = None
        fora_aviso = False
        # Rotacao aprendida na web em 07/12/2026 (guias GameRant /
        # Exiled Ascendants / Mobalytics — ver poe2/guia-aprendizado.md):
        #  grupo: Pancada Giratoria (Y) 1 golpe p/ preparar atordoamento
        #         -> Esmaga-Ossos (RB) imediato p/ detonar o atordoamento
        #         -> Golpe com Maca (X) no que sobrar.
        #  chefe: Salto Impactante (LB) p/ encher atordoamento -> RB -> X.
        #  Investida com Escudo (B) p/ fechar distancia / sair de cerco.
        #  Arauto Vulcanico ligado limpa o resto (explosao de fogo).
        #  Azarian (fogo): NAO acertar os braseiros dos cantos da arena.
        #  Kabala (caos/veneno): sair do Poco quando as paredes de osso
        #  subirem; bater nela enquanto invoca cobras (ela fica parada).
        #  Raio em 1% e o ponto fraco: remedio permanente +10% nas
        #  Irmas de Garukhan (Espiras de Deshar) + anel de topazio.
        #  EQUIPAMENTO (pesquisa 07/12/2026 — ver guia-aprendizado.md):
        #  prioridade: vida maxima > resistencias > forca > armadura;
        #  botas COM velocidade de movimento (obrigatorio); maca 2 maos:
        #  dano fisico adicionado > % dano fisico > vel. ataque >
        #  +nivel de habilidades corpo a corpo; 1 mao + escudo (armadura
        #  maxima) quando estiver morrendo muito. Pecado Original NAO
        #  troca; Anel de Esmeralda Sanguineo do Lince (+122 precisao,
        #  +37 vida, +10 DES) vai no SEGUNDO slot de anel. Comprar com
        #  ouro: anel de topazio (raio+vida), botas c/ velocidade, maca
        #  de 2 maos, amuleto ambar, frasco Gigante (Nv. 23). Farm: Keth
        #  (amuleto magico no bau subterraneo), Cidade Perdida (joia e
        #  gema de espirito), Buried Shrines (vaso de raio = anel de raio).
        # Rotacao de combate (self.rotacao): ordem fixa da barra do
        # Darkmaister, refinada pelo perfil aprendido quando houver.
        # (Y,RB,X,X,RB,B,LB,A,LT — RT e bloqueio, fora da rotacao.)
        ult_log = time.time()
        try:
            while not self.parar.is_set():
                if time.time() - inicio > self.max_min * 60:
                    self._log("tempo maximo (30 min), parando")
                    break
                agora = time.time()
                try:
                    data, stride = self.tela.grab()
                    hp, mana, fv, fm = self.tela.ler_vida_mana(data, stride)
                    achou, inx, iny, indist, nverm = self.tela.detectar_inimigo(data, stride)
                    inimigo = achou
                    mini = self.tela.borda_mini(data, stride)
                except Exception as e:
                    self._log("erro ao ler tela: %s" % e)
                    time.sleep(0.2)
                    continue
                # --- TRAVA 1: so jogar DENTRO do jogo (correcao 06/12) ---
                # Antes o piloto ligava no login/Explorador, lia vida lixo
                # (34%->24%->17%), gastava frascos e desligava em ~7 s.
                # Agora: sem processo, sem janela em primeiro plano ou sem
                # orbes validos = NAO move, NAO ataca, NAO usa frasco.
                em_jogo = (jogo_em_primeiro_plano()
                           and self.tela.orbes_validos(fv, fm))
                if not em_jogo:
                    if fora_jogo_desde is None:
                        fora_jogo_desde = agora
                    self.pad.zero()
                    if not fora_aviso:
                        fora_aviso = True
                        self._log("FORA DO JOGO (jogo nao esta em primeiro "
                                  "plano ou orbes nao visiveis) — aguardando, "
                                  "sem mover/atacar/usar frasco")
                    self.status("fora do jogo — aguardando", hp, mana, False)
                    # tenta trazer o jogo p/ frente de vez em quando
                    if agora - ult_foco > 10:
                        ult_foco = agora
                        focar_jogo()
                    time.sleep(1.0)
                    continue
                if fora_aviso:
                    self._log("dentro do jogo novamente (fora por %.0fs)"
                              % (agora - fora_jogo_desde))
                fora_jogo_desde = None
                fora_aviso = False
                hp_suave = 0.7 * hp_suave + 0.3 * hp
                # Mana suavizada igual: uma leitura isolada com defeito
                # (ex.: 17% do nada) ja gastou frasco de mana a toa.
                mana_suave = 0.7 * mana_suave + 0.3 * mana

                # --- deteccao de travado (bordas paradas enquanto anda) ---
                # Melhoria 07/12/2026 ~01h (reacao rapida + precisa):
                # reage em 1,2 s (antes 2 s) e CONTORNA o obstaculo em
                # rajadas curtas de 1,2 s (antes desvio fixo de 4 s):
                # alterna o lado do desvio perpendicular; a cada 3 travadas
                # seguidas tenta o rumo da rota com +-45 graus. Enquanto
                # contorna, NAO ataca (o ramo de luta e pulado).
                if mini_ant is not None and agora - ult_mini > 0.9:
                    diff = sum(abs(a - b) for a, b in zip(mini, mini_ant)) / len(mini)
                    ult_diff = diff
                    talvez_travado = diff < 8
                    # No modo observar o piloto NAO anda de proposito — as
                    # bordas paradas sao normais, nao travamento (sem esse
                    # filtro o log enche de "travado" falso).
                    if diff < 5 and not self.observar:
                        if travado_desde is None:
                            travado_desde = agora
                        if agora - travado_desde > 1.2 and agora > desviar_ate:
                            travadas += 1
                            travadas_consec += 1
                            gx, gy = self.goal
                            if travadas_consec % 3 == 0:
                                # contorno: rumo da rota com desvio de 45
                                # graus (alterna o lado a cada 3 travadas)
                                sinal = 1 if (travadas_consec // 3) % 2 else -1
                                ang = math.atan2(gy, gx) + math.radians(45 * sinal)
                                dir_desvio = (int(20000 * math.cos(ang)),
                                              int(20000 * math.sin(ang)))
                                modo_desvio = "rumo rota %s45" % ("+" if sinal > 0 else "-")
                            else:
                                if lado > 0:
                                    dir_desvio = (gy, -gx)
                                else:
                                    dir_desvio = (-gy, gx)
                                lado = -lado
                                modo_desvio = "lado"
                            desviar_ate = agora + 1.2
                            travado_desde = None
                            self._log("travado (diff=%.0f), contornando %s %s por 1,2s"
                                      % (diff, modo_desvio, dir_desvio))
                    else:
                        travado_desde = None
                        travadas_consec = 0
                    mini_ant = mini
                    ult_mini = agora
                elif mini_ant is None:
                    mini_ant = mini
                    ult_mini = agora

                if hp_suave < 0.10:
                    mortes += 1
                    if mortes >= 3:
                        self._log("HP zerado varias vezes, parando")
                        break
                else:
                    mortes = 0

                # "Tomando dano" pelo HP SUAVIZADO (queda >4%): o HP bruto
                # oscila 81-100% parado (ruido do orbe) e o gatilho antigo
                # (queda >5% no HP bruto) disparava "lutando (tomando dano)"
                # sem inimigo nenhum — o piloto atacava o nada.
                if hp_suave < hp_suave_ant - 0.04:
                    ult_dano = agora
                # Dano em rajada (queda brusca de HP num so tick): pode ser
                # raio de serpente — resistencia de raio em 1% (ponto fraco).
                # Em vez de ficar trocando golpe, bloqueia + recua na hora.
                # Exige queda >8% E confirmacao no HP suavizado, p/ nao
                # reagir a uma leitura isolada com defeito do orbe.
                # Melhoria 07/12/2026 ~01h: limiar 10% -> 8% (reacao mais
                # rapida) e o recuo e PARA LONGE do inimigo (se visivel),
                # nao p/ um canto fixo.
                # LICAO MORTE KETH 07/12/2026: dano em rajada -53% (98% ->
                # 45%) matou o Darkmaister porque o recuo era curto
                # (bloqueio 0,4 s + andar 0,4 s). Agora o recuo e LONGO:
                # Salto Impactante (LB) para LONGE do inimigo + bloqueio
                # RT 0,8 s + caminhada para longe 1,2 s. Nunca recuar
                # curto nem mergulhar para frente com HP baixo/cercado.
                if (hp_ant - hp > 0.05 and hp_suave < hp_suave_ant
                        and hp_suave < 0.90):
                    self._log("dano em rajada (-%.0f%% HP): LB p/ longe + RT + recuo longo"
                              % ((hp_ant - hp) * 100))
                    if achou:
                        dx, dy = 720 - inx, 450 - iny
                        n = max(1.0, math.hypot(dx, dy))
                        rlx, rly = int(dx / n * 20000), int(dy / n * 20000)
                    else:
                        rlx, rly = -15000, -15000
                    # LB: Salto Impactante para longe do inimigo
                    self.pad.submit(rlx, rly, 0, 0, 256, 0, 0)
                    time.sleep(0.6)
                    self.pad.zero()
                    # RT: Erguer Escudo (bloqueio) 0,8 s
                    self.pad.submit(0, 0, 0, 0, 0, 0, 255)
                    time.sleep(0.8)
                    self.pad.zero()
                    # Caminhada para longe 1,2 s (recuo LONGO)
                    self.pad.submit(rlx, rly, 0, 0, 0, 0, 0)
                    time.sleep(1.2)
                    self.pad.zero()
                    hp_suave_ant = hp_suave
                    hp_ant = hp
                    self.status("dano em rajada: bloqueando + recuando",
                                hp, mana, inimigo)
                    continue
                hp_suave_ant = hp_suave
                hp_ant = hp
                tomando_dano = (agora - ult_dano) < 1.5

                if agora - ult_foco > 10:
                    ult_foco = agora
                    focar_jogo()

                # --- frascos (2 leituras seguidas, p/ nao gastar a toa) ---
                # Limiar fixo: vida 70%, mana 30%; o perfil aprendido
                # refina (dentro de limites seguros) quando existe.
                if hp_suave < self.limiar_vida:
                    cont_vida += 1
                else:
                    cont_vida = 0
                # Mana pelo valor SUAVIZADO (mesmo motivo do HP): uma
                # leitura isolada com defeito nao pode gastar o frasco.
                if mana_suave < self.limiar_mana:
                    cont_mana += 1
                else:
                    cont_mana = 0
                if cont_vida >= 2 and agora - ult_frasco_vida > 2.5:
                    if not self.observar:
                        focar_jogo()
                        time.sleep(0.12)
                        apertar_tecla(0x31)  # "1" = frasco de vida
                    ult_frasco_vida = agora
                    cont_vida = 0
                    self._log("frasco de vida (HP=%.0f%%)" % (hp_suave * 100))
                if cont_mana >= 2 and agora - ult_frasco_mana > 2.5:
                    if not self.observar:
                        focar_jogo()
                        time.sleep(0.12)
                        apertar_tecla(0x32)  # "2" = frasco de mana
                    ult_frasco_mana = agora
                    cont_mana = 0
                    self._log("frasco de mana")

                acao = "explorando"
                if self.observar:
                    acao = "observando (sem mover/atacar)"
                    self.status(acao, hp, mana, inimigo)
                    self.pad.zero()
                    time.sleep(0.25)
                    continue

                # --- parada critica: HP < 25% (regra fixa, modo sobrevivencia) ---
                if hp_suave < HP_PARADA_CRITICA:
                    self._log("HP critico <25%, parando (controle zerado)")
                    self.pad.zero()
                    self.status("HP critico <15% — parado", hp, mana, inimigo)
                    break

                # --- defesa critica ---
                # Melhoria 07/12/2026 ~01h: recua PARA LONGE do inimigo
                # (se visivel) com salto p/ tras (LB Salto Impactante)
                # + bloqueio (RT); antes o recuo era p/ um canto fixo.
                if hp_suave < 0.30:
                    acao = "CRITICO: LB p/ longe + RT + recuo longo"
                    self._log("CRITICO HP=%.0f%%: LB p/ longe + RT + recuo longo"
                              % (hp_suave * 100))
                    if achou:
                        dx, dy = 720 - inx, 450 - iny
                        n = max(1.0, math.hypot(dx, dy))
                        rlx, rly = int(dx / n * 20000), int(dy / n * 20000)
                    else:
                        rlx, rly = 15000, 15000
                    self.pad.submit(rlx, rly, 0, 0, 256, 0, 0)
                    time.sleep(0.6)
                    self.pad.zero()
                    self.pad.submit(0, 0, 0, 0, 0, 0, 255)
                    time.sleep(0.8)
                    self.pad.zero()
                    # Recuo LONGO apos o bloqueio (licao morte Keth)
                    self.pad.submit(rlx, rly, 0, 0, 0, 0, 0)
                    time.sleep(1.2)
                    self.pad.zero()
                    if hp_suave < 0.28:
                        self._log("HP muito baixo, voltando p/ Ponto de Rota e parando")
                        self.pad.submit(20000, 20000, 0, 0, 0, 0, 0)
                        time.sleep(2)
                        self.pad.zero()
                        break
                    time.sleep(0.1)
                    self.status(acao, hp, mana, inimigo)
                    continue

                # --- DANO SEM INIMIGO VISIVEL: recuar na hora ---
                # LICAO MORTE KETH 07/12/2026 (rodada 02:16): o dano que
                # matou veio de FORA da tela (raio/veneno de serpente,
                # raio em 1%) enquanto o piloto batia no nada parado
                # ("lutando (tomando dano)" HP=58% sem inimigo visivel).
                # Ao tomar dano sem inimigo visivel, NAO lutar: recuar
                # na hora com LB p/ tras (direcao oposta ao rumo da
                # rota, de volta p/ o terreno ja limpo) + bloqueio RT
                # 0,8 s + caminhada p/ longe 1,2 s (recuo LONGO, igual
                # ao do dano em rajada). Cooldown 3 s p/ nao spammar LB.
                if tomando_dano and not achou and agora - ult_recuo_invisivel > 3:
                    ult_recuo_invisivel = agora
                    self._log("dano sem inimigo visivel: LB p/ tras + RT + recuo longo")
                    self.pad.submit(20000, -10000, 0, 0, 256, 0, 0)
                    time.sleep(0.6)
                    self.pad.zero()
                    self.pad.submit(0, 0, 0, 0, 0, 0, 255)
                    time.sleep(0.8)
                    self.pad.zero()
                    self.pad.submit(20000, -10000, 0, 0, 0, 0, 0)
                    time.sleep(1.2)
                    self.pad.zero()
                    self.status("dano invisivel: bloqueando + recuando",
                                hp, mana, inimigo)
                    continue

                # --- recuperar escudo parado quando seguro (modo sobrevivencia: <80%) ---
                if hp_suave < 0.80 and not tomando_dano and agora - ult_dano > 4:
                    acao = "recuperando escudo (parado)"
                    self.pad.zero()
                    time.sleep(1.0)
                    self.status(acao, hp, mana, inimigo)
                    continue

                # --- LUTAR: so com inimigo visivel, PERTO e MIRADO ---
                # Correcao 06/12: antes atacava p/ sudoeste fixo, com o
                # analogico direito em zero, e a qualquer distancia —
                # por isso nada acertava. Agora: detecta a POSICAO,
                # aproxima se longe, mira com o analogico direito e
                # para de andar antes de atacar.
                ALCANCE_CORPO_A_CORPO = 220  # px (1440x900) do centro
                # Melhoria 07/12/2026 ~01h: enquanto contorna um obstaculo
                # (desviar_ate ativo) NAO aproxima nem ataca — primeiro
                # sai da parede, depois volta a lutar. Aproximacao em
                # rajada de 0,15 s (antes 0,25 s) p/ mirar de novo rapido.
                if achou and indist > ALCANCE_CORPO_A_CORPO and agora >= desviar_ate:
                    acao = "aproximando do inimigo (%d px)" % indist
                    dx, dy = inx - 720, iny - 450
                    n = max(1.0, math.hypot(dx, dy))
                    lx = int(dx / n * 19000)
                    ly = int(dy / n * 19000)
                    self.pad.submit(lx, ly, lx, ly, 0, 0, 0)
                    time.sleep(0.15)
                    self.pad.zero()
                    self.status(acao, hp, mana, True)
                    continue
                # (achou or tomando_dano): o ramo tomando_dano sem inimigo
                # visivel so e alcancado quando o recuo de dano invisivel
                # acima esta em cooldown (3 s) — fora isso, dano sem
                # inimigo visivel RECUA, nao luta parado no nada.
                if (achou or tomando_dano) and agora >= desviar_ate:
                    acao = "lutando (inimigo a %d px)" % indist if achou else "lutando (tomando dano)"
                    b, lt, nome_hab = self.rotacao[rot % len(self.rotacao)]
                    rot += 1
                    # mira: analogico direito aponta p/ o inimigo
                    if achou:
                        dx, dy = inx - 720, iny - 450
                        n = max(1.0, math.hypot(dx, dy))
                        rx = int(dx / n * 20000)
                        ry = int(dy / n * 20000)
                    else:
                        rx, ry = 0, 0
                    # parado antes de atacar (nao anda + ataca ao mesmo tempo)
                    self.pad.zero()
                    time.sleep(0.05)
                    self.pad.submit(0, 0, rx, ry, b, lt, 0)
                    # ritmo: tempo de reacao mediano do Joao (perfil) ou
                    # 0,20s (fixo), com variacao humana — limitado a 0,30s
                    # (o ritmo 0,477s do perfil e lento demais p/ correcoes
                    # rapidas; melhoria 07/12/2026 ~01h)
                    time.sleep(min(self.ritmo, 0.30) + self.rnd.random() * 0.05)
                    if hp_suave < 0.60:
                        self.pad.submit(0, 0, rx, ry, 0, 0, 255)
                        time.sleep(0.25)
                    self.pad.zero()
                    time.sleep(0.02 + self.rnd.random() * 0.04)
                    self.status(acao, hp, mana, inimigo)
                    continue

                # --- EXPLORAR: caminhada aleatoria humana (script do Joao)
                # 8 direcoes, forca/duracao variadas, sem varredura de
                # ataque no vazio: sem inimigo visivel, NAO ataca ---
                if agora < desviar_ate:
                    bx, by = dir_desvio
                    dur = 0.8
                else:
                    bx, by = self._rumo_aleatorio_humano()
                    dur = 0.4 + self.rnd.random() * 0.8
                mag = 18000 + self.rnd.randint(0, 2000)
                mx = int(bx * mag / 20000)
                my = int(by * mag / 20000)
                self.pad.submit(mx, my, 0, 0, 0, 0, 0)
                acao = "andando (rumo aleatorio)" if agora >= desviar_ate else "desviando de parede"
                if talvez_travado:
                    acao += " (talvez travado, sem atacar)"
                self.status(acao, hp, mana, inimigo)
                fim = time.time() + dur
                while time.time() < fim and not self.parar.is_set():
                    time.sleep(0.12)
                self.pad.zero()
                if self.rnd.random() < 0.15:
                    time.sleep(0.2 + self.rnd.random() * 0.3)
                time.sleep(0.05 + self.rnd.random() * 0.08)

                if agora - ult_log > 15:
                    ult_log = agora
                    self._log("HP=%.0f%% mana=%.0f%% inimigo=%s travadas=%d"
                              % (hp_suave * 100, mana * 100,
                                 "sim" if inimigo else "nao", travadas))
                time.sleep(0.05)
        finally:
            try:
                self.pad.zero()
                self.pad.unplug()
            except Exception:
                pass
            self._log("piloto encerrado")
            self.status("parado", 0, 0, False)


# --------------------------------------------------------------------------
# Interface grafica (tkinter) + modos de teste
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--teste-mouse", action="store_true",
                    help="teste do mouse virtual do Joao: centro (720,450)"
                         " -> arco ate um botao -> clique")
    ap.add_argument("--teste-framework", action="store_true",
                    help="teste do framework do Joao: captura (mss) + "
                         "OpenCV (procurar cor vermelha) + mover_para no "
                         "centro. Nao ataca.")
    ap.add_argument("--aprendizado-treinar", action="store_true",
                    help="treina a IA com as sessoes gravadas do Joao "
                         "(aprendizado-ia.py --treinar) e salva o perfil")
    ap.add_argument("--aprendizado-estatisticas", action="store_true",
                    help="mostra estatisticas do aprendizado")
    ap.add_argument("--observar", type=int, default=0,
                    help="so observa a tela por N segundos, sem mover/atacar")
    ap.add_argument("--modo", choices=["controle", "mouse"], default="controle",
                    help="modo do piloto: controle virtual ViGEm (padrao) "
                         "ou mouse+teclado (framework, alternativa)")
    ap.add_argument("--rodar", type=int, default=0,
                    help="roda o piloto de verdade por N segundos, sem "
                         "janela (modo ViGEm por padrao; use --modo mouse "
                         "para a alternativa)")
    args = ap.parse_args()

    # Modos de linha de comando tambem gravam o log em
    # piloto-cli-log.txt ao lado do script/exe (o .exe --windowed nao
    # tem console visivel; o log em arquivo permite conferir depois).
    _cli_log = None
    if args.selftest or args.observar > 0 or args.rodar > 0:
        try:
            _cli_log = open(os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "piloto-cli-log.txt"), "a", encoding="utf-8")
            _cli_log.write("\n=== %s modo=%s selftest=%s observar=%s rodar=%s ===\n"
                           % (time.strftime("%d/%m %H:%M:%S"), args.modo,
                              args.selftest, args.observar, args.rodar))
            _cli_log.flush()
        except Exception:
            _cli_log = None
        if _cli_log is not None:
            class _Tee:
                def __init__(self, *streams):
                    self.streams = [s for s in streams if s is not None]
                def write(self, s):
                    for st in self.streams:
                        try:
                            st.write(s)
                            st.flush()
                        except Exception:
                            pass
                def flush(self):
                    for st in self.streams:
                        try:
                            st.flush()
                        except Exception:
                            pass
            sys.stdout = _Tee(sys.stdout, _cli_log)
            sys.stderr = _Tee(sys.stderr, _cli_log)

    if args.selftest:
        print("selftest: plugando controle virtual...")
        pad = VigemPad()
        try:
            pad.plug()
            print("selftest: controle plugado OK")
            tela = ScreenReader()
            for i in range(3):
                data, stride = tela.grab()
                hp, mana, fv, fm = tela.ler_vida_mana(data, stride)
                achou, cx, cy, dist, nv = tela.detectar_inimigo(data, stride)
                print("selftest: leitura %d HP=%.2f mana=%.2f inimigo=%s "
                      "(%d,%d dist=%d vermelhos=%d) orbes_validos=%s "
                      "em_primeiro_plano=%s tela=%dx%d"
                      % (i + 1, hp, mana, achou, cx, cy, dist, nv,
                         tela.orbes_validos(fv, fm), jogo_em_primeiro_plano(),
                         tela.w, tela.h))
                pad.submit(0, 0, 0, 0, 0, 0, 0)
                time.sleep(0.3)
            print("selftest: OK")
            return 0
        except Exception as e:
            import traceback
            traceback.print_exc()
            print("selftest: FALHOU: %s" % e)
            return 1
        finally:
            pad.unplug()

    if args.teste_mouse:
        print("teste-mouse: mouse virtual do Joao (centro -> arco -> clique)")
        mv = MouseVirtual()
        print("teste-mouse: posicao inicial %s tela %dx%d"
              % (mv.posicao_atual(), mv.w, mv.h))
        final = mv.teste_joao()
        print("teste-mouse: posicao final %s (esperado perto de %d,%d)"
              % (final, int(mv.w * 0.7), mv.h // 2))
        print("teste-mouse: OK")
        return 0

    if args.aprendizado_treinar or args.aprendizado_estatisticas:
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "..", "aprendizado-ia.py")
        script = os.path.normpath(script)
        if not os.path.exists(script):
            script = r"C:\Users\SEU_USUARIO\Muse\aprendizado-ia.py"
        cmd = [sys.executable, script,
               "--treinar" if args.aprendizado_treinar else "--estatisticas"]
        print("aprendizado:", " ".join(cmd))
        return subprocess.call(cmd)

    if args.teste_framework:
        print("teste-framework: mss + OpenCV + pyautogui/pynput")
        print("teste-framework: deps OK =", FRAMEWORK_OK)
        if not FRAMEWORK_OK:
            print("teste-framework: FALHOU (deps ausentes)")
            return 1
        fw = Framework(print)
        frame = fw.capturar_tela()
        print("teste-framework: captura %s" % (frame.shape,))
        alvo = fw.procurar_cor(frame)
        print("teste-framework: procurar_cor =", alvo)
        cx, cy = fw.centro
        print("teste-framework: centro (%d,%d) — mover_para sem clicar "
              "em nada perigoso" % (cx, cy))
        fw.mover_para(cx, cy, tempo=0.3)
        print("teste-framework: OK")
        return 0

    def _status_economico(prefixo):
        """Status com economia: imprime quando a acao muda ou a cada 5 s
        (o piloto chama o status a cada ~100 ms; sem isso o log explode)."""
        estado = {"acao": None, "t": 0.0}
        def _cb(a, hp, mana, ini):
            agora = time.time()
            if a != estado["acao"] or agora - estado["t"] > 5:
                estado["acao"] = a
                estado["t"] = agora
                print("%s: %s HP=%.0f%% mana=%.0f%% inimigo=%s"
                      % (prefixo, a, hp * 100, mana * 100, ini), flush=True)
        return _cb

    if args.observar > 0:
        piloto = Piloto(print, _status_economico("observar"),
                        observar=True, modo=args.modo)
        t = threading.Thread(target=piloto.rodar, daemon=True)
        t.start()
        time.sleep(args.observar)
        piloto.parar.set()
        t.join(timeout=10)
        print("observar: fim")
        return 0

    if args.rodar > 0:
        print("rodar: piloto LIGADO por %d s (modo %s, ViGEm por padrao)"
              % (args.rodar, args.modo))
        piloto = Piloto(print, _status_economico("rodar"),
                        observar=False, modo=args.modo)
        piloto.max_min = max(1, args.rodar // 60 + 1)
        t = threading.Thread(target=piloto.rodar, daemon=True)
        t.start()
        time.sleep(args.rodar)
        piloto.parar.set()
        t.join(timeout=15)
        print("rodar: fim (piloto parado, controle zerado)")
        return 0

    import tkinter as tk
    from tkinter import scrolledtext

    root = tk.Tk()
    root.title("Muse Piloto — Path of Exile 2 (Darkmaister)")
    root.geometry("560x520")
    root.resizable(False, False)

    estado = {"piloto": None, "thread": None, "observar": tk.BooleanVar(value=False),
              "modo": tk.StringVar(value="controle")}

    lbl_vida = tk.Label(root, text="Vida: —", font=("Segoe UI", 13, "bold"))
    lbl_vida.pack(pady=(12, 0))
    lbl_mana = tk.Label(root, text="Mana: —", font=("Segoe UI", 13))
    lbl_mana.pack()
    lbl_acao = tk.Label(root, text="Ação: parado", font=("Segoe UI", 12))
    lbl_acao.pack()
    lbl_inimigo = tk.Label(root, text="Inimigo visível: —", font=("Segoe UI", 12))
    lbl_inimigo.pack(pady=(0, 8))
    lbl_perfil = tk.Label(root, text="Perfil: conhecimento fixo (sem sessões gravadas)",
                          font=("Segoe UI", 10), fg="gray")
    lbl_perfil.pack(pady=(0, 4))

    log_box = scrolledtext.ScrolledText(root, height=16, width=66,
                                        font=("Consolas", 9))
    log_box.pack(padx=10, pady=5)
    log_box.config(state="disabled")

    def log(msg):
        ts = time.strftime("%H:%M:%S")
        def _add():
            log_box.config(state="normal")
            log_box.insert("end", "%s %s\n" % (ts, msg))
            log_box.see("end")
            log_box.config(state="disabled")
        root.after(0, _add)

    def status(acao, hp, mana, inimigo):
        def _up():
            lbl_vida.config(text="Vida: %.0f%%" % (hp * 100))
            lbl_mana.config(text="Mana: %.0f%%" % (mana * 100))
            lbl_acao.config(text="Ação: %s" % acao)
            lbl_inimigo.config(
                text="Inimigo visível: %s" % ("SIM" if inimigo else "não"))
        root.after(0, _up)

    def ligar():
        if estado["thread"] and estado["thread"].is_alive():
            log("ja esta ligado")
            return
        if not focar_jogo():
            log("aviso: jogo nao encontrado em primeiro plano — "
                "abra o PoE 2 antes de ligar")
        p = Piloto(log, status, observar=estado["observar"].get(),
                   modo=estado["modo"].get())
        estado["piloto"] = p
        if p.perfil:
            lbl_perfil.config(
                text="Perfil aprendido: %d sessões | vida %.0f%% mana %.0f%% ritmo %.2fs"
                % (p.perfil.get("sessoes", 0), p.limiar_vida * 100,
                   p.limiar_mana * 100, p.ritmo))
        else:
            lbl_perfil.config(
                text="Sem perfil aprendido — conhecimento fixo (vida 70% mana 30%)")
        t = threading.Thread(target=p.rodar, daemon=True)
        estado["thread"] = t
        t.start()
        log("piloto LIGADO (modo %s)" % p.modo
            + (" (modo observar)" if p.observar else ""))

    def parar():
        p = estado["piloto"]
        if p:
            p.parar.set()
            log("parando... (controle zerado)")
        else:
            log("piloto ja estava parado")

    botoes = tk.Frame(root)
    botoes.pack(pady=8)
    tk.Button(botoes, text="▶  LIGAR", font=("Segoe UI", 13, "bold"),
              bg="#2e7d32", fg="white", width=12, command=ligar).pack(
                  side="left", padx=6)
    tk.Button(botoes, text="■  PARAR", font=("Segoe UI", 13, "bold"),
              bg="#c62828", fg="white", width=12, command=parar).pack(
                  side="left", padx=6)
    tk.Checkbutton(root, text="Só observar (não move nem ataca — seguro p/ testar)",
                   variable=estado["observar"]).pack()
    modo_frame = tk.Frame(root)
    modo_frame.pack(pady=(4, 0))
    tk.Label(modo_frame, text="Modo:", font=("Segoe UI", 10)).pack(side="left")
    tk.Radiobutton(modo_frame, text="Controle virtual (ViGEm)",
                   variable=estado["modo"], value="controle").pack(side="left")
    tk.Radiobutton(modo_frame, text="Mouse+Teclado (framework)",
                   variable=estado["modo"], value="mouse").pack(side="left")
    tk.Label(root, text="Máx. 30 min por rodada • Para se a vida ficar crítica • "
             "Só ataca com inimigo visível • F12 = parar tudo",
             font=("Segoe UI", 9), fg="gray").pack(pady=(6, 0))
    root.bind("<F12>", lambda e: parar())
    log("Pronto. Abra o PoE 2 (modo Controle, Xbox Controller #1) e clique em LIGAR.")
    root.protocol("WM_DELETE_WINDOW", lambda: (parar(), root.after(400, root.destroy)))
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
