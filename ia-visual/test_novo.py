"""Testes da IA visual PoE 2 (sem jogo, sem cv2 real).

Cobre: validacao de barra (pedra x barra), estabilidade de posicao,
fuga de canto, REVIDAR, foco no combo, equipar (incl. View->mapa,
tecla I + mouse virtual), confirmacao de pickup, config editavel,
cooldown de frasco (precisao), parede em 2 frames, sensores,
mouse virtual, memoria de mapa e hp_min.
Roda com stubs (cv2/mss/tkinter/ctypes.windll/pynput ausentes).
"""
import sys, types, time, json, math, tempfile
from pathlib import Path

fails = []

# ---------- stubs ----------
cv2 = types.ModuleType("cv2")
class _Ocl:
    @staticmethod
    def haveOpenCL(): return False
    @staticmethod
    def setUseOpenCL(v): pass
    @staticmethod
    def useOpenCL(): return False
cv2.ocl = _Ocl
cv2.UMat = lambda x: x
cv2.COLOR_BGR2GRAY = 6
cv2.INTER_AREA = 3
cv2.INTER_NEAREST = 0
cv2.THRESH_BINARY = 0
cv2.RETR_EXTERNAL = 0
cv2.CHAIN_APPROX_SIMPLE = 0
for _n in ("cvtColor", "inRange", "countNonZero", "resize", "absdiff",
           "threshold", "bitwise_and", "findContours",
           "connectedComponentsWithStats"):
    setattr(cv2, _n, lambda *a, **k: None)
sys.modules["cv2"] = cv2

mss = types.ModuleType("mss")
class _Mon:
    monitors = [{}, {"left": 0, "top": 0, "width": 1440, "height": 900}]
    def grab(self, mon): return bytes(1440 * 900 * 4)
mss.mss = lambda: _Mon()
mss.MSS = lambda: _Mon()
sys.modules["mss"] = mss

tk = types.ModuleType("tkinter")
class _Var:
    def __init__(self, value=""): self._v = value
    def set(self, v): self._v = v
    def get(self): return self._v
class _Lbl:
    def __init__(self, *a, **k): pass
    def pack(self, *a, **k): pass
class _Tk:
    def __init__(self): pass
    def overrideredirect(self, *a): pass
    def attributes(self, *a): pass
    def geometry(self, *a): pass
    def configure(self, *a, **k): pass
    def winfo_id(self): return 0
    def update_idletasks(self): pass
    def update(self): pass
    def destroy(self): pass
tk.Tk = _Tk
tk.StringVar = _Var
tk.Label = _Lbl
sys.modules["tkinter"] = tk

import ctypes
class _User32:
    def GetWindowLongW(self, *a): return 0
    def SetWindowLongW(self, *a): return 0
    def GetForegroundWindow(self): return 0
    def IsWindowVisible(self, *a): return False
    def EnumWindows(self, *a): return True
    def GetWindowTextW(self, *a): return 0
    def GetWindowThreadProcessId(self, *a): return 0
    def SetForegroundWindow(self, *a): return True
ctypes.windll = types.SimpleNamespace(user32=_User32())

# ---------- carrega o modulo ----------
import importlib.util
spec = importlib.util.spec_from_file_location(
    "ia_visual", "/home/hatch/workspace/pc-access/ia-visual-poe2.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
# movimento: nao escrever no caminho do Windows; usa tmp
mod.MOVIMENTO_ARQ = Path(tempfile.gettempdir()) / "test-movimento.json"
if mod.MOVIMENTO_ARQ.exists():
    mod.MOVIMENTO_ARQ.unlink()


def check(nome, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + nome + (" | " + str(extra) if extra else ""))
    if not cond:
        fails.append(nome)


def nova_ia():
    ia = mod.IAVisual("jogar", 600, (-19000, 4000))
    ia.inicio = time.time() - 60
    # humanizacao DESLIGADA por padrao nos testes (o nucleo tem que
    # ser deterministico): reacao 0, hesitacao 0, variacao 0, desvio 0,
    # sequencias desligadas. Os testes da secao 30 ligam cada um para
    # verificar o comportamento.
    ia.cfg["execucao"]["tempo_reacao_max_ms"] = 0
    ia.cfg["execucao"]["hesitacao_prob"] = 0.0
    ia.cfg["execucao"]["variacao_aproximar_graus"] = 0
    ia.cfg["execucao"]["desvio_alvo_px"] = 0
    ia.cfg["execucao"]["sequencias_variaveis"] = False
    return ia


def visao(hp=0.97, mana=0.9, ini=None, chefe=False, borda=20.0, parede=False,
          item=None, dialogo=False, tela_pausa=False, inv=False, cel=None,
          req=False, hostil=None, n_barras=0, grupo_xy=None, item_chao=None,
          inventario_itens=None, prompt=None, pontos=False, mm_azul=None,
          mm_vermelho=None, dialogo_painel=None):
    return {"hp": hp, "mana": mana, "hp_raw": hp, "inimigo": ini,
            "chefe": chefe, "dialogo": dialogo, "instancia": False,
            "dialogo_painel": (dialogo if dialogo_painel is None
                               else dialogo_painel),
            "pausado": False, "menu_aberto": False, "sem_controle": False,
            "borda_diff": borda, "borda_esq": 20.0, "borda_dir": 20.0,
            "parede_frente": parede, "abertura": [(100.0, (19000, 0))],
            "item_unico": item, "item_chao": item_chao,
            "itens_chao": ([item_chao] if item_chao else []),
            "inventario_itens": inventario_itens or [],
            "opcoes_npc": 0, "loja_aberta": False,
            "pontos_passivos": pontos, "requisito_vermelho": req,
            "painel_personagem": False, "arvore_passiva": False,
            "prompt_falar": prompt is not None, "opcao_loja": False,
            "prompt_interagir": prompt,
            "inventario_aberto": inv, "item_unico_inventario": cel,
            "tela_pausa": tela_pausa, "hostil": hostil,
            "n_barras": n_barras, "grupo_xy": grupo_xy,
            "minimapa_waypoint": mm_azul, "minimapa_marcador": mm_vermelho}


def visao_inv(hp=0.97, ini=None, inv=False, cel=None, req=False, tela_pausa=False, dialogo=False):
    return visao(hp=hp, ini=ini, inv=inv, cel=cel, req=req, tela_pausa=tela_pausa, dialogo=dialogo)


INI = {"x": 890.0, "y": 450.0, "dist": 170.0, "fonte": "barra"}
ITEM = {"x": 800.0, "y": 450.0, "dist": 100.0}

# ---- 1) validar_barra_inimigo: pedra (medido nos prints) x barra real ----
check("pedra w11 h8 fill0.26 rejeitada", not mod.validar_barra_inimigo(11, 8, 23))
check("pedra w9 h9 fill0.48 rejeitada", not mod.validar_barra_inimigo(9, 9, 39))
check("pedra w8 h7 fill0.38 rejeitada", not mod.validar_barra_inimigo(8, 7, 21))
check("barra real w24 h5 fill0.59 aceita", mod.validar_barra_inimigo(24, 5, 71))
check("barra real w27 h2 fill0.98 aceita", mod.validar_barra_inimigo(27, 2, 53))
check("barra real w23 h4 fill0.71 aceita", mod.validar_barra_inimigo(23, 4, 65))
check("barra estreita w14 rejeitada", not mod.validar_barra_inimigo(14, 4, 40))
check("barra grossa h8 rejeitada", not mod.validar_barra_inimigo(30, 8, 200))

# ---- 2) estabilidade de posicao: barra que pula de lugar nao liga ----
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI))
r = ia.decidir(visao(hp=0.97, ini={"x": 500.0, "y": 300.0, "dist": 200.0, "fonte": "barra"}))
check("barra pulando de lugar nao vira hostil", not ia._hostil_estavel_ant, r[0])
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI))
r = ia.decidir(visao(hp=0.97, ini=INI))
check("barra mesma posicao 2x vira hostil", ia._hostil_estavel_ant, r[0])

# ---- 3) fuga de canto: travadas espacadas escalam (janela 60 s) ----
mv = mod.Movimentacao((-19000, 4000))
t0 = time.time()
d1, _, r1 = mv.desviar(t0, (-19000, 4000))
check("1a travada: 90 graus", "90" in r1, r1)
check("1a travada: rumo fixado 12 s", abs(mv.rumo_fuga_ate - (t0 + 12.0)) < 0.5)
d2, _, r2 = mv.desviar(t0 + 20, (-19000, 4000))
check("2a travada: 180 graus + salto LB", "180" in r2 and mv.salto_fuga_pendente, r2)
d3, _, r3 = mv.desviar(t0 + 40, (-19000, 4000))
check("3a travada: 135 graus + salto LB", "135" in r3 and mv.salto_fuga_pendente, r3)
check("3a travada: rumo fixado 60 s (config)", abs(mv.rumo_fuga_ate - (t0 + 40 + 60.0)) < 0.5, mv.rumo_fuga_ate - t0)
# setor punido com escalonamento
mv2 = mod.Movimentacao((-19000, 4000))
mv2.registrar_travada((-19000, 4000), t0)
mv2.registrar_travada((-19000, 4000), t0 + 1)
s = mv2._setor(-19000, 4000)
check("setor punido 60 s apos 2 travadas", abs(mv2.travada_setor_ate[s] - (t0 + 1 + 60.0)) < 0.5)
check("memoria: total do setor = 1", mv2.travadas_total_setor[s] == 1)
mv2.registrar_travada((-19000, 4000), t0 + 2)
mv2.registrar_travada((-19000, 4000), t0 + 3)
check("setor punido 120 s na 2a punicao (escala)", abs(mv2.travada_setor_ate[s] - (t0 + 3 + 120.0)) < 0.5)
mv2.salvar()
mv3 = mod.Movimentacao((-19000, 4000))
check("memoria persiste entre rodadas", mv3.travadas_total_setor[s] == 2 and mv3.punicoes_setor.get(s) == 2)

# ---- 4) REVIDAR: apanhando de inimigo confirmado, bate de volta ----
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.99, ini=INI))  # calibra; 1a leitura da barra
ia.decidir(visao(hp=0.895, ini=INI))  # queda -9,5%; hostil trava (2a leitura)
# FRASCO ANTES DO REVIDAR (08/12/2026 — frasco chefe com teto 90%):
# com hostil perto (<=180 px) o limiar do frasco e 90% e o HP
# (84%) ja esta abaixo ha 2 leituras — o frasco sai primeiro (300 ms)
# e o REVIDAR vem no tick seguinte. Sobrevivencia primeiro, depois o
# contra-ataque (nao e perda do revidar, e a ordem certa).
r = ia.decidir(visao(hp=0.84, ini=INI))
check("REVIDAR: com HP<90% e hostil perto o frasco sai primeiro",
      r[0] == "FRASCO vida", r[0])
r = ia.decidir(visao(hp=0.785, ini=INI))  # queda -5,5% de novo -> dano confirmado
check("REVIDAR dispara sob ataque (HP>=50%)", r[0].startswith("REVIDAR"), r[0])
check("REVIDAR conta no B4", ia.n_revidar >= 1, ia.n_revidar)
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.46, ini=INI))
ia.decidir(visao(hp=0.40, ini=INI))
r = ia.decidir(visao(hp=0.34, ini=INI))
check("REVIDAR nao dispara com HP<50%", not r[0].startswith("REVIDAR"), r[0])
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.99, mana=0.05, ini=INI))
ia.decidir(visao(hp=0.935, mana=0.05, ini=INI))
r = ia.decidir(visao(hp=0.88, mana=0.05, ini=INI))
check("REVIDAR nao dispara sem mana", not r[0].startswith("REVIDAR"), r[0])
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.94, ini=None))
ia.decidir(visao(hp=0.88, ini=None))
r = ia.decidir(visao(hp=0.82, ini=None))
check("REVIDAR nao dispara com dano sem inimigo visivel", not r[0].startswith("REVIDAR"), r[0])

# ---- 5) foco no combo: Y->RB->X->A->B sem interrupcao ----
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
r = ia.decidir(visao(hp=0.97, ini=INI))
check("combo comeca no Y e trava o foco", "COMBO Y" in r[0] and ia._combo_lock, r[0])
r = ia.decidir(visao(hp=0.97, ini=INI, item=ITEM, parede=True))
check("item + parede nao interrompem o combo (RB)", "COMBO RB" in r[0], r[0])
r = ia.decidir(visao(hp=0.97, ini=INI))
check("combo continua no X e mantem o foco", "COMBO X" in r[0] and ia._combo_lock, r[0])
r = ia.decidir(visao(hp=0.97, ini=INI))
check("combo usa o A (ataque basico)", "COMBO A" in r[0] and ia._combo_lock, r[0])
r = ia.decidir(visao(hp=0.97, ini=INI))
check("ciclo termina no B e destrava o foco", "COMBO B" in r[0] and not ia._combo_lock, r[0])
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))  # Y, lock ativo
ia.decidir(visao(hp=0.60, ini=INI))  # rajada -37% num tick (suspeita)
r = ia.decidir(visao(hp=0.60, ini=INI))  # HP continua baixo: confirma
check("rajada forte quebra o foco", not ia._combo_lock and "RAJADA" in r[0], r[0])
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))  # Y
ia.ult_barra_vista = time.time() - 3.0  # sensor sem confirmacao ha 3 s (> 2,5 s)
r = ia.decidir(visao(hp=0.97, ini=None))  # inimigo sumiu
check("inimigo some -> volta a EXPLORAR", "EXPLORAR" in r[0], r[0])

# ---- 6) equipar: grade, navegar, equipar, guardas ----
ia = nova_ia()
ia.equip.unico_para_equipar = True
cel = {"x": 900, "y": 250, "cols": 2, "rows": 2, "grupo": "medio_2x2", "col": 2, "row": 2}
r = ia.equip.equipar_passo(visao_inv(), time.time(), ia.mov, None, ia=ia)
check("equipar: abre com View", r[0] == "EQUIPAR abrir inventario" and r[1][4] == mod.VIEW, r[0])
r = ia.equip.equipar_passo(visao_inv(), time.time(), ia.mov, None, ia=ia)
check("equipar: confirma inventario", r[0] == "EQUIPAR confirmar inventario", r[0])
r = ia.equip.equipar_passo(visao_inv(inv=True, cel=cel), time.time(), ia.mov, None, ia=ia)
check("equipar: achou item 2x2 na grade", r[0] == "EQUIPAR indo ate o item", r[0])
n = 0
while ia.equip.equipar_estado == "navegar" and n < 20:
    r = ia.equip.equipar_passo(visao_inv(inv=True, cel=cel), time.time(), ia.mov, None, ia=ia)
    n += 1
check("equipar: navegou ate a celula", ia.equip.equipar_estado == "verificar", ia.equip.equipar_estado)
r = ia.equip.equipar_passo(visao_inv(inv=True, cel=cel), time.time(), ia.mov, None, ia=ia)
check("equipar: equipa com A", r[0] == "EQUIPAR equipando (A)" and r[1][4] == mod.A, r[0])
r = ia.equip.equipar_passo(visao_inv(inv=True, cel=cel), time.time(), ia.mov, None, ia=ia)
r = ia.equip.equipar_passo(visao_inv(inv=True, cel=cel), time.time(), ia.mov, None, ia=ia)
check("equipar: feito e registrado", ia.equip.equipar_tentado and ia.equip.n_equipar_tentativas == 1, ia.equip.equipar_pendente)
ia = nova_ia(); ia.equip.unico_para_equipar = True
check("equipar: bloqueado com inimigo", ia.equip.equipar_passo(visao_inv(ini=INI), time.time(), ia.mov, INI, ia=ia) is None)
ia = nova_ia(); ia.equip.unico_para_equipar = True
check("equipar: bloqueado HP<70%", ia.equip.equipar_passo(visao_inv(hp=0.5), time.time(), ia.mov, None, ia=ia) is None)
ia = nova_ia(); ia.equip.unico_para_equipar = True
ia.equip.equipar_passo(visao_inv(), time.time(), ia.mov, None, ia=ia)
ia.equip.equipar_passo(visao_inv(), time.time(), ia.mov, None, ia=ia)
cel1 = {"x": 850, "y": 200, "cols": 1, "rows": 1, "grupo": "pequeno_1x1", "col": 1, "row": 1}
ia.equip.equipar_passo(visao_inv(inv=True, cel=cel1), time.time(), ia.mov, None, ia=ia)
while ia.equip.equipar_estado == "navegar":
    ia.equip.equipar_passo(visao_inv(inv=True, cel=cel1), time.time(), ia.mov, None, ia=ia)
r = ia.equip.equipar_passo(visao_inv(inv=True, cel=cel1), time.time(), ia.mov, None, ia=ia)
check("equipar: 1x1 aborta (anel?)", r[0] == "EQUIPAR abortado", r[0])

# ---- 6b) equipar: View abriu mapa -> tecla I + mouse virtual ----
class FakeKB:
    def __init__(self): self.teclas = []
    def press(self, k): self.teclas.append(("press", k))
    def release(self, k): self.teclas.append(("release", k))
class FakeMouse:
    def __init__(self): self.pos = (0, 0); self.cliques = []
    @property
    def position(self): return self.pos
    @position.setter
    def position(self, v): self.pos = v
    def click(self, btn, count=1): self.cliques.append((btn, count))
    def scroll(self, dx, dy): pass
class FakeBtn:
    left = "left"; right = "right"; middle = "middle"

ia = nova_ia()
ia.tecla_ok = True
ia.teclado = FakeKB()
ia.mouse.mouse = FakeMouse()
ia.mouse.Button = FakeBtn
ia.mouse.ativo = True
ia.mouse.comandos = {"mover": True, "clicar": True, "duplo_clique": False,
                     "botao_direito": True, "rolar": False}
ia.equip.unico_para_equipar = True
r = ia.equip.equipar_passo(visao_inv(), time.time(), ia.mov, None, ia=ia)
r = ia.equip.equipar_passo(visao_inv(), time.time(), ia.mov, None, ia=ia)
r = ia.equip.equipar_passo(visao_inv(tela_pausa=True), time.time(), ia.mov, None, ia=ia)
check("equipar: tela pausa -> fecha mapa e tenta tecla I", r[0] == "EQUIPAR fechar mapa (B)" and ia.equip.equipar_estado == "abrir_teclado", r[0])
r = ia.equip.equipar_passo(visao_inv(), time.time(), ia.mov, None, ia=ia)
r = ia.equip.equipar_passo(visao_inv(), time.time(), ia.mov, None, ia=ia)
check("equipar: tecla I pressionada, via mouse", ("press", "i") in ia.teclado.teclas and ia.equip.equipar_via_mouse, ia.teclado.teclas)
r = ia.equip.equipar_passo(visao_inv(inv=True, cel=cel), time.time(), ia.mov, None, ia=ia)
n = 0
while ia.equip.equipar_estado == "navegar" and n < 20:
    ia.equip.equipar_passo(visao_inv(inv=True, cel=cel), time.time(), ia.mov, None, ia=ia)
    n += 1
r = ia.equip.equipar_passo(visao_inv(inv=True, cel=cel), time.time(), ia.mov, None, ia=ia)
check("equipar: via mouse nao aperta A no verificar", r[0] == "EQUIPAR equipando (mouse)", r[0])
r = ia.equip.equipar_passo(visao_inv(inv=True, cel=cel), time.time(), ia.mov, None, ia=ia)
check("equipar: mouse moveu e clicou direito no item",
      ia.mouse.mouse.pos == (900, 250) and ("right", 1) in ia.mouse.mouse.cliques,
      (ia.mouse.mouse.pos, ia.mouse.mouse.cliques))

# ---- 6c) equipar: dialogo no meio aborta ----
ia = nova_ia()
ia.equip.unico_para_equipar = True
ia.equip.equipar_passo(visao_inv(), time.time(), ia.mov, None, ia=ia)
ia.equip.equipar_passo(visao_inv(), time.time(), ia.mov, None, ia=ia)
r = ia.equip.equipar_passo(visao_inv(inv=True, cel=cel, dialogo=True), time.time(), ia.mov, None, ia=ia)
check("equipar: dialogo no meio aborta", r[0] == "EQUIPAR abortado", r[0])

# ---- 7) pickup: A sozinho nao prova; item sumiu 2 s = pego ----
ia = nova_ia()
eq = ia.equip
_t0 = time.time()
r = eq.passo(visao(item={"x": 800.0, "y": 450.0, "dist": 100.0}), _t0, ia.mov, None)
r = eq.passo(visao(item={"x": 805.0, "y": 452.0, "dist": 100.0}), _t0 + 0.5, ia.mov, None)
check("pickup: A apertado mas unico_para_equipar ainda False", r is not None and "pegando" in r[0] and not eq.unico_para_equipar, r[0] if r else None)
check("pickup: aguardando confirmacao", eq.aguardando_pickup is not None)
r = eq.passo(visao(item=None), _t0 + 3.0, ia.mov, None)
check("pickup: item sumiu 2 s -> pego confirmado", eq.unico_para_equipar, eq.unico_para_equipar)
# celula 120 px: posicao tremendo nao zera o contador
ia = nova_ia()
eq = ia.equip
_t0 = time.time()
eq.passo(visao(item={"x": 500.0, "y": 230.0, "dist": 100.0}), _t0, ia.mov, None)
eq.passo(visao(item={"x": 510.0, "y": 235.0, "dist": 100.0}), _t0 + 0.5, ia.mov, None)  # A 1x, celula (4,1)
eq.passo(visao(item={"x": 505.0, "y": 232.0, "dist": 100.0}), _t0 + 4.0, ia.mov, None)  # gap > 2 s: re-confirma
eq.passo(visao(item={"x": 505.0, "y": 232.0, "dist": 100.0}), _t0 + 4.5, ia.mov, None)  # A 2x, mesma celula
check("pickup: mesma celula 120 px conta tentativa 2", eq.tentativas_pegar == 2, eq.tentativas_pegar)

# ---- 8) config editavel ----
cfg0, orig0, alt0 = mod.carregar_config()
check("config: padrao carrega (arquivo existe)", orig0 == "arquivo" and cfg0["sensor"]["barra_w_min"] == 16, orig0)
with tempfile.TemporaryDirectory() as td:
    p = Path(td) / "ia-config.json"
    p.write_text(json.dumps({"sensor": {"barra_w_min": 30, "leituras_confirmar": 3}}), encoding="utf-8")
    mod.CONFIG_ARQUIVO = p
    cfg, orig, alt = mod.carregar_config()
    mod.CONFIG = cfg
    check("config: override muda validacao de barra", not mod.validar_barra_inimigo(24, 5, 71), "w24 < 30")
    check("config: leituras_confirmar=3 lido", cfg["sensor"]["leituras_confirmar"] == 3)
    p.write_text("{json invalido", encoding="utf-8")
    cfg2, orig2, _ = mod.carregar_config()
    check("config: arquivo invalido -> padrao", orig2.startswith("padrao") and cfg2["sensor"]["barra_w_min"] == 16, orig2)
    p.write_text(json.dumps({"sensor": {"barra_w_min": 500}}), encoding="utf-8")
    cfg3, _, _ = mod.carregar_config()
    check("config: valor fora do limite e ajustado (max 40)", cfg3["sensor"]["barra_w_min"] == 40, cfg3["sensor"]["barra_w_min"])
    mod.CONFIG_ARQUIVO = Path("/home/hatch/workspace/pc-access/ia-config.json")
    mod.CONFIG, _, _ = mod.carregar_config()

# ---- 9) precisao: cooldown de frasco (3 s vida / 5 s mana) ----
# (08/12/2026 — guarda anti-spam: fora de combate com HP >= 60% o
# frasco de vida NAO sai; em combate sai como antes.)
ia = nova_ia()
ia.hp_ant_raw = 0.80  # sem queda brusca (rajada beberia o frasco antes)
ia.decidir(visao(hp=0.80, mana=0.9, ini=INI))  # cont vida 1
r = ia.decidir(visao(hp=0.80, mana=0.9, ini=INI))  # cont vida 2 -> frasco
check("frasco vida sai com 2 leituras baixas (em combate)", r[0] == "FRASCO vida", r[0])
ia = nova_ia()
ia.hp_ant_raw = 0.81
ia.decidir(visao(hp=0.81, mana=0.9))  # cont vida 1
r = ia.decidir(visao(hp=0.81, mana=0.9))  # cont vida 2, sem inimigo
check("frasco vida NAO sai fora de combate com HP 81% (anti-spam)",
      r[0] != "FRASCO vida" and ia.ult_frasco_vida == 0.0,
      (r[0], ia.ult_frasco_vida))
ia = nova_ia()
ia.hp_ant_raw = 0.80
ia.decidir(visao(hp=0.80, mana=0.9, ini=INI))
r = ia.decidir(visao(hp=0.80, mana=0.9, ini=INI))
ia.ult_frasco_vida = time.time()
ia.decidir(visao(hp=0.80, mana=0.9, ini=INI))
r = ia.decidir(visao(hp=0.80, mana=0.9, ini=INI))
check("frasco vida respeita cooldown 3 s (precisao)", r[0] != "FRASCO vida", r[0])
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, mana=0.20))
r = ia.decidir(visao(hp=0.97, mana=0.20))
check("frasco mana sai com 2 leituras baixas", r[0] == "FRASCO mana", r[0])
ia.ult_frasco_mana = time.time()
ia.decidir(visao(hp=0.97, mana=0.20))
r = ia.decidir(visao(hp=0.97, mana=0.20))
check("frasco mana respeita cooldown 5 s (precisao)", r[0] != "FRASCO mana", r[0])
# precisao do frasco (Joao, 08/12/2026): HP CAINDO apos beber nao e
# "sem efeito" (o dano superou a cura); so HP PARADO conta como falha
ia = nova_ia()
ia.hp_ant_raw = 0.80
ia.ult_frasco_vida = time.time()  # sem beber de novo no teste
ia.frasco_hp_antes = 0.80
ia.frasco_aguardando_efeito_ate = time.time() - 0.1
ia.decidir(visao(hp=0.75, mana=0.9))  # HP caiu 5% (dano) apos o frasco
check("frasco: HP caindo apos beber nao conta como sem efeito",
      ia.frasco_sem_efeito == 0 and ia.frasco_suprimido_ate == 0.0,
      (ia.frasco_sem_efeito, ia.frasco_suprimido_ate))
ia = nova_ia()
ia.hp_ant_raw = 0.80
for _ in range(3):  # HP parado 3x seguidas = frasco sem efeito de verdade
    ia.ult_frasco_vida = time.time()
    ia.frasco_hp_antes = 0.80
    ia.frasco_aguardando_efeito_ate = time.time() - 0.1
    ia.decidir(visao(hp=0.80, mana=0.9))
check("frasco: HP parado 3x suprime por 60 s",
      ia.frasco_suprimido_ate > time.time(),
      ia.frasco_suprimido_ate)

# ---- 10) precisao: parede em 2 frames (1 frame nao desvia) ----
ia = nova_ia()
r = ia.decidir(visao(parede=True))
check("parede 1 frame nao desvia", "DESVIAR" not in r[0] and ia.cont_parede == 1, r[0])
r = ia.decidir(visao(parede=True))
check("parede 2 frames seguidos desvia", "DESVIAR ANTECIPADO" in r[0], r[0])

# ---- 11) sensores: leitura clara de tudo que a IA percebe ----
ia = nova_ia()
ia.ult_rajada = time.time()
ia.ult_rajada_pct = 0.22
ia.chefe_ativo = True
v = visao(hp=0.30, mana=0.20, ini=INI, chefe=True, parede=True,
          item={"x": 800.0, "y": 450.0, "dist": 178.0}, hostil=True)
s = ia.sensores_texto(v, time.time())
check("sensores: inimigo SIM com distancia", "INI SIM 170px" in s, s)
check("sensores: rajada -22%", "RAJ -22%" in s, s)
check("sensores: parede SIM", "PAR SIM" in s, s)
check("sensores: item 178px", "ITM 178px" in s, s)
check("sensores: HP BAIXO e mana BAIXA", "HP BAIXO" in s and "MN BAIXA" in s, s)
check("sensores: chefe SIM", "CHF SIM" in s, s)
ia2 = nova_ia()
v2 = visao(hp=0.97, mana=0.9)
s2 = ia2.sensores_texto(v2, time.time())
check("sensores: tudo ok quando vazio", "INI nao" in s2 and "CHF nao" in s2 and "ITM nao" in s2, s2)

# ---- 12) mouse virtual: comandos editaveis ----
mv0 = mod.MouseVirtual({"mouse": {"ativado": True, "mover_ms": 400,
                                  "comandos": {"mover": False, "clicar": False,
                                               "duplo_clique": False,
                                               "botao_direito": False,
                                               "rolar": False}}})
check("mouse: sem pynput fica inativo (seguro)", not mv0.ativo)
mv1 = mod.MouseVirtual({"mouse": {"ativado": True, "mover_ms": 10,
                                  "comandos": {"mover": True, "clicar": True,
                                               "duplo_clique": False,
                                               "botao_direito": True,
                                               "rolar": False}}})
mv1.mouse = FakeMouse()
mv1.Button = FakeBtn
mv1.ativo = True
check("mouse: mover em curva ate o ponto", mv1.mover(720, 450) and mv1.mouse.pos == (720, 450), mv1.mouse.pos)
check("mouse: botao direito funciona", mv1.botao_direito() and ("right", 1) in mv1.mouse.cliques)
check("mouse: duplo clique desligado na config nao executa", not mv1.duplo_clique(), "desligado")

# ---- 13) hp_min ignora leitura 0 (frame escuro no inicio) ----
ia = nova_ia()
ia.decidir(visao(hp=0.0))
check("hp_min ignora HP 0 (nao fica 0.0%)", ia.hp_min == 1.0, ia.hp_min)

# ---- 14) latencia do ataque: trava de 2 leituras (medida em ticks) ----
# O tick de visao ao vivo mede ~70 ms (ms_media 69-75 no status.json):
# 2 leituras = ~140 ms, nao segundos. O teste conta as chamadas decidir.
ia = nova_ia()
r1 = ia.decidir(visao(hp=0.97, ini=INI))
check("latencia: 1a leitura nao ataca (trava 1/2)", "COMBO" not in r1[0], r1[0])
r2 = ia.decidir(visao(hp=0.97, ini=INI))
check("latencia: 1o ataque na 2a leitura (~140 ms)", r2[0] == "ATACAR COMBO Y Pancada", r2[0])
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=None))
ia.decidir(visao(hp=0.97, ini=None))
ia.decidir(visao(hp=0.97, ini=INI))  # 1a leitura COM barra
r = ia.decidir(visao(hp=0.97, ini=INI))  # 2a leitura COM barra -> ataca
check("latencia: sem barra antes, 2 leituras travam e atacam", r[0] == "ATACAR COMBO Y Pancada", r[0])

# ---- 15) janela de ataque vs chefe (a causa real da demora) ----
# Antes: rajada -> afastar 4 s renovado a cada rajada (1-2 s) = 0 ataques
# em 2 rodadas (87 s + 81 s). Agora: com HP>=70%, mana>=30%, hostil perto
# e >=1,5 s desde a rajada, abre 1 ciclo e volta a respirar 2 s.
ia = nova_ia()
ia.chefe_ativo = True
ia.chefe_visto_ate = time.time()
ia.decidir(visao(hp=0.97, ini=INI))  # trava 1/2
ia.decidir(visao(hp=0.97, ini=INI))  # Y (combo comeca)
ia.decidir(visao(hp=0.85, ini=INI))  # rajada -12% num tick (suspeita)
r = ia.decidir(visao(hp=0.85, ini=INI))  # confirma: recua na hora
check("chefe: rajada recua na hora (confirmada no 2o tick)", r[0] == "RAJADA CHEFE recuar", r[0])
r = ia.decidir(visao(hp=0.95, ini=INI))  # <0,8 s desde a rajada
check("chefe: sem janela antes de 0,8 s (afastado)", "ATACAR COMBO" not in r[0] and "afastar" in r[0].lower(), r[0])
time.sleep(1.6)
r = ia.decidir(visao(hp=0.95, ini=INI))  # janela: HP 95%, 1,6 s apos rajada
check("chefe: janela abre 1 ciclo apos 0,8 s", r[0].startswith("ATACAR COMBO"), r[0])
# sem HP a janela nao abre (sobrevivencia acima de tudo)
ia = nova_ia()
ia.chefe_ativo = True
ia.chefe_visto_ate = time.time()
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.85, ini=INI))  # rajada
time.sleep(1.6)
r = ia.decidir(visao(hp=0.60, ini=INI))  # HP 60% < 70%: sem janela
check("chefe: sem janela com HP<70%", "ATACAR COMBO" not in r[0], r[0])

# ---- 16) detector de chefe: corrida horizontal (medido em prints) ----
import numpy as _np
def _masc(barra=True):
    m = _np.zeros((80, 600), dtype=bool)
    if barra:
        m[10:13, 100:308] = True  # barra 208 px (Bruxa Cultista)
    else:
        m[10:18, 100:178] = True  # pedra fragmentada (max 78 px)
        m[30:40, 300:350] = True
    return m
check("chefe: barra 208 px detectada", mod.max_corrida_horizontal(_masc(True)) == 208)
check("chefe: pedra 78 px nao detecta", mod.max_corrida_horizontal(_masc(False)) == 78)
check("chefe: mascara vazia = 0", mod.max_corrida_horizontal(_np.zeros((10, 10), dtype=bool)) == 0)

# ---- 17) multi-inimigo: mira no grupo, AoE rapido ----
BAR2 = {"x": 850.0, "y": 350.0, "dist": 141.0, "fonte": "barra"}
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))
r = ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))
check("multi: ativo com 2 barras", ia.multi_ativo and ia.n_inimigos == 2, ia.n_inimigos)
check("multi: mira no centro do grupo (nao no mais proximo)",
      (r[0].startswith("ATACAR COMBO") or r[0].startswith("ATACAR INIMIGO MUITO PRÓXIMO"))
      and r[1][0] < 18000 and r[1][1] < 0,
      (r[0], r[1][:2]))
s = ia.sensores_texto(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)), time.time())
check("multi: sensores mostram MUL 2", "MUL 2" in s, s)
# primeiro Y ate 250 px quando multi (sozinho so ate 180 px)
ia = nova_ia()
LONGE = {"x": 920.0, "y": 450.0, "dist": 200.0, "fonte": "barra"}
MP = {"x": 850.0, "y": 450.0, "dist": 130.0, "fonte": "barra"}  # muito proximo (<= 150)
NR = {"x": 880.0, "y": 450.0, "dist": 160.0, "fonte": "barra"}  # normal (> 150)
ia.decidir(visao(hp=0.97, ini=LONGE, n_barras=2, grupo_xy=(920.0, 450.0)))
r = ia.decidir(visao(hp=0.97, ini=LONGE, n_barras=2, grupo_xy=(920.0, 450.0)))
check("multi: Y sai a 200 px (grupo)", r[0] == "ATACAR COMBO Y Pancada", r[0])
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=LONGE, n_barras=1, grupo_xy=None))
r = ia.decidir(visao(hp=0.97, ini=LONGE, n_barras=1, grupo_xy=None))
check("sozinho: a 200 px so aproxima (nao ataca)", "APROXIMAR" in r[0], r[0])
# pausa entre combos: 0,2 s multi vs 0,4 s sozinho (antes 0,3 s / 0,8 s)
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))  # Y
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))  # RB
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))  # X
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))  # A
_t = time.time()
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))  # B (fecha)
check("multi: pausa pos-ciclo 0,2 s", abs((ia.prox_combo_ate - _t) - 0.2) < 0.15, round(ia.prox_combo_ate - _t, 2))
check("multi: ciclo contado", ia.n_multi == 1, ia.n_multi)
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))  # Y
ia.decidir(visao(hp=0.97, ini=INI))  # RB
ia.decidir(visao(hp=0.97, ini=INI))  # X
ia.decidir(visao(hp=0.97, ini=INI))  # A
_t = time.time()
ia.decidir(visao(hp=0.97, ini=INI))  # B (fecha)
check("sozinho: pausa pos-ciclo 0,4 s", abs((ia.prox_combo_ate - _t) - 0.4) < 0.15, round(ia.prox_combo_ate - _t, 2))

# ---- 18) B5 Rolar e Atacar (3+ inimigos) ----
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI, n_barras=3, grupo_xy=(800.0, 400.0)))
r = ia.decidir(visao(hp=0.97, ini=INI, n_barras=3, grupo_xy=(800.0, 400.0)))
check("B5: com 3 inimigos comeca rolando", r[0] == "B5 ROLAR reposicionar", r[0])
r = ia.decidir(visao(hp=0.97, ini=INI, n_barras=3, grupo_xy=(800.0, 400.0)))
check("B5: depois do rolar vem o Y em area", r[0] == "B5 ATACAR Y Pancada", r[0])
r = ia.decidir(visao(hp=0.97, ini=INI, n_barras=3, grupo_xy=(800.0, 400.0)))
check("B5: depois do Y vem o RB em area", r[0] == "B5 ATACAR RB Esmaga", r[0])
check("B5: ciclo completo contado", ia.n_b5 == 1, ia.n_b5)
r = ia.decidir(visao(hp=0.97, ini=INI, n_barras=3, grupo_xy=(800.0, 400.0)))
check("B5: ciclo recomeca rolando", r[0] == "B5 ROLAR reposicionar", r[0])
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))
r = ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))
check("B5: com 2 inimigos nao dispara (combo normal)", r[0].startswith("ATACAR") and "B5" not in r[0], r[0])
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=None, n_barras=0, grupo_xy=None))
r = ia.decidir(visao(hp=0.97, ini=None, n_barras=0, grupo_xy=None))
check("B5: sem inimigo nao dispara", "B5" not in r[0], r[0])
# overlay: B5 classifica na barra certa (antes cairia na B4 por "ATACAR")
ov = mod.Overlay()
d = {"hp": 0.97, "mana": 0.9, "acao": "B5 ATACAR Y Pancada", "estado_acao": "ATACAR",
     "sensores": "INI SIM 100px | RAJ — | PAR nao | ITM nao | HP ok | MN ok | CHF nao",
     "sabedoria": "teste", "ms": 70.0, "ms_media": 70.0, "ms_p95": 80.0,
     "modo": "jogar", "tempo": 10.0, "extra": "atq=1"}
ov.atualizar(d)
check("B5: overlay guarda na barra B5", ov.barras["b5"] == "B5 ATACAR Y Pancada", ov.barras["b5"])
check("B5: overlay marca a B5 (seta)", ov.vars["barra5"].get().startswith("▶ B5 Rolar e Atacar"), "barra5 marcada")
check("B5: B4 nao rouba a acao", ov.barras["b4"] == "—", ov.barras["b4"])
d2 = dict(d, acao="ATACAR COMBO Y Pancada")
ov.atualizar(d2)
check("B5: combo normal continua na B4", ov.barras["b4"] == "ATACAR COMBO Y Pancada", ov.barras["b4"])

# ---- 19) B4 ATACAR INIMIGO MUITO PROXIMO (colado, sem esperar) ----
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=MP, n_barras=1))
r = ia.decidir(visao(hp=0.97, ini=MP, n_barras=1))
check("B4: inimigo colado mostra MUITO PROXIMO", r[0].startswith("ATACAR INIMIGO MUITO PRÓXIMO"), r[0])
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=NR, n_barras=1))
r = ia.decidir(visao(hp=0.97, ini=NR, n_barras=1))
check("B4: a 160 px e combo normal", r[0] == "ATACAR COMBO Y Pancada", r[0])
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=MP, n_barras=1))
ia.decidir(visao(hp=0.97, ini=MP, n_barras=1))  # Y
ia.decidir(visao(hp=0.97, ini=MP, n_barras=1))  # RB
ia.decidir(visao(hp=0.97, ini=MP, n_barras=1))  # X (poe a pausa 0,8 s)
r = ia.decidir(visao(hp=0.97, ini=MP, n_barras=1))
check("B4: colado ignora a pausa e ataca na hora", r[0].startswith("ATACAR INIMIGO MUITO PRÓXIMO"), r[0])
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=NR, n_barras=1))
ia.decidir(visao(hp=0.97, ini=NR, n_barras=1))  # Y
ia.decidir(visao(hp=0.97, ini=NR, n_barras=1))  # RB
ia.decidir(visao(hp=0.97, ini=NR, n_barras=1))  # X
ia.decidir(visao(hp=0.97, ini=NR, n_barras=1))  # A
ia.decidir(visao(hp=0.97, ini=NR, n_barras=1))  # B (fecha o ciclo, poe a pausa 0,4 s)
r = ia.decidir(visao(hp=0.97, ini=NR, n_barras=1))
check("B4: a 160 px a pausa ainda vale (reposiciona)", r[0] == "ATACAR pausa entre combos", r[0])
# overlay: o rotulo cai na B4
ov = mod.Overlay()
d = {"hp": 0.97, "mana": 0.9, "acao": "ATACAR INIMIGO MUITO PRÓXIMO Y Pancada", "estado_acao": "ATACAR",
     "sensores": "INI SIM 130px | RAJ — | PAR nao | ITM nao | HP ok | MN ok | CHF nao",
     "sabedoria": "teste", "ms": 70.0, "ms_media": 70.0, "ms_p95": 80.0,
     "modo": "jogar", "tempo": 10.0, "extra": "atq=1"}
ov.atualizar(d)
check("B4: overlay guarda MUITO PROXIMO na B4", ov.barras["b4"] == "ATACAR INIMIGO MUITO PRÓXIMO Y Pancada", ov.barras["b4"])
check("B4: overlay mostra seta na B4", ov.vars["barra4"].get().startswith("▶ B4 Atacar"), "barra4 marcada")

# ---- 20) EQUILIBRIO ATAQUE x DEFESA (Joao, 07/12/2026 17:55) ----
# Medido na rodada 17:52 (116 s, chefe Espreitador das Dunas): 16
# ciclos de combo (48 golpes) mas 0 JANELA DE ATAQUE, 11 tentativas
# de pickup de item unico no meio da luta e 3 de 8 estados amostrados
# em "CHEFE afastar RT". Causas: (1) o fim de cada combo marcava
# ult_rajada, entao a janela exigia >=1,5 s desde a "rajada" e >=2 s
# desde o fim do ciclo dentro de um afastar que expirava em 2,0 s;
# (2) respiro fixo de 2 s a cada ciclo; (3) item interrompia a luta.
MOV = {"x": 890.0, "y": 450.0, "dist": 170.0, "fonte": "movimento"}
# respiro curto com HP alto: 1,0 s apos o ciclo ele ja ataca de novo
ia = nova_ia()
ia.chefe_ativo = True
ia.chefe_visto_ate = time.time()
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))  # Y
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))  # RB
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))  # X (respiro 0,8 s)
check("equilibrio: 1 ciclo = 3 ticks de ataque", ia.n_tick_ataque == 3, ia.n_tick_ataque)
time.sleep(1.0)
r = ia.decidir(visao(hp=0.97, ini=INI, chefe=True))
check("equilibrio: HP>=70% volta a atacar apos 1,0 s (respiro 0,8 s)", r[0].startswith("ATACAR COMBO"), r[0])
# respiro longo com HP baixo: 1,0 s apos o ciclo ainda esta afastado
ia = nova_ia()
ia.chefe_ativo = True
ia.chefe_visto_ate = time.time()
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))  # Y
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))  # RB
ia.decidir(visao(hp=0.60, ini=INI, chefe=True))  # X com HP 60% (respiro 2 s)
time.sleep(1.0)
ia.decidir(visao(hp=0.60, ini=INI, chefe=True))  # queda -37% (suspeita)
r = ia.decidir(visao(hp=0.60, ini=INI, chefe=True))  # confirma: recua
# com HP 60% o frasco de vida sai primeiro (bloco acima do afastar);
# no tick seguinte, ainda dentro do respiro de 2 s, ele esta afastado
ia.ult_frasco_vida = time.time()  # sem frasco no tick seguinte
r = ia.decidir(visao(hp=0.60, ini=INI, chefe=True))
if "FRASCO" in r[0]:
    r = ia.decidir(visao(hp=0.60, ini=INI, chefe=True))
check("equilibrio: HP<70% ainda afastado apos 1,0 s (respiro 2 s)", "afastar" in r[0].lower(), r[0])
check("equilibrio: tick de afastar contado", ia.n_tick_afastar >= 1, ia.n_tick_afastar)
# janela abre com alvo por movimento (chefe confirmado pela barra do topo)
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=MOV, chefe=True))
ia.decidir(visao(hp=0.97, ini=MOV, chefe=True))  # Y (latch do sensor)
ia.decidir(visao(hp=0.85, ini=MOV, chefe=True))  # rajada -12% (suspeita)
r = ia.decidir(visao(hp=0.85, ini=MOV, chefe=True))  # confirma: recua
check("equilibrio: rajada com HP alto recua", r[0] == "RAJADA CHEFE recuar", r[0])
time.sleep(1.6)
r = ia.decidir(visao(hp=0.95, ini=MOV, chefe=True))
check("equilibrio: janela abre com alvo movimento vs chefe", r[0].startswith("ATACAR COMBO"), r[0])
# item unico NAO interrompe a luta contra chefe
ia = nova_ia()
ia.chefe_ativo = True
ia.chefe_visto_ate = time.time()
r = ia.decidir(visao(hp=0.97, ini=None, chefe=True, item=ITEM))
check("equilibrio: item nao rouba tempo de ataque vs chefe", "ITEM" not in r[0], r[0])

# ---- 21) identificar itens por cor/tier + missao + inventario ----
# cores medidas do PoE 2 (BGR): unico laranja, raro amarelo, magico azul,
# gema/quest verde, moeda marrom; branco e vermelho do HP nao sao item
check("itens: pixel laranja = unico", mod.tier_etiqueta(50, 120, 200) == "unico", mod.tier_etiqueta(50, 120, 200))
check("itens: pixel amarelo = raro", mod.tier_etiqueta(50, 180, 200) == "raro", mod.tier_etiqueta(50, 180, 200))
check("itens: pixel azul = magico", mod.tier_etiqueta(200, 120, 50) == "magico", mod.tier_etiqueta(200, 120, 50))
check("itens: pixel verde = gema/quest", mod.tier_etiqueta(80, 180, 60) == "gema_quest", mod.tier_etiqueta(80, 180, 60))
check("itens: pixel marrom = moeda", mod.tier_etiqueta(80, 140, 170) == "moeda", mod.tier_etiqueta(80, 140, 170))
check("itens: branco nao e item", mod.tier_etiqueta(200, 200, 200) is None)
check("itens: vermelho do HP nao e item", mod.tier_etiqueta(50, 50, 200) is None)
check("itens: prioridade unico > gema > moeda > raro > magico",
      mod.PRIORIDADE_TIER["unico"] < mod.PRIORIDADE_TIER["gema_quest"] < mod.PRIORIDADE_TIER["moeda"] < mod.PRIORIDADE_TIER["raro"] < mod.PRIORIDADE_TIER["magico"])
# missao: passos, rumo e avanco ao entrar em zona nova
_m = mod.Missao(passo_inicial=0)
check("missao: passo 1 e Vale dos Titas -> Keth (OSO)", "Keth" in _m.texto() and _m.rumo() == "OSO", _m.texto())
_novo = _m.ao_entrar_instancia()
check("missao: entrar em zona nova avanca para Keth -> Cidade Perdida (L)", _m.passo == 1 and _m.rumo() == "L", _novo)
check("missao: passo 2 fala da Reliquia Kabala", "Kabala" in _m.atual()["detalhe"], _m.atual()["detalhe"])
_m2 = mod.Missao(passo_inicial=99)
check("missao: passo fora do limite e ajustado para o ultimo", _m2.passo == len(mod.PASSOS_MISSAO) - 1, _m2.passo)
check("missao: no ultimo passo nao avanca mais", _m2.ao_entrar_instancia() is None)
# inventario: leitura da grade por tier (so log) + vender sobrando
ia = nova_ia()
eq = ia.equip
eq.equipar_estado = "confirmar"  # inventario so e lido no meio do equipar
_itens_inv = [{"tier": "unico", "cols": 2, "rows": 2, "grupo": "medio_2x2", "col": 3, "row": 2, "x": 950, "y": 250},
              {"tier": "magico", "cols": 1, "rows": 1, "grupo": "pequeno_1x1", "col": 5, "row": 4, "x": 1050, "y": 350},
              {"tier": "raro", "cols": 2, "rows": 2, "grupo": "medio_2x2", "col": 6, "row": 5, "x": 1100, "y": 400}]
eq.inventariar(visao(inv=True, inventario_itens=_itens_inv), time.time())
eq.inventariar(visao(inv=True, inventario_itens=_itens_inv), time.time() + 0.2)  # 2a leitura igual = estavel
check("inventario: resumo lista os 3 itens por tier", "UNICO 1" in eq.inventario_resumo and "RARO 1" in eq.inventario_resumo and "MAGICO 1" in eq.inventario_resumo, eq.inventario_resumo)
check("inventario: magico/raro sobrando vao para vender no NPC", eq.vender_pendente == 2, eq.vender_pendente)
# pickup por tier: moeda e pega (2a confirmacao + A) e contada
ia = nova_ia()
eq = ia.equip
_t0 = time.time()
_moeda = {"tier": "moeda", "x": 800.0, "y": 450.0, "dist": 100.0}
r = eq.passo(visao(item_chao=_moeda), _t0, ia.mov, None)
r = eq.passo(visao(item_chao=_moeda), _t0 + 0.5, ia.mov, None)
check("itens: moeda no chao e pega com A", r is not None and "MOEDA" in r[0], r[0] if r else None)
r = eq.passo(visao(item_chao=None), _t0 + 3.0, ia.mov, None)
check("itens: moeda sumiu 2 s -> coletado contado", eq.coletados.get("moeda", 0) == 1, eq.coletados)
# magico no chao e ignorado (nao pega)
ia = nova_ia()
eq = ia.equip
_mag = {"tier": "magico", "x": 800.0, "y": 450.0, "dist": 100.0}
r = eq.passo(visao(item_chao=_mag), time.time(), ia.mov, None)
check("itens: magico no chao e ignorado", r is None, r)
# config: secao missao existe e passo e limitado a 0..4
cfg0, orig0, _alt0 = mod.carregar_config()
check("config: secao missao existe (passo 0)", "missao" in cfg0 and cfg0["missao"]["passo"] == 0, cfg0.get("missao"))

# ---- 22) guia de movimentacao: desviar projetil + passo lateral + inventario com guarda ----
# rajada de longe (sem inimigo perto) = DESVIAR PROJETIL (passo lateral + RT)
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=None, chefe=True))
ia.decidir(visao(hp=0.97, ini=None, chefe=True))
ia.decidir(visao(hp=0.85, ini=None, chefe=True))  # rajada -12% de longe (suspeita)
r = ia.decidir(visao(hp=0.85, ini=None, chefe=True))  # confirma: desvia
check("movimento: rajada de longe desvia de projetil (passo lateral)", r[0] == "DESVIAR PROJÉTIL", r[0])
check("movimento: desviar projetil contado", ia.n_desviar_projetil == 1, ia.n_desviar_projetil)
# rajada de perto (chefe colado) = recuo LB+RT de sempre
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))
ia.decidir(visao(hp=0.85, ini=INI, chefe=True))  # rajada -12% (suspeita)
r = ia.decidir(visao(hp=0.85, ini=INI, chefe=True))  # confirma: recua
check("movimento: rajada de perto mantem recuo LB+RT", r[0] == "RAJADA CHEFE recuar", r[0])
check("movimento: rajada de perto nao conta como projetil", ia.n_desviar_projetil == 0, ia.n_desviar_projetil)
# passo lateral entre combos (ataca -> move -> ataca) e contado
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))  # Y
ia.decidir(visao(hp=0.97, ini=INI))  # RB
ia.decidir(visao(hp=0.97, ini=INI))  # X
ia.decidir(visao(hp=0.97, ini=INI))  # A
ia.decidir(visao(hp=0.97, ini=INI))  # B (ciclo completo Y->RB->X->A->B)
r = ia.decidir(visao(hp=0.97, ini=INI))
check("movimento: pausa entre combos reposiciona de lado", "pausa entre combos" in r[0], r[0])
check("movimento: passo lateral contado", ia.n_passos_laterais >= 1, ia.n_passos_laterais)
# inventario: sem pickup nao registra (tela escura nao e inventario)
ia = nova_ia()
eq = ia.equip
_itens_inv2 = [{"tier": "unico", "cols": 2, "rows": 2, "grupo": "medio_2x2", "col": 3, "row": 2, "x": 950, "y": 250}]
eq.inventariar(visao(inv=True, inventario_itens=_itens_inv2), time.time())
check("inventario: sem pickup, tela escura nao registra inventario", eq.inventario_resumo == "", eq.inventario_resumo)
eq.equipar_estado = "confirmar"
eq.inventariar(visao(inv=True, inventario_itens=_itens_inv2), time.time())
eq.inventariar(visao(inv=True, inventario_itens=_itens_inv2), time.time() + 0.2)  # 2a leitura igual = estavel
check("inventario: apos pickup, registra o inventario", "UNICO 1" in eq.inventario_resumo, eq.inventario_resumo)

# ---- 23) rotacao A/X/Y/B + defesa curta (Joao, 07/12/2026 18:32/18:33) ----
# CAUSA RAIZ da demora: a rotacao era SO Y->RB->X — A e B nunca eram
# usados em combate. Agora a sequencia e Y->RB->X->A->B, cada passo
# 170 ms (antes 220 ms), e a defesa apos rajada dura 1,0 s com HP>=70%
# (antes 2,0 s) / 2,5 s com HP<70% (antes 4,0 s).
ia = nova_ia()
check("rotacao: sequencia padrao Y->RB->X->A->B",
      ia.cfg["combo"]["sequencia"] == ["Y", "RB", "X", "A", "B"],
      ia.cfg["combo"]["sequencia"])
check("rotacao: passo de 170 ms", ia.cfg["combo"]["passo_ms"] == 170,
      ia.cfg["combo"]["passo_ms"])
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))  # trava 1/2
labels = [ia.decidir(visao(hp=0.97, ini=INI))[0] for _ in range(5)]
check("rotacao: ciclo completo Y,RB,X,A,B",
      labels == ["ATACAR COMBO Y Pancada", "ATACAR COMBO RB Esmaga",
                 "ATACAR COMBO X Golpe", "ATACAR COMBO A Ataque",
                 "ATACAR COMBO B Investida"], labels)
# os botoes enviados sao os certos: Y=32768, RB=512, X=16384, A=4096, B=8192
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
botoes = [ia.decidir(visao(hp=0.97, ini=INI))[1][4] for _ in range(5)]
check("rotacao: botoes Y,RB,X,A,B enviados",
      botoes == [mod.Y, mod.RB, mod.X, mod.A, mod.B], botoes)
# cada passo dura 170 ms (duracao retornada pelo _combo)
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
r = ia.decidir(visao(hp=0.97, ini=INI))
check("rotacao: passo Y dura 170 ms", r[2] == 170, r[2])
# ROTACAO CONTRA CHEFE (Joao, 08/12/2026 — "se nao conseguir de
# primeira voce vai mudando as habilidades"): T1 padrao, T2 abre com
# Salto (LB), T3 abre com Investida (B). Comeca em T2 (indice 1) — a
# T1 ja perdeu 7 vezes para o chefe no dia. Morte para o chefe avanca
# a rotacao e persiste no config. Usa config TEMPORARIO: o
# registrar_morte abaixo persiste no arquivo e nao pode sujar o
# ia-config.json real (antes poluia: indice_chefe 2 no arquivo real).
_td_rot = tempfile.TemporaryDirectory()
mod.CONFIG_ARQUIVO = Path(_td_rot.name) / "ia-config.json"
ia = nova_ia()
check("rotacao chefe: comeca em T2 (indice 1)",
      ia.cfg["combo"]["indice_chefe"] == 1, ia.cfg["combo"]["indice_chefe"])
ia.chefe_ativo = True
ia.cfg["combo"]["indice_chefe"] = 1
r = ia._combo(0, 0, 0, 0, "ATACAR COMBO", {"fonte": "movimento"})
check("rotacao chefe: T2 comeca com Salto (LB)",
      r[0] == "ATACAR COMBO LB Salto" and r[1][4] == mod.LB, r)
ia = nova_ia()
ia.chefe_ativo = False
r = ia._combo(0, 0, 0, 0, "ATACAR COMBO", {"fonte": "movimento"})
check("rotacao chefe: sem chefe usa a sequencia padrao (Y)",
      r[0] == "ATACAR COMBO Y Pancada", r)
# morte para o chefe avanca a rotacao T2 -> T3 e persiste no arquivo
ia = nova_ia()
ia.cfg["combo"]["indice_chefe"] = 1
ia.ult_rajada = time.time()
ia.ult_rajada_pct = 0.22
ia.chefe_ativo = True
ia.registrar_morte(visao(hp=0.0, mana=0.9), time.time())
check("rotacao chefe: morte para o chefe avanca T2 -> T3",
      ia.cfg["combo"]["indice_chefe"] == 2, ia.cfg["combo"]["indice_chefe"])
check("rotacao chefe: indice persistido no arquivo",
      json.loads(mod.CONFIG_ARQUIVO.read_text(encoding="utf-8"))
      ["combo"]["indice_chefe"] == 2,
      json.loads(mod.CONFIG_ARQUIVO.read_text(encoding="utf-8"))
      ["combo"].get("indice_chefe"))
mod.CONFIG_ARQUIVO = Path("/home/hatch/workspace/pc-access/ia-config.json")
# defesa curta: afastar apos rajada com HP>=70% = 1,0 s (antes 2,0 s)
# / 2,5 s com HP<70% (antes 4,0 s). O TETO do aprendizado pos-morte
# e 1,0 s / 2,5 s (registrar_morte) — o config chegou a 2,0 s / 3,5 s
# na epoca do teto antigo (5,0 s / 3,0 s) e foi CORRIGIDO de volta
# para o teto em 08/12/2026 06:0x (a alavanca de sobrevivencia apos
# rajada e o frasco, nao recuar mais tempo).
check("defesa curta: afastar HP alto 1,0 s",
      ia.cfg["sobrevivencia"]["afastar_chefe_hp_alto_s"] == 1.0,
      ia.cfg["sobrevivencia"]["afastar_chefe_hp_alto_s"])
check("defesa curta: afastar HP baixo 2,5 s",
      ia.cfg["sobrevivencia"]["afastar_chefe_s"] == 2.5,
      ia.cfg["sobrevivencia"]["afastar_chefe_s"])
check("defesa curta: janela de ataque 0,8 s",
      ia.cfg["sobrevivencia"]["janela_ataque_s"] == 0.8,
      ia.cfg["sobrevivencia"]["janela_ataque_s"])
check("defesa curta: respiro chefe HP alto 0,4 s",
      ia.cfg["combo"]["respiro_chefe_hp_alto_s"] == 0.4,
      ia.cfg["combo"]["respiro_chefe_hp_alto_s"])
check("defesa curta: respiro chefe HP baixo 1,2 s",
      ia.cfg["combo"]["respiro_chefe_s"] == 1.2,
      ia.cfg["combo"]["respiro_chefe_s"])
# config invalida: sequencia com botao desconhecido volta ao padrao
cfg_teste, _, _ = mod.carregar_config()
check("config: sequencia padrao carregada",
      cfg_teste["combo"]["sequencia"] == ["Y", "RB", "X", "A", "B"],
      cfg_teste["combo"]["sequencia"])

# ---- 23) wiki Fextralife (07/12/2026): sabedoria + fallback + combo ----
_sab = json.loads(Path("/home/hatch/workspace/pc-access/sabedoria-poe2.json").read_text(encoding="utf-8"))
check("wiki: secao wiki_fextralife existe", "wiki_fextralife" in _sab, list(_sab.keys()))
check("wiki: ascendencia recomendada e Tita", _sab["wiki_fextralife"]["classes_guerreiro"]["ascendencias"]["recomendacao"].startswith("Tita"), _sab["wiki_fextralife"]["classes_guerreiro"]["ascendencias"]["recomendacao"])
check("wiki: arauto 30 Espirito", "30" in _sab["wiki_fextralife"]["arauto"]["status"], _sab["wiki_fextralife"]["arauto"]["status"])
check("wiki: charme topazio prioridade", "Topaz Charm" in _sab["wiki_fextralife"]["charms_frascos"]["charme_prioridade_darkmaister"], _sab["wiki_fextralife"]["charms_frascos"]["charme_prioridade_darkmaister"])
check("wiki: Ato 2 precisa 85% bruto p/ 75%", _sab["wiki_fextralife"]["resistencias_detalhe"]["precisa_bruto_para_75"]["Ato 2"] == 85, _sab["wiki_fextralife"]["resistencias_detalhe"]["precisa_bruto_para_75"])
check("wiki: regra charme_topazio existe", "charme_topazio" in _sab["regras_decisao"], list(_sab["regras_decisao"].keys()))
check("wiki: regra chefe_rolar_atraves existe", "chefe_rolar_atraves" in _sab["regras_decisao"])
check("wiki: regra escudo_quebra_postura existe", "escudo_quebra_postura" in _sab["regras_decisao"])
check("wiki: regra terremoto_chefe existe", "terremoto_chefe" in _sab["regras_decisao"])
check("wiki: regra cancelar_segundo_golpe existe", "cancelar_segundo_golpe" in _sab["regras_decisao"])
check("wiki: Zalmarath e Jamanra final documentados", "zalmarath" in _sab["wiki_fextralife"]["chefes_ato2"] and "jamanra_abominacao" in _sab["wiki_fextralife"]["chefes_ato2"])
check("wiki: charme topazio na lista de compras", any("topazio" in c for c in _sab["equipamento"]["comprar_com_ouro"]), _sab["equipamento"]["comprar_com_ouro"][:2])
check("wiki: fallback SABEDORIA_PADRAO tem as 5 regras novas", all(k in mod.SABEDORIA_PADRAO["regras_decisao"] for k in ("cancelar_segundo_golpe", "chefe_rolar_atraves", "escudo_quebra_postura", "charme_topazio", "terremoto_chefe")))
check("wiki: fallback tem wiki_fextralife", "wiki_fextralife" in mod.SABEDORIA_PADRAO and mod.SABEDORIA_PADRAO["wiki_fextralife"]["ascendencia_recomendada"].startswith("Tita"))
check("wiki: combo padrao usa A e B (sequencia Y,RB,X,A,B)", mod.SABEDORIA_PADRAO["regras_decisao"]["combo_grupo"]["sequencia"] == ["Y", "RB", "X", "A", "B"], mod.SABEDORIA_PADRAO["regras_decisao"]["combo_grupo"])
# Reels Zyraan ERRO 12 (DPS) e ERRO 11 (tags passivas), 08/12/2026:
# as regras vivem no sabedoria-poe2.json (fonte ao vivo da IA) e o
# fallback em codigo (SABEDORIA_PADRAO) tem as chaves.
_sab = mod.carregar_sabedoria()["regras_decisao"]
check("sabedoria: regra ERRO 12 (DPS) carregada do JSON",
      _sab.get("dps_nao_e_tudo") is not None
      and "tempo_kill_grupo" in _sab["dps_nao_e_tudo"].get("avaliar_por", []),
      _sab.get("dps_nao_e_tudo"))
check("sabedoria: regra ERRO 11 (tags) carregada do JSON",
      _sab.get("tags_passivas") is not None
      and "Ataque" in _sab["tags_passivas"].get("tags_validas", [])
      and "dano magico aumentado" in _sab["tags_passivas"].get("nao_usar", []),
      _sab.get("tags_passivas"))
check("sabedoria: fallback em codigo tem as chaves ERRO 11/12",
      "dps_nao_e_tudo" in mod.SABEDORIA_PADRAO["regras_decisao"]
      and "tags_passivas" in mod.SABEDORIA_PADRAO["regras_decisao"],
      list(mod.SABEDORIA_PADRAO["regras_decisao"].keys()))

# ---- 24) item nao rouba ataque + ponto falso bloqueado (Joao, 07/12/2026 18:42) ----
# EVIDENCIA AO VIVO (rodada 18:38): 207 s com 0 ataques perseguindo um
# "unico" que era o monstro Lich Ressecado (etiqueta laranja, nao item).
# (a) com inimigo confirmado o item NAO interrompe o combate;
# (b) 2 ciclos de 3 falhas na mesma celula bloqueiam o ponto na rodada.
ia = nova_ia()
ia.hp_ant_raw = 1.0
ITEM_LICH = {"tier": "unico", "x": 800.0, "y": 450.0, "dist": 100.0}
labels = [ia.decidir(visao(hp=0.97, ini=INI, item_chao=ITEM_LICH))[0]
          for _ in range(6)]
check("item nao rouba ataque com inimigo confirmado",
      not any("ITEM" in l for l in labels) and any("COMBO" in l for l in labels),
      labels)
# controle: sem inimigo, o mesmo item e perseguido
ia2 = nova_ia()
ia2.hp_ant_raw = 1.0
labels2 = [ia2.decidir(visao(hp=0.97, item_chao=ITEM_LICH))[0]
           for _ in range(4)]
check("sem inimigo o item continua sendo pego",
      any("ITEM" in l for l in labels2), labels2)
# bloqueio do ponto: 2 ciclos de 3 tentativas falhas na mesma celula
ia3 = nova_ia()
eq, mov = ia3.equip, ia3.mov
t = 100.0
for _ciclo in range(2):
    for _tent in range(3):
        eq.passo(visao(hp=0.97, item_chao=ITEM_LICH), t, mov, None)
        t += 0.5
        eq.passo(visao(hp=0.97, item_chao=ITEM_LICH), t, mov, None)  # A
        t += 3.5
    t += 31.0  # expira o ignore de 30 s do 1o ciclo
check("ponto bloqueado apos 2 ciclos falhos",
      (800 // 120, 450 // 120) in eq.pontos_bloqueados, eq.pontos_bloqueados)
check("ponto bloqueado: passo devolve None mesmo com o item la",
      eq.passo(visao(hp=0.97, item_chao=ITEM_LICH), t, mov, None) is None)
check("ponto bloqueado: etiqueta andando na mesma celula tambem ignora",
      eq.passo(visao(hp=0.97, item_chao={"tier": "unico", "x": 760.0,
                                         "y": 470.0, "dist": 100.0}),
               t + 1.0, mov, None) is None)
check("outra celula nao e bloqueada",
      (200 // 120, 200 // 120) not in eq.pontos_bloqueados)

# ---- 25) baus/objetos, missoes secundarias, waypoint, talentos ----
PROMPT = {"x": 750.0, "y": 430.0, "dist": 35.0}
# interagir: prompt, sem inimigo, HP ok -> A
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, prompt=PROMPT))
r = ia.decidir(visao(hp=0.97, prompt=PROMPT))
check("interagir: prompt sem inimigo e HP ok -> A",
      r is not None and "INTERAGIR" in r[0] and r[1][4] == 4096, r[0] if r else None)
# interagir: com inimigo confirmado nao interage
ia = nova_ia()
ia.hp_ant_raw = 1.0
labels = [ia.decidir(visao(hp=0.97, ini=INI, hostil=True, prompt=PROMPT))[0]
          for _ in range(4)]
check("interagir: com inimigo nao abre bau (luta primeiro)",
      not any("INTERAGIR" in l for l in labels), labels)
# interagir: HP baixo nao interage
ia = nova_ia()
it = ia.interag
check("interagir: HP < 50% bloqueado",
      it.passo(visao(hp=0.40, prompt=PROMPT), time.time(), ia.mov, None,
               0.40, False) is None)
# interagir: tomando dano nao interage
check("interagir: tomando dano bloqueado",
      it.passo(visao(hp=0.97, prompt=PROMPT), time.time(), ia.mov, None,
               0.97, True) is None)
# interagir: prompt sumiu apos o A -> aberto confirmado
ia = nova_ia()
it = ia.interag
t0 = time.time()
it.passo(visao(hp=0.97, prompt=PROMPT), t0, ia.mov, None, 0.97, False)
it.passo(visao(hp=0.97, prompt=PROMPT), t0 + 0.5, ia.mov, None, 0.97, False)
check("interagir: A apertado, aguardando confirmacao",
      it.aguardando is not None)
it.passo(visao(hp=0.97, prompt=None), t0 + 3.0, ia.mov, None, 0.97, False)
check("interagir: prompt sumiu 2 s apos o A -> aberto=1", it.abertos == 1, it.abertos)
# interagir: 3 tentativas sem abrir bloqueiam a celula
ia = nova_ia()
it = ia.interag
t0 = time.time()
for _c in range(3):
    it.passo(visao(hp=0.97, prompt=PROMPT), t0, ia.mov, None, 0.97, False)
    it.passo(visao(hp=0.97, prompt=PROMPT), t0 + 0.5, ia.mov, None, 0.97, False)
    t0 += 4.0
    it.aguardando = None  # prompt persistiu: A nao abriu
check("interagir: 3 tentativas sem abrir bloqueiam a celula",
      (750 // 120, 430 // 120) in it.pontos_bloqueados, it.pontos_bloqueados)
check("interagir: celula bloqueada nao tenta mais",
      it.passo(visao(hp=0.97, prompt=PROMPT), t0, ia.mov, None, 0.97, False) is None)
# secundaria: no Vale e A Crown of Stone (foco do Joao 18:59)
# (passo 0 explicito: o passo salvo no arquivo pode ser Keth=1)
m0 = mod.Missao(passo_inicial=0)
check("secundaria: Vale dos Titas -> A Crown of Stone",
      m0.secundaria_ativa() is not None
      and m0.secundaria_ativa()["nome"] == "A Crown of Stone",
      m0.secundaria_ativa()["nome"] if m0.secundaria_ativa() else None)
check("secundaria: texto traz os 3 selos",
      "Rajendra" in m0.texto_secundaria(), m0.texto_secundaria())
check("secundaria: Keth tem Abandoned Shrine e Kabala",
      any(m["nome"] == "Abandoned Shrine" for m in mod.MISSOES_SECUNDARIAS
          if m["zona"] == "Keth")
      and any(m["nome"] == "Kabala / Venom Pit" for m in mod.MISSOES_SECUNDARIAS
              if m["zona"] == "Keth"))
# waypoint: auditoria honesta — sabe andar ate o waypoint, segurar o
# painel e escolher destino com pin calibrado (23:47)
check("waypoint: sabe reviver no checkpoint",
      "reviver_no_checkpoint" in mod.WAYPOINT_SABE)
check("waypoint: sabe escolher destino no Mapa do Deserto (pin calibrado)",
      mod.WAYPOINT_SABE["escolher_destino_mapa_deserto"].startswith("sim"),
      mod.WAYPOINT_SABE["escolher_destino_mapa_deserto"])
# talentos: recomenda, nao aplica sozinho
ia = nova_ia()
ordem = ia.equip.recomendar_distribuicao()
check("talentos: ordem comeca por vida maxima", ordem[0][0] == "Vida maxima", ordem[0])
check("talentos: raio em 2o (ponto fraco)", ordem[1][0] == "Resistencia a raio", ordem[1])
check("talentos: aplicar_sozinho e False no config",
      ia.cfg.get("talentos", {}).get("aplicar_sozinho") is False,
      ia.cfg.get("talentos"))
r = ia.equip.aviso_talentos(visao(hp=0.97, pontos=True), time.time())
check("talentos: ponto disponivel -> aviso com ordem e sem aplicar",
      r is True and "NAO aplicado sozinho" in ia.equip.talentos_pendente,
      ia.equip.talentos_pendente)
# talentos: decidir com ponto passivo nao aplica nada sozinho (so explora/luta)
ia = nova_ia()
ia.hp_ant_raw = 1.0
r = ia.decidir(visao(hp=0.97, pontos=True))
check("talentos: ponto passivo nao muda a acao (sem auto-aplicar)",
      r is not None and "TALENTO" not in r[0].upper().replace("TALENTOS", ""),
      r[0])
# sensores: OBJ aparece na linha
ia = nova_ia()
s_txt = ia.sensores_texto(visao(hp=0.97, prompt=PROMPT), time.time())
check("sensores: OBJ SIM com prompt", "OBJ SIM" in s_txt, s_txt)
s_txt2 = ia.sensores_texto(visao(hp=0.97), time.time())
check("sensores: OBJ nao sem prompt", "OBJ nao" in s_txt2, s_txt2)


# ---- 26) videos do YouTube (Joao, 07/12/2026 19:08: "olha no YouTube
# como melhorar") — Warrior Tech (LexD), Campaign Layouts (Keyson),
# Jamanra (SirGog), guia de iniciantes 1.0 ----
_sab = json.loads(Path("/home/hatch/workspace/pc-access/sabedoria-poe2.json").read_text(encoding="utf-8"))
check("youtube: regra jamanra_abominacao existe",
      "jamanra_abominacao" in _sab["regras_decisao"], list(_sab["regras_decisao"].keys()))
check("youtube: Jamanra — tempestade atras da Asala",
      "Asala" in _sab["regras_decisao"]["jamanra_abominacao"]["descricao"])
check("youtube: Jamanra — economizar frascos p/ fase final (3-5 cargas)",
      "3-5" in _sab["regras_decisao"]["jamanra_abominacao"]["descricao"])
check("youtube: Jamanra — fase 2 vai para o CENTRO, nao para a borda",
      "CENTRO" in _sab["regras_decisao"]["jamanra_abominacao"]["descricao"])
check("youtube: Jamanra — preparo >= 700 vida e raio 50-75%",
      "700" in _sab["regras_decisao"]["jamanra_abominacao"]["descricao"]
      and "50-75%" in _sab["regras_decisao"]["jamanra_abominacao"]["descricao"])
check("youtube: regra abracar_parede existe",
      "abracar_parede" in _sab["regras_decisao"])
check("youtube: abracar a parede — Keth saida oposta, Cidade Perdida ponte em V",
      "ponte em V" in _sab["regras_decisao"]["abracar_parede"]["descricao"])
check("youtube: regra cancelar_animacao_escudo existe",
      "cancelar_animacao_escudo" in _sab["regras_decisao"])
check("youtube: cancelar animacao — Brink I/II na Pancada",
      "Brink" in _sab["regras_decisao"]["cancelar_animacao_escudo"]["descricao"])
check("youtube: fallback SABEDORIA_PADRAO tem as 3 regras novas",
      all(k in mod.SABEDORIA_PADRAO["regras_decisao"] for k in
          ("jamanra_abominacao", "abracar_parede", "cancelar_animacao_escudo")))
check("youtube: guia-aprendizado tem a secao dos videos",
      "Vídeos do YouTube: como melhorar" in Path("/home/hatch/workspace/poe2/guia-aprendizado.md").read_text(encoding="utf-8"))
# abracar a parede ao vivo no codigo: todos os rumos punidos -> gira
# 90 graus para o lado da parede (lado_parede), NAO volta 180 graus.
mv = mod.Movimentacao((-19000, 4000))
mv.lado_parede = 1
mv.travada_setor_ate = [time.time() + 300.0] * 8  # todos punidos
mv.rumo_abertura = None
mv.ult_jitter = 0.0
d = mv.explorar(time.time())
check("youtube: explorar com tudo punido abraca a parede (90 graus, nao 180)",
      d == (4000, 19000) or d[0] > 0, d)
# 3a travada seguida troca o lado da parede
mv2 = mod.Movimentacao((-19000, 4000))
mv2.lado_parede = 1
_t = time.time()
mv2.desviar(_t)
mv2.desviar(_t + 1)
mv2.desviar(_t + 2)
check("youtube: 3a travada troca o lado da parede",
      mv2.lado_parede == -1, mv2.lado_parede)
# lado da parede persiste entre rodadas (arquivo de movimento)
mv3 = mod.Movimentacao((-19000, 4000))
check("youtube: lado_parede persiste entre rodadas",
      mv3.lado_parede == -1, mv3.lado_parede)

# ---- 26) minimapa, viagem waypoint, pos-morte, autoavaliacao, tela escura ----
np = mod.np
# minimapa: marcador vermelho no NE do recorte
rec = np.zeros((195, 260, 3), dtype=np.uint8)
rec[25:35, 195:205] = (0, 0, 200)  # BGR vermelho
mm = mod.direcao_marcador_minimapa(rec)
check("minimapa: marcador vermelho achado",
      mm is not None and mm["cor"] == "vermelho", mm)
check("minimapa: rumo e para o NE (LX>0, LY<0)",
      mm is not None and mm["rumo"][0] > 0 and mm["rumo"][1] < 0, mm["rumo"] if mm else None)
rec2 = np.zeros((195, 260, 3), dtype=np.uint8)
check("minimapa: sem marcador -> None",
      mod.direcao_marcador_minimapa(rec2) is None)
# minimapa: so o centro (seta do jogador) nao conta
rec3 = np.zeros((195, 260, 3), dtype=np.uint8)
rec3[90:110, 145:155] = (0, 0, 200)
check("minimapa: vermelho so no centro (jogador) -> None",
      mod.direcao_marcador_minimapa(rec3) is None)
# viagem waypoint: painel aberto registra e CALIBRA o oeste (frente 1)
# Keth nao e pin de waypoint: sem pin da Caravana, a IA paneia o mapa
# para o oeste com D-pad ESQUERDA em vez de fechar com B no escuro.
vw = mod.ViagemWaypoint()
t0 = time.time()
vw.painel_aberto("Vale dos Titãs", t0)
check("waypoint: ativado registrado", "Vale dos Titãs" in vw.ativados, vw.ativados)
r = vw.passo({"dialogo": True}, t0 + 1.0)
check("waypoint: sem pin da Caravana -> calibra com D-pad ESQUERDA",
      r is not None and "calibrando" in r[0] and r[1][4] == mod.DPAD_ESQ,
      r[0] if r else None)
r2 = vw.passo({"dialogo": True}, t0 + 2.0)
check("waypoint: 2a chamada aguarda o pan (nao fecha de novo)",
      r2 is not None and "aguardando" in r2[0], r2[0] if r2 else None)
# pos-morte: rajada -> causa certa e ajuste limitado
# registrar_morte agora persiste o ajuste em ia-config.json —
# apontar o caminho para um temp (o teste nao reescreve o config real)
_td = tempfile.TemporaryDirectory()
mod.CONFIG_ARQUIVO = Path(_td.name) / "ia-config.json"
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.ult_rajada = time.time()
ia.ult_rajada_pct = 0.22
ia.chefe_ativo = True
af_antes = ia.cfg["sobrevivencia"]["afastar_chefe_s"]
ia.decidir(visao(hp=0.0, mana=0.9))
ia.decidir(visao(hp=0.0, mana=0.9))
r = ia.decidir(visao(hp=0.0, mana=0.9))
check("pos-morte: HP zerado 3x -> MORTO", r[0] == "MORTO", r[0])
check("pos-morte: causa rajada registrada",
      "rajada -22%" in ia.ult_morte_info.get("causa", ""), ia.ult_morte_info.get("causa"))
check("pos-morte: afastar apos rajada aumentou (limitado ao teto 2,5 s)",
      ia.cfg["sobrevivencia"]["afastar_chefe_s"] == min(2.5, af_antes + 0.5),
      ia.cfg["sobrevivencia"]["afastar_chefe_s"])
check("pos-morte: ajuste persistido no arquivo (vale na proxima rodada)",
      json.loads(mod.CONFIG_ARQUIVO.read_text(encoding="utf-8"))
      ["sobrevivencia"]["afastar_chefe_s"] == min(2.5, af_antes + 0.5),
      json.loads(mod.CONFIG_ARQUIVO.read_text(encoding="utf-8"))
      ["sobrevivencia"].get("afastar_chefe_s"))
# teto da defesa curta (Joao, 08/12/2026): 5 mortes seguidas por rajada
# NAO empurram o afastar acima de 2,5 s / 1,0 s — o teto antigo (5,0/3,0)
# deixou o config em 3,0/1,5 e quebrou os 2 testes de defesa curta
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.cfg["frascos"]["hp_vida_chefe"] = 0.80
fr_antes = 0.80
for _ in range(5):
    ia.ult_rajada = time.time()
    ia.ult_rajada_pct = 0.22
    ia.chefe_ativo = True
    ia.registrar_morte(visao(hp=0.0, mana=0.9), time.time())
check("teto defesa curta: afastar nunca passa de 2,5 s apos 5 mortes",
      ia.cfg["sobrevivencia"]["afastar_chefe_s"] <= 2.5,
      ia.cfg["sobrevivencia"]["afastar_chefe_s"])
check("teto defesa curta: afastar HP alto nunca passa de 1,0 s apos 5 mortes",
      ia.cfg["sobrevivencia"]["afastar_chefe_hp_alto_s"] <= 1.0,
      ia.cfg["sobrevivencia"]["afastar_chefe_hp_alto_s"])
check("teto defesa curta: frasco chefe sobe +2% por morte ate o teto 90%",
      ia.cfg["frascos"]["hp_vida_chefe"] == min(0.90, fr_antes + 0.02 * 5),
      ia.cfg["frascos"]["hp_vida_chefe"])
ia.cfg["frascos"]["hp_vida_chefe"] = 0.90  # restaura o canonico (teto 90%)
# pos-morte: canto -> setor punido x2 e lado invertido
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.travadas = 4
ia.ult_rajada = 0.0
ia.ult_rajada_pct = 0.0
pun_antes = ia.cfg["movimento"]["setor_punido_s"]
lado_antes = ia.mov.lado_parede
ia.decidir(visao(hp=0.0, mana=0.9))
ia.decidir(visao(hp=0.0, mana=0.9))
ia.decidir(visao(hp=0.0, mana=0.9))
check("pos-morte: canto -> causa travado",
      "canto" in ia.ult_morte_info.get("causa", ""), ia.ult_morte_info.get("causa"))
check("pos-morte: canto -> setor punido dobrou e lado inverteu",
      ia.cfg["movimento"]["setor_punido_s"] == min(300, pun_antes * 2)
      and ia.mov.lado_parede == -lado_antes,
      (ia.cfg["movimento"]["setor_punido_s"], ia.mov.lado_parede))
# volta o caminho do config real (o temp some com o diretorio)
mod.CONFIG_ARQUIVO = Path("/home/hatch/workspace/pc-access/ia-config.json")
mod.CONFIG, _, _ = mod.carregar_config()
_td.cleanup()
# autoavaliacao: melhorou -> VALIDA; piorou -> PIOROU
ia = nova_ia()
ia.inicio = time.time() - 60
ia.n_ataques = 120
ia.mortes = 0
ia.travadas = 2
ia.n_ataques_sem_inimigo = 0
ia.hp_min = 0.90
ia.resumo_anterior = {"ataques_por_min": 10, "mortes": 1, "travadas": 5,
                      "ataques_sem_inimigo": 0, "hp_min_pct": 50, "pontos": 100}
av = ia.avaliar_rodada()
check("autoavaliacao: pontos subiram + mortes zeraram -> MELHORIA VALIDA",
      "MELHORIA VALIDA" in av["veredito_geral"], av["veredito_geral"])
ia2 = nova_ia()
ia2.inicio = time.time() - 60
ia2.n_ataques = 10
ia2.mortes = 2
ia2.resumo_anterior = {"ataques_por_min": 50, "mortes": 0, "travadas": 2,
                       "ataques_sem_inimigo": 0, "hp_min_pct": 90, "pontos": 500}
av2 = ia2.avaliar_rodada()
check("autoavaliacao: pontos cairam -> PIOROU",
      "PIOROU" in av2["veredito_geral"], av2["veredito_geral"])
ia3 = nova_ia()
ia3.resumo_anterior = None
check("autoavaliacao: sem base -> PRIMEIRA RODADA",
      "PRIMEIRA RODADA" in ia3.avaliar_rodada()["veredito_geral"])
# tela escura 60 s: para em vez de ficar em loop (bug da rodada 19:02)
ia = nova_ia()
ia.hp_ant_raw = 0.0
ia.escuro_desde = time.time() - 61.0
r = ia.decidir(visao(hp=0.0, mana=0.0))
check("tela escura 60 s -> para a rodada (login/desconectado)",
      r[0].startswith("TELA ESCURA 60 s") and ia.parou != "", r[0])


# ---- 27) frasco inalcançavel, saida do checkpoint, resposta, precisao ----
PROMPT_LONGE = {"x": 750.0, "y": 430.0, "dist": 400.0}
# interagiveis: aproximacao sem chegar perto -> 1o ciclo ignora 30 s, 2o bloqueia
ia = nova_ia()
it = ia.interag
t0 = time.time()
it.passo(visao(hp=0.97, prompt=PROMPT_LONGE), t0, ia.mov, None, 0.97, False)
r = it.passo(visao(hp=0.97, prompt=PROMPT_LONGE), t0 + 0.5, ia.mov, None, 0.97, False)
check("interagiveis longe: indo ate o objeto (dur 100 ms)",
      r is not None and "indo ate o objeto" in r[0] and r[2] == 100, r[0] if r else None)
_bloq = None
for _s in range(1, 40):
    _t = t0 + 0.5 + _s * 0.5
    it.passo(visao(hp=0.97, prompt=PROMPT_LONGE), _t, ia.mov, None, 0.97, False)
    if (750 // 120, 430 // 120) in it.aprox_ignorado:
        _bloq = "ignorado-30s"
        break
check("interagiveis longe: 8 s sem chegar perto -> ignora 30 s (ciclo 1)",
      _bloq == "ignorado-30s", it.aprox_ignorado)
check("interagiveis longe: durante o ignore nao tenta",
      it.passo(visao(hp=0.97, prompt=PROMPT_LONGE), t0 + 20.0, ia.mov, None, 0.97, False) is None)
# 2o ciclo apos expirar o ignore -> bloqueia a celula na rodada
t1 = t0 + 31.0
it.passo(visao(hp=0.97, prompt=PROMPT_LONGE), t1, ia.mov, None, 0.97, False)
it.passo(visao(hp=0.97, prompt=PROMPT_LONGE), t1 + 0.5, ia.mov, None, 0.97, False)
for _s in range(1, 40):
    _t = t1 + 0.5 + _s * 0.5
    it.passo(visao(hp=0.97, prompt=PROMPT_LONGE), _t, ia.mov, None, 0.97, False)
    if (750 // 120, 430 // 120) in it.pontos_bloqueados:
        break
check("interagiveis longe: 2o ciclo falho -> celula bloqueada na rodada",
      (750 // 120, 430 // 120) in it.pontos_bloqueados, it.pontos_bloqueados)
check("interagiveis longe: celula bloqueada nao tenta mais",
      it.passo(visao(hp=0.97, prompt=PROMPT_LONGE), t1 + 60.0, ia.mov, None, 0.97, False) is None)
# aproximacao que chega perto nao bloqueia (dist cai para <= 300)
ia = nova_ia()
it = ia.interag
t0 = time.time()
it.passo(visao(hp=0.97, prompt=PROMPT_LONGE), t0, ia.mov, None, 0.97, False)
it.passo(visao(hp=0.97, prompt=PROMPT_LONGE), t0 + 0.5, ia.mov, None, 0.97, False)
r = it.passo(visao(hp=0.97, prompt={"x": 750.0, "y": 430.0, "dist": 100.0}),
             t0 + 1.0, ia.mov, None, 0.97, False)
check("interagiveis: chegou perto -> sessao de aproximacao zera (tenta o A)",
      r is not None and r[1][4] == 4096, r[0] if r else None)
# saida do checkpoint: nos primeiros 20 s nao para para ITEM/equipar,
# mas o prompt do waypoint/bau fica LIBERADO (correcao pos-morte 17:
# bloquear o prompt travava a saida para Keth pelo Mapa do Deserto)
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.sair_checkpoint_ate = time.time() + 20.0
_v = visao(hp=0.97, item_chao={"tier": "raro", "x": 800.0, "y": 450.0, "dist": 100.0})
labels = [ia.decidir(_v)[0] for _ in range(4)]
check("saida checkpoint: nao pega item nos primeiros 20 s",
      not any("ITEM" in l for l in labels), labels)
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.sair_checkpoint_ate = time.time() + 20.0
labels = [ia.decidir(visao(hp=0.97, prompt=PROMPT))[0] for _ in range(4)]
check("saida checkpoint: prompt do waypoint/bau liberado (saida para Keth)",
      any("INTERAGIR" in l for l in labels), labels)
# resposta: holds de movimento 100 ms (era 200 ms)
ia = nova_ia()
ia.hp_ant_raw = 1.0
r = ia.decidir(visao(hp=0.97))
check("resposta: EXPLORAR andar dura 100 ms",
      r[0] == "EXPLORAR andar" and r[2] == 100, (r[0], r[2]))
ia = nova_ia()
ia.hp_ant_raw = 1.0
INI_LONGE = {"x": 940.0, "y": 450.0, "dist": 220.0, "fonte": "barra"}
ia.decidir(visao(hp=0.97, ini=INI_LONGE))
r = ia.decidir(visao(hp=0.97, ini=INI_LONGE))
check("resposta: ATACAR APROXIMAR dura 100 ms",
      "APROXIMAR" in r[0] and r[2] == 100, (r[0], r[2]))
check("resposta: tick_ms padrao 60 (era 100)",
      mod.CONFIG_PADRAO["geral"]["tick_ms"] == 60,
      mod.CONFIG_PADRAO["geral"]["tick_ms"])
# precisao: movimento sozinho precisa de 3 leituras; barra continua 2
ia = nova_ia()
ia.hp_ant_raw = 1.0
MOV = {"x": 890.0, "y": 450.0, "dist": 170.0, "fonte": "movimento"}
ia.decidir(visao(hp=0.99, ini=MOV))
ia.decidir(visao(hp=0.935, ini=MOV))
ia.decidir(visao(hp=0.88, ini=MOV))
check("precisao: movimento sozinho com 2 leituras NAO trava hostil",
      not ia._hostil_estavel_ant, ia._hostil_estavel_ant)
ia.decidir(visao(hp=0.825, ini=MOV))
check("precisao: movimento sozinho com 2 ticks hostis NAO trava hostil",
      not ia._hostil_estavel_ant, ia._hostil_estavel_ant)
ia.decidir(visao(hp=0.77, ini=MOV))
check("precisao: movimento sozinho com 3 ticks hostis trava hostil",
      ia._hostil_estavel_ant, ia._hostil_estavel_ant)
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))
check("precisao: barra vermelha continua com 2 leituras",
      ia._hostil_estavel_ant, ia._hostil_estavel_ant)
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini={"x": 890.0, "y": 450.0, "dist": 400.0, "fonte": "barra"}))
check("precisao: barra longe nao confirmada conta como rejeicao",
      ia.n_sensor_rejeitado >= 1, ia.n_sensor_rejeitado)
ia = nova_ia()
ia.n_ataques = 100
ia.n_ataques_sem_inimigo = 0
check("precisao: 0 ataques sem inimigo -> 100%",
      ia.precisao_pct() == 100.0, ia.precisao_pct())
ia.n_ataques_sem_inimigo = 5
check("precisao: 5/100 sem inimigo -> 95%",
      ia.precisao_pct() == 95.0, ia.precisao_pct())

# ---- 28) historia primeiro + atualizacao de 3 min ----
m0 = mod.Missao(passo_inicial=0)
_hist = m0.progresso_historia()
check("historia: passo 0 = ~25% da historia (Ato 1 + metade do Ato 2)",
      24.0 <= _hist["pct"] <= 26.0, _hist["pct"])
check("historia: passo 4 avanca o %",
      mod.Missao(passo_inicial=4).progresso_historia()["pct"] > _hist["pct"])
check("historia: falta inclui Ato 3, Ato 6 e endgame (1.0: sem Cruel)",
      any("Ato 3" in f for f in _hist["falta"])
      and any("Ato 6" in f for f in _hist["falta"])
      and any("Endgame" in f for f in _hist["falta"]))
_ato2 = m0.lista_ato2()
check("missoes Ato 2: 10 missoes listadas",
      len(_ato2) == 10, len(_ato2))
check("missoes Ato 2: primeira a concluir e A Crown of Stone (em andamento)",
      _ato2[1]["nome"] == "A Crown of Stone"
      and _ato2[1]["status"] == "em_andamento", _ato2[1])
check("missoes Ato 2: Cidade das Sete Aguas em andamento, Jamanra nao iniciada",
      any(m["nome"] == "A Cidade das Sete Águas" and m["status"] == "em_andamento" for m in _ato2)
      and any(m["nome"] == "Jamanra / The Dreadnought" and m["status"] == "nao_iniciada" for m in _ato2))
check("missoes Ato 2: Trail of Corruption ja concluida (chegou a Keth)",
      any(m["nome"] == "The Trail of Corruption" and m["status"] == "concluida" for m in _ato2))
check("modo historia: ligado por padrao",
      mod.CONFIG_PADRAO["geral"]["modo_historia"] is True)
# modo historia: com marcador da missao visivel, item comum fica no chao
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.sair_checkpoint_ate = 0.0
ia.modo_historia = True
_v = visao(hp=0.97, item_chao={"tier": "raro", "x": 800.0, "y": 450.0, "dist": 100.0})
_v["minimapa_marcador"] = {"rumo": (19000, 0), "dist_px": 100.0}
labels = [ia.decidir(_v)[0] for _ in range(4)]
check("modo historia: item raro com marcador da missao -> nao para",
      not any("ITEM" in l for l in labels), labels)
ia2 = nova_ia()
ia2.hp_ant_raw = 1.0
ia2.sair_checkpoint_ate = 0.0
ia2.modo_historia = True
_v2 = visao(hp=0.97, item_chao={"tier": "unico", "x": 800.0, "y": 450.0, "dist": 100.0})
_v2["minimapa_marcador"] = {"rumo": (19000, 0), "dist_px": 100.0}
labels2 = [ia2.decidir(_v2)[0] for _ in range(4)]
check("modo historia: item unico com marcador -> para sim",
      any("ITEM" in l for l in labels2), labels2)
# waypoint modo historia: segura o painel 10 s para calibrar
_vg = mod.ViagemWaypoint(modo_historia=True)
_t0 = time.time()
_vg.painel_aberto("Vale dos Titãs", _t0)
_r = _vg.passo(visao(dialogo=True), _t0 + 1.0)
check("waypoint historia: painel segurado (aguardando calibracao)",
      _r is not None and "aguardando calibracao" in _r[0], _r[0] if _r else None)
_r = _vg.passo(visao(dialogo=True), _t0 + 11.0)
check("waypoint historia: apos 10 s calibra o oeste (Keth via Caravana)",
      _r is not None and "calibrando" in _r[0] and _r[1][4] == mod.DPAD_ESQ,
      _r[0] if _r else None)
_vg2 = mod.ViagemWaypoint(modo_historia=False)
_vg2.painel_aberto("Vale dos Titãs", _t0)
_r = _vg2.passo(visao(dialogo=True), _t0 + 1.0)
check("waypoint sem historia: calibra o oeste na hora",
      _r is not None and "calibrando" in _r[0] and _r[1][4] == mod.DPAD_ESQ,
      _r[0] if _r else None)
# atualizacao 3 min: 0 ataques + travadas subindo -> forca reavaliar
ia = nova_ia()
ia.hp_ant_raw = 1.0
_s1 = ia.atualizacao_3min(visao(hp=0.97), time.time())
check("atualizacao 3 min: 1a chamada sem ajustes (sem base)",
      _s1["ajustes"] == [], _s1["ajustes"])
ia.travadas = 2
_s2 = ia.atualizacao_3min(visao(hp=0.97), time.time() + 180.0)
check("atualizacao 3 min: 0 ataques + travadas -> forca reavaliar",
      ia._forcar_reavaliar and any("REAVALIAR" in a for a in _s2["ajustes"]),
      _s2["ajustes"])
check("atualizacao 3 min: sem inimigo/marcador -> rumo girado 90 graus",
      ia.mov.rumo_fuga is not None, ia.mov.rumo_fuga)
check("atualizacao 3 min: snap traz historia e precisao",
      "historia_pct" in _s2 and "precisao_pct" in _s2, _s2)

# ---- 29) melhorias 23:46-23:47: marcador azul, guarda na pausa, flanco,
# rolar-atraves, navegacao do waypoint com pins, confirmar viagem ----
# marcador azul: passo 0 segue o waypoint; passo 1 nao desvia a missao
AZUL = {"cor": "azul", "x": 1300.0, "y": 100.0, "dist_px": 120.0,
        "rumo": (19000, 0)}
ia = nova_ia()
ia.hp_ant_raw = 1.0
r = ia.decidir(visao(hp=0.97, mm_azul=AZUL))
check("waypoint: marcador azul no passo 0 -> segue o waypoint",
      ia.mov.rumo_minimapa == (19000, 0) and "EXPLORAR" in r[0],
      (r[0], ia.mov.rumo_minimapa))
ia = nova_ia()
ia.missao.passo = 1
ia.hp_ant_raw = 1.0
r = ia.decidir(visao(hp=0.97, mm_azul=AZUL))
check("waypoint: marcador azul no passo 1 nao desvia a missao",
      ia.mov.rumo_minimapa is None, ia.mov.rumo_minimapa)


def _ciclo_completo(chefe):
    _ia = nova_ia()
    _ia.hp_ant_raw = 1.0
    _nr = {"x": 880, "y": 450, "dist": 160, "fonte": "barra"}
    for _ in range(6):
        _ia.decidir(visao(hp=0.97, ini=_nr, n_barras=1, chefe=chefe))
    return _ia.decidir(visao(hp=0.97, ini=_nr, n_barras=1, chefe=chefe))


r = _ciclo_completo(True)
check("combate: pausa contra chefe levanta o escudo (RT=255)",
      r[0] == "ATACAR pausa entre combos" and r[1][6] == 255, r)
r = _ciclo_completo(False)
check("combate: pausa sem chefe nao levanta o escudo (RT=0)",
      r[0] == "ATACAR pausa entre combos" and r[1][6] == 0, r)


def _aproximar(chefe):
    _ia = nova_ia()
    _ia.hp_ant_raw = 1.0
    _ia.decidir(visao(hp=0.97, ini=INI_LONGE, chefe=chefe))
    return _ia.decidir(visao(hp=0.97, ini=INI_LONGE, chefe=chefe))


r = _aproximar(True)
check("combate: flanco contra chefe gira o movimento 35 graus",
      "APROXIMAR" in r[0] and abs(r[1][0] - 14744) <= 2
      and abs(r[1][1] - 10324) <= 2, r[1])
check("combate: flanco mantem a mira no chefe (rx, ry intactos)",
      r[1][2] == 20000 and r[1][3] == 0, r[1])
r = _aproximar(False)
check("combate: sem chefe a aproximacao e de frente",
      "APROXIMAR" in r[0] and r[1][0] == 18000 and r[1][1] == 0, r[1])
# rolar-atraves: rajada com chefe colado rola de lado, nao para tras
# (dir_atual fixado: o explorar usa jitter e a direcao seria aleatoria)
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))
ia.mov.dir_atual = (18000, 0)
ia.decidir(visao(hp=0.60, ini=INI, chefe=True))  # rajada -37% (suspeita)
r = ia.decidir(visao(hp=0.60, ini=INI, chefe=True))  # confirma: rola de lado
# recuar() vira dir_atual p/ tras (-18000, 0) e reposicionar() gira
# 90 graus a direita dele -> (0, +18000): passo LATERAL, nao reto
check("combate: rajada com chefe colado rola de lado (LB+RT)",
      r[0] == "RAJADA CHEFE recuar" and r[1][4] == mod.LB
      and r[1][6] == 255 and r[1][0] == 0 and r[1][1] == 18000, r)
check("combate: rolar-atraves contado", ia.n_rolar_atraves == 1,
      ia.n_rolar_atraves)
# controle: rajada sem chefe recua reto para tras
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))
ia.mov.dir_atual = (18000, 0)
ia.decidir(visao(hp=0.60, ini=INI))  # rajada -37% (suspeita)
r = ia.decidir(visao(hp=0.60, ini=INI))  # confirma: recua reto
check("combate: rajada sem chefe recua reto para tras",
      r[0] == "RAJADA CHEFE recuar" and r[1][0] == -18000
      and r[1][1] == 0, r[1])
# navegacao do waypoint com pins calibrados (mouse + D-pad + A)
# Keth via Caravana (frente 1): o pin calibrado e o da Caravana, nao
# o de Keth — Keth so existe no Mapa do Deserto, dentro da Caravana.
ia = nova_ia()
ia.mouse.mouse = FakeMouse()
ia.mouse.Button = FakeBtn
ia.mouse.ativo = True
ia.mouse.comandos = {"mover": True, "clicar": True, "duplo_clique": False,
                     "botao_direito": True, "rolar": False}
vw = mod.ViagemWaypoint(modo_historia=True, cfg={
    "waypoint": {"pins": {"Caravana Ardura": [530, 610], "Vale dos Titãs": [810, 700]},
                 "destino": "Keth", "navegar_mouse": True}})
t0 = time.time()
vw.painel_aberto("Vale dos Titãs", t0)
r = vw.passo({"dialogo": True}, t0 + 1.0)
check("waypoint nav: painel segurado antes de viajar",
      r is not None and "aguardando calibracao" in r[0], r[0] if r else None)
r = vw.passo({"dialogo": True}, t0 + 11.0, ia.mouse)
check("waypoint nav: apos 10 s clica no pin da Caravana com o mouse",
      r is not None and "viajar (mouse)" in r[0]
      and ia.mouse.mouse.pos == (530, 610)
      and ("left", 1) in ia.mouse.mouse.cliques,
      (r[0] if r else None, ia.mouse.mouse.pos, ia.mouse.mouse.cliques))
r = vw.passo({"dialogo": True}, t0 + 12.6, ia.mouse)
check("waypoint nav: clique so seleciona -> confirma com A",
      r is not None and "confirmando com A" in r[0] and r[1][4] == 4096,
      r)
r = vw.passo({"dialogo": True}, t0 + 18.0, ia.mouse)
check("waypoint nav: A sem viajar -> prepara D-pad",
      r is not None and "aguardando confirmacao" in r[0], r[0] if r else None)
r = vw.passo({"dialogo": True}, t0 + 18.5, ia.mouse)
check("waypoint nav: D-pad BOTAO para o oeste (nao analogico)",
      r is not None and "D-pad ESQUERDA" in r[0] and r[1][4] == 4
      and r[1][0] == 0 and r[1][1] == 0,
      r)
r = vw.passo({"dialogo": True}, t0 + 19.5, ia.mouse)
check("waypoint nav: D-pad termina com A para viajar",
      r is not None and "A" in r[0] and r[1][4] == 4096, r)
# missao: avancar_para_zona so avanca para o proximo passo
_m = mod.Missao(passo_inicial=0)
check("missao: avancar_para_zona Keth vai para o passo 1",
      _m.avancar_para_zona("Keth") is not None and _m.passo == 1, _m.passo)
_m2 = mod.Missao(passo_inicial=0)
check("missao: avancar_para_zona Caravana nao pula etapas",
      _m2.avancar_para_zona("Caravana Ardura") is None and _m2.passo == 0,
      _m2.passo)
# confirmar viagem: painel fechou + loading + frame vivo -> avanca
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.missao.passo = 0
ia.viagem.navegando = {"destino": "Keth", "etapa": "aguardar",
                       "desde": time.time(), "tentativas": 1}
t = time.time()
ia.confirmar_viagem({"dialogo": False, "hp": 0.97, "mana": 0.9}, t)
check("viagem: painel fechou apos navegar -> aguardando loading",
      ia.viagem.viagem_aguardando == "Keth" and ia.viagem.navegando is None,
      ia.viagem.viagem_aguardando)
ia.confirmar_viagem({"dialogo": False, "hp": 0.0, "mana": 0.0,
                     "media_geral": 30.0}, t + 1.0)
check("viagem: tela escura marca o inicio do loading",
      ia._viagem_escuro_desde is not None, ia._viagem_escuro_desde)
ia.confirmar_viagem({"dialogo": False, "hp": 0.97, "mana": 0.9}, t + 4.0)
check("viagem: loading + frame vivo -> passo da missao avanca p/ Keth",
      ia.missao.passo == 1 and ia.viagem.viagem_aguardando is None,
      ia.missao.passo)
# sem confirmacao em 60 s -> desiste sem avancar
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.missao.passo = 0
ia.viagem.navegando = {"destino": "Keth", "etapa": "aguardar",
                       "desde": time.time(), "tentativas": 1}
t = time.time()
ia.confirmar_viagem({"dialogo": False, "hp": 0.97, "mana": 0.9}, t)
ia.confirmar_viagem({"dialogo": False, "hp": 0.97, "mana": 0.9}, t + 61.0)
check("viagem: sem confirmacao em 60 s -> desiste sem avancar",
      ia.missao.passo == 0 and ia.viagem.viagem_aguardando is None,
      ia.missao.passo)
# loading curto (< 2 s) -> nao confirma chegada
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.missao.passo = 0
ia.viagem.navegando = {"destino": "Keth", "etapa": "aguardar",
                       "desde": time.time(), "tentativas": 1}
t = time.time()
ia.confirmar_viagem({"dialogo": False, "hp": 0.97, "mana": 0.9}, t)
ia.confirmar_viagem({"dialogo": False, "hp": 0.0, "mana": 0.0,
                     "media_geral": 30.0}, t + 1.0)
ia.confirmar_viagem({"dialogo": False, "hp": 0.97, "mana": 0.9}, t + 1.5)
check("viagem: loading < 2 s nao confirma chegada",
      ia.missao.passo == 0, ia.missao.passo)
# salvar_config: persiste o valor e preserva _doc/_comentario
# (parte de uma copia do config real, que tem _doc)
_td2 = tempfile.TemporaryDirectory()
import shutil
shutil.copy(Path("/home/hatch/workspace/pc-access/ia-config.json"),
            Path(_td2.name) / "ia-config.json")
mod.CONFIG_ARQUIVO = Path(_td2.name) / "ia-config.json"
_cfg = mod.carregar_config()[0]
_cfg["sobrevivencia"]["afastar_chefe_s"] = 3.0
mod.salvar_config(_cfg)
_dados = json.loads(mod.CONFIG_ARQUIVO.read_text(encoding="utf-8"))
check("config: salvar_config persiste o valor",
      _dados["sobrevivencia"]["afastar_chefe_s"] == 3.0,
      _dados["sobrevivencia"].get("afastar_chefe_s"))
check("config: salvar_config preserva _doc",
      "_doc" in _dados["sobrevivencia"], _dados["sobrevivencia"].keys())
mod.CONFIG_ARQUIVO = Path("/home/hatch/workspace/pc-access/ia-config.json")
mod.CONFIG, _, _ = mod.carregar_config()
_td2.cleanup()

# ---- 30) guia IA jogos complexos + glossario + confianca-06 + interagiveis ----
# confianca: a formula reproduz as regras de 2/3 leituras (limiar 0.6)
check("confianca: barra 2 leituras = 0.7",
      abs(mod.confianca_inimigo("barra", 2) - 0.7) < 1e-9,
      mod.confianca_inimigo("barra", 2))
check("confianca: movimento sozinho 2 leituras = 0.5 (abaixo de 0.6)",
      abs(mod.confianca_inimigo("movimento", 2) - 0.5) < 1e-9,
      mod.confianca_inimigo("movimento", 2))
check("confianca: movimento 3 leituras = 0.6 (atinge o limiar)",
      abs(mod.confianca_inimigo("movimento", 3) - 0.6) < 1e-9,
      mod.confianca_inimigo("movimento", 3))
check("confianca: movimento + chefe 2 leituras = 0.7",
      abs(mod.confianca_inimigo("movimento", 2, chefe_perto=True) - 0.7) < 1e-9,
      mod.confianca_inimigo("movimento", 2, chefe_perto=True))
check("confianca: movimento + dano 2 leituras = 0.7",
      abs(mod.confianca_inimigo("movimento", 2, tomou_dano=True) - 0.7) < 1e-9,
      mod.confianca_inimigo("movimento", 2, tomou_dano=True))
check("confianca: barra 1 leitura = 0.6 (limiar, mas o latch exige 2)",
      abs(mod.confianca_inimigo("barra", 1) - 0.6) < 1e-9,
      mod.confianca_inimigo("barra", 1))
# IoU: caixas iguais = 1, sem sobreposicao = 0, metade = ~1/3
check("iou: caixas iguais = 1.0",
      mod.iou_caixas({"x": 0, "y": 0, "w": 10, "h": 10},
                     {"x": 0, "y": 0, "w": 10, "h": 10}) == 1.0)
check("iou: sem sobreposicao = 0.0",
      mod.iou_caixas({"x": 0, "y": 0, "w": 10, "h": 10},
                     {"x": 100, "y": 100, "w": 10, "h": 10}) == 0.0)
check("iou: metade sobreposta ~1/3",
      abs(mod.iou_caixas({"x": 0, "y": 0, "w": 10, "h": 10},
                         {"x": 5, "y": 0, "w": 10, "h": 10}) - 1 / 3) < 0.01)
_b = [(100.0, 100.0, 50.0, 24, 4), (101.0, 100.0, 52.0, 24, 4),
      (300.0, 100.0, 200.0, 24, 4)]
check("iou: dedup junta barras sobrepostas (3 -> 2)",
      len(mod.dedup_barras(_b, 0.7)) == 2, len(mod.dedup_barras(_b, 0.7)))
check("iou: dedup com limiar 0.95 nao junta (3 -> 3)",
      len(mod.dedup_barras(_b, 0.95)) == 3, len(mod.dedup_barras(_b, 0.95)))
# rotulo + mesma deteccao
check("rotulo: chefe = CHEFE", mod.rotulo_inimigo(INI, True) == "CHEFE")
check("rotulo: barra = INIMIGO", mod.rotulo_inimigo(INI, False) == "INIMIGO")
check("rotulo: movimento = MOVIMENTO",
      mod.rotulo_inimigo({"fonte": "movimento"}, False) == "MOVIMENTO")
check("mesma deteccao: 10 px = mesma",
      mod.mesma_deteccao({"x": 0, "y": 0}, {"x": 10, "y": 0}, 80))
check("mesma deteccao: 200 px = outra",
      not mod.mesma_deteccao({"x": 0, "y": 0}, {"x": 200, "y": 0}, 80))
# latch conta a deteccao, poe o rotulo e registra a confianca
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))
check("precisao deteccao: latch conta 1 confirmada",
      ia.n_deteccao_confirmada == 1, ia.n_deteccao_confirmada)
check("precisao deteccao: rotulo na deteccao",
      ia.inimigo_estavel.get("rotulo") == "INIMIGO", ia.inimigo_estavel)
check("precisao deteccao: confianca registrada 0.8",
      abs(ia.confianca_atual - 0.8) < 1e-9, ia.confianca_atual)
_v = visao(hp=0.97, ini=INI)
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(_v)
s = ia.sensores_texto(_v, time.time())
check("precisao deteccao: overlay mostra CF0.8", "CF0.8" in s, s)
ia = nova_ia()
ia.n_deteccao_confirmada = 3
ia.n_sensor_rejeitado = 1
check("precisao deteccao: 3 confirmadas + 1 rejeitada = 75%",
      ia.precisao_deteccao_pct() == 75.0, ia.precisao_deteccao_pct())
ia.n_deteccao_confirmada = 0
ia.n_sensor_rejeitado = 0
check("precisao deteccao: sem dados = 0%",
      ia.precisao_deteccao_pct() == 0.0, ia.precisao_deteccao_pct())
# reacao humana: 250 ms antes do 1o golpe num inimigo novo
# (min=max=250: deterministico — na rodada real e 180-450 ms)
ia = nova_ia()
ia.cfg["execucao"]["tempo_reacao_min_ms"] = 250
ia.cfg["execucao"]["tempo_reacao_max_ms"] = 250
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
r = ia.decidir(visao(hp=0.97, ini=INI))
check("humano: reacao 250ms — 1o golpe nao sai na hora",
      r[0] == "ATACAR APROXIMAR andar", r[0])
time.sleep(0.3)
r = ia.decidir(visao(hp=0.97, ini=INI))
check("humano: apos 250ms o combo comeca no Y",
      r[0] == "ATACAR COMBO Y Pancada", r[0])
# sob dano o revidar nao espera a reacao (o frasco de 90% sai antes,
# como na secao 4 — o revidar vem no tick seguinte, sem esperar os
# 250 ms de reacao humana)
ia = nova_ia()
ia.cfg["execucao"]["tempo_reacao_min_ms"] = 250
ia.cfg["execucao"]["tempo_reacao_max_ms"] = 250
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.99, ini=INI))
ia.decidir(visao(hp=0.895, ini=INI))
r = ia.decidir(visao(hp=0.84, ini=INI))
check("humano: sob dano o frasco de 90% sai antes do revidar",
      r[0] == "FRASCO vida", r[0])
r = ia.decidir(visao(hp=0.785, ini=INI))
check("humano: sob dano o revidar nao espera a reacao",
      r[0].startswith("REVIDAR"), r[0])
# hesitacao: 100% pausa antes do combo; contra chefe nao hesita
# (min=max=200: deterministico — na rodada real e 250-600 ms)
ia = nova_ia()
ia.cfg["execucao"]["hesitacao_prob"] = 1.0
ia.cfg["execucao"]["hesitacao_min_ms"] = 200
ia.cfg["execucao"]["hesitacao_max_ms"] = 200
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
r = ia.decidir(visao(hp=0.97, ini=INI))
check("humano: hesitacao 100% pausa antes do combo",
      r[0] == "ATACAR hesitar" and r[2] == 200, r)
ia = nova_ia()
ia.cfg["execucao"]["hesitacao_prob"] = 1.0
ia.cfg["execucao"]["hesitacao_min_ms"] = 200
ia.cfg["execucao"]["hesitacao_max_ms"] = 200
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))
r = ia.decidir(visao(hp=0.97, ini=INI, chefe=True))
# o 1o passo e o da rotacao atual contra o chefe (T2 = LB Salto,
# 08/12/2026) — o teste e "nao hesita", nao "o 1o passo e Y".
_rot_chefe = mod.IAVisual.SEQUENCIAS_CHEFE[ia.cfg["combo"]["indice_chefe"]]
check("humano: contra chefe nao hesita",
      r[0] == "ATACAR COMBO " + mod.IAVisual.COMBO_BOTOES[_rot_chefe[0]][1],
      r[0])
# variacao de direcao: gira no maximo 5 graus, preserva a magnitude
_mv = mod.Movimentacao((-19000, 4000))
_rng = mod.random.Random(0)
lx, ly = _mv.variar_direcao(18000, 0, 5, _rng)
_ang = math.degrees(math.atan2(ly, lx))
check("humano: variacao gira no maximo 5 graus", abs(_ang) <= 5.0, _ang)
check("humano: variacao preserva a magnitude",
      abs(math.hypot(lx, ly) - 18000) <= 2, math.hypot(lx, ly))
check("humano: variacao 0 nao muda nada",
      _mv.variar_direcao(18000, 0, 0) == (18000, 0))
# aproximar de longe (> 180 px, fora do alcance do combo) varia o
# angulo; de perto nao (dist 220: confirma a barra — limite 250 px —
# e esta fora do alcance do combo, 180 px)
_LONGE = {"x": 940.0, "y": 450.0, "dist": 220.0, "fonte": "barra"}
ia = nova_ia()
ia.cfg["execucao"]["variacao_aproximar_graus"] = 5
ia._rng = mod.random.Random(0)
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=_LONGE))
r = ia.decidir(visao(hp=0.97, ini=_LONGE))
_ang = math.degrees(math.atan2(r[1][1], r[1][0]))
check("humano: aproximar de longe varia o angulo (<= 5 graus)",
      "APROXIMAR" in r[0] and abs(_ang) <= 5.0, (r[0], _ang))
check("humano: aproximar de longe nao e perfeitamente reto",
      r[1][0] != 18000 or r[1][1] != 0, r[1])
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=_LONGE))
r = ia.decidir(visao(hp=0.97, ini=_LONGE))
check("humano: sem variacao a aproximacao e reta",
      r[1][0] == 18000 and r[1][1] == 0, r[1])
# ---- guia movimentos humanos (08/12/2026): reacao 180-450 ms,
# desvio +-12 px, hesitacao 12% (0,25-0,6 s), sequencias variaveis
check("humano: config padrao reacao 180-450 ms",
      mod.CONFIG_PADRAO["execucao"]["tempo_reacao_min_ms"] == 180
      and mod.CONFIG_PADRAO["execucao"]["tempo_reacao_max_ms"] == 450,
      mod.CONFIG_PADRAO["execucao"])
check("humano: config padrao hesitacao 12% (250-600 ms)",
      mod.CONFIG_PADRAO["execucao"]["hesitacao_prob"] == 0.12
      and mod.CONFIG_PADRAO["execucao"]["hesitacao_min_ms"] == 250
      and mod.CONFIG_PADRAO["execucao"]["hesitacao_max_ms"] == 600,
      mod.CONFIG_PADRAO["execucao"])
check("humano: config padrao desvio +-12 px e sequencias ligadas",
      mod.CONFIG_PADRAO["execucao"]["desvio_alvo_px"] == 12
      and mod.CONFIG_PADRAO["execucao"]["sequencias_variaveis"] is True,
      mod.CONFIG_PADRAO["execucao"])
# reacao aleatoria: o atraso sorteado fica entre 180 e 450 ms
ia = nova_ia()
ia.cfg["execucao"]["tempo_reacao_min_ms"] = 180
ia.cfg["execucao"]["tempo_reacao_max_ms"] = 450
ia.hp_ant_raw = 1.0
_t0 = time.time()
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))
_atraso = ia._reacao_ate - _t0
check("humano: reacao sorteada entre 180 e 450 ms",
      0.17 <= _atraso <= 0.48, _atraso)
# desvio +-12 px: aproximar de longe desvia pouco (<= ~4 graus) e
# nunca e perfeitamente reto (em ao menos uma de 5 sementes)
_vetores = []
for _s in range(5):
    _ia = nova_ia()
    _ia.cfg["execucao"]["desvio_alvo_px"] = 12
    _ia._rng = mod.random.Random(_s)
    _ia.hp_ant_raw = 1.0
    _ia.decidir(visao(hp=0.97, ini=_LONGE))
    _r = _ia.decidir(visao(hp=0.97, ini=_LONGE))
    _vetores.append(_r[1])
_angulos = [abs(math.degrees(math.atan2(v[1], v[0]))) for v in _vetores]
check("humano: desvio +-12 px gira no maximo ~4 graus",
      all(a <= 4.0 for a in _angulos), _angulos)
check("humano: desvio +-12 px muda pouco a magnitude (<= ~1100)",
      all(abs(math.hypot(v[0], v[1]) - 18000) <= 1100 for v in _vetores),
      [math.hypot(v[0], v[1]) for v in _vetores])
check("humano: desvio +-12 px nao e perfeitamente reto em ao menos 1 semente",
      any(v != (18000, 0) for v in _vetores), _vetores)
# sequencias variaveis: a abertura varia (aproximar/recuar/combo) e
# o combo comeca em ate 5 ticks; contra chefe nao ha sequencia
ia = nova_ia()
ia.cfg["execucao"]["sequencias_variaveis"] = True
ia._rng = mod.random.Random(0)
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
r = ia.decidir(visao(hp=0.97, ini=INI))
check("humano: sequencia variavel — 1a fase e aproximar, recuar ou combo",
      r[0] in ("ATACAR APROXIMAR andar", "ATACAR RECUAR andar",
               "ATACAR COMBO Y Pancada"), r[0])
_rotulos = [r[0]]
for _ in range(4):
    _r = ia.decidir(visao(hp=0.97, ini=INI))
    _rotulos.append(_r[0])
check("humano: sequencia variavel — combo comeca em ate 5 ticks",
      "ATACAR COMBO Y Pancada" in _rotulos, _rotulos)
ia = nova_ia()
ia.cfg["execucao"]["sequencias_variaveis"] = True
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI, chefe=True))
r = ia.decidir(visao(hp=0.97, ini=INI, chefe=True))
# vai direto ao combo: o 1o passo e o da rotacao atual (T2 = LB Salto).
_rot_chefe = mod.IAVisual.SEQUENCIAS_CHEFE[ia.cfg["combo"]["indice_chefe"]]
check("humano: contra chefe nao ha sequencia variavel (vai direto ao combo)",
      r[0] == "ATACAR COMBO " + mod.IAVisual.COMBO_BOTOES[_rot_chefe[0]][1],
      r[0])
# ---- 31) correcoes binarias (08/12/2026): SIM/NAO claros nos
# detectores/decisoes — chave liga/desliga por fonte + limiar unico
check("binario: config padrao tem as 3 fontes ligadas",
      mod.CONFIG_PADRAO["binario"] == {"inimigo_barra": True,
                                       "inimigo_movimento": True,
                                       "inimigo_dano": True},
      mod.CONFIG_PADRAO["binario"])
check("binario: barra DESLIGADA zera a base (2 leituras = 0.1, nao 0.7)",
      mod.confianca_inimigo("barra", 2,
                            fontes={"inimigo_barra": False}) == 0.1,
      mod.confianca_inimigo("barra", 2, fontes={"inimigo_barra": False}))
check("binario: movimento DESLIGADO nao confirma nem com chefe (0.4)",
      mod.confianca_inimigo("movimento", 3, chefe_perto=True,
                            fontes={"inimigo_movimento": False}) == 0.4,
      mod.confianca_inimigo("movimento", 3, chefe_perto=True,
                            fontes={"inimigo_movimento": False}))
check("binario: dano DESLIGADO zera a base (2 leituras + dano = 0.3)",
      abs(mod.confianca_inimigo("dano", 2, tomou_dano=True,
                                fontes={"inimigo_dano": False}) - 0.3) < 1e-9,
      mod.confianca_inimigo("dano", 2, tomou_dano=True,
                            fontes={"inimigo_dano": False}))
check("binario: fontes=None (padrao) mantem o comportamento antigo",
      mod.confianca_inimigo("barra", 2) == 0.7,
      mod.confianca_inimigo("barra", 2))
_cfg = mod.CONFIG_PADRAO
_b = lambda **kw: mod.decisoes_binarias(_cfg, **kw)
check("binario: inimigo vira SIM exatamente em 0.60 (e NAO em 0.59)",
      _b(confianca=0.59)["inimigo"] is False
      and _b(confianca=0.60)["inimigo"] is True, _b(confianca=0.60))
check("binario: sem confianca (None) inimigo e NAO",
      _b(confianca=None)["inimigo"] is False, _b(confianca=None))
check("binario: perigo vira SIM em rajada 10% (e NAO em 9%)",
      _b(rajada_pct=0.09, rajada_idade_s=1.0)["perigo"] is False
      and _b(rajada_pct=0.10, rajada_idade_s=1.0)["perigo"] is True,
      _b(rajada_pct=0.10, rajada_idade_s=1.0))
check("binario: rajada velha (> 10 s) nao e perigo",
      _b(rajada_pct=0.50, rajada_idade_s=11.0)["perigo"] is False
      and _b(rajada_pct=0.50, rajada_idade_s=10.0)["perigo"] is True,
      _b(rajada_pct=0.50, rajada_idade_s=11.0))
check("binario: critico vira SIM com HP 24% ou mana 9% (e NAO com 26%/11%)",
      _b(hp=0.24)["critico"] is True
      and _b(hp=0.26, mana=0.5)["critico"] is False
      and _b(hp=0.9, mana=0.09)["critico"] is True
      and _b(hp=0.26, mana=0.11)["critico"] is False,
      _b(hp=0.24))
check("binario: pode_interagir exige HP >= 50% e sem dano",
      _b(hp=0.49)["pode_interagir"] is False
      and _b(hp=0.51)["pode_interagir"] is True
      and _b(hp=0.9, tomando_dano=True)["pode_interagir"] is False,
      _b(hp=0.51))
check("binario: travado vira SIM em 1,2 s sem se mover (e NAO em 1,19 s)",
      _b(travado_s=1.19)["travado"] is False
      and _b(travado_s=1.2)["travado"] is True, _b(travado_s=1.2))
check("binario: chefe_colado so com chefe a <= 200 px",
      _b(chefe=True, chefe_dist_px=199)["chefe_colado"] is True
      and _b(chefe=True, chefe_dist_px=201)["chefe_colado"] is False
      and _b(chefe=False, chefe_dist_px=100)["chefe_colado"] is False
      and _b(chefe=True, chefe_dist_px=None)["chefe_colado"] is False,
      _b(chefe=True, chefe_dist_px=199))
check("binario: pode_atacar = inimigo E NAO perigo E NAO critico",
      _b(confianca=0.7)["pode_atacar"] is True
      and _b(confianca=0.7, rajada_pct=0.2,
              rajada_idade_s=1.0)["pode_atacar"] is False
      and _b(confianca=0.7, hp=0.1)["pode_atacar"] is False
      and _b(confianca=0.5)["pode_atacar"] is False,
      _b(confianca=0.7))
check("binario: deve_fugir = critico OU perigo",
      _b(hp=0.1)["deve_fugir"] is True
      and _b(rajada_pct=0.3, rajada_idade_s=1.0)["deve_fugir"] is True
      and _b(confianca=0.7)["deve_fugir"] is False,
      _b(confianca=0.7))
# integracao: fonte movimento desligada nao confirma inimigo ao vivo
_MOV = {"x": 890.0, "y": 450.0, "dist": 170.0, "fonte": "movimento"}
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=_MOV, chefe=True))
ia.decidir(visao(hp=0.97, ini=_MOV, chefe=True))
check("binario: movimento+chefe confirma com a fonte ligada",
      ia.inimigo_estavel is not None, ia.inimigo_estavel)
ia = nova_ia()
ia.cfg["binario"]["inimigo_movimento"] = False
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=_MOV, chefe=True))
r = ia.decidir(visao(hp=0.97, ini=_MOV, chefe=True))
check("binario: movimento DESLIGADO nao confirma (nem com chefe)",
      ia.inimigo_estavel is None, (ia.inimigo_estavel, r[0]))
ia.cfg["binario"]["inimigo_movimento"] = True
# overlay: a linha BIN propria mostra os SIM/NAO binarios
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))
check("binario: linha BIN mostra inimigo SIM e pode_atacar SIM",
      ia.binario_texto() == "IS PN CN AS FN", ia.binario_texto())
# ---- 32) rajada: confirmacao binaria em 2 ticks (08/12/2026 —
# "RAJ -81%" suspeito) + guarda anti-spam de frasco fora de combate
ia = nova_ia()
ia.hp_ant_raw = 0.97
ia.decidir(visao(hp=0.97, mana=0.9))  # calibra
r = ia.decidir(visao(hp=0.16, mana=0.9))  # queda -81% num tick
check("rajada: queda de 81% num tick sozinha NAO recua (suspeita)",
      "RAJADA" not in r[0] and "DESVIAR" not in r[0]
      and ia._rajada_suspeita is not None and ia.ult_rajada_pct == 0.0,
      (r[0], ia._rajada_suspeita, ia.ult_rajada_pct))
ia._rajada_suspeita = (0.97, 0.81, time.time() - 1.0)  # passou 0,5 s
r = ia.decidir(visao(hp=0.97, mana=0.9))  # HP voltou: leitura falsa
check("rajada: HP voltou no tick seguinte = leitura falsa (n=1)",
      ia.n_rajada_falsa == 1 and ia._rajada_suspeita is None
      and ia.ult_rajada_pct == 0.0, (ia.n_rajada_falsa, ia.ult_rajada_pct))
ia = nova_ia()
ia.hp_ant_raw = 0.97
ia.decidir(visao(hp=0.97, mana=0.9))  # calibra
ia.decidir(visao(hp=0.67, mana=0.9))  # queda -30% num tick (suspeita)
r = ia.decidir(visao(hp=0.67, mana=0.9))  # HP continua baixo: confirma
check("rajada: queda real confirma no tick seguinte (recua + frasco)",
      r[0] == "DESVIAR PROJÉTIL"
      and abs(ia.ult_rajada_pct - 0.30) < 1e-9
      and ia.frasco_urgente is True,
      (r[0], ia.ult_rajada_pct, ia.frasco_urgente))
check("rajada: confirmada NAO conta como falsa",
      ia.n_rajada_falsa == 0, ia.n_rajada_falsa)
# taxa de aprendizado: 2.0 dobra o passo do ajuste pos-morte
# (parte de 1,0 s para o teto 2,5 s nao mascarar o passo dobrado)
_td = tempfile.TemporaryDirectory()
mod.CONFIG_ARQUIVO = Path(_td.name) / "ia-config.json"
ia = nova_ia()
ia.cfg["aprendizado"]["taxa"] = 2.0
ia.cfg["sobrevivencia"]["afastar_chefe_s"] = 1.0
ia.hp_ant_raw = 1.0
ia.ult_rajada = time.time()
ia.ult_rajada_pct = 0.22
ia.chefe_ativo = True
af_antes = ia.cfg["sobrevivencia"]["afastar_chefe_s"]
ia.decidir(visao(hp=0.0, mana=0.9))
ia.decidir(visao(hp=0.0, mana=0.9))
r = ia.decidir(visao(hp=0.0, mana=0.9))
check("aprendizado: taxa 2.0 dobra o passo (afastar +1.0)",
      ia.cfg["sobrevivencia"]["afastar_chefe_s"] == min(2.5, af_antes + 1.0),
      ia.cfg["sobrevivencia"]["afastar_chefe_s"])
mod.CONFIG_ARQUIVO = Path("/home/hatch/workspace/pc-access/ia-config.json")
mod.CONFIG, _, _ = mod.carregar_config()
_td.cleanup()
# epoca: comeca em 0 (o rodar() incrementa a cada rodada)
ia = nova_ia()
check("epoca: comeca em 0", ia.epoca == 0, ia.epoca)
# interagiveis: A que abre painel/dialogo conta como aberto (progressao)
it = mod.Interagiveis({"hp_min": 0.5})
_mv = mod.Movimentacao((-19000, 4000))
_P = {"x": 700.0, "y": 400.0, "dist": 100.0}
it.passo({"prompt_interagir": _P, "dialogo": False}, time.time(),
         _mv, None, 0.97, False)
r = it.passo({"prompt_interagir": _P, "dialogo": False}, time.time(),
             _mv, None, 0.97, False)
check("interagiveis: prompt perto -> abre com A",
      r is not None and "A" in r[0], r[0] if r else None)
it.passo({"prompt_interagir": _P, "dialogo": True}, time.time() + 2.5,
         _mv, None, 0.97, False)
check("interagiveis: dialogo apos o A conta como aberto (progressao)",
      it.abertos == 1 and it.aguardando is None, (it.abertos, it.aguardando))

# ---- 31) item unico fantasma (Joao, 08/12/2026 01:24) ----
# EVIDENCIA AO VIVO (rodada 01:18): acao "ITEM UNICO — indo ate ele"
# toda hora; 8 "unicos" coletados, 0 reais. Causa medida em 2 frames:
# potes de barro do checkpoint (7132 px na mascara unico) e cristais
# da essencia do Lich passam no filtro de cor; a "coleta" era falsa
# (o rotulo tremia e "sumia" 2 s apos o A). Correcao:
# (a) etiqueta de texto e linha fina: exige w >= 2*h (fantasmas
#     medidos 19x10 e 10x12; rotulo real "Goldrim" ~25x6);
# (b) "unico" que reaparece na mesma celula ate 120 s apos uma coleta
#     era fantasma: desfaz a contagem, limpa o unico_para_equipar e
#     bloqueia a celula na rodada.
check("fantasma: blob 19x10 nao e etiqueta", not mod.etiqueta_texto(19, 10, 72))
check("fantasma: blob 10x12 nao e etiqueta", not mod.etiqueta_texto(10, 12, 50))
check("fantasma: rotulo 25x6 e etiqueta", mod.etiqueta_texto(25, 6, 90))
check("fantasma: rotulo 36x11 e etiqueta", mod.etiqueta_texto(36, 11, 152))
check("fantasma: componente grande nao e etiqueta", not mod.etiqueta_texto(74, 54, 1417))
ia4 = nova_ia()
eq4, mov4 = ia4.equip, ia4.mov
t = 200.0
r1 = eq4.passo(visao(hp=0.97, item_chao=ITEM_LICH), t, mov4, None)
r2 = eq4.passo(visao(hp=0.97, item_chao=ITEM_LICH), t + 0.5, mov4, None)
check("fantasma: 2a vista do unico -> A para pegar",
      r2 is not None and "ITEM UNICO" in r2[0], r2[0] if r2 else None)
eq4.passo(visao(hp=0.97, item_chao=None, item=None), t + 3.0, mov4, None)
check("fantasma: sumiu apos o A -> coletado conta 1",
      eq4.coletados["unico"] == 1 and eq4.unico_para_equipar,
      (eq4.coletados["unico"], eq4.unico_para_equipar))
r4 = eq4.passo(visao(hp=0.97, item_chao=ITEM_LICH), t + 13.0, mov4, None)
check("fantasma: reapareceu apos coleta -> passo None", r4 is None, r4)
check("fantasma: contagem desfeita", eq4.coletados["unico"] == 0,
      eq4.coletados["unico"])
check("fantasma: unico_para_equipar limpo", eq4.unico_para_equipar is False)
check("fantasma: celula bloqueada na rodada",
      (800 // 120, 450 // 120) in eq4.pontos_bloqueados, eq4.pontos_bloqueados)
check("fantasma: mesma celula continua ignorada",
      eq4.passo(visao(hp=0.97, item_chao={"tier": "unico", "x": 760.0,
                                          "y": 470.0, "dist": 100.0}),
                t + 14.0, mov4, None) is None)
# controle: unico de verdade em OUTRA celula depois da coleta nao e fantasma
ia5 = nova_ia()
eq5, mov5 = ia5.equip, ia5.mov
eq5.coletados["unico"] = 1
eq5.coletas = [("unico", 800.0, 450.0, 200.0)]
r5 = eq5.passo(visao(hp=0.97, item_chao={"tier": "unico", "x": 200.0,
                                         "y": 200.0, "dist": 100.0}),
               210.0, mov5, None)
check("fantasma: unico real em outra celula nao e bloqueado",
      r5 is None and (200 // 120, 200 // 120) not in eq5.pontos_bloqueados
      and eq5.coletados["unico"] == 1, (r5, eq5.coletados["unico"]))

# ---- 32) frente 3 + frente 1 (08/12/2026 06:0x): OCR, tier runa,
# waypoint chegado, anti-repeticao do reavaliar, fallback alternado,
# calibracao oeste da Caravana + Mapa do Deserto ----
# OCR: helpers puros (sem tesseract — nao precisam do binario)
check("ocr: 'Runa da Tempestade Menor' e runa", mod.eh_runa("Runa da Tempestade Menor"))
check("ocr: 'Lesser Storm Rune' e runa", mod.eh_runa("Lesser Storm Rune"))
check("ocr: 'Goldrim' nao e runa", not mod.eh_runa("Goldrim"))
check("ocr: texto vazio nao e runa", not mod.eh_runa(""))
check("ocr: normaliza acento p/ comparar", mod.normalizar_texto_ocr("Runa da Tempestade Menor") == "runa da tempestade menor")
check("ocr: normaliza 'RUNA' maiuscula", mod.normalizar_texto_ocr("RUNA") == "runa")
# OCR: classe com executor falso (sem binario no teste)
import threading as _th
_ocr = mod.OCR(executor=lambda crop, psm, lang: "Runa da Tempestade Menor")
_ocr.disponivel = True
check("ocr: ler_texto com executor falso", _ocr.ler_texto(None) == "Runa da Tempestade Menor")
_th.Thread(target=_ocr._trabalhar, daemon=True).start()
check("ocr: solicitar enfileira", _ocr.solicitar("item:6,3", None))
check("ocr: solicitar duplicado nao duplica", not _ocr.solicitar("item:6,3", None))
time.sleep(0.5)
_res = _ocr.coletar()
check("ocr: coletar devolve o resultado", ("item:6,3", "Runa da Tempestade Menor") in _res, _res)
# tier runa: avaliar_item re-tiera "unico" por cor quando o OCR diz runa
ia32 = nova_ia()
eq32 = ia32.equip
_cel_runa = (800 // 120, 450 // 120)
eq32.rotulos_ocr[_cel_runa] = "Runa da Tempestade Menor"
_t, _d = eq32.avaliar_item(visao(item_chao={"tier": "unico", "x": 800.0, "y": 450.0, "dist": 100.0}))
check("runa: OCR 'Runa...' re-tiera unico -> runa", _t == "runa", _t)
ia32b = nova_ia()
_t2, _d2 = ia32b.equip.avaliar_item(visao(item_chao={"tier": "unico", "x": 800.0, "y": 450.0, "dist": 100.0}))
check("runa: sem OCR continua unico", _t2 == "unico", _t2)
check("runa: prioridade maior que unico", mod.PRIORIDADE_TIER["runa"] < mod.PRIORIDADE_TIER["unico"])
# fantasma tambem vale para runa: pega e reaparece na mesma celula
ia32c = nova_ia()
eq32c, mov32c = ia32c.equip, ia32c.mov
eq32c.rotulos_ocr[_cel_runa] = "Runa da Tempestade Menor"
_t32 = 300.0
_ITEM_RUNA = {"tier": "unico", "x": 800.0, "y": 450.0, "dist": 100.0}
eq32c.passo(visao(hp=0.97, item_chao=_ITEM_RUNA), _t32, mov32c, None)
_r32 = eq32c.passo(visao(hp=0.97, item_chao=_ITEM_RUNA), _t32 + 0.5, mov32c, None)
check("runa: 2a vista -> A para pegar", _r32 is not None and "RUNA" in _r32[0], _r32[0] if _r32 else None)
eq32c.passo(visao(hp=0.97, item_chao=None, item=None), _t32 + 3.0, mov32c, None)
check("runa: sumiu apos o A -> coletado conta 1 (runa)",
      eq32c.coletados["runa"] == 1, eq32c.coletados["runa"])
check("runa: coletada nao vai para o equipar", eq32c.unico_para_equipar is False)
_r32b = eq32c.passo(visao(hp=0.97, item_chao=_ITEM_RUNA), _t32 + 13.0, mov32c, None)
check("runa: reapareceu apos coleta -> fantasma (passo None)", _r32b is None, _r32b)
check("runa: contagem desfeita", eq32c.coletados["runa"] == 0, eq32c.coletados["runa"])
check("runa: celula bloqueada na rodada", _cel_runa in eq32c.pontos_bloqueados, eq32c.pontos_bloqueados)
# waypoint chegado: azul perto nao e seguido (empurrava para a pedra)
check("waypoint: azul a 30px = chegou", mod.chegou_waypoint(30.0))
check("waypoint: azul a 44px = chegou", mod.chegou_waypoint(44.0))
check("waypoint: azul a 100px = nao chegou", not mod.chegou_waypoint(100.0))
ia32d = nova_ia()
ia32d.inicio = time.time() - 60
_r32d = ia32d.decidir(visao(hp=0.97, mm_azul={"cor": "azul", "x": 1250.0, "y": 100.0, "dist_px": 30.0, "rumo": (19000, 0)}))
check("waypoint: chegou -> NAO da mais o passo cego para o oeste",
      "passo para o oeste" not in _r32d[0], _r32d[0])
check("waypoint: chegou -> continua seguindo o rumo do marcador",
      ia32d.mov.rumo_minimapa == (19000, 0), ia32d.mov.rumo_minimapa)
ia32e = nova_ia()
ia32e.inicio = time.time() - 60
_r32e = ia32e.decidir(visao(hp=0.97, mm_azul={"cor": "azul", "x": 1250.0, "y": 100.0, "dist_px": 100.0, "rumo": (19000, 0)}))
check("waypoint: azul longe -> segue o azul (EXPLORAR)", "EXPLORAR" in _r32e[0], _r32e[0])
check("waypoint: azul longe -> rumo do minimapa setado", ia32e.mov.rumo_minimapa is not None)
# anti-repeticao do reavaliar: melhor abertura ja tentada -> pega a 2a
ia32f = nova_ia()
_t32f = time.time()
ia32f.ultimos_reavaliar = [((19000, 0), _t32f)]
_v32f = {"abertura": [(100.0, (19000, 0)), (90.0, (0, 19000)),
                      (80.0, (-19000, 0)), (70.0, (0, -19000))]}
_r32f = ia32f._iniciar_reavaliar(_v32f, _t32f, "teste")
check("reavaliar: nao repete a melhor abertura tentada ha pouco",
      ia32f.dir_reavaliar == (0, 19000), ia32f.dir_reavaliar)
ia32g = nova_ia()
ia32g.ultimos_reavaliar = [((19000, 0), _t32f), ((0, 19000), _t32f),
                           ((-19000, 0), _t32f), ((0, -19000), _t32f)]
_r32g = ia32g._iniciar_reavaliar(_v32f, _t32f, "teste")
check("reavaliar: todas tentadas -> pega a pior (eixo diferente)",
      ia32g.dir_reavaliar == (0, -19000), ia32g.dir_reavaliar)
# fallback alternado do explorar: abertura, depois parede
mv32 = mod.Movimentacao((-19000, 4000))
mv32.lado_parede = 1  # deterministico (o arquivo persiste entre rodadas)
mv32.rumo_abertura = (19000, 0)
mv32.travada_setor_ate = [time.time() + 1000.0] * 8  # todos punidos
_t32h = time.time()
_d32a = mv32.explorar(_t32h)
check("explorar: todos punidos -> usa a abertura",
      _d32a[0] > 10000 and abs(_d32a[1]) < 2000, _d32a)
_d32b = mv32.explorar(_t32h + 3.0)
check("explorar: abertura falhou de novo -> abraca a parede",
      _d32b[0] > 0 and _d32b[1] > 10000, _d32b)
# pins do painel: escolha oeste/leste (pura)
check("pins: oeste do Vale e o de menor x",
      mod.escolher_pin_oeste([(722, 415), (400, 500), (900, 300)], (722, 415)) == (400, 500))
check("pins: sem pin a oeste -> None",
      mod.escolher_pin_oeste([(722, 415), (900, 300)], (722, 415)) is None)
check("pins: leste da Caravana e o de maior x",
      mod.escolher_pin_leste([(700, 450), (1000, 450), (500, 450)], (700, 450)) == (1000, 450))
check("pins: sem pin a leste -> None",
      mod.escolher_pin_leste([(700, 450), (500, 450)], (700, 450)) is None)
# detectar_pins_painel: com o stub de cv2 (sem componentes) nao quebra
import numpy as _np
_img32 = _np.zeros((900, 1440, 3), dtype=_np.int16)
check("pins: stub sem componentes -> [] sem quebrar",
      mod.detectar_pins_painel(_img32) == [])
# viagem: calibracao oeste — pin da Caravana aparece a oeste do Vale
mod.MISSAO_ARQ = Path(tempfile.gettempdir()) / "test-missao.json"
_salvar_orig = mod.salvar_config
mod.salvar_config = lambda cfg=None: True  # nao escrever no config real
try:
    ia32h = nova_ia()
    vg32 = ia32h.viagem
    vg32.pins = {"Vale dos Titãs": [722, 415]}
    vg32.zona_atual = "Vale dos Titãs"
    vg32.painel_segurar_ate = 0.0
    _v32h = visao(dialogo=True)
    _v32h["pins_painel"] = [(722, 415), (400, 500)]
    _r32h = vg32.passo(_v32h, time.time(), None)
    check("viagem: pin a oeste vira Caravana calibrada",
          vg32.pins.get("Caravana Ardura") == [400, 500], vg32.pins)
    check("viagem: apos calibrar, navega para a Caravana",
          _r32h is not None and "WAYPOINT viajar" in _r32h[0], _r32h[0] if _r32h else None)
    # viagem: sem pin a oeste -> pan com D-pad ESQUERDA
    ia32i = nova_ia()
    vg32i = ia32i.viagem
    vg32i.pins = {"Vale dos Titãs": [722, 415]}
    vg32i.zona_atual = "Vale dos Titãs"
    vg32i.painel_segurar_ate = 0.0
    _v32i = visao(dialogo=True)
    _v32i["pins_painel"] = [(722, 415)]
    _r32i = vg32i.passo(_v32i, time.time(), None)
    check("viagem: sem pin a oeste -> D-pad ESQUERDA",
          _r32i is not None and _r32i[1][4] == mod.DPAD_ESQ, _r32i)
    # viagem: Mapa do Deserto na Caravana — Keth e o pin a leste
    ia32j = nova_ia()
    vg32j = ia32j.viagem
    vg32j.na_caravana = True
    _v32j = visao(dialogo=True)
    _v32j["pins_painel"] = [(700, 450), (1000, 450)]
    _r32j = vg32j.passo(_v32j, time.time(), None)
    check("mapa deserto: Keth = pin a leste do atual",
          vg32j.pins_mapa.get("Keth") == [1000, 450], vg32j.pins_mapa)
    check("mapa deserto: navega para Keth",
          _r32j is not None and "WAYPOINT viajar" in _r32j[0], _r32j[0] if _r32j else None)
    # missao: chegar na Caravana nao avanca o passo; ir a Keth avanca e limpa
    _missao_tmp = Path(tempfile.gettempdir()) / "test-missao.json"
    if _missao_tmp.exists():
        _missao_tmp.unlink()  # senao a rodada anterior (passo 1) contamina
    _m32 = mod.Missao()
    _m32.chegar_caravana()
    check("missao: chegar na Caravana marca na_caravana",
          _m32.na_caravana is True and _m32.passo == 0, (_m32.na_caravana, _m32.passo))
    _novo32 = _m32.avancar_para_zona("Keth")
    check("missao: avancar para Keth limpa na_caravana",
          _m32.passo == 1 and _m32.na_caravana is False, (_m32.passo, _m32.na_caravana))
finally:
    mod.salvar_config = _salvar_orig

# ---- 33) B generico de dialogo NAO fecha o painel durante a viagem ----
# (08/12/2026, rodada 8 tentativa 1: o painel fechava com B ~2-3 s
# depois do clique no pin, antes do confirmar-A viajar.)
# Comportamento antigo (navegando=None): dialogo ha > 2 s -> FECHAR dialogo.
ia33a = nova_ia()
ia33a.dialogo_desde = time.time() - 3.0
_r33a = ia33a.decidir(visao(hp=0.97, dialogo=True))
check("dialogo generico: sem viagem -> FECHAR dialogo com B",
      _r33a[0] == "FECHAR dialogo" and _r33a[1][4] == mod.B, _r33a[0])
# Com viagem em andamento: o B generico NAO dispara e o timer zera.
ia33b = nova_ia()
ia33b.viagem.navegando = {"destino": "Caravana Ardura", "etapa": "aguardar",
                          "desde": time.time(), "tentativas": 1}
ia33b.dialogo_desde = time.time() - 3.0
_r33b = ia33b.decidir(visao(hp=0.97, dialogo=True))
check("dialogo generico: navegando -> NAO fecha com B",
      _r33b[0] != "FECHAR dialogo", _r33b[0])
check("dialogo generico: navegando -> timer do dialogo zerado",
      ia33b.dialogo_desde is None and ia33b.fechou_dialogo is False,
      (ia33b.dialogo_desde, ia33b.fechou_dialogo))
check("dialogo generico: navegando -> viagem continua ativa",
      ia33b.viagem.navegando is not None
      and ia33b.viagem.navegando["destino"] == "Caravana Ardura",
      ia33b.viagem.navegando)
# Varios ticks seguidos com o painel aberto: nunca fecha enquanto navega.
ia33c = nova_ia()
ia33c.viagem.navegando = {"destino": "Caravana Ardura", "etapa": "dpad",
                          "desde": time.time(), "tentativas": 1}
_rot33c = [ia33c.decidir(visao(hp=0.97, dialogo=True))[0] for _ in range(5)]
check("dialogo generico: 5 ticks navegando -> nenhum FECHAR dialogo",
      "FECHAR dialogo" not in _rot33c, _rot33c)
# Viagem terminou (navegando=None): o B generico volta a valer.
ia33d = nova_ia()
ia33d.viagem.navegando = {"destino": "Caravana Ardura", "etapa": "aguardar",
                          "desde": time.time(), "tentativas": 1}
ia33d.dialogo_desde = time.time() - 3.0
ia33d.decidir(visao(hp=0.97, dialogo=True))
ia33d.viagem.navegando = None
ia33d.dialogo_desde = time.time() - 3.0
_r33d = ia33d.decidir(visao(hp=0.97, dialogo=True))
check("dialogo generico: viagem terminou -> FECHAR dialogo volta",
      _r33d[0] == "FECHAR dialogo", _r33d[0])

# ---- 34) minimapa fantasma (08/12/2026): dois icones azuis -> vale o leste ----
# (rodadas 9-12 + busca manual 09:44-09:57: o waypoint (leste, junto ao
# rotulo "Ponto de Controle") e um cristal azul (oeste-sul) eram
# mediados num fantasma a sudoeste; a IA seguia o fantasma para a
# parede e declarava "chegou" sem estar na pedra.)
import numpy as _np34
_crop34 = _np34.zeros((195, 260, 3), dtype=_np34.uint8)
_crop34[122:128, 121:127] = (200, 150, 50)  # cristal oeste (6x6)
_crop34[104:110, 173:179] = (200, 150, 50)  # waypoint leste (6x6)
_r34 = mod.direcao_marcador_minimapa(_crop34)
check("minimapa: dois azuis -> cor azul", _r34 is not None and _r34["cor"] == "azul", _r34)
check("minimapa: dois azuis -> vale o aglomerado LESTE (waypoint)",
      _r34 is not None and _r34["x"] > 1340, _r34["x"] if _r34 else None)
check("minimapa: dois azuis -> nao e a media fantasma (x~1330)",
      _r34 is not None and abs(_r34["x"] - 1330) > 10, _r34["x"] if _r34 else None)
check("minimapa: dois azuis -> rumo para leste-sul (lx>0, ly>0)",
      _r34 is not None and _r34["rumo"][0] > 0 and _r34["rumo"][1] > 0, _r34["rumo"] if _r34 else None)
# um so aglomerado: comportamento antigo (media = aglomerado)
_crop34b = _np34.zeros((195, 260, 3), dtype=_np34.uint8)
_crop34b[104:110, 173:179] = (200, 150, 50)
_r34b = mod.direcao_marcador_minimapa(_crop34b)
check("minimapa: um azul so -> acha o waypoint",
      _r34b is not None and 1350 < _r34b["x"] < 1362, _r34b["x"] if _r34b else None)
# vermelho continua funcionando (objetivo/saida)
_crop34c = _np34.zeros((195, 260, 3), dtype=_np34.uint8)
_crop34c[50:56, 200:206] = (50, 50, 200)  # vermelho BGR
_r34c = mod.direcao_marcador_minimapa(_crop34c)
check("minimapa: vermelho so -> cor vermelho",
      _r34c is not None and _r34c["cor"] == "vermelho", _r34c)
# agrupamento: fragmentos do mesmo icone viram um so aglomerado
check("minimapa: fragmentos proximos -> um aglomerado",
      len(mod._agrupar_pontos_minimapa([10, 11, 12, 50], [10, 11, 10, 10])) == 2,
      mod._agrupar_pontos_minimapa([10, 11, 12, 50], [10, 11, 10, 10]))
check("minimapa: sem pixels -> []",
      mod._agrupar_pontos_minimapa([], []) == [])

# ---- 35) B generico NAO fecha o painel na janela de seguranca ----
# (08/12/2026, rodada 13: painel abriu 09:58:44 e 10:01:12 e fechou
# com o B generico em 6-11 s, antes da navegacao comecar. Causa: o
# timer dialogo_desde era armado nos 1os ticks do painel — quando
# aguardando ainda bloqueia o ramo do waypoint — e nunca zerado
# enquanto o ramo roda (early return pula o reset); um unico tick
# sem o ramo disparava o B no ato. A guarda antiga so cobria
# navegando, que so existe DEPOIS da seguranca de 10 s.)
# Painel recem-aberto (A ha 5 s): o B generico NAO dispara.
ia35a = nova_ia()
ia35a.interag.abertos = 1
ia35a.interag.ult_a = time.time() - 5.0
ia35a.dialogo_desde = time.time() - 3.0
_r35a = ia35a.decidir(visao(hp=0.97, dialogo=True))
check("painel seguranca: A ha 5 s -> NAO fecha com B",
      _r35a[0] != "FECHAR dialogo", _r35a[0])
check("painel seguranca: A ha 5 s -> timer do dialogo zerado",
      ia35a.dialogo_desde is None and ia35a.fechou_dialogo is False,
      (ia35a.dialogo_desde, ia35a.fechou_dialogo))
# Ramo do waypoint rodando com timer velho armado: o ramo zera o timer.
ia35b = nova_ia()
ia35b.interag.abertos = 1
ia35b.interag.ult_a = time.time() - 5.0
ia35b.interag.aguardando = None
ia35b.dialogo_desde = time.time() - 3.0
_r35b = ia35b.decidir(visao(hp=0.97, dialogo=True))
check("painel seguranca: ramo do waypoint zera o timer velho",
      ia35b.dialogo_desde is None and ia35b.fechou_dialogo is False,
      (ia35b.dialogo_desde, ia35b.fechou_dialogo))
check("painel seguranca: ramo do waypoint assume o painel",
      "WAYPOINT painel" in _r35b[0], _r35b[0])
# Varios ticks com o painel recem-aberto: nunca fecha.
ia35c = nova_ia()
ia35c.interag.abertos = 1
ia35c.interag.ult_a = time.time() - 5.0
_rot35c = [ia35c.decidir(visao(hp=0.97, dialogo=True))[0]
           for _ in range(5)]
check("painel seguranca: 5 ticks com A ha 5 s -> nenhum FECHAR dialogo",
      "FECHAR dialogo" not in _rot35c, _rot35c)
# Claim velho (A ha 35 s, fora da janela de 30 s do ramo do waypoint
# e dos 15 s da guarda): o B generico volta a valer.
ia35d = nova_ia()
ia35d.interag.abertos = 1
ia35d.interag.ult_a = time.time() - 35.0
ia35d.dialogo_desde = time.time() - 3.0
_r35d = ia35d.decidir(visao(hp=0.97, dialogo=True))
check("painel seguranca: A ha 35 s -> FECHAR dialogo volta",
      _r35d[0] == "FECHAR dialogo" and _r35d[1][4] == mod.B, _r35d[0])

# ---- 36) rodada 17 (08/12/2026 10:15): inventario sequestrou a viagem ----
# Causa raiz: o View do equipar abriu o inventario no mesmo tick em que
# o painel de viagem abriu; o inventario da falso positivo de painel
# (icones dourados no topo + barra clara embaixo), a viagem rodou sobre
# ele, os orbes sumiram (HP 0) e a rodada parou por "tela escura 60 s"
# com o personagem VIVO (Vida 652/652 no print de 10:21).
# 36a) equipar NAO comeca com dialogo/painel aberto nem com viagem ativa.
ia36 = nova_ia(); ia36.equip.unico_para_equipar = True
check("r17: equipar nao comeca com dialogo=True",
      ia36.equip.equipar_passo(visao(dialogo=True), time.time(), ia36.mov, None, ia=ia36) is None)
ia36b = nova_ia(); ia36b.equip.unico_para_equipar = True
ia36b.viagem.ult_painel = time.time() - 5.0
check("r17: equipar nao comeca com painel aberto ha 5 s",
      ia36b.equip.equipar_passo(visao(), time.time(), ia36b.mov, None, ia=ia36b) is None)
ia36c = nova_ia(); ia36c.equip.unico_para_equipar = True
ia36c.viagem.navegando = {"destino": "Caravana Ardura", "etapa": "mouse",
                          "desde": time.time(), "tentativas": 0}
check("r17: equipar nao comeca com navegacao ativa",
      ia36c.equip.equipar_passo(visao(), time.time(), ia36c.mov, None, ia=ia36c) is None)
ia36d = nova_ia(); ia36d.equip.unico_para_equipar = True
ia36d.viagem.ult_painel = time.time() - 120.0
_r36d = ia36d.equip.equipar_passo(visao(), time.time(), ia36d.mov, None, ia=ia36d)
check("r17: equipar comeca normal com painel velho (120 s)",
      _r36d is not None and "EQUIPAR abrir inventario" in _r36d[0], _r36d)
# 36b) seguranca do painel: 3 s com pin calibrado, 10 s sem pin.
ia36e = nova_ia()
ia36e.viagem.pins["Caravana Ardura"] = [172, 736]
ia36e.viagem.ult_painel = 0.0
_t36e = time.time()
ia36e.viagem.painel_aberto("Vale dos Titãs", _t36e)
check("r17: seguranca de 3 s com pin da Caravana calibrado",
      abs((ia36e.viagem.painel_segurar_ate - _t36e) - 3.0) < 0.01,
      ia36e.viagem.painel_segurar_ate - _t36e)
ia36f = nova_ia()
ia36f.viagem.pins.pop("Caravana Ardura", None)
ia36f.viagem.ult_painel = 0.0
_t36f = time.time()
ia36f.viagem.painel_aberto("Vale dos Titãs", _t36f)
check("r17: seguranca de 10 s sem pin calibrado",
      abs((ia36f.viagem.painel_segurar_ate - _t36f) - 10.0) < 0.01,
      ia36f.viagem.painel_segurar_ate - _t36f)
# 36c) leitura invalida com inventario aberto -> fecha com B, sem contar escuro.
ia36g = nova_ia()
_r36g = ia36g.decidir(visao(hp=0.0, mana=0.0, inv=True))
check("r17: inventario aberto + HP 0 -> fecha com B, sem contar escuro",
      _r36g[0].startswith("FECHAR inventario") and _r36g[1][4] == mod.B
      and ia36g.escuro_desde is None, _r36g[0])
# 36d) leitura invalida com painel aberto -> aguarda sem contar escuro.
# (ult_fechou_dialogo recente tira o B generico do caminho; painel_fechado
# tira o ramo do waypoint — sobra o ramo da leitura invalida.)
ia36h = nova_ia()
ia36h.ult_fechou_dialogo = time.time()
ia36h.viagem.painel_fechado = True
ia36h.escuro_desde = time.time() - 30.0
_r36h = ia36h.decidir(visao(hp=0.0, mana=0.0, dialogo=True))
check("r17: painel aberto + HP 0 -> aguarda sem contar escuro",
      "painel" in _r36h[0] and ia36h.escuro_desde is not None
      and (time.time() - ia36h.escuro_desde) < 5.0, _r36h[0])
# 36e) cap de 120 s: painel aberto para sempre nao segura a rodada infinita.
ia36i = nova_ia()
ia36i.ult_fechou_dialogo = time.time()
ia36i.viagem.painel_fechado = True
ia36i._escuro_painel_desde = time.time() - 130.0
ia36i.escuro_desde = time.time() - 70.0
_r36i = ia36i.decidir(visao(hp=0.0, mana=0.0, dialogo=True))
check("r17: painel aberto ha 130 s + escuro 70 s -> para a rodada",
      _r36i[0].startswith("TELA ESCURA 60 s"), _r36i[0])
# 36f) confirmar_viagem: orbes escuros com o mundo claro NAO confirmam.
ia36j = nova_ia(); ia36j.missao.passo = 0
ia36j.viagem.navegando = {"destino": "Caravana Ardura", "etapa": "aguardar",
                          "desde": time.time(), "tentativas": 1}
_t36j = time.time()
ia36j.confirmar_viagem({"dialogo": False, "hp": 0.97, "mana": 0.9}, _t36j)
ia36j.confirmar_viagem({"dialogo": False, "hp": 0.0, "mana": 0.0,
                        "media_geral": 100.0}, _t36j + 1.0)
ia36j.confirmar_viagem({"dialogo": False, "hp": 0.97, "mana": 0.9}, _t36j + 4.0)
check("r17: orbes escuros com mundo claro NAO confirmam viagem",
      ia36j.missao.na_caravana is False
      and ia36j.viagem.viagem_aguardando is None,
      (ia36j.missao.na_caravana, ia36j.viagem.viagem_aguardando))
# 36g) confirmar_viagem: loading escuro de verdade confirma a chegada.
ia36k = nova_ia(); ia36k.missao.passo = 0
ia36k.viagem.navegando = {"destino": "Caravana Ardura", "etapa": "aguardar",
                          "desde": time.time(), "tentativas": 1}
_t36k = time.time()
ia36k.confirmar_viagem({"dialogo": False, "hp": 0.97, "mana": 0.9}, _t36k)
ia36k.confirmar_viagem({"dialogo": False, "hp": 0.0, "mana": 0.0,
                        "media_geral": 30.0}, _t36k + 1.0)
ia36k.confirmar_viagem({"dialogo": False, "hp": 0.97, "mana": 0.9}, _t36k + 4.0)
check("r17: loading escuro de verdade confirma chegada na Caravana",
      ia36k.missao.na_caravana is True
      and ia36k.viagem.viagem_aguardando is None,
      (ia36k.missao.na_caravana, ia36k.viagem.viagem_aguardando))
# Limpeza (poluicao entre execucoes): chegar_caravana() acima salva
# na_caravana=True no test-missao.json temporario (MISSAO_ARQ da secao
# 32); sem limpar, a proxima execucao carrega na_caravana=True e os
# testes da secao 32 (calibracao oeste) falham indo para o Mapa do
# Deserto. Apagar deixa a proxima execucao com o padrao (False).
try:
    Path(tempfile.gettempdir(), "test-missao.json").unlink(missing_ok=True)
except Exception:
    pass

# ---- 37) rodada 19 (08/12/2026 10:34-10:35): painel fantasma do chefe ----
# Causa raiz: com a barra do Gigante Ambulante na tela, o "dialogo"
# dispara sobre o MUNDO (pedra do waypoint + brilho do fogo lidos como
# painel) e a viagem "segura 3 s, clica no pin (172,736), confirma com A"
# no mundo, sem viajar — em loop. Prints 10:34:55 e 10:35:08 provam:
# mundo + chefe, sem painel. O painel REAL e tela cheia: a barra do
# chefe NAO pode estar visivel com ele aberto. O pin [172,736] era
# falso (calibrado sobre o mundo) e foi limpo do config — a proxima
# abertura real recalibra paneando para o oeste.
# 37a) com chefe na tela, o ramo da viagem NAO reivindica o "painel".
ia37 = nova_ia()
ia37.interag.abertos = 1
ia37.interag.ult_a = time.time() - 5.0
ia37.interag.aguardando = None
_r37 = ia37.decidir(visao(hp=0.97, dialogo=True, chefe=True))
check("r19: chefe na tela -> ramo da viagem nao reivindica o painel",
      "WAYPOINT" not in _r37[0], _r37[0])
# 37b) sem chefe, o mesmo estado reivindica o painel (controle).
ia37b = nova_ia()
ia37b.interag.abertos = 1
ia37b.interag.ult_a = time.time() - 5.0
ia37b.interag.aguardando = None
_r37b = ia37b.decidir(visao(hp=0.97, dialogo=True, chefe=False))
check("r19: sem chefe -> ramo da viagem reivindica o painel",
      "WAYPOINT painel" in _r37b[0], _r37b[0])
# 37c) pin falso da Caravana limpo do config (recalibrar no painel real).
_cfg37 = json.loads(Path("/home/hatch/workspace/pc-access/ia-config.json")
                    .read_text(encoding="utf-8"))
check("r19: pin da Caravana limpo do ia-config.json",
      "Caravana Ardura" not in _cfg37.get("waypoint", {}).get("pins", {}),
      _cfg37.get("waypoint", {}).get("pins", {}))

# ---- 38) rodada 20 (08/12/2026 10:45): inventario sequestrou a viagem ----
# Causa raiz: o "dialogo" do inventario vem do detector de NPC (painel
# escuro + icones claros, medido: painel=59, claro=0,029) e o ramo da
# viagem reivindicava qualquer dialogo. O painel REAL ("PONTOS DE
# CONTROLE", print-wp-selecao-caravana-0219) e o UNICO com titulo
# dourado no topo + barra inferior (ouro 0,041; inventario/mundo: 0,000).
# O ramo passa a exigir dialogo_painel (so essa fonte). Medido tambem:
# o pin [722,415] do config e o cursor de selecao no centro do painel
# (~706,421), nao um pin do mapa — a calibracao oeste continua valendo.
# 38a) dialogo de inventario (dialogo_painel=False) NAO e reivindicado.
ia38 = nova_ia()
ia38.interag.abertos = 1
ia38.interag.ult_a = time.time() - 5.0
ia38.interag.aguardando = None
_r38 = ia38.decidir(visao(hp=0.97, dialogo=True, dialogo_painel=False))
check("r20: dialogo sem dialogo_painel -> viagem nao reivindica",
      "WAYPOINT" not in _r38[0], _r38[0])
# 38b) painel real (dialogo_painel=True) e reivindicado.
ia38b = nova_ia()
ia38b.interag.abertos = 1
ia38b.interag.ult_a = time.time() - 5.0
ia38b.interag.aguardando = None
_r38b = ia38b.decidir(visao(hp=0.97, dialogo=True, dialogo_painel=True))
check("r20: dialogo_painel=True -> viagem reivindica o painel",
      "WAYPOINT painel" in _r38b[0], _r38b[0])
# 38c) painel real + chefe na tela -> nao reivindica (guarda da secao 37).
ia38c = nova_ia()
ia38c.interag.abertos = 1
ia38c.interag.ult_a = time.time() - 5.0
ia38c.interag.aguardando = None
_r38c = ia38c.decidir(visao(hp=0.97, dialogo=True, dialogo_painel=True,
                            chefe=True))
check("r20: dialogo_painel + chefe -> viagem nao reivindica",
      "WAYPOINT" not in _r38c[0], _r38c[0])

print()
print("FALHAS:", fails if fails else "nenhuma")
sys.exit(1 if fails else 0)
