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
    return ia


def visao(hp=0.97, mana=0.9, ini=None, chefe=False, borda=20.0, parede=False,
          item=None, dialogo=False, tela_pausa=False, inv=False, cel=None,
          req=False, hostil=None, n_barras=0, grupo_xy=None):
    return {"hp": hp, "mana": mana, "hp_raw": hp, "inimigo": ini,
            "chefe": chefe, "dialogo": dialogo, "instancia": False,
            "pausado": False, "menu_aberto": False, "sem_controle": False,
            "borda_diff": borda, "borda_esq": 20.0, "borda_dir": 20.0,
            "parede_frente": parede, "abertura": [(100.0, (19000, 0))],
            "item_unico": item, "opcoes_npc": 0, "loja_aberta": False,
            "pontos_passivos": False, "requisito_vermelho": req,
            "painel_personagem": False, "arvore_passiva": False,
            "prompt_falar": False, "opcao_loja": False,
            "inventario_aberto": inv, "item_unico_inventario": cel,
            "tela_pausa": tela_pausa, "hostil": hostil,
            "n_barras": n_barras, "grupo_xy": grupo_xy}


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
ia.decidir(visao(hp=0.935, ini=INI))  # queda -5,5%; hostil trava (2a leitura)
r = ia.decidir(visao(hp=0.88, ini=INI))  # queda -5,5% de novo -> dano confirmado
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

# ---- 5) foco no combo: Y->RB->X sem interrupcao ----
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
r = ia.decidir(visao(hp=0.97, ini=INI))
check("combo comeca no Y e trava o foco", "COMBO Y" in r[0] and ia._combo_lock, r[0])
r = ia.decidir(visao(hp=0.97, ini=INI, item=ITEM, parede=True))
check("item + parede nao interrompem o combo (RB)", "COMBO RB" in r[0], r[0])
r = ia.decidir(visao(hp=0.97, ini=INI))
check("ciclo termina no X e destrava o foco", "COMBO X" in r[0] and not ia._combo_lock, r[0])
ia = nova_ia()
ia.hp_ant_raw = 1.0
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))  # Y, lock ativo
r = ia.decidir(visao(hp=0.60, ini=INI))  # rajada -37% num tick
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
ia = nova_ia()
ia.hp_ant_raw = 0.80  # sem queda brusca (rajada beberia o frasco antes)
ia.decidir(visao(hp=0.80, mana=0.9))  # cont vida 1
r = ia.decidir(visao(hp=0.80, mana=0.9))  # cont vida 2 -> frasco
check("frasco vida sai com 2 leituras baixas", r[0] == "FRASCO vida", r[0])
ia.ult_frasco_vida = time.time()
ia.decidir(visao(hp=0.80, mana=0.9))
r = ia.decidir(visao(hp=0.80, mana=0.9))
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
r = ia.decidir(visao(hp=0.85, ini=INI))  # rajada -12% num tick
check("chefe: rajada recua na hora", r[0] == "RAJADA CHEFE recuar", r[0])
r = ia.decidir(visao(hp=0.95, ini=INI))  # <1,5 s desde a rajada
check("chefe: sem janela antes de 1,5 s (afastado)", "ATACAR COMBO" not in r[0] and "afastar" in r[0].lower(), r[0])
time.sleep(1.6)
r = ia.decidir(visao(hp=0.95, ini=INI))  # janela: HP 95%, 1,6 s apos rajada
check("chefe: janela abre 1 ciclo apos 1,5 s", r[0].startswith("ATACAR COMBO"), r[0])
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
# pausa entre combos: 0,3 s multi vs 0,8 s sozinho
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))  # Y
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))  # RB
_t = time.time()
ia.decidir(visao(hp=0.97, ini=INI, n_barras=2, grupo_xy=(800.0, 400.0)))  # X
check("multi: pausa pos-ciclo 0,3 s", abs((ia.prox_combo_ate - _t) - 0.3) < 0.15, round(ia.prox_combo_ate - _t, 2))
check("multi: ciclo contado", ia.n_multi == 1, ia.n_multi)
ia = nova_ia()
ia.decidir(visao(hp=0.97, ini=INI))
ia.decidir(visao(hp=0.97, ini=INI))  # Y
ia.decidir(visao(hp=0.97, ini=INI))  # RB
_t = time.time()
ia.decidir(visao(hp=0.97, ini=INI))  # X
check("sozinho: pausa pos-ciclo 0,8 s", abs((ia.prox_combo_ate - _t) - 0.8) < 0.15, round(ia.prox_combo_ate - _t, 2))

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
ia.decidir(visao(hp=0.97, ini=NR, n_barras=1))  # X (poe a pausa 0,8 s)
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

print()
print("FALHAS:", fails if fails else "nenhuma")
sys.exit(1 if fails else 0)
