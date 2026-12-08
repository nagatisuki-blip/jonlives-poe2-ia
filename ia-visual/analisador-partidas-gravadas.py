"""
ANALISADOR DE PARTIDAS GRAVADAS — PoE 2 (offline, so estudo)
=============================================================
Analisa um video gravado de uma partida e aponta erros com
timestamp. NUNCA toca no jogo online: le apenas o arquivo de
video e escreve um relatorio JSON.

Detectores (visao classica, mesmas formulas da IA visual ao vivo):
  - HP/mana pelos orbes (mesmos crops e mascaras da IA; o video da
    rodada 8 e 1280x720 — os crops de 1440x900 sao reescalados).
  - HP validado contra o texto "Vida X/652" (OCR, se disponivel:
    pytesseract ou rapidocr; sem OCR, a validacao e pulada e o
    relatorio diz isso — o HP do orbe segue valendo).
  - Chefe: barra larga vermelha no topo da tela.
  - Barras de inimigos: corridas vermelhas horizontais no campo.
  - Painel/inventario aberto: orbes somem (HP~0 e mana~0) com o
    mundo claro — a assinatura exata da rodada 17 (08/12/2026).
  - Parado/travado: diferenca de quadro no campo INTEIRO + no
    minimapa. O detector antigo (so bordas) falha em canto escuro:
    la as bordas sao escuras e uniformes e o diff vai a ~0 mesmo
    andando; o minimapa continua rolando quando o personagem anda,
    entao travado so vale quando campo E minimapa estao parados.

Regras que o analisador cobra (erros da rodada 17):
  - NUNCA abrir inventario com HP baixo (<70%) ou chefe perto.
  - HP < 25% por mais de 3 s sem recuar = vida baixa.
  - Parado por mais de 5 s sem painel aberto = travado.
  - Chefe ativo + HP caindo rapido = rajada (recuar).

YOLOv8n (ultralytics) e OPCIONAL e so informativo: o modelo
generico so reconhece classes COCO (person, etc.) — NAO reconhece
barra de vida, inimigo ou chefe de PoE 2. A deteccao util aqui e
a visao classica acima; o YOLO nao decide nada.

Uso:
  python analisador-partidas-gravadas.py <video.mp4> [--amostra N]
  (sem argumento, pergunta o caminho)
"""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

try:
    from ultralytics import YOLO
except Exception:  # ultralytics ausente: o analisador segue sem YOLO
    YOLO = None

# ------------------------------------------------------------------
# Geometria: a IA ve em 1440x900; o video da rodada 8 e 1280x720.
# Tudo e reescalado por (w/1440, h/900).
# ------------------------------------------------------------------
REF_W, REF_H = 1440.0, 900.0
HP_MAX = 652  # Vida maxima do Darkmaister (validar contra o OCR)


def _sx(w):
    return w / REF_W


def _sy(h):
    return h / REF_H


def ler_orbes(frame):
    """HP/mana pelos orbes — mesmas mascaras da IA visual."""
    h, w = frame.shape[:2]
    kx, ky = _sx(w), _sy(h)
    hp_crop = frame[int(690 * ky):int(860 * ky):3, int(60 * kx):int(215 * kx):3]
    b, g, r = hp_crop[:, :, 0], hp_crop[:, :, 1], hp_crop[:, :, 2]
    frac_v = float(np.mean((r > 120) & (g < 90) & (b < 90)))
    hp = max(0.0, min(1.0, (frac_v - 0.016) / 0.164))
    mn_crop = frame[int(690 * ky):int(860 * ky):3,
                    int(1225 * kx):int(1385 * kx):3]
    b2, g2, r2 = mn_crop[:, :, 0], mn_crop[:, :, 1], mn_crop[:, :, 2]
    frac_m = float(np.mean((b2 > 110) & (r2 < 100) & (g2 < 150)))
    mana = max(0.0, min(1.0, (frac_m - 0.016) / 0.27))
    return hp, mana


def _ocr_vida(frame):
    """Le 'Vida X/652' no canto inferior esquerdo. Devolve (x, 652)
    ou None se nao houver OCR disponivel ou nao ler. Tenta
    pytesseract, depois rapidocr; sem nenhum, retorna None."""
    h, w = frame.shape[:2]
    kx, ky = _sx(w), _sy(h)
    # A linha "Vida" fica ACIMA da linha "Escudo": medir no video da
    # rodada 8 mostrou Vida em y520-545 (720p) e Escudo em y545-560 —
    # o crop antigo pegava o Escudo e validava o HP contra 113.
    x0, x1 = int(20 * kx), int(170 * kx)
    y0, y1 = int(648 * ky), int(700 * ky)
    crop = frame[y0:y1, x0:x1]
    if crop.size == 0:
        return None
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray, None, fx=3, fy=3,
                      interpolation=cv2.INTER_CUBIC)
    _, bw = cv2.threshold(gray, 150, 255, cv2.THRESH_BINARY)
    texto = None
    try:
        import pytesseract
        texto = pytesseract.image_to_string(
            bw, config="--psm 7 -c tessedit_char_whitelist=0123456789/Vida")
    except Exception:
        pass
    if not texto:
        try:
            from rapidocr_onnxruntime import RapidOCR
            eng = RapidOCR()
            res, _ = eng(bw)
            if res:
                texto = " ".join(t for _, t, _ in res)
        except Exception:
            pass
    if not texto:
        return None
    import re
    # Preferir o par que vem DEPOIS da palavra "Vida" — o crop pode
    # pegar a linha "Escudo" junto e o 1o N/N seria o escudo (113).
    m = re.search(r"Vida[^0-9]*(\d{1,4})\s*/\s*(\d{1,4})", texto)
    if not m:
        m = re.search(r"(\d{1,4})\s*/\s*(\d{1,4})", texto)
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


def tem_chefe(frame):
    """Barra larga do chefe no topo: corrida vermelha horizontal."""
    h, w = frame.shape[:2]
    kx, ky = _sx(w), _sy(h)
    faixa = frame[int(5 * ky):int(35 * ky), int(400 * kx):int(1040 * kx)]
    b, g, r = faixa[:, :, 0], faixa[:, :, 1], faixa[:, :, 2]
    masc = (r > 120) & (g < 90) & (b < 90)
    # chefe = linha com muitos pixels vermelhos seguidos
    por_linha = masc.mean(axis=1)
    return bool((por_linha > 0.25).any())


def contar_barras(frame):
    """Barras de vida de inimigos no campo (aproximacao): pixels
    vermelhos em corridas horizontais finas fora da UI."""
    h, w = frame.shape[:2]
    kx, ky = _sx(w), _sy(h)
    campo = frame[int(150 * ky):int(700 * ky), int(200 * kx):int(1200 * kx)]
    b, g, r = campo[:, :, 0], campo[:, :, 1], campo[:, :, 2]
    masc = ((r > 130) & (g < 100) & (b < 100)).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(masc, 8)
    barras = 0
    for i in range(1, n):
        x, y, ww, hh, area = stats[i]
        # barra real: larga, fina, preenchida (mesmo criterio da IA)
        if 18 <= ww <= 60 and 2 <= hh <= 7 and area >= ww * hh * 0.5:
            barras += 1
    return barras


def painel_aberto(frame):
    """Painel/inventario aberto: orbes somem com o mundo claro.
    Assinatura da rodada 17: HP~0 e mana~0 mas a tela nao e
    loading (media geral alta)."""
    hp, mana = ler_orbes(frame)
    if hp > 0.02 or mana > 0.05:
        return False
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    return float(np.mean(gray)) > 40.0


DICAS = {
    "vida_baixa": "Vida abaixo de 25% por mais de 3 s sem recuar — "
                  "deveria ter recuado e bebido o frasco mais cedo.",
    "muitos_inimigos": "3+ inimigos ao redor — usar habilidade de area "
                       "(Pancada Giratoria) em vez de ataque unico.",
    "perto_do_chefe": "Chefe ativo — cuidado com as rajadas; manter "
                      "distancia e recuar apos cada combo.",
    "rajada_chefe": "Rajada do chefe: HP caiu mais de 20% em 2 s — "
                    "recuar com escudo (RT) e frasco.",
    "inventario_inseguro": "ERRO: painel/inventario aberto com HP baixo "
                           "ou chefe perto — nunca abrir painel em "
                           "combate (rodada 17: o inventario sequestrou "
                           "a viagem e zerou a leitura de HP).",
    "parado": "Parado/travado por mais de 5 s sem painel aberto — o "
              "detector usa campo + minimapa (o de bordas sozinho "
              "falha em canto escuro).",
    "hp_suspeito": "HP do orbe diverge do texto 'Vida X/652' — leitura "
                   "de HP suspeita neste trecho.",
}


def analisar_quadro(frame, tempo, estado, yolo=None):
    """Um quadro -> lista de (tempo, codigo, detalhe). `estado`
    carrega o historico entre quadros (hp anterior, timers)."""
    h, w = frame.shape[:2]
    hp, mana = ler_orbes(frame)
    chefe = tem_chefe(frame)
    barras = contar_barras(frame)
    painel = painel_aberto(frame)
    dicas = []

    # --- vida baixa sustentada ---
    if hp < 0.25 and not painel:
        if estado["vida_baixa_desde"] is None:
            estado["vida_baixa_desde"] = tempo
        elif tempo - estado["vida_baixa_desde"] > 3.0 \
                and not estado["vida_baixa_aviso"]:
            estado["vida_baixa_aviso"] = True
            dicas.append(("vida_baixa", f"HP {hp:.0%}"))
    else:
        estado["vida_baixa_desde"] = None
        estado["vida_baixa_aviso"] = False

    # --- rajada do chefe: queda brusca de HP ---
    if estado["hp_ant"] is not None and chefe:
        queda = estado["hp_ant"] - hp
        if queda >= 0.20 and tempo - estado.get("ult_rajada", -99) > 5:
            estado["ult_rajada"] = tempo
            dicas.append(("rajada_chefe", f"HP {estado['hp_ant']:.0%} -> {hp:.0%}"))
    if not painel:
        estado["hp_ant"] = hp

    # --- muitos inimigos ---
    if barras >= 3 and tempo - estado.get("ult_grupo", -99) > 10:
        estado["ult_grupo"] = tempo
        dicas.append(("muitos_inimigos", f"{barras} barras no campo"))

    # --- chefe aparece ---
    if chefe and not estado["chefe_ativo"]:
        estado["chefe_ativo"] = True
        dicas.append(("perto_do_chefe", "barra do chefe no topo"))
    elif not chefe:
        estado["chefe_ativo"] = False

    # --- painel/inventario inseguro: abriu com HP baixo ou chefe perto ---
    # HP "antes" = o MAIOR HP dos ~3 s antes de abrir (o ultimo quadro
    # antes do painel ja pode ter o orbe escondido e ler 0).
    if painel and not estado["painel_ativo"]:
        estado["painel_ativo"] = True
        hp_antes = max(estado.get("hp_hist") or [1.0])
        if hp_antes < 0.70 or estado["chefe_ativo"]:
            dicas.append(("inventario_inseguro",
                          f"HP antes {hp_antes:.0%}, chefe={estado['chefe_ativo']}"))
    elif not painel:
        estado["painel_ativo"] = False
        estado["hp_hist"] = (estado.get("hp_hist") or [])[-9:] + [hp]

    # --- parado: campo E minimapa sem mudar por 5 s ---
    if estado["frame_ant"] is not None and not painel:
        dif_campo = cv2.absdiff(
            cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY),
            estado["frame_ant"]).mean()
        mm = frame[int(0.03 * h):int(0.28 * h), int(0.78 * w):w]
        mm_ant = estado["mm_ant"]
        dif_mm = cv2.absdiff(
            cv2.cvtColor(mm, cv2.COLOR_BGR2GRAY), mm_ant).mean() \
            if mm_ant is not None else 99.0
        parado = dif_campo < 1.5 and dif_mm < 1.5
        if parado:
            if estado["parado_desde"] is None:
                estado["parado_desde"] = tempo
            elif tempo - estado["parado_desde"] > 5.0 \
                    and not estado["parado_aviso"]:
                estado["parado_aviso"] = True
                dicas.append(("parado",
                              f"campo {dif_campo:.2f} minimapa {dif_mm:.2f}"))
        else:
            estado["parado_desde"] = None
            estado["parado_aviso"] = False
    estado["frame_ant"] = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    mm_now = frame[int(0.03 * h):int(0.28 * h), int(0.78 * w):w]
    estado["mm_ant"] = cv2.cvtColor(mm_now, cv2.COLOR_BGR2GRAY)

    # --- validacao do HP contra "Vida X/652" (1x a cada 30 s) ---
    if tempo - estado.get("ult_ocr", -99) > 30:
        estado["ult_ocr"] = tempo
        ocr = _ocr_vida(frame)
        if ocr is not None:
            estado["ocr_ok"] = True
            vida_txt, max_txt = ocr
            hp_txt = vida_txt / max_txt if max_txt else 0
            # Limiar 15%: o video 720p e um downscale do 1440x900 e o
            # orbe perde ~10% de vermelho na reducao (t=0.3: orbe 87%
            # x texto 100%). Acima de 15% e divergencia de verdade.
            if abs(hp_txt - hp) > 0.15 and not painel:
                dicas.append(("hp_suspeito",
                              f"orbe {hp:.0%} x texto {vida_txt}/{max_txt}"))

    # --- YOLO generico (so informativo; COCO nao tem PoE) ---
    if yolo is not None:
        try:
            res = yolo(cv2.resize(frame, (640, 360)),
                       conf=0.6, verbose=False)[0]
            nomes = sorted({yolo.names[int(c)] for c in res.boxes.cls}) \
                if len(res.boxes) else []
            if nomes and tempo - estado.get("ult_yolo", -99) > 30:
                estado["ult_yolo"] = tempo
                dicas.append(("yolo_info",
                              "COCO: " + ",".join(nomes) +
                              " (generico — nao e deteccao de PoE)"))
        except Exception:
            pass

    return [(tempo, cod, DICAS.get(cod, cod) + f" [{det}]")
            for cod, det in dicas]


def _novo_estado():
    return {"vida_baixa_desde": None, "vida_baixa_aviso": False,
            "hp_ant": None, "ult_rajada": -99, "ult_grupo": -99,
            "chefe_ativo": False, "painel_ativo": False,
            "hp_hist": [], "frame_ant": None, "mm_ant": None,
            "parado_desde": None, "parado_aviso": False,
            "ult_ocr": -99, "ocr_ok": False, "ult_yolo": -99}


def analisar_video(caminho_video, amostra=5, usar_yolo=False):
    print(f"\nVideo: {caminho_video}")
    cap = cv2.VideoCapture(str(caminho_video))
    if not cap.isOpened():
        print("Nao foi possivel abrir o video!")
        return []
    fps = cap.get(cv2.CAP_PROP_FPS) or 15.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    print(f"FPS: {fps:.1f} | quadros: {total} | amostra: 1 a cada {amostra}")
    yolo = None
    if usar_yolo and YOLO is not None:
        try:
            yolo = YOLO("yolov8n.pt")
            print("YOLOv8n carregado (COCO generico — so informativo).")
        except Exception as e:
            print(f"YOLO indisponivel ({e}) — seguindo so com visao classica.")
    elif usar_yolo:
        print("ultralytics nao instalado — seguindo so com visao classica.")
    estado = _novo_estado()
    historico = []
    n = 0
    while True:
        ok, quadro = cap.read()
        if not ok:
            break
        n += 1
        tempo = n / fps
        if n % amostra != 0:
            continue
        for tempo_d, cod, dica in analisar_quadro(quadro, tempo, estado, yolo):
            minuto, segundo = int(tempo_d // 60), int(tempo_d % 60)
            print(f"{minuto:02d}:{segundo:02d} [{cod}] {dica}")
            historico.append({"tempo": round(tempo_d, 1), "codigo": cod,
                              "dica": dica})
        if n % 300 == 0:
            print(f"\rProgresso: {100.0 * n / max(total, 1):.1f}%", end="")
    cap.release()
    saida = Path(caminho_video).with_suffix("").parent / (
        f"relatorio_{Path(caminho_video).stem}_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    saida.write_text(json.dumps({
        "video": str(caminho_video), "fps": fps, "quadros": total,
        "ocr_disponivel": estado["ocr_ok"],
        "dicas": historico,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n\nAnalise concluida: {len(historico)} dicas.")
    print(f"Relatorio: {saida}")
    if not estado["ocr_ok"]:
        print("OCR 'Vida X/652' indisponivel (sem pytesseract/rapidocr) — "
              "a validacao do HP foi pulada; o HP do orbe segue valendo.")
    return historico


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("video", nargs="?", help="caminho do video .mp4")
    ap.add_argument("--amostra", type=int, default=5,
                    help="analisar 1 quadro a cada N (padrao 5)")
    ap.add_argument("--yolo", action="store_true",
                    help="ligar o YOLOv8n generico (so informativo)")
    args = ap.parse_args()
    caminho = args.video or input("\nDigite o caminho do video: ").strip()
    analisar_video(caminho, amostra=args.amostra, usar_yolo=args.yolo)
