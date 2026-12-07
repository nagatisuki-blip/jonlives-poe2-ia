#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MusePilotoPoE2v2 — NOVO piloto do Path of Exile 2, escrito do zero.
Substitui o MusePilotoPoE2 (v1). A pedido do Joao (07/12/2026):
"se o piloto nao vai bem, faca outro programa".

POR QUE UM PROGRAMA NOVO (diagnostico do v1, com prova nos logs):
1. VISAO LENTA: o v1 capturava a tela INTEIRA por GDI e varria os
   pixels em loops Python puros (~17 mil amostras/frame em
   detectar_inimigo + orbes). Cada tick custava 200-400 ms — o piloto
   "reagia" em segundos, nao em ~100 ms.
   V2: captura com mss (numpy) e visao VETORIZADA (numpy + OpenCV):
   so regioes pequenas (orbes, centro, bordas). Meta: tick <= 50 ms.
2. CEGO DURANTE O RECUO: o v1 fazia LB + RT + caminhada com
   time.sleep(0.6+0.8+1.2 = 2,6 s) SEM ler a tela — nesse tempo nao
   via rajada, nao bebia frasco, nao reagia. Foi assim que o
   Darkmaister morreu varias vezes.
   V2: MAQUINA DE ESTADOS SEM BLOQUEIOS. Cada tick (50 ms) le a tela
   e pode interromper qualquer acao (recuo, ataque, caminhada) na
   hora. Nenhum sleep > 50 ms no caminho da decisao.
3. MOVIMENTO AOS TRANCOS: o v1 andava em rajadas (0,4-1,2 s),
   zerava o controle, dormia e re-sorteava o rumo — andar
   robotico, que travava em parede e perdia a mira.
   V2: DIRECAO CONTINUA. O analogico esquerdo e recalculado a cada
   tick, com virada suave (max ~25 graus/tick) e velocidade conforme
   a distancia. O analogico direito mira no inimigo O TEMPO TODO
   enquanto aproxima e ataca.
4. ATAQUE SEM CONFIRMACAO: o v1 rodava uma rotacao fixa de 9
   habilidades (Y,RB,X,X,RB,B,LB,A,LT) sem checar se o inimigo
   ainda estava la — batia no vazio e gastava mana.
   V2: ataque em PULSOS CURTOS (120 ms) com re-checagem a cada
   pulso: Y (1x, prepara atordoamento) -> RB (detona) -> X (x2).
   Inimigo sumiu ou saiu do alcance? Para na hora. Mana < 15%?
   Pula o Y (custa 27 de mana).
5. REACAO LENTA A RAJADA: o v1 so reagia a queda de HP depois de
   2 leituras + sleeps da sequencia. Rajada de -56% a -88% num tick
   (serpente, raio em 1%) matava antes de qualquer reacao.
   V2: deteccao de rajada NO MESMO TICK (queda bruta >= 5%):
   entra em RETREAT imediatamente, frasco ja aos 85% com apenas
   2 ticks (100 ms) de confirmacao.
6. MODO SOBREVIVENCIA FRACO: v1 parava so com HP < 25% e fugia
   para um canto fixo.
   V2: fuga para o checkpoint (direcao oposta a rota), parada
   critica aos 25%, recuperacao de escudo parado, e ao PARAR o
   piloto DESPLUGA o controle — o jogo pausa sozinho ("CONECTE
   UM CONTROLE"), entao o Darkmaister NUNCA fica parado em Keth
   sem piloto e sem pausa (ele ja morreu parado no checkpoint
   uma vez, entre 03:22 e 07:05 do dia 07/12).

V2.1 (07/12, ~11:15 — a pedido do Joao, que reclamou de
movimentacao lenta e de ~1 min para se orientar):
7. MOVIMENTO LENTO: o v2 andava com forca 16000-20000, rampa do
   analogico 0.4/tick (~250 ms ate 90%), rumo re-sorteado a cada
   2-4 s e reacao a parede de ~2,1 s (0,9 s de leitura + 1,2 s
   de confirmacao) — devagar demais na pratica.
   V2.1: forca 21000-26000 (+30%), rampa 0.65/tick (~150 ms),
   rumo re-sorteado a cada 1,5-3 s, parede detectada em ~1,1 s
   (0,5 s + 0,6 s), contorno de 2 s, aproximacao mais rapida
   (22000/19000/16000) e menos pausa de escudo (so abaixo de
   70% de HP, por 2 s). Precisao mantida: so ataca com inimigo
   visivel e de perto, mira continua no analogico direito.
8. ORIENTACAO LENTA (~1 MIN): o v2 nao lia posicao, marcos nem
   minimapa — comecava a andar com rumo ALEATORIO (153 +- 60
   graus) e vagava ate achar inimigo ou rota por acaso.
   V2.1: orientacao em SEGUNDOS — ao entrar no jogo, le o
   minimapa (canto superior direito: brilho + ponto azul do
   waypoint) e TRAVA o rumo nos primeiros 10 s em 153 graus
   (saida OSO da Caravana Ardura, ja localizada pelo Joao),
   sem variacao aleatoria. So depois volta a variacao humana
   (+- 60). A rota a pe substitui o waypoint, que nao foi
   resolvido: Caravana -> saida OSO -> deserto/Keth andando.
9. PRIORIDADE XP (07/12, ~11:15 — Joao: "crescer de nivel
   primeiro"): farmar inimigos em area segura e subir de nivel
   ANTES de avancar na rota da missao. Nada de avancar rapido
   arriscando morte. O piloto v2.1 explora a partir da saida
   OSO e luta grupo por grupo; a rota da missao (Shrine,
   Kabala, Cidade Perdida) so depois de subir de nivel.

REGRAS FIXAS (conhecimento adquirido, guia-aprendizado.md):
- Darkmaister, Guerreiro Nv.27, Ato 2 Keth, "A Cidade das Sete Aguas".
- Rota: leste pela borda de Keth (marcos: poco, checkpoint+escadas,
  areia -> pedra pavimentada, ponte/arena em lagrima) -> Abandoned
  Shrine (predio intacto, bau = amuleto magico, limpar emboscada
  antes) -> Kabala/Venom Pit (+2 pontos de arma) -> Cidade Perdida
  -> Buried Shrines -> Azarian -> Essencia da Agua -> Zarka.
- MAPA (consultado 07/12, Odealo/Game8/Fextralife/Mobalytics):
  Keth e DIAGONAL (nv. 21): a entrada da Cidade Perdida fica
  diagonalmente oposta a secao inicial; o Venom Pit/Kabala fica
  no terco do meio; o Shrine of Hotak fica perto de um checkpoint;
  o terreno muda de areia para pedra pavimentada perto da entrada.
  Os mapas sao gerados proceduralmente — o padrao e geral, nao
  fixo. Viagem entre zonas e pelo MAPA DO DESERTO na Caravana
  (perto de Sekhema Asala, na frente da caravana), nao a pe entre
  zonas; a caminhada a pe (saida OSO) vale dentro da zona, para
  explorar/farmar. PRIORIDADE XP: farmar em area segura e subir
  de nivel ANTES de avancar na rota da missao.
- Barra: LT redemoinho, LB Salto Impactante Nv.7, A basico,
  X Golpe com Maca Nv.8 (principal), Y Pancada Giratoria Nv.6,
  B Investida com Escudo Nv.5, RB Esmaga-Ossos Nv.6,
  RT Erguer Escudo Nv.1. Arauto Vulcanico LIGADO (30/100 espirito).
- Anel "Pecado Original" EQUIPADO — NAO trocar, nunca.
- Resistencia a raio 1% (ponto fraco): serpentes dao raio/veneno.
- Frascos: vida tecla "1" < 85%, mana "2" < 30%.
- SEM GRAVACAO, SEM S/T, SEM sessao gravada. ViGEm padrao.
- NAO reativar o Steam Input p/ o PoE 2 (ele engole o ViGEm —
  UseSteamControllerConfig 0 no localconfig.vdf, app 2694490).
- ANTES de plugar: PARAR o MuseControlePersistente (senao o
  driver recusa o plug com erro 87 — mesmo serial). Depois da
  rodada: REINICIAR o feeder.

Uso:
  MusePilotoPoE2v2.exe --selftest    (pluga, le 3x, despluga)
  MusePilotoPoE2v2.exe --benchmark   (mede visao+decisao, 200 ticks)
  MusePilotoPoE2v2.exe --observar 60
  MusePilotoPoE2v2.exe --rodar 150   (joga de verdade, ViGEm)
  MusePilotoPoE2v2.exe               (janela LIGAR / PARAR)

Requer: Windows 11, ViGEmBus, PoE 2 em modo Controle
(Xbox Controller #1), jogo em primeiro plano.
"""
import argparse
import ctypes
import math
import os
import random
import struct
import sys
import threading
import time
from ctypes import wintypes

try:
    import cv2
    import numpy as np
    from mss import MSS as _mss
    VISAO_OK = True
except Exception:
    cv2 = np = _mss = None
    VISAO_OK = False

# --------------------------------------------------------------------------
# Win32 (ctypes, so biblioteca padrao)
# --------------------------------------------------------------------------
user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
setupapi = ctypes.windll.setupapi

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
user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, wintypes.INT]
INVALID_HANDLE = 0xFFFFFFFFFFFFFFFF

# --------------------------------------------------------------------------
# ViGEmBus — controle virtual Xbox 360 (IOCTLs provados do v1/feeder)
# --------------------------------------------------------------------------
VIGEM_GUID = "{96E42B22-F5E9-42F8-B043-ED0F932F014F}"
IOCTL_PLUGIN = 0x2AA004
IOCTL_UNPLUG = 0x2AA008
IOCTL_CHECK_VERSION = 0x2AA00C
IOCTL_WAIT_READY = 0x2AA010
IOCTL_XUSB_SUBMIT = 0x2AA808

B_A = 4096
B_B = 8192
B_X = 16384
B_Y = 32768
B_LB = 256
B_RB = 512
B_START = 16
B_BACK = 32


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
                raise VigemError("Nenhuma interface do ViGEmBus encontrada")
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
        self.handle = kernel32.CreateFileW(path, GENERIC, 3, None, 3, 0, None)
        if self.handle in (None, -1, INVALID_HANDLE):
            raise VigemError("CreateFile no bus falhou: erro %d"
                             % kernel32.GetLastError())
        self._ioctl(IOCTL_CHECK_VERSION, struct.pack("<II", 8, 1))
        self._ioctl(IOCTL_UNPLUG, struct.pack("<II", 8, 1))
        plug = struct.pack("<IIIHH", 16, 1, 0, 0x045E, 0x028E)
        self._ioctl(IOCTL_PLUGIN, plug)
        self._ioctl(IOCTL_WAIT_READY, struct.pack("<II", 8, 1))
        time.sleep(1.5)  # primeiro envio pode falhar (erro 259) sem pausa

    def submit(self, lx=0, ly=0, rx=0, ry=0, botoes=0, lt=0, rt=0):
        report = struct.pack(
            "<IIHBBhhhh", 20, 1, botoes & 0xFFFF,
            max(0, min(255, lt)), max(0, min(255, rt)),
            max(-32768, min(32767, lx)), max(-32768, min(32767, ly)),
            max(-32768, min(32767, rx)), max(-32768, min(32767, ry)))
        try:
            self._ioctl(IOCTL_XUSB_SUBMIT, report)
            return True
        except VigemError:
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
# CONHECIMENTO FIXO do Darkmaister (guia-aprendizado.md, 07/12/2026)
# --------------------------------------------------------------------------
PERSONAGEM = {"nome": "Darkmaister", "classe": "Guerreiro", "nivel": 27,
              "ato": 2, "zona": "Keth", "missao": "A Cidade das Sete Aguas",
              "vida_max": 640, "escudo_max": 126, "mana_max": 184}
RESISTENCIAS = {"fogo": 0.32, "gelo": 0.11, "raio": 0.01, "caos": 0.49}
# Barra: LT redemoinho, LB Salto Impactante Nv.7, A basico,
# X Golpe com Maca Nv.8, Y Pancada Giratoria Nv.6, B Investida Nv.5,
# RB Esmaga-Ossos Nv.6, RT Erguer Escudo Nv.1. Arauto Vulcanico LIGADO.
# Rota: leste pela borda de Keth -> Abandoned Shrine (amuleto magico)
# -> Kabala -> Cidade Perdida -> Buried Shrines -> Azarian -> Zarka.
ROTA_RUMO_GRAUS = 153.0  # rumo da rota na tela (canto oposto ao waypoint)
# Saida OSO (sudoeste) da Caravana Ardura, ja localizada pelo Joao:
# e o rumo inicial travado na orientacao (v2.1) — andar a pe ate
# o deserto/Keth, em vez de insistir no waypoint.
ORIENTACAO_SEGUNDOS = 10.0  # rumo travado em 153 nos primeiros 10 s
# Movimento v2.1 (aceleracao, 07/12): forca e rampa do analogico.
FORCA_EXPLORAR_MIN = 21000  # era 16000
FORCA_EXPLORAR_MAX = 26000  # era 20000
RAMPA_ANALOGICO = 0.65      # era 0.4 (90% do alvo em ~3 ticks)
LIMIAR_VIDA = 0.85        # frasco de vida (tecla "1") ja aos 85%
LIMIAR_MANA = 0.30        # frasco de mana (tecla "2") aos 30%
HP_PARADA_CRITICA = 0.25  # parar se HP < 25% (despluga = jogo pausa)
HP_FUGA = 0.28            # fugir p/ o checkpoint abaixo de 28%
ALCANCE_CORPO_A_CORPO = 200  # px do centro (1440x900)
# v2.1: captura a 40 Hz (era 20 Hz) — o PC aguenta (Ryzen 5 5500):
# a visao otimizada (borda amostrada, sem soma do frame inteiro)
# custa ~12-15 ms/tick, entao o tick de 25 ms da ~30-40 prints/s.
TICK_ALVO_S = 0.025       # 25 ms por tick (40 Hz) — era 0.05

# --------------------------------------------------------------------------
# Visao RAPIDA — mss + numpy + OpenCV, so regioes pequenas, vetorizado.
# Nada de loops Python por pixel: o v1 gastava 200-400 ms/frame aqui.
# --------------------------------------------------------------------------
class TelaRapida:
    def __init__(self):
        if not VISAO_OK:
            raise RuntimeError("mss/opencv/numpy nao instalados")
        self.sct = _mss()
        self.mon = self.sct.monitors[1]  # tela principal 1440x900
        self.w = self.mon["width"]
        self.h = self.mon["height"]
        self.sx = self.w / 1440.0
        self.sy = self.h / 900.0

    def grab(self):
        """Um grab por tick; os recortes abaixo sao views (sem copia)."""
        return np.array(self.sct.grab(self.mon))  # BGRA uint8

    def _xy(self, x, y):
        return int(x * self.sx), int(y * self.sy)

    def ler_vida_mana(self, img):
        """Orbes calibrados em prints reais (mesma calibracao do v1).
        Retorna (hp, mana, fv, fm). Vetorizado: ~1 ms."""
        x0, y0 = self._xy(60, 690)
        x1, y1 = self._xy(215, 860)
        orb_v = img[y0:y1, x0:x1]
        fv = float(np.mean((orb_v[:, :, 2] > 120) & (orb_v[:, :, 1] < 90)
                           & (orb_v[:, :, 0] < 90)))
        x0, y0 = self._xy(1225, 690)
        x1, y1 = self._xy(1385, 860)
        orb_m = img[y0:y1, x0:x1]
        fm = float(np.mean((orb_m[:, :, 0] > 110) & (orb_m[:, :, 2] < 100)
                           & (orb_m[:, :, 1] < 150)))
        hp = max(0.0, min(1.0, (fv - 0.016) / 0.164))
        mana = max(0.0, min(1.0, (fm - 0.016) / 0.27))
        return hp, mana, fv, fm

    @staticmethod
    def orbes_validos(fv, fm):
        return 0.008 <= fv <= 0.32 and 0.008 <= fm <= 0.36

    def detectar_inimigo(self, img):
        """Barra de vida vermelha no centro da tela, com POSICAO.
        cv2.connectedComponents: filtra por forma (faixa horizontal:
        largura >= 25, largura >= 2.5x altura, area 15-1500) — nao
        confunde faisca/fogo/texto com inimigo. Retorna
        (achou, cx, cy, dist_px, area) em coords 1440x900."""
        x0, y0 = self._xy(300, 150)
        x1, y1 = self._xy(1140, 700)
        rec = img[y0:y1, x0:x1]
        mask = ((rec[:, :, 2] > 140) & (rec[:, :, 1] < 90)
                & (rec[:, :, 0] < 90)).astype(np.uint8)
        n, _rot, stats, cent = cv2.connectedComponentsWithStats(mask, 8)
        melhor = None
        for i in range(1, n):
            left, top, w, h, area = stats[i]
            if area < 15 or area > 1500:
                continue
            if w < 25 or h < 2 or w < h * 2.5:
                continue
            if melhor is None or area > melhor[0]:
                melhor = (area, cent[i][0], cent[i][1])
        if melhor is None:
            return (False, 0, 0, 9999, 0)
        area, cx, cy = melhor
        cx = int(cx / self.sx) + 300
        cy = int(cy / self.sy) + 150
        dist = int(math.hypot(cx - 720, cy - 450))
        return (True, cx, cy, dist, int(area))

    def ler_minimapa(self, img):
        """Minimapa (canto superior direito, 1440x900): brilho medio
        e presenca de azul (waypoint/checkpoint). Cidade (Caravana)
        = escuro e denso; deserto de Keth = claro (areia). Retorna
        (brilho 0-255, tem_azul). Vetorizado, ~0,2 ms. V2.1: e a
        leitura de orientacao — em segundos, nao em 1 minuto."""
        x0, y0 = self._xy(1150, 0)
        x1, y1 = self._xy(1440, 150)
        mm = img[y0:y1, x0:x1]
        brilho = float(np.mean(mm[:, :, :3]))
        azul = float(np.mean((mm[:, :, 0] > 100)
                             & (mm[:, :, 1] < 130)
                             & (mm[:, :, 2] < 130)))
        return brilho, azul > 0.005

    def borda_mini(self, img):
        """Brilho SO das bordas (longe dos ataques no centro), para
        saber se o personagem esta andando ou travado numa parede.
        V2.1: amostra SO os pontos usados (antes somava o frame
        inteiro 1440x900 — o maior custo da visao). ~10x mais
        rapido; e o que permite subir a captura para 30-40/s."""
        pts = []
        for x in range(0, 1101, 40):
            pts.append(int(img[30, x].astype(np.int16).sum() // 3))
        for y in range(100, 701, 40):
            pts.append(int(img[y, 20].astype(np.int16).sum() // 3))
        for y in range(300, 701, 40):
            pts.append(int(img[y, 1420].astype(np.int16).sum() // 3))
        return pts


# --------------------------------------------------------------------------
# Jogo em primeiro plano + foco + frascos (teclado via SendInput)
# --------------------------------------------------------------------------
def _janela_do_jogo():
    """Acha a janela VISIVEL do PoE 2 pelo titulo (contenha 'exile'
    ou 'path') e devolve (hwnd, pid). CORRECAO v2 (07/12/2026):
    o v1 pegava o PRIMEIRO PathOfExileSteam.exe do snapshot — em
    07/12 havia DOIS processos (7000, zumbi sem janela, e 10800,
    com a janela) e o piloto achava o PID errado, via 'FORA DO
    JOGO' para sempre e nunca jogava. Aqui a janela manda, nao o
    snapshot de processos."""
    achado = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def cb(hwnd, _):
        try:
            if not user32.IsWindowVisible(hwnd):
                return True
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 256)
            titulo = buf.value.lower()
            if "exile" in titulo or "path" in titulo:
                p = wintypes.DWORD()
                user32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
                achado.append((hwnd, p.value))
                return False
        except Exception:
            pass
        return True
    try:
        user32.EnumWindows(cb, 0)
    except Exception:
        pass
    return achado[0] if achado else (None, None)


def _pid_jogo():
    _, pid = _janela_do_jogo()
    return pid


def jogo_em_primeiro_plano():
    hwnd, _ = _janela_do_jogo()
    if not hwnd:
        return False
    try:
        return user32.GetForegroundWindow() == hwnd
    except Exception:
        return False


def focar_jogo():
    hwnd, _ = _janela_do_jogo()
    if not hwnd:
        return False
    try:
        user32.ShowWindow(hwnd, 9)
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        return False


def apertar_tecla(vk):
    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.c_void_p)]

    class INPUT(ctypes.Structure):
        _fields_ = [("type", wintypes.DWORD), ("ki", KEYBDINPUT)]

    for flags in (0, 0x0002):  # down, up
        inp = INPUT()
        inp.type = 1
        inp.ki.wVk = vk
        inp.ki.dwFlags = flags
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))


def parar_feeder_persistente():
    """Para a tarefa MuseControlePersistente ANTES de plugar o v2.
    Sem isso o driver ViGEmBus recusa o plug (erro 87, mesmo serial).
    Retorna True se a tarefa estava rodando e foi parada."""
    import subprocess
    try:
        out = subprocess.run(
            ["schtasks", "/End", "/TN", "MuseControlePersistente"],
            capture_output=True, text=True, timeout=20)
        txt = (out.stdout + out.stderr).lower()
        return " êxito" in txt or "success" in txt or out.returncode == 0
    except Exception:
        return False


def reiniciar_feeder_persistente():
    import subprocess
    try:
        subprocess.run(["schtasks", "/Run", "/TN", "MuseControlePersistente"],
                       capture_output=True, timeout=20)
        return True
    except Exception:
        return False


def steam_input_desativado_poe2():
    """Confere se o Steam Input continua desativado SO p/ o PoE 2
    (UseSteamControllerConfig 0 no bloco apps/2694490). Nunca reativa."""
    import re
    caminho = (r"C:\Program Files (x86)\Steam\userdata\SEU_STEAM_USER_ID"
               r"\config\localconfig.vdf")
    try:
        with open(caminho, encoding="utf-8", errors="ignore") as f:
            txt = f.read()
        m = re.search(r'"2694490"\s*\{(.*?)\}', txt, re.S)
        if not m:
            return None  # bloco nao encontrado
        return '"UseSteamControllerConfig"\t\t"0"' in m.group(1) or \
            '"UseSteamControllerConfig" "0"' in m.group(1)
    except Exception:
        return None

# --------------------------------------------------------------------------
# Piloto v2 — maquina de estados SEM BLOQUEIOS.
# Cada tick (50 ms): le a tela, decide, envia UM relatorio ao controle.
# Qualquer estado pode ser interrompido no tick seguinte (rajada,
# frasco, morte, inimigo sumiu). Nenhum sleep > 50 ms na decisao.
# --------------------------------------------------------------------------
class PilotoV2:
    ESTADOS = ("EXPLORE", "APPROACH", "ATTACK", "RETREAT", "RECOVER",
               "FLEE", "STOP")

    def __init__(self, log_cb, status_cb, observar=False):
        self.log = log_cb
        self.status = status_cb
        self.observar = observar
        self.parar = threading.Event()
        self.pad = VigemPad()
        self.tela = TelaRapida()
        self.rnd = random.Random()
        self.max_min = 30
        # --- estado da maquina ---
        self.estado = "EXPLORE"
        self.estado_ate = 0.0
        self.estado_desde = time.time()
        # --- analogicos (suavizados: virada maxima por tick) ---
        self.lx = self.ly = 0.0
        self.rx = self.ry = 0.0
        # --- rumo de exploracao (rota leste, com variacao humana) ---
        self.rumo_graus = ROTA_RUMO_GRAUS
        self.rumo_ate = 0.0
        self.rumo_parede_ate = 0.0
        self.lado_parede = 1
        # --- orientacao v2.1: rumo travado nos primeiros 10 s ---
        self.orientacao_ate = 0.0
        self.orientado = False
        self.orientacao_ms = None
        # --- memoria do ultimo inimigo (navegacao com objetivo) ---
        self.ult_inimigo_ang = None
        self.ult_inimigo_quando = 0.0
        # --- combate ---
        self.ataque_passo = 0
        self.ataque_ate = 0.0
        self.ataque_pausa_ate = 0.0
        # --- vida (EMA rapida: reage a rajada sem disparar com ruido) ---
        self.hp_suave = 1.0
        self.mana_suave = 1.0
        self.hp_bruto_ant = 1.0
        self.ult_dano = 0.0
        self.ult_reacao_ms = None
        # --- frascos / foco / travado ---
        self.cont_vida = 0
        self.cont_mana = 0
        self.ult_frasco_vida = 0.0
        self.ult_frasco_mana = 0.0
        self.ult_foco = 0.0
        self.borda_ant = None
        self.ult_borda = 0.0
        self.travado_desde = None
        self.travadas = 0
        # --- estatisticas de velocidade (a prova da aceleracao) ---
        self.tick_ms = []
        self.tick_pior = 0.0
        self.mortes_vistas = 0
        self.inimigos_atacados = 0
        self.ult_log = 0.0

    # -- utilidades ------------------------------------------------------
    def _log(self, msg):
        try:
            self.log(msg)
        except Exception:
            pass

    def _trocar_estado(self, novo, duracao=None):
        if novo != self.estado:
            self._log("estado %s -> %s" % (self.estado, novo))
            self.estado = novo
            self.estado_desde = time.time()
        self.estado_ate = (time.time() + duracao) if duracao else 0.0

    def _mirar(self, inx, iny):
        """Analogico direito aponta p/ o inimigo (normalizado, 20000)."""
        dx, dy = inx - 720, iny - 450
        n = max(1.0, math.hypot(dx, dy))
        self.rx = dx / n * 20000
        self.ry = dy / n * 20000

    def _andar_para(self, ang_graus, mag=19000):
        """Alvo do analogico esquerdo; a suavizacao acontece no submit."""
        a = math.radians(ang_graus)
        self._alvo_lx = int(mag * math.cos(a))
        self._alvo_ly = int(mag * math.sin(a))

    def _andar_direcao(self, dx, dy, mag=19000):
        n = max(1.0, math.hypot(dx, dy))
        self._alvo_lx = int(dx / n * mag)
        self._alvo_ly = int(dy / n * mag)

    def _parar_andar(self):
        self._alvo_lx = 0
        self._alvo_ly = 0

    def _rumo_exploracao(self, agora):
        """Rota leste (153 graus) com PEQUENA variacao humana
        (+- 25 graus, novo rumo a cada 3-5 s). V2.1: era +- 60
        graus a cada 1,5-3 s — isso fazia o personagem andar em
        zigue-zague e ir para lugares aleatorios. Agora o rumo
        e estavel e tem motivo: rota, ultimo inimigo ou desvio
        de parede. Nos primeiros 10 s (orientacao), o rumo fica
        TRAVADO em 153 (saida OSO), sem variacao nenhuma."""
        if agora < self.orientacao_ate:
            return ROTA_RUMO_GRAUS
        if agora >= self.rumo_ate:
            self.rumo_graus = ROTA_RUMO_GRAUS + self.rnd.uniform(-25, 25)
            self.rumo_ate = agora + self.rnd.uniform(3.0, 5.0)
        return self.rumo_graus

    # -- loop principal --------------------------------------------------
    def rodar(self):
        self._log("MusePilotoPoE2v2 — MODO SEM GRAVACAO: ViGEm com o "
                  "conhecimento ja adquirido, sem S/T, sem sessao gravada")
        self._log("Darkmaister Nv.27 Keth 'A Cidade das Sete Aguas' | "
                  "raio 1%% (ponto fraco) | Pecado Original equipado | "
                  "frasco vida 85%% mana 30%% | tick alvo 50 ms")
        si = steam_input_desativado_poe2()
        self._log("Steam Input PoE 2 desativado: %s (None = nao conferido)"
                  % si)
        # O feeder para em QUALQUER modo (observar tambem pluga o
        # controle; sem parar, o plug falha com erro 87).
        if parar_feeder_persistente():
            self._log("feeder persistente PARADO antes de plugar "
                      "(evita erro 87)")
        else:
            self._log("aviso: nao confirmei a parada do feeder — "
                      "o plug tem 3 tentativas")
        plug_ok = False
        for tentativa in (1, 2, 3):
            try:
                self.pad.plug()
                self._log("controle virtual plugado (Xbox 360)")
                plug_ok = True
                break
            except Exception as e:
                self._log("ERRO ao plugar (tentativa %d/3): %s"
                          % (tentativa, e))
                if tentativa < 3:
                    time.sleep(1)  # v2.1: era 3 s (orientacao mais rapida)
        if not plug_ok:
            self.status("ERRO controle", 0, 0, False)
            return
        inicio = time.time()
        fora_aviso = False
        fora_desde = None
        try:
            while not self.parar.is_set():
                t0 = time.perf_counter()
                agora = time.time()
                if agora - inicio > self.max_min * 60:
                    self._log("tempo maximo (30 min), parando")
                    break
                # --- 1. VISAO (todo tick, sem excecao) ---
                try:
                    img = self.tela.grab()
                    hp, mana, fv, fm = self.tela.ler_vida_mana(img)
                    achou, inx, iny, indist, area = \
                        self.tela.detectar_inimigo(img)
                    borda = self.tela.borda_mini(img)
                except Exception as e:
                    self._log("erro ao ler tela: %s" % e)
                    time.sleep(0.05)
                    continue
                em_jogo = (jogo_em_primeiro_plano()
                           and self.tela.orbes_validos(fv, fm))
                if not em_jogo:
                    self.pad.zero()
                    if fora_desde is None:
                        fora_desde = agora
                    if not fora_aviso:
                        fora_aviso = True
                        self._log("FORA DO JOGO — aguardando (sem "
                                  "mover/atacar/frasco)")
                    self.status("fora do jogo — aguardando", hp, mana, False)
                    if agora - self.ult_foco > 5:
                        self.ult_foco = agora
                        focar_jogo()
                    time.sleep(0.5)
                    continue
                if fora_aviso:
                    self._log("dentro do jogo novamente (fora por %.0fs)"
                              % (agora - fora_desde))
                fora_desde = None
                fora_aviso = False
                # --- ORIENTACAO v2.1 (uma vez, nos primeiros segundos) ---
                # Antes: sem leitura de posicao — o piloto vagava com
                # rumo aleatorio por ~1 min ate se orientar. Agora:
                # le o minimapa no primeiro tick em jogo e trava o
                # rumo na saida OSO por 10 s. Medido e registrado.
                if not self.orientado:
                    t_ori = time.perf_counter()
                    brilho_mm, azul_mm = self.tela.ler_minimapa(img)
                    self.orientacao_ms = \
                        (time.perf_counter() - t_ori) * 1000
                    self.orientado = True
                    self.orientacao_ate = agora + ORIENTACAO_SEGUNDOS
                    zona = ("deserto (Keth)" if brilho_mm > 90
                            else "cidade (Caravana)")
                    self._log("ORIENTADO em %.0f ms: minimapa brilho=%.0f "
                              "azul=%s zona=%s | rumo travado 153 (saida "
                              "OSO) por %.0fs"
                              % (self.orientacao_ms, brilho_mm,
                                 "sim" if azul_mm else "nao", zona,
                                 ORIENTACAO_SEGUNDOS))
                # --- MEMORIA DO ULTIMO INIMIGO (navegacao com objetivo) ---
                # Guarda para onde estava o ultimo inimigo visto: sem
                # inimigo na tela, o piloto anda ATE LA (farmar onde
                # ha inimigos) em vez de vagar sem rumo.
                if achou:
                    self.ult_inimigo_ang = math.degrees(
                        math.atan2(iny - 450, inx - 720))
                    self.ult_inimigo_quando = agora
                # --- 2. VIDA (EMA rapida) + DETECCAO DE RAJADA ---
                hp_ant_bruto = self.hp_bruto_ant
                self.hp_suave = 0.5 * self.hp_suave + 0.5 * hp
                self.mana_suave = 0.5 * self.mana_suave + 0.5 * mana
                self.hp_bruto_ant = hp
                queda_bruta = hp_ant_bruto - hp
                if hp_ant_bruto - hp > 0.02:
                    self.ult_dano = agora
                # Rajada: queda bruta >= 5% num tick = dano de serpente
                # (raio 1%). Reacao NO MESMO TICK: entra em RETREAT e
                # mede quanto tempo levou da leitura ate a acao.
                rajada = queda_bruta >= 0.05 and self.hp_suave < 0.95
                if rajada and self.estado not in ("RETREAT", "FLEE", "STOP"):
                    t_reacao = (time.perf_counter() - t0) * 1000
                    self.ult_reacao_ms = t_reacao
                    self._log("RAJADA -%.0f%% HP: recuo imediato "
                              "(reacao %.0f ms)" % (queda_bruta * 100, t_reacao))
                    self._trocar_estado("RETREAT", 2.5)
                    self._retreat_fase = 0
                    self._retreat_ate = agora + 0.35
                tomando_dano = (agora - self.ult_dano) < 1.5
                # Morte: HP zerado 3 ticks seguidos -> parar (o jogo
                # pausa ao desplugar; revive e feito pelo operador).
                if hp <= 0.02:
                    self.mortes_vistas += 1
                    if self.mortes_vistas >= 3:
                        self._log("HP zerado — Darkmaister morreu, parando "
                                  "(desplugar pausa o jogo; revive com "
                                  "D-pad cima + A pelo feeder)")
                        break
                else:
                    self.mortes_vistas = 0
                if agora - self.ult_foco > 5:
                    self.ult_foco = agora
                    focar_jogo()
                # --- 3. FRASCOS (2 ticks = 100 ms de confirmacao) ---
                if self.hp_suave < LIMIAR_VIDA:
                    self.cont_vida += 1
                else:
                    self.cont_vida = 0
                if self.mana_suave < LIMIAR_MANA:
                    self.cont_mana += 1
                else:
                    self.cont_mana = 0
                if (self.cont_vida >= 2
                        and agora - self.ult_frasco_vida > 2.5
                        and not self.observar):
                    apertar_tecla(0x31)  # "1" = frasco de vida
                    self.ult_frasco_vida = agora
                    self.cont_vida = 0
                    self._log("frasco de vida (HP=%.0f%%)"
                              % (self.hp_suave * 100))
                if (self.cont_mana >= 2
                        and agora - self.ult_frasco_mana > 2.5
                        and not self.observar):
                    apertar_tecla(0x32)  # "2" = frasco de mana
                    self.ult_frasco_mana = agora
                    self.cont_mana = 0
                    self._log("frasco de mana")
                # --- 4. TRAVADO (bordas paradas enquanto anda) ---
                self._detectar_travado(borda, agora)
                # --- 5. MAQUINA DE ESTADOS (decide UM relatorio) ---
                botoes = 0
                lt = rt = 0
                self._alvo_lx = 0
                self._alvo_ly = 0
                acao = self.estado
                if self.observar:
                    acao = "observando (sem mover/atacar)"
                    self._parar_andar()
                    self.rx = self.ry = 0
                elif self.hp_suave < HP_PARADA_CRITICA:
                    self._log("HP critico <25%%, parando (desplugar pausa)")
                    break
                elif self.estado == "FLEE":
                    acao, botoes, lt, rt = self._estado_fuga(agora, achou,
                                                             inx, iny)
                elif self.estado == "RETREAT":
                    acao, botoes, lt, rt = self._estado_recuo(
                        agora, achou, inx, iny, tomando_dano)
                elif self.estado == "RECOVER":
                    acao = self._estado_recuperar(agora, tomando_dano)
                elif achou and indist > ALCANCE_CORPO_A_CORPO:
                    self._trocar_estado("APPROACH")
                    acao, botoes, lt, rt = self._estado_aproximar(
                        agora, inx, iny, indist)
                elif achou:
                    self._trocar_estado("ATTACK")
                    acao, botoes, lt, rt = self._estado_atacar(
                        agora, inx, iny, indist)
                elif tomando_dano:
                    # Dano SEM inimigo visivel: NAO lutar parado —
                    # recuar na hora (licao das mortes em Keth).
                    self._trocar_estado("RETREAT", 2.5)
                    self._retreat_fase = 0
                    self._retreat_ate = agora + 0.35
                    acao = "dano invisivel: recuando"
                elif self.hp_suave < HP_FUGA:
                    self._trocar_estado("FLEE", 2.0)
                    acao = "HP baixo: fugindo p/ checkpoint"
                elif self.hp_suave < 0.70 and not tomando_dano \
                        and agora - self.ult_dano > 4:
                    # v2.1: menos pausa parada (era <80% por 3 s) —
                    # so recupera escudo abaixo de 70%, por 2 s.
                    self._trocar_estado("RECOVER", 2.0)
                    acao = "recuperando escudo (parado)"
                else:
                    self._trocar_estado("EXPLORE")
                    acao = self._estado_explorar(agora)
                # --- 6. SUAVIZACAO DO ANALOGICO + ENVIO (1x por tick) ---
                # v2.1: rampa 0.65 (era 0.4) — 90% do alvo em ~3 ticks
                # (~150 ms, era ~5 ticks/~250 ms). Ainda suave, sem
                # tranco: a virada continua limitada por tick.
                self.lx += (self._alvo_lx - self.lx) * RAMPA_ANALOGICO
                self.ly += (self._alvo_ly - self.ly) * RAMPA_ANALOGICO
                if abs(self.lx) < 3000 and abs(self.ly) < 3000:
                    slx, sly = 0, 0
                else:
                    slx, sly = int(self.lx), int(self.ly)
                self.pad.submit(slx, sly, int(self.rx), int(self.ry),
                                botoes, lt, rt)
                self.status("%s HP=%.0f%%" % (acao, self.hp_suave * 100),
                            hp, mana, achou)
                # --- 7. ESTATISTICAS + RITMO DO TICK ---
                dt_ms = (time.perf_counter() - t0) * 1000
                self.tick_ms.append(dt_ms)
                if len(self.tick_ms) > 200:
                    self.tick_ms.pop(0)
                if dt_ms > self.tick_pior:
                    self.tick_pior = dt_ms
                if agora - self.ult_log > 15:
                    self.ult_log = agora
                    ordenado = sorted(self.tick_ms)
                    p95 = ordenado[int(len(ordenado) * 0.95)] \
                        if ordenado else 0
                    media = sum(self.tick_ms) / max(1, len(self.tick_ms))
                    self._log("tick media=%.0f ms p95=%.0f ms pior=%.0f ms | "
                              "HP=%.0f%% mana=%.0f%% inimigo=%s travadas=%d "
                              "reacao_rajada=%s"
                              % (media, p95, self.tick_pior,
                                 self.hp_suave * 100, self.mana_suave * 100,
                                 "sim" if achou else "nao", self.travadas,
                                 ("%.0f ms" % self.ult_reacao_ms)
                                 if self.ult_reacao_ms else "-"))
                espera = TICK_ALVO_S - (time.perf_counter() - t0)
                if espera > 0:
                    time.sleep(espera)
        finally:
            try:
                self.pad.zero()
                self.pad.unplug()
                self._log("controle desplugado (jogo pausa sozinho) — "
                          "Darkmaister NAO fica parado em Keth sem pausa")
            except Exception:
                pass
            reiniciar_feeder_persistente()
            self._log("feeder persistente REINICIADO")
            ordenado = sorted(self.tick_ms)
            if ordenado:
                media = sum(self.tick_ms) / len(self.tick_ms)
                p95 = ordenado[int(len(ordenado) * 0.95)]
                self._log("RESUMO VELOCIDADE: tick media=%.0f ms p95=%.0f ms "
                          "pior=%.0f ms | reacao a rajada=%s | "
                          "inimigos atacados=%d travadas=%d"
                          % (media, p95, self.tick_pior,
                             ("%.0f ms" % self.ult_reacao_ms)
                             if self.ult_reacao_ms else "sem rajada",
                             self.inimigos_atacados, self.travadas))
            self._log("piloto v2 encerrado")
            self.status("parado", 0, 0, False)

    # -- deteccao de travado ---------------------------------------------
    def _detectar_travado(self, borda, agora):
        if self.borda_ant is None:
            self.borda_ant = borda
            self.ult_borda = agora
            return
        if agora - self.ult_borda < 0.5:  # v2.1: era 0.9 s
            return
        diff = sum(abs(a - b) for a, b in zip(borda, self.borda_ant)) \
            / max(1, len(borda))
        self.borda_ant = borda
        self.ult_borda = agora
        andando = abs(self.lx) > 5000 or abs(self.ly) > 5000
        if diff < 5 and andando and not self.observar:
            if self.travado_desde is None:
                self.travado_desde = agora
            if agora - self.travado_desde > 0.6:  # v2.1: era 1,2 s
                self.travadas += 1
                self.travado_desde = None
                # Contorno: gira 90 graus (alterna o lado) e segue a
                # parede por ate 2 s (v2.1, era 3 s) — em vez do
                # desvio fixo de 1,2 s do v1, que batia na mesma
                # parede de novo. Reacao total a parede: ~1,1 s
                # (0,5 + 0,6), era ~2,1 s.
                self.lado_parede = -self.lado_parede
                self.rumo_graus = (self.rumo_graus
                                   + 90 * self.lado_parede) % 360
                self.rumo_parede_ate = agora + 2.0
                self.rumo_ate = agora + 2.0
                self._log("travado, contornando parede (rumo %.0f por 2s)"
                          % self.rumo_graus)
        else:
            self.travado_desde = None

    # -- estados ----------------------------------------------------------
    def _estado_explorar(self, agora):
        """Anda com OBJETIVO — todo movimento tem um motivo:
        (1) contorno de parede, (2) ir ate o ultimo inimigo
        visto (ate 8 s atras, para farmar onde ha inimigos),
        (3) seguir a rota leste (153) para Keth. Nunca andar
        sem rumo: sem inimigo e sem rota, o piloto PARA em vez
        de vagar (nao e mouse jiggler)."""
        if agora < self.rumo_parede_ate:
            ang = self.rumo_graus
            motivo = "desvio de parede"
        elif (self.ult_inimigo_ang is not None
                and agora - self.ult_inimigo_quando < 8):
            ang = self.ult_inimigo_ang
            motivo = "ultimo inimigo"
        else:
            ang = self._rumo_exploracao(agora)
            motivo = "rota leste p/ Keth"
        # v2.1: forca 21000-26000 (era 16000-20000, +30%) — passos
        # mais longos e rapidos, sem perder a precisao (a mira e
        # o ataque continuam iguais).
        mag = self.rnd.randint(FORCA_EXPLORAR_MIN, FORCA_EXPLORAR_MAX)
        self._andar_para(ang, mag)
        self.rx = self.ry = 0
        return "explorando (rumo %.0f, %s)" % (ang, motivo)

    def _estado_aproximar(self, agora, inx, iny, indist):
        """Aproxima MIRANDO: analogico esquerdo para o inimigo,
        analogico direito tambem para o inimigo (o v1 andava com o
        direito em zero e so mirava ao chegar). Velocidade cai
        conforme chega perto — nao atropela o inimigo."""
        self._mirar(inx, iny)
        # v2.1: aproximacao mais rapida (era 20000/17000/13000),
        # ainda freando perto para nao atropelar o inimigo.
        if indist > 400:
            mag = 22000
        elif indist > 280:
            mag = 19000
        else:
            mag = 16000
        self._andar_direcao(inx - 720, iny - 450, mag)
        return "aproximando (%d px)" % indist

    def _estado_atacar(self, agora, inx, iny, indist):
        """Pulsos curtos com re-checagem: Y (prepara atordoamento)
        -> RB (detona) -> X (x2). Cada pulso dura 120 ms; entre
        pulsos ha 30 ms de folga. Se o inimigo sumir, o estado
        troca no proximo tick e o ataque PARA na hora (o v1
        completava a rotacao inteira batendo no vazio)."""
        self._mirar(inx, iny)
        self._parar_andar()  # parado antes de atacar (v1 andava + batia)
        passos = [(B_Y, "Y"), (B_RB, "RB"), (B_X, "X"), (B_X, "X")]
        if self.mana_suave < 0.15:
            passos = [(B_RB, "RB"), (B_X, "X"), (B_X, "X")]  # sem Y: sem mana
        if agora >= self.ataque_pausa_ate and agora >= self.ataque_ate:
            if self.ataque_passo >= len(passos):
                self.ataque_passo = 0
            self.ataque_ate = agora + 0.12
            self.ataque_pausa_ate = self.ataque_ate + 0.02  # v2.1: era 0.03
            self.inimigos_atacados += 1
        if agora < self.ataque_ate:
            cod, nome = passos[self.ataque_passo % len(passos)]
            self._ataque_botao = cod
            self._ataque_nome = nome
            return ("atacando %s (inimigo a %d px)"
                    % (nome, indist)), cod, 0, 0
        self.ataque_passo += 1
        if self.hp_suave < 0.60:
            # HP medio: bloqueia entre os golpes (RT rapido)
            return "atacando + bloqueando", 0, 0, 255
        return "atacando (pausa)", 0, 0, 0

    def _estado_recuo(self, agora, achou, inx, iny, tomando_dano):
        """Recuo LONGO em fases, mas NAO-BLOQUEANTE: cada tick
        re-le a tela e pode sair do recuo se o HP recuperar, ou
        entrar em FUGA se piorar. Fase 0: LB p/ longe (0,35 s).
        Fase 1: RT bloqueando (0,6 s). Fase 2: caminhada p/ longe.
        Recua PARA TRAS (longe do inimigo), nunca p/ frente."""
        if achou:
            dx, dy = 720 - inx, 450 - iny
        else:
            # Sem inimigo visivel: volta p/ o terreno ja limpo
            # (direcao oposta a rota).
            a = math.radians(ROTA_RUMO_GRAUS + 180)
            dx, dy = math.cos(a), math.sin(a)
        n = max(1.0, math.hypot(dx, dy))
        ux, uy = dx / n, dy / n
        fase = getattr(self, "_retreat_fase", 0)
        if agora >= getattr(self, "_retreat_ate", 0):
            fase += 1
            self._retreat_fase = fase
            self._retreat_ate = agora + (0.6 if fase == 1 else 1.0)
        if fase == 0:
            self._andar_direcao(ux, uy, 20000)
            self._mirar(inx, iny) if achou else None
            return "recuando: LB p/ longe", B_LB, 0, 0
        if fase == 1:
            self._parar_andar()
            return "recuando: RT bloqueando", 0, 0, 255
        # Fase 2: caminhada p/ longe; sai antes se recuperar.
        if self.hp_suave > 0.75 and not tomando_dano:
            self._trocar_estado("EXPLORE")
            return "recuo ok, voltando a explorar", 0, 0, 0
        self._andar_direcao(ux, uy, 17000)
        if agora >= self.estado_ate:
            self._trocar_estado("EXPLORE")
        return "recuando: afastando", 0, 0, 0

    def _estado_recuperar(self, agora, tomando_dano):
        """Parado, sem tomar dano: deixa o escudo de energia
        recarregar sozinho. Qualquer dano interrompe na hora."""
        self._parar_andar()
        self.rx = self.ry = 0
        if tomando_dano or agora >= self.estado_ate:
            self._trocar_estado("EXPLORE")
        return "recuperando escudo (parado)"

    def _estado_fuga(self, agora, achou, inx, iny):
        """HP < 28%: corre p/ o checkpoint (direcao oposta a rota)
        por 2 s. Se continuar < 25%, o loop principal para."""
        a = math.radians(ROTA_RUMO_GRAUS + 180)
        self._andar_para(math.degrees(a), 20000)
        self.rx = self.ry = 0
        if agora >= self.estado_ate:
            self._trocar_estado("EXPLORE")
        return "FUGA p/ checkpoint", 0, 0, 0


# --------------------------------------------------------------------------
# Modos de teste + interface
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--benchmark", action="store_true",
                    help="mede visao+decisao por 200 ticks, sem jogar")
    ap.add_argument("--observar", type=int, default=0)
    ap.add_argument("--rodar", type=int, default=0)
    args = ap.parse_args()

    _cli_log = None
    if args.selftest or args.benchmark or args.observar > 0 or args.rodar > 0:
        # No .exe onefile, __file__ aponta p/ a pasta temporaria _MEI
        # (apagada ao sair) — o log sumia. No executavel, gravar ao
        # lado do .exe (sys.executable); no .py, ao lado do fonte.
        if getattr(sys, "frozen", False):
            _base = os.path.dirname(sys.executable)
        else:
            _base = os.path.dirname(os.path.abspath(__file__))
        try:
            _cli_log = open(os.path.join(
                _base, "piloto-v2-cli-log.txt"), "a", encoding="utf-8")
            _cli_log.write("\n=== v2 %s selftest=%s benchmark=%s "
                           "observar=%s rodar=%s ===\n"
                           % (time.strftime("%d/%m %H:%M:%S"), args.selftest,
                              args.benchmark, args.observar, args.rodar))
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
        print("v2 selftest: parando o feeder persistente antes de plugar "
              "(evita erro 87)...")
        parar_feeder_persistente()
        time.sleep(2)
        print("v2 selftest: plugando controle virtual...")
        pad = VigemPad()
        try:
            pad.plug()
            print("v2 selftest: controle plugado OK")
            tela = TelaRapida()
            for i in range(3):
                img = tela.grab()
                hp, mana, fv, fm = tela.ler_vida_mana(img)
                achou, cx, cy, dist, ar = tela.detectar_inimigo(img)
                print("v2 selftest: leitura %d HP=%.2f mana=%.2f inimigo=%s "
                      "(%d,%d dist=%d) orbes_validos=%s em_jogo=%s tela=%dx%d"
                      % (i + 1, hp, mana, achou, cx, cy, dist,
                         tela.orbes_validos(fv, fm), jogo_em_primeiro_plano(),
                         tela.w, tela.h))
                pad.submit(0, 0, 0, 0, 0, 0, 0)
                time.sleep(0.3)
            print("v2 selftest: OK")
            return 0
        except Exception as e:
            import traceback
            traceback.print_exc()
            print("v2 selftest: FALHOU: %s" % e)
            return 1
        finally:
            pad.unplug()
            reiniciar_feeder_persistente()
            print("v2 selftest: feeder persistente reiniciado")

    if args.benchmark:
        print("v2 benchmark: 200 ticks de visao (grab + orbes + inimigo "
              "+ bordas), sem jogar...")
        try:
            tela = TelaRapida()
        except Exception as e:
            print("v2 benchmark: FALHOU (sem visao): %s" % e)
            return 1
        tempos = []
        for _ in range(200):
            t0 = time.perf_counter()
            img = tela.grab()
            tela.ler_vida_mana(img)
            tela.detectar_inimigo(img)
            tela.borda_mini(img)
            tela.ler_minimapa(img)  # v2.1: leitura de orientacao
            tempos.append((time.perf_counter() - t0) * 1000)
        tempos.sort()
        print("v2 benchmark: media=%.1f ms p50=%.1f ms p95=%.1f ms "
              "pior=%.1f ms (meta: p95 <= 50 ms)"
              % (sum(tempos) / len(tempos), tempos[100], tempos[190],
                 tempos[-1]))
        return 0

    def _status_economico(prefixo):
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
        piloto = PilotoV2(print, _status_economico("v2 observar"),
                          observar=True)
        t = threading.Thread(target=piloto.rodar, daemon=True)
        t.start()
        time.sleep(args.observar)
        piloto.parar.set()
        t.join(timeout=10)
        print("v2 observar: fim")
        return 0

    if args.rodar > 0:
        print("v2 rodar: piloto LIGADO por %d s (ViGEm)" % args.rodar)
        piloto = PilotoV2(print, _status_economico("v2 rodar"),
                          observar=False)
        piloto.max_min = max(1, args.rodar // 60 + 1)
        t = threading.Thread(target=piloto.rodar, daemon=True)
        t.start()
        time.sleep(args.rodar)
        piloto.parar.set()
        t.join(timeout=15)
        print("v2 rodar: fim (piloto parado, controle desplugado = jogo "
              "pausado)")
        return 0

    import tkinter as tk
    from tkinter import scrolledtext

    root = tk.Tk()
    root.title("Muse Piloto v2 — Path of Exile 2 (Darkmaister)")
    root.geometry("560x520")
    root.resizable(False, False)

    estado = {"piloto": None, "thread": None,
              "observar": tk.BooleanVar(value=False)}

    lbl_vida = tk.Label(root, text="Vida: —", font=("Segoe UI", 13, "bold"))
    lbl_vida.pack(pady=(12, 0))
    lbl_mana = tk.Label(root, text="Mana: —", font=("Segoe UI", 13))
    lbl_mana.pack()
    lbl_acao = tk.Label(root, text="Ação: parado", font=("Segoe UI", 12))
    lbl_acao.pack()
    lbl_inimigo = tk.Label(root, text="Inimigo visível: —",
                           font=("Segoe UI", 12))
    lbl_inimigo.pack(pady=(0, 8))
    lbl_info = tk.Label(
        root, text="v2: tick 50 ms • sem gravacao • ViGEm • frasco vida 85%",
        font=("Segoe UI", 10), fg="gray")
    lbl_info.pack(pady=(0, 4))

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
        p = PilotoV2(log, status, observar=estado["observar"].get())
        estado["piloto"] = p
        t = threading.Thread(target=p.rodar, daemon=True)
        estado["thread"] = t
        t.start()
        log("piloto v2 LIGADO" + (" (modo observar)" if p.observar else ""))

    def parar():
        p = estado["piloto"]
        if p:
            p.parar.set()
            log("parando... (controle desplugado = jogo pausa)")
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
    tk.Checkbutton(
        root, text="Só observar (não move nem ataca — seguro p/ testar)",
        variable=estado["observar"]).pack()
    tk.Label(root, text="Máx. 30 min por rodada • Para se a vida ficar "
             "crítica • Só ataca com inimigo visível e de perto • "
             "Ao parar, despluga e o jogo pausa",
             font=("Segoe UI", 9), fg="gray").pack(pady=(6, 0))
    root.bind("<F12>", lambda e: parar())
    log("Pronto. Abra o PoE 2 (modo Controle, Xbox Controller #1) e "
        "clique em LIGAR.")
    root.protocol("WM_DELETE_WINDOW",
                  lambda: (parar(), root.after(400, root.destroy)))
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
