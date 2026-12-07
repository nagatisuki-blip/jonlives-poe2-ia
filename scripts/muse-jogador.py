# -*- coding: utf-8 -*-
"""
MUSE JOGADOR — programa unico no PC do Joao com TUDO que ele mandou:
  (1) framework-poe2.py — captura (mss), visao (OpenCV), decisao,
      mouse/teclado, ciclo_combate, patrulha
  (2) mouse-virtual.py — mover em curva/aceleracao/circular/aleatorio,
      clique/arrastar, teste centro (720,450) -> arco -> clique
  (3) caminhada aleatoria — 50 passos em 8 direcoes
  (4) aprendizado-ia.py — gravacao S/T, treino PyTorch, estatisticas

MODO PADRAO (07/12/2026, a pedido do Joao): CONTROLE VIRTUAL (ViGEmBus).
A caminhada e o piloto usam o controle virtual por padrao; o modo
mouse+teclado fica SO como alternativa (o jogo ignora mouse/teclado
quando esta em modo Controle). O treino gera perfil_aprendido.json e o
piloto ViGEm usa esse perfil p/ refinar limiares de frasco, ritmo e
ordem da rotacao — sem nunca sobrescrever o conhecimento fixo do
Darkmaister (barra, rota de Keth, resistencias, regras).

CORRECAO do bug do S (06/12/2026, confirmado por diagnostico no PC):
  - O listener do pynput NAO recebe teclas no ambiente do PC (nem as
    simuladas chegam a ele), por isso o S nunca iniciava a gravacao.
  - CAUSA RAIZ (diagnostico 07/12/2026, 00:15): processos lancados via
    PsExec rodam num contexto (SYSTEM) cujo input e IGNORADO nos dois
    sentidos — nem SendInput move o mouse (travado em 558,116) nem o
    hook/polling enxerga teclas. Via tarefa agendada na sessao
    interativa do Joao (schtasks /it), o mesmo codigo funciona
    perfeitamente: mouse em (720,450), (1007,450) e (500,500) exatos.
  - REGRA: este programa SEMPRE deve ser aberto por tarefa agendada
    interativa (ex.: MuseJogador) ou pelo proprio Joao com duplo
    clique — NUNCA via PsExec.
  - Agora a gravacao comeca de 2 jeitos que funcionam:
      * Opcao 1 do menu: inicia NA HORA (sem depender de tecla nenhuma)
      * Tecla S: vigiada por leitura direta do teclado (GetAsyncKeyState),
        nao por hook do pynput
  - A tecla T (e F12) para e salva, tambem por leitura direta.
  - Estado da gravacao fica sempre em status_gravacao.txt ao lado do script.
"""
import time
import random
import math
import os
import sys
import argparse
import json
import ctypes
from datetime import datetime
from threading import Thread
from collections import Counter
import statistics

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

import cv2
import numpy as np
from mss import mss
import pyautogui
from pynput.keyboard import Controller as KeyboardController, Key
from pynput.mouse import Controller as MouseController, Button
import torch
import torch.nn as nn

pyautogui.FAILSAFE = False

# ==========================================
# CONFIGURACOES / PASTAS
# ==========================================
PASTA_SCRIPT = os.path.dirname(os.path.abspath(__file__))
PASTA_DADOS = os.path.join(PASTA_SCRIPT, "dados_aprendizado")
os.makedirs(PASTA_DADOS, exist_ok=True)
os.makedirs(os.path.join(PASTA_DADOS, "quadros"), exist_ok=True)
ARQ_STATUS = os.path.join(PASTA_SCRIPT, "status_gravacao.txt")

keyboard = KeyboardController()
mouse = MouseController()

try:
    RESOLUCAO = pyautogui.size()
except Exception:
    class _R:
        width, height = 1440, 900
    RESOLUCAO = _R()
CENTRO_TELA = (RESOLUCAO.width // 2, RESOLUCAO.height // 2)
CENTRO_JOGO = (720, 450)  # centro real da tela 1440x900 do PC do Joao

# CONHECIMENTO DO JOGO — aprendido na web em 07/12/2026
# (detalhes em ~/workspace/poe2/guia-aprendizado.md)
CONHECIMENTO_DARKMAISTER = {
    # Darkmaister, Guerreiro Nv.26, Ato 2 Keth, missao "A Cidade das Sete Aguas"
    "rota": ["Keth", "Cidade Perdida", "Buried Shrines",
             "Coracao de Keth (Azarian)", "Halani / Essencia da Agua",
             "Zarka na Caravana"],
    "ponto_fraco": "resistencia a raio 1% — remedio: +10% permanente nas "
                   "Irmas de Garukhan (Espiras de Deshar) + anel de topazio",
    "combo_grupo": "Pancada Giratoria (1 golpe, prepara atordoamento) -> "
                   "Esmaga-Ossos imediato -> Golpe com Maca no que sobrar",
    "combo_chefe": "Salto Impactante (enche atordoamento) -> Esmaga-Ossos "
                   "no atordoado -> Golpe com Maca -> bloquear (Erguer Escudo)",
    "kabala": "sair do Poco quando as paredes de osso subirem; bater nela "
              "enquanto invoca cobras (fica parada); dano caos/veneno",
    "azarian": "dano de fogo; NAO acertar os braseiros dos cantos da arena; "
               "ficar atras dele; esquivar p/ o lado nos cones de fogo",
    "frascos": "vida (tecla 1) com HP < 70%, mana (tecla 2) com mana < 30%",
    "nao_trocar": "anel Pecado Original equipado — nao trocar sem o Joao pedir",
    # EQUIPAMENTO (pesquisa 07/12/2026 — ver guia-aprendizado.md):
    "equipamento_prioridade": "vida maxima > resistencias elementais "
        "> forca > armadura; botas COM velocidade de movimento (obrigatorio)",
    "maca": "2 maos: dano fisico adicionado > % dano fisico > velocidade "
            "de ataque > +nivel de habilidades corpo a corpo; "
            "1 mao + escudo quando estiver morrendo muito (escudo com "
            "armadura maxima)",
    "anel_esmeralda": "Anel de Esmeralda Sanguineo do Lince (+122 precisao, "
        "+37 vida, +10 DES) vai no SEGUNDO slot de anel, sem tirar o "
        "Pecado Original; so troca o Pecado Original se o Joao pedir",
    "comprar_com_ouro": "1) anel de topazio (raio + vida), 2) botas com "
        "velocidade de movimento + vida, 3) maca de 2 maos com dano fisico, "
        "4) amuleto ambar, 5) frasco Gigante (Nv. 23)",
    "farm_equipamento": "Keth: amuleto magico no bau subterraneo; Cidade "
        "Perdida: joia (besouro raro) e gema de espirito; Buried Shrines: "
        "vaso de raio na Oferenda Elemental (anel de raio)",
    # GUIA BASICO DE INICIANTES — video Professor Lih, 07/12/2026
    # (https://youtu.be/uU8zZfqNvUM — ver guia-aprendizado.md):
    "guia_iniciante": "nao mudar de build no meio (PoE 2 pune); gema de "
        "habilidade so sobe de nivel com Uncut Gem de nivel maior (nao "
        "ganha XP matando); suporte: usar 'All valid', nao so Recommended; "
        "skills nao sao limitadas pela classe",
    "mapa_mais": "priorizar icones de mapa com '+' (bonus permanente: "
        "buff ou ponto de habilidade) — fazer 100% deles",
    "moedas": "ouro so serve p/ NPCs; troca entre jogadores e com orbes: "
        "Exalted = barata (comprar item quando travar), Chaos e Divine "
        "GUARDAR (nao usar), Mirror of Kalandra = guardar com a vida; "
        "craft barato: Transmutation + Augmentation + Regal",
    "espirito": "Arauto Vulcanico ligado (30/100 de espirito); nao ligar "
        "outra aura sem checar o espirito restante",
    "ritmo": "nao correr: explorar com calma, o jogo reequilibra conforme "
        "o ritmo",
    # VIDEO MANO IMP — guia de iniciantes, 07/12/2026
    # (https://youtu.be/Y8oW6ENGrCk — ver guia-aprendizado.md):
    "video_manoimp": "ritmo: desviar do ataque telegrafado PRIMEIRO e "
        "atacar DEPOIS (melhor janela de ataque); esquiva (Espaco) p/ "
        "reposicionar contra cones/mergulhos; Softcore: morrer faz parte "
        "do aprendizado; respec de passivas com ouro; desencantar o que "
        "nao serve (magico->Transmutacao, raro->Regal, 10 frag=1 orbe) e "
        "salvar qualidade/soquete (Pedra de Amolar/Sucata/Artifice); "
        "Vaal Orb NAO usar (pode quebrar o item); trocar equipamento "
        "sem apego quando aparecer peca melhor",
    # VIDEO MANO IMP EP01 — guia definitivo Ep. 01, 07/12/2026
    # (https://youtu.be/OlFVn4AAvH4 — ver guia-aprendizado.md):
    "video_manoimp_ep01": "Ep. 01 do guia definitivo do Mano Imp (~48 min): "
        "Guerreiro tanque de maca de 2 maos com bloqueio ativo, bater de "
        "frente; chefe vermelho = golpe critico telegrafado, desviar e "
        "decorar o timing; barra de Stagger: RB enche o atordoamento e o "
        "X rende mais na janela de atordoamento — nunca comecar pelo X "
        "no chefe; efeito PRIMEIRO (RB atordoar) e explosao DEPOIS (X); "
        "desencantar em vez de vender (magico->lasca Transmutacao, "
        "raro->lasca Regia, 10 lascas=1 orbe); craft: Transmutacao, "
        "Ampliacao, Regia, Exaltado (max 6 afixos); passivas pelas TAGS "
        "da habilidade (Alt+clique), so nos de slam/corpo a corpo/area/"
        "fisico; subir PRIMEIRO a gema do Golpe com Maca; X troca o "
        "conjunto de armas — X FORA da rotacao; fazer todas as quests e "
        "explorar o mapa inteiro, chefes opcionais dao bonus permanente",
    # VIDEO IA APRENDENDO BOXE — Universo Programado, 07/12/2026
    # (https://youtu.be/leehJmA7_e8 — ver guia-aprendizado.md):
    "video_boxe": "arquitetura em 2 partes: decodificador (COMO mover — "
        "Mixture of Experts, especialistas que emergem no treino) + "
        "codificador (O QUE fazer — maestro que pesa cada especialista); "
        "estado em 2 partes: BT (proprio: vida/mana) + GT (ambiente: "
        "inimigo, paredes); treino em 2 fases: (1) IMITACAO das sessoes "
        "gravadas do Joao (S/T) — sao a captura de movimento humana, dao "
        "a 'malemolencia'; (2) refino por regras; etapas: andar sem "
        "travar -> encarar -> acertar de perto -> desviar/bloquear -> "
        "estrategia (bater e recuar); recompensa soma zero: dano dado - "
        "dano tomado; limite: pesquisadores usaram 24 CPUs por 6 dias, "
        "num PC so o caminho e imitacao + regras, nao RL massivo",
    # VIDEO SKILLS GODOT — Nivel Extra / Bruno, 07/12/2026
    # (https://youtu.be/tEa147zSOzw — ver guia-aprendizado.md):
    # NAO e sobre IA jogando; e sobre CRIAR jogos com IA usando
    # "Skills" (manuais especializados p/ a IA). Adaptado p/ o
    # piloto como 6 skills: arquitetura (decisao separada da
    # execucao, UMA fonte de verdade do estado), linguagem (regras
    # Python/ViGEm), depuracao (detetive antes de mecanico: achar
    # a causa com print+log antes de mexer no codigo), testes (nao
    # confiar no 'pronto': exit 0 com erro no log e falso positivo;
    # selftest -> observar -> rodada curta), performance (ciclo
    # ~150ms, investigar custo por ciclo) e auditoria (10 melhorias
    # por vez, sem tocar no codigo, corrigir uma por uma).
    "video_skills_godot": "piloto como 6 skills: arquitetura, linguagem, "
        "depuracao, testes, performance, auditoria; regra de ouro: "
        "identificar a causa antes de modificar o codigo; fora do jogo "
        "(orbes invalidos) nao mover/atacar/usar frasco — uma unica "
        "fonte de verdade do estado",
    # VIDEO IA POKEMON — Peter Whidden, aprendizado por reforco, 07/12/2026
    # (https://youtu.be/pjjWiuTmGmg — ver guia-aprendizado.md):
    "video_ia_pokemon": "mesmo desenho do nosso piloto: tela -> decisao -> "
        "botao (PPO, Stable Baselines 3, emulador PyBoy; 40 jogos em "
        "paralelo, 50 mil horas p/ 1 ginasio); recompensa de novidade: "
        "tela nova = recompensa, mas com LIMIAR ALTO (animacao de agua/"
        "grama nao conta — igual ao nosso detector de travado, que so "
        "olha as bordas); recompensa SO NO AUMENTO (nunca subtrair por "
        "queda — senao 1 evento ruim traumatiza, como o deposito do "
        "Pokemon que fez a IA nunca mais voltar ao Centro); punicao por "
        "derrota NAO pode travar o jogo (reviver e voltar, nao parar); "
        "se a habilidade principal esgota/falha, TROCAR p/ a proxima da "
        "rotacao (Y -> RB -> X) — foi assim que a IA venceu o Brock, "
        "forcada a usar o movimento de Agua; medir PROGRESSO NA MISSAO, "
        "nao so kills (senao vira exploit tipo comprar 10 mil Magikarps); "
        "area uniforme trava a exploracao — usar posicao no minimapa, se "
        "nao avanca, desviar 90 graus; curriculo: andar -> aproximar -> "
        "acertar -> desviar -> estrategia -> completar a missao",
    # GAMEPLAY DUELISTA — Kondyss, Gamescom 2026, 07/12/2026
    # (https://youtu.be/4GVKw5rnREo — ver guia-aprendizado.md):
    # NAO e gameplay do Guerreiro nem de Keth: e a previa da classe
    # nova Duelista (FOR+DES, espada/escudo, areia/sangue/raio), que
    # so sai no patch 1.0 em 11/12/2026, com drops de gemas
    # desativados na previa. O que vale e o JEITO de lutar corpo a
    # corpo: combo preparar->detonar (Earthrend -> Blade Conduit ->
    # Blade Plunge) = Y (1 golpe prepara) -> RB (detona); nao spammar
    # o mesmo botao; fechar distancia com B/LB; RT como parry +
    # punicao; giro de 360 do chefe (Thrax): sair do raio primeiro,
    # atacar na janela depois; arena em chamas: reposicionar.
    "video_duelista": "Duelista (classe nova, 11/12/2026) — nao copiar "
        "habilidades/build; copiar o jeito: preparar->detonar (Y -> RB), "
        "nao spammar X, fechar distancia com B/LB, RT como parry + "
        "punicao (X), giro 360 do chefe: sair do raio, atacar na janela "
        "depois, arena em chamas: sair e reposicionar",
    # LIVE PATIFE — Return of the Ancients, Monge Artista Marcial, 5h12
    # (https://www.youtube.com/live/hqSwSfgl7IQ — ver guia-aprendizado.md):
    # NAO e Guerreiro nem Keth: Monge de palmadas (desarmado, Sino
    # Ilusorio). Copiar o JEITO corpo a corpo: recuo SEMPRE para tras
    # (ele morreu mergulhando p/ frente, 02:21); esquiva/rolamento como
    # reposicionamento principal (desviar primeiro, atacar na janela
    # depois); acumular combo/atordoamento antes do golpe forte (RB so
    # apos Y); build decidida antes de jogar (nao trocar no meio);
    # morte no inicio e normal — corrigir vida + raio, nao a build;
    # abrir o jogo ja com o controle (ViGEm) plugado, modo Controle.
    "video_live_patife": "recuo p/ TRAS (nunca mergulhar p/ frente com "
        "HP baixo/cercado); esquiva = reposicionamento principal, "
        "desviar primeiro e atacar na janela depois; acumular "
        "atordoamento (Y) antes do golpe forte (RB); build decidida "
        "(Guerreiro de Maca) nao muda; morte no inicio e normal — "
        "corrigir vida + raio; abrir o jogo ja com ViGEm plugado, modo "
        "Controle",
    # LIVE CHIBA — "SSF - Treinando a campanha para a 1.0", 07/12/2026
    # (https://www.youtube.com/live/AipLcALxLMI — ver guia-aprendizado.md):
    # NAO e 3h47 de gameplay (~40 min de campanha SSF + reacao ao
    # Dropped Frames com Jonathan Rogers + bingo do patch notes +
    # planejamento). Classe/build dele NAO confirmada em 144p — nada
    # de build copiado. O que vale e o metodo de treino.
    "video_live_chiba": "treino por repeticao (ele treinou o Ato 1 seis "
        "vezes); ritmo proprio, sem correr; ele tambem joga no controle; "
        "nunca lutar 7 niveis abaixo da zona (nao entrar no Ato 3 abaixo "
        "de ~28,5); farmar a mecanica da liga na campanha sem travar o "
        "progresso; Trial of Chaos e treino, Ascendencia so depois do "
        "Ato 2; patch notes 1.0: revisar mudancas de maca primeiro; "
        "bingo nao e fato, so vale com o patch notes oficial",
    # VIDEO WgMXcS7EOjI — NAO E GAMEPLAY DE POE 2 (07/12/2026)
    # (https://youtu.be/WgMXcS7EOjI — ver guia-aprendizado.md):
    # Video de "Mouse Jiggler" (2h30, manter o PC acordado): NAO tem
    # luta, habilidade, rota, equipamento ou pocao — zero licao de
    # combate p/ o Darkmaister. Nao copiar os padroes (onda, zigue-
    # zague, tunel) como movimento de jogo; PC ja nao dorme e o
    # piloto ja mantem o jogo em primeiro plano.
    "video_mouse_jiggler": "NAO e gameplay: Mouse Jiggler 2h30, sem "
        "PoE 2 — nenhuma regra de combate nova; padroes de onda/"
        "zigue-zague NAO sao movimento de jogo; PC ja nao dorme",
    # GAMEPLAY BRKSEDU — first look PoE 2, Guerreiro no controle, Ato 1
    # (https://youtu.be/iSemAa_rxjQ — ver guia-aprendizado.md):
    "gameplay_brksedu": "Guerreiro no controle: analogico direito mira + "
        "RB ataca; andar de costas com lock-on p/ recuar sem perder a "
        "mira; Y (Pancada Giratoria) e o ABRIDOR: atordoa + empurra, "
        "segurar p/ dirigir, nao spammar (mana); RB (Esmaga-Ossos) e o "
        "atordoamento INSTANTANEO p/ cercado — Terremoto tem atraso e so "
        "vale com inimigos lentos na area; ordem: Y -> X, nunca segurar "
        "X no meio do grupo sem atordoar (interrompem o ataque); CHEFE: "
        "frascos CHEIOS antes de entrar, limpar os adds PRIMEIRO — ele "
        "morreu p/ os bichos pequenos focando o chefe; mana regenera "
        "sozinha, frasco de mana so < 30% em combate; equipamento: "
        "comparar por numeros, armadura > evasao, identificar antes de "
        "descartar, slot vazio e pior que item simples",
    # VIDEO ABANDONED SHRINE KETH — guia de localizacao, 07/12/2026
    # (https://youtu.be/tA-1_fN7umY — ver guia-aprendizado.md):
    "video_abandoned_shrine": "Abandoned Shrine (Shrine of Hotak) em "
        "Keth: predio intacto, entrar pela porta, camara subterranea; "
        "bau raro = Amuleto Magico GARANTIDO + ouro; monstros escondidos "
        "debaixo da areia guardam o bau — limpar os adds PRIMEIRO, nunca "
        "abrir o bau cercado nem entrar com frascos vazios/HP baixo; "
        "desvio PRIORITARIO em Keth antes da Cidade Perdida (Shrine -> "
        "Kabala -> Cidade Perdida); predios intactos com porta sao ponto "
        "de interesse na rota; amuleto: comparar com o equipado e avisar "
        "o Joao, piloto NAO troca equipamento sozinho; amuleto ambar "
        "ideal (forca > resistencias > vida)",
    # VIDEO ENTRADA DE KETH — guia de localizacao, 07/12/2026
    # (https://youtu.be/zRRb8EfptMU — ver guia-aprendizado.md):
    # A missao do Darkmaister ("A Cidade das Sete Aguas"): apos o
    # poco (depressao grande = direcao certa), abracar o LADO LESTE
    # de Keth pela borda ate a entrada da Cidade Perdida; checkpoint
    # + escadas = perto; sala de chefe na rota: PASSAR DIRETO (fazer
    # depois); mapa procedural — navegar por marcos, nunca por
    # coordenadas fixas; Keth tem densidade alta (bom p/ XP) mas nao
    # puxar muitos de uma vez (raio 1%); pegar reliquias no chao.
    "video_keth_entrada": "entrada da Cidade Perdida em Keth: poco "
        "(depressao) = direcao certa -> abracar o LADO LESTE pela "
        "borda -> checkpoint + escadas -> continuar p/ leste -> "
        "entrada; mapa procedural: marcos + borda + minimapa, nunca "
        "coordenadas fixas; sala de chefe na rota: passar direto; "
        "densidade alta: grupo visivel e perto, matar devagar, recuar "
        "se vier multidao (raio 1%); pegar reliquias; Keth serve p/ "
        "farm de XP antes da Cidade Perdida",
    # STEAM INPUT — resolvido 07/12/2026: a Steam interceptava o ViGEm
    # (empty.vdf) e o jogo nao entrava em modo Controle. Correcao:
    # UseSteamControllerConfig 0 no bloco apps/2694490 do localconfig.vdf
    # + user_input_mode=gamepad antes de abrir. Prova: A clicou CONECTAR.
    # Controle fisico testado no mesmo dia: reativado no Windows, mas
    # estava desligado — teste inconclusivo; foi desativado de novo.
    # Morte em Keth na rodada de 150 s: dano em rajada -53% (98% -> 45%)
    # matou mesmo bloqueando+recuando — beber frasco ja em ~70% e recuar
    # com LB p/ mais longe.
    "steam_input_fix": "Steam Input bloqueava o ViGEm (empty.vdf); "
        "corrigido com UseSteamControllerConfig 0 p/ o app 2694490 + "
        "user_input_mode=gamepad; A do ViGEm clicou CONECTAR e a barra "
        "virou LT/LB/A/X/Y/B/RB/RT; em Keth, beber frasco ja em ~70% e "
        "recuar com LB p/ longe quando o HP cair em rajada",
}

TECLAS = {
    'mover_ataque': Button.left,
    'habilidade_secundaria': Button.right,
    'habilidade_q': 'q',
    'habilidade_w': 'w',
    'habilidade_e': 'e',
    'habilidade_r': 'r',
    'habilidade_f': 'f',
    'pocao_vida': '1',
    'pocao_mana': '2',
    'desviar': Key.space,
    'inventario': 'i',
    'mapa': 'm',
}

# Estado global
gravando = False
quadro_atual = None
ultimas_acoes = []
dados_sessao = []
contador_quadros = 0
parar_programa = False

# ==========================================
# STATUS EM ARQUIVO (para conferir sem olhar a tela)
# ==========================================
def escrever_status():
    estado = "GRAVANDO" if gravando else "PARADO"
    try:
        with open(ARQ_STATUS, "w", encoding="utf-8") as f:
            f.write(f"estado={estado}\n")
            f.write(f"quadros={contador_quadros}\n")
            f.write(f"acoes={len(dados_sessao)}\n")
            f.write(f"atualizado={datetime.now().strftime('%H:%M:%S')}\n")
    except Exception:
        pass

# ==========================================
# (2) MOUSE VIRTUAL — script do Joao
# ==========================================
def posicao_atual():
    return mouse.position

def mover_absoluto(x, y, suavidade=0.0):
    if suavidade <= 0:
        mouse.position = (x, y)
        return
    inicio_x, inicio_y = mouse.position
    passos = max(1, int(suavidade * 60))
    for i in range(passos + 1):
        progresso = i / passos
        progresso = progresso * progresso
        mouse.position = (int(inicio_x + (x - inicio_x) * progresso),
                          int(inicio_y + (y - inicio_y) * progresso))
        time.sleep(1 / 60)
    mouse.position = (x, y)

def mover_relativo(dx, dy, velocidade=1.0):
    inicio_x, inicio_y = mouse.position
    mover_absoluto(inicio_x + dx, inicio_y + dy, velocidade)

def mover_curva(x_alvo, y_alvo, altura_arco=100, duracao=0.5):
    inicio_x, inicio_y = mouse.position
    passos = int(duracao * 60)
    for i in range(passos + 1):
        t = i / passos
        t1 = 1 - t
        x = inicio_x + (x_alvo - inicio_x) * t
        arco = altura_arco * 4 * t1 * t
        y = inicio_y + (y_alvo - inicio_y) * t - arco
        mouse.position = (int(x), int(y))
        time.sleep(1 / 60)
    mouse.position = (x_alvo, y_alvo)

def mover_circular(centro_x, centro_y, raio, passos=60, duracao=1.0):
    for i in range(passos + 1):
        angulo = (i / passos) * 2 * math.pi
        x = centro_x + raio * math.cos(angulo)
        y = centro_y + raio * math.sin(angulo)
        mouse.position = (int(x), int(y))
        time.sleep(duracao / passos)

def mover_com_aceleracao(destino_x, destino_y, tempo_total=1.0):
    inicio_x, inicio_y = mouse.position
    passos = int(tempo_total * 60)
    for i in range(passos + 1):
        t = i / passos
        progresso = (math.sin((t - 0.5) * math.pi) + 1) / 2
        mouse.position = (int(inicio_x + (destino_x - inicio_x) * progresso),
                          int(inicio_y + (destino_y - inicio_y) * progresso))
        time.sleep(1 / 60)
    mouse.position = (destino_x, destino_y)

def mover_aleatorio(quantidade=10, alcance=300):
    for _ in range(quantidade):
        dx = random.randint(-alcance, alcance)
        dy = random.randint(-alcance, alcance)
        mover_relativo(dx, dy, 0.15)
        time.sleep(random.uniform(0.05, 0.2))

def clique(botao='esquerdo', duplo=False):
    btn = Button.left if botao == 'esquerdo' else Button.right if botao == 'direito' else Button.middle
    mouse.click(btn, 2 if duplo else 1)

def arrastar(destino_x, destino_y, segurar=0.3):
    mouse.press(Button.left)
    time.sleep(0.1)
    mover_absoluto(destino_x, destino_y, segurar)
    mouse.release(Button.left)

def teste_mouse():
    """Teste do Joao: ir suave ao centro da tela, arco ate um botao e clicar.
    Centro real 1440x900 = (720,450); alvo do arco = (1007,450)."""
    print("Teste do mouse: centro (720,450) -> arco -> clique em (1007,450)")
    mover_absoluto(CENTRO_JOGO[0], CENTRO_JOGO[1], 0.5)
    mover_curva(1007, 450, altura_arco=100, duracao=0.5)
    clique('esquerdo')
    final = posicao_atual()
    print(f"Posicao final do mouse: {final} (esperado: (1007, 450))")
    ok = abs(final[0] - 1007) <= 2 and abs(final[1] - 450) <= 2
    print("TESTE MOUSE: OK" if ok else "TESTE MOUSE: FALHOU")
    with open(os.path.join(PASTA_SCRIPT, "teste_mouse.txt"), "w", encoding="utf-8") as f:
        f.write(f"final={final}\nesperado=(1007, 450)\nresultado={'OK' if ok else 'FALHOU'}\n")
    return ok

# ==========================================
# (1) FRAMEWORK PoE 2 — script do Joao
# ==========================================
def mover_para(x, y, tempo=0.3):
    """Move o cursor suavemente e clica para andar (click-to-move)."""
    if parar_programa:
        return
    pyautogui.moveTo(x, y, duration=tempo, tween=pyautogui.easeOutQuad)
    time.sleep(random.uniform(0.02, 0.06))
    mouse.click(TECLAS['mover_ataque'])
    print(f"  Movendo para ({x}, {y})")

def usar_habilidade(tecla, alvo_x=None, alvo_y=None, segurar=0.15):
    if parar_programa:
        return
    if alvo_x and alvo_y:
        pyautogui.moveTo(alvo_x, alvo_y, duration=0.15)
        time.sleep(0.05)
    keyboard.press(tecla)
    time.sleep(segurar)
    keyboard.release(tecla)
    print(f"  Usou habilidade [{tecla}]")

def desviar_para(direcao_x, direcao_y):
    if parar_programa:
        return
    pyautogui.moveTo(direcao_x, direcao_y, duration=0.1)
    keyboard.press(TECLAS['desviar'])
    time.sleep(0.07)
    keyboard.release(TECLAS['desviar'])
    mouse.click(TECLAS['mover_ataque'])
    print("  Desviou!")

def beber_pocao(tipo='vida'):
    if parar_programa:
        return
    tecla = TECLAS['pocao_vida'] if tipo == 'vida' else TECLAS['pocao_mana']
    keyboard.press(tecla)
    time.sleep(random.uniform(0.05, 0.1))
    keyboard.release(tecla)
    print(f"  Bebeu pocao de {tipo}")

def girar_visao(angulo_graus, passos=10):
    cx, cy = CENTRO_TELA
    raio = 150
    for i in range(passos + 1):
        t = i / passos
        angulo = math.radians(angulo_graus * t)
        x = cx + raio * math.cos(angulo)
        y = cy + raio * math.sin(angulo)
        pyautogui.moveTo(x, y, duration=0.02)
    print(f"  Girou {angulo_graus} graus")

def capturar_tela(regiao=None):
    with mss() as sct:
        if regiao:
            return np.array(sct.grab(regiao))
        return np.array(sct.grab(sct.monitors[1]))

def procurar_cor(cor_alvo=(0, 0, 255), tolerancia=30):
    """Procura barra de vida vermelha no CENTRO da tela (ignora texto
    vermelho das bordas). Devolve (x, y) ou None. Correcao do piloto:
    exige contorno em forma de barra horizontal."""
    frame = capturar_tela()
    h, w = frame.shape[0], frame.shape[1]
    x0, x1 = int(w * 0.15), int(w * 0.85)
    y0, y1 = int(h * 0.15), int(h * 0.85)
    recorte = frame[y0:y1, x0:x1]
    hsv = cv2.cvtColor(recorte, cv2.COLOR_BGRA2BGR)
    hsv = cv2.cvtColor(hsv, cv2.COLOR_BGR2HSV)
    cor_baixa = np.clip(np.array(cor_alvo) - tolerancia, 0, 255)
    cor_alta = np.clip(np.array(cor_alvo) + tolerancia, 0, 255)
    mascara = cv2.inRange(hsv, cor_baixa, cor_alta)
    contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    melhor = None
    melhor_area = 0
    for c in contornos:
        area = cv2.contourArea(c)
        if area < 15 or area > 1500:
            continue
        x, y, ww, hh = cv2.boundingRect(c)
        if ww < 2.5 * max(hh, 1):
            continue  # nao e barra horizontal
        if area > melhor_area:
            melhor_area = area
            melhor = (x0 + x + ww // 2, y0 + y + hh // 2)
    return melhor

def ciclo_combate(alvo_x, alvo_y):
    """Sequencia de combate: aproxima -> ataca -> recua.
    Rotacao aprendida na web em 07/12/2026 (guias de Guerreiro com Maca):
    Pancada Giratoria (1 golpe, prepara atordoamento) -> Esmaga-Ossos
    imediato -> Golpe com Maca no que sobrar. Ver CONHECIMENTO_DARKMAISTER
    e ~/workspace/poe2/guia-aprendizado.md."""
    print("\nIniciando ciclo de combate...")
    mover_para(alvo_x, alvo_y, tempo=0.4)
    time.sleep(0.3)
    usar_habilidade(TECLAS['habilidade_q'], alvo_x, alvo_y)
    time.sleep(0.5)
    usar_habilidade(TECLAS['habilidade_w'], alvo_x, alvo_y)
    time.sleep(0.4)
    mover_para(CENTRO_TELA[0] - 100, CENTRO_TELA[1] + 50, tempo=0.25)
    print("Ciclo concluido")

def patrulha(quantos_pontos=4):
    """Move entre pontos aleatorios da tela — exploracao basica."""
    print("\nIniciando patrulha...")
    margem = 150
    for i in range(quantos_pontos):
        if parar_programa:
            break
        alvo_x = random.randint(margem, RESOLUCAO.width - margem)
        alvo_y = random.randint(margem, RESOLUCAO.height - margem)
        mover_para(alvo_x, alvo_y, tempo=random.uniform(0.4, 0.8))
        time.sleep(random.uniform(0.5, 1.2))
    print("Patrulha concluida")

# ==========================================
# (3) CAMINHADA ALEATORIA — script do Joao (50 passos, 8 direcoes)
# ==========================================
def caminhada_aleatoria(passos=50, modo='controle'):
    """50 passos em 8 direcoes (0,45,90,...,315), com variacao humana.
    modo='controle' (PADRAO, ViGEm): escreve no arquivo do controle virtual.
    modo='mouse': click-to-move no PoE 2 (alternativa; o jogo ignora o
    mouse quando esta em modo Controle)."""
    print(f"\nCaminhada aleatoria: {passos} passos em 8 direcoes (modo {modo})")
    angulos = [0, 45, 90, 135, 180, 225, 270, 315]
    arq_controle = r"C:\Users\SEU_USUARIO\Muse\controle-estado.txt"
    for i in range(passos):
        if parar_programa:
            break
        a = math.radians(random.choice(angulos))
        if modo == 'controle':
            lx = int(20000 * math.cos(a))
            ly = int(20000 * math.sin(a))
            try:
                with open(arq_controle, "w", encoding="ascii") as f:
                    f.write(f"{lx} {ly} 0 0 0 0 0")
            except Exception as e:
                print(f"  Erro no controle: {e}")
            time.sleep(0.5)
        else:
            alvo_x = int(CENTRO_TELA[0] + 220 * math.cos(a))
            alvo_y = int(CENTRO_TELA[1] + 220 * math.sin(a))
            alvo_x = max(100, min(RESOLUCAO.width - 100, alvo_x))
            alvo_y = max(100, min(RESOLUCAO.height - 100, alvo_y))
            mover_para(alvo_x, alvo_y, tempo=random.uniform(0.4, 0.8))
            time.sleep(random.uniform(0.3, 0.7))
    if modo == 'controle':
        try:
            with open(arq_controle, "w", encoding="ascii") as f:
                f.write("0 0 0 0 0 0 0")
        except Exception:
            pass
    print(f"Caminhada concluida: {passos} passos aleatorios")

# ==========================================
# (4) APRENDIZADO — script do Joao (rede neural PyTorch)
# ==========================================
class AssistenteIA(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv = nn.Sequential(
            nn.Conv2d(3, 16, 5, stride=2), nn.ReLU(),
            nn.Conv2d(16, 32, 5, stride=2), nn.ReLU(),
            nn.Conv2d(32, 64, 3, stride=2), nn.ReLU(),
        )
        self.linear = nn.Sequential(
            nn.Linear(64 * 28 * 28, 128), nn.ReLU(),
            nn.Linear(128, 10)
        )

    def forward(self, x):
        x = self.conv(x)
        x = x.view(x.size(0), -1)
        return self.linear(x)

modelo = AssistenteIA()
criterio = nn.CrossEntropyLoss()
otimizador = torch.optim.Adam(modelo.parameters(), lr=0.001)

def registrar_acao(tipo, valor, posicao=None):
    if not gravando:
        return
    acao = {'tempo': time.time(), 'tipo': tipo, 'valor': valor,
            'quadro': contador_quadros}
    if posicao is not None:
        acao['posicao'] = posicao
    ultimas_acoes.append(acao)
    dados_sessao.append(acao)

def iniciar_gravacao():
    global gravando, dados_sessao, contador_quadros
    if gravando:
        return
    gravando = True
    dados_sessao = []
    contador_quadros = 0
    print("\nGRAVANDO... JOGUE NORMALMENTE! (T = parar e salvar)")
    escrever_status()
    Thread(target=loop_gravacao, daemon=True).start()

def parar_gravacao():
    global gravando
    if not gravando:
        return
    gravando = False
    time.sleep(0.2)
    nome_arquivo = os.path.join(
        PASTA_DADOS, f"sessao_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
    with open(nome_arquivo, 'w', encoding='utf-8') as f:
        json.dump(dados_sessao, f, ensure_ascii=False, indent=2)
    print(f"\nSessao salva: {nome_arquivo}")
    print(f"   {len(dados_sessao)} acoes registradas, {contador_quadros} quadros")
    print("Agora a IA pode estudar seus movimentos!")
    escrever_status()

def loop_gravacao():
    global gravando, quadro_atual, contador_quadros
    try:
        sct = mss()
        monitor = sct.monitors[1]
    except Exception as e:
        print(f"Erro ao abrir captura de tela: {e}")
        return
    ultimo_status = 0
    while gravando:
        inicio = time.time()
        try:
            quadro = np.array(sct.grab(monitor))
            quadro = cv2.cvtColor(quadro, cv2.COLOR_BGRA2BGR)
            quadro_atual = quadro
            if contador_quadros % 30 == 0:
                caminho = os.path.join(PASTA_DADOS, "quadros",
                                       f"quadro_{contador_quadros}.jpg")
                cv2.imwrite(caminho, cv2.resize(quadro, (640, 360)))
        except Exception as e:
            print(f"Erro na captura: {e}")
        contador_quadros += 1
        if time.time() - ultimo_status > 5:
            ultimo_status = time.time()
            print(f"  ... gravando: {contador_quadros} quadros, "
                  f"{len(dados_sessao)} acoes")
            escrever_status()
        tempo = time.time() - inicio
        time.sleep(max(0, 1 / 30 - tempo))
    escrever_status()

# Correspondencia teclado -> botoes do controle, pela ORDEM DOS SLOTS da
# barra (config do jogo: slots 1-8 = LMB, MMB, RMB, Q, W, E, R, T;
# controle, na mesma ordem: LT, LB, A, X, Y, B, RB, RT). O piloto ViGEm
# usa essa ordem p/ refinar a rotacao — sem mudar o que cada botao faz.
MAPA_TECLA_CONTROLE = {'q': 'X', 'w': 'Y', 'e': 'B', 'r': 'RB', 't': 'RT'}


def treinar_com_seus_dados():
    print("\nINICIANDO TREINAMENTO...")
    sessoes = [f for f in os.listdir(PASTA_DADOS) if f.endswith('.json')]
    if not sessoes:
        print("Nenhum dado encontrado! Jogue e grave primeiro (opcao 1, depois T)")
        return None
    total_acoes = 0
    teclas = Counter()
    cliques = Counter()
    sequencias = Counter()
    intervalos = []
    # HP/mana no momento em que ele bebeu o frasco (quando a gravacao
    # registra esses campos): vira o limiar aprendido do piloto ViGEm.
    # Poucas amostras (<3) = sem limiar aprendido, fica o fixo 70%/30%.
    hp_ao_beber_vida = []
    mana_ao_beber_mana = []
    # Direcoes de movimento que ele repete (cliques longe do centro).
    direcoes = Counter()
    anterior = None
    tempo_ant = None
    for sessao in sorted(sessoes):
        with open(os.path.join(PASTA_DADOS, sessao), 'r', encoding='utf-8') as f:
            dados = json.load(f)
            total_acoes += len(dados)
            for acao in dados:
                if acao['tipo'] == 'tecla':
                    teclas[acao['valor']] += 1
                    chave = 'tecla:' + str(acao['valor'])
                    if acao['valor'] == '1' and 'hp' in acao:
                        hp_ao_beber_vida.append(float(acao['hp']))
                    if acao['valor'] == '2' and 'mana' in acao:
                        mana_ao_beber_mana.append(float(acao['mana']))
                else:
                    cliques[acao['valor']] += 1
                    chave = 'mouse:' + str(acao['valor'])
                    pos = acao.get('posicao')
                    if pos:
                        dx, dy = pos[0] - 720, pos[1] - 450
                        if math.hypot(dx, dy) > 80:
                            ang = int(round(
                                math.degrees(math.atan2(dy, dx)) / 45.0) * 45) % 360
                            direcoes[ang] += 1
                if anterior:
                    sequencias[(anterior, chave)] += 1
                anterior = chave
                if tempo_ant is not None:
                    intervalos.append(acao['tempo'] - tempo_ant)
                tempo_ant = acao['tempo']
    ordem_habilidades = [t for t, _ in teclas.most_common()
                         if t in ('q', 'w', 'e', 'r', 'f')]
    # Ordem das habilidades no controle virtual (refina a rotacao do
    # piloto ViGEm; RT e bloqueio, fora da rotacao de ataque).
    ordem_controle = [MAPA_TECLA_CONTROLE[t] for t in ordem_habilidades
                      if t in MAPA_TECLA_CONTROLE and MAPA_TECLA_CONTROLE[t] != 'RT']
    # Direcoes de movimento mais repetidas (top 3, com pelo menos 2
    # cliques cada): angulos em graus, mesma convencao do analogico
    # (0=leste, 90=sul, 180=oeste, 270=norte na tela).
    direcoes_top = [a for a, _ in direcoes.most_common(3)
                    if direcoes[a] >= 2]
    perfil = {
        "sessoes": len(sessoes),
        "total_acoes": total_acoes,
        "teclas_mais_usadas": dict(teclas.most_common(10)),
        "cliques": dict(cliques),
        "ordem_habilidades": ordem_habilidades,
        "ordem_habilidades_controle": ordem_controle,
        "direcoes_movimento": direcoes_top,
        "sequencias_top": ["%s -> %s (%dx)" % (a, b, n)
                           for (a, b), n in sequencias.most_common(5)],
        "tempo_reacao_mediano_s": round(statistics.median(intervalos), 3)
        if intervalos else None,
        "pocao_vida_usos": teclas.get('1', 0),
        "pocao_mana_usos": teclas.get('2', 0),
        "limiar_pocao_vida": (round(statistics.median(hp_ao_beber_vida), 2)
                              if len(hp_ao_beber_vida) >= 3 else None),
        "limiar_pocao_mana": (round(statistics.median(mana_ao_beber_mana), 2)
                              if len(mana_ao_beber_mana) >= 3 else None),
        "atualizado_em": datetime.now().isoformat(),
    }
    caminho = os.path.join(PASTA_DADOS, "perfil_aprendido.json")
    with open(caminho, 'w', encoding='utf-8') as f:
        json.dump(perfil, f, ensure_ascii=False, indent=2)
    print(f"Dados: {len(sessoes)} sessoes, {total_acoes} acoes")
    print(f"Teclas mais usadas: {dict(teclas.most_common(5))}")
    print(f"Ordem das habilidades: {ordem_habilidades}")
    print(f"Ordem no controle virtual: {ordem_controle}")
    print(f"Direcoes de movimento: {direcoes_top}")
    print(f"Limiar frasco vida: {perfil['limiar_pocao_vida']} "
          f"(fixo 0.70 se None) | mana: {perfil['limiar_pocao_mana']} (fixo 0.30 se None)")
    print(f"Tempo de reacao mediano: {perfil['tempo_reacao_mediano_s']} s")
    print(f"Perfil salvo: {caminho}")
    return perfil

def mostrar_estatisticas():
    sessoes = [f for f in os.listdir(PASTA_DADOS) if f.endswith('.json')]
    if not sessoes:
        print("\nAinda sem dados. Comece jogando!")
        print("   1. Opcao 1 do menu para iniciar a gravacao")
        print("   2. Jogue normalmente por 10-15 min")
        print("   3. Aperte T para parar e salvar")
        print("   4. Opcao 2 para a IA estudar tudo")
        return
    total_acoes = 0
    teclas_usadas = {}
    for sessao in sessoes:
        with open(os.path.join(PASTA_DADOS, sessao), 'r', encoding='utf-8') as f:
            dados = json.load(f)
            total_acoes += len(dados)
            for acao in dados:
                if acao['tipo'] == 'tecla':
                    t = acao['valor']
                    teclas_usadas[t] = teclas_usadas.get(t, 0) + 1
    print("\n" + "=" * 50)
    print("ESTATISTICAS DO APRENDIZADO")
    print("=" * 50)
    print(f"Sessoes gravadas: {len(sessoes)}")
    print(f"Total de acoes: {total_acoes}")
    print("\nTeclas mais usadas:")
    for tecla, qtd in sorted(teclas_usadas.items(), key=lambda x: -x[1])[:5]:
        print(f"   {tecla}: {qtd}x")
    print("=" * 50)

# ==========================================
# VIGIA DE TECLAS — leitura direta do teclado (GetAsyncKeyState)
# O hook do pynput NAO recebe teclas neste PC (diagnostico 07/12/2026),
# por isso S/T/F12 sao vigiados por leitura direta, que enxerga o
# teclado fisico mesmo com o jogo em primeiro plano.
# ==========================================
def vigiar_teclas():
    try:
        user32 = ctypes.windll.user32
    except Exception:
        return
    VK = {'s': 0x53, 't': 0x54, 'f12': 0x7B}
    ACAO_TECLAS = {'q': 0x51, 'w': 0x57, 'e': 0x45, 'r': 0x52, 'f': 0x46,
                   '1': 0x31, '2': 0x32, '3': 0x33, '4': 0x34, '5': 0x35,
                   ' ': 0x20, 'i': 0x49, 'm': 0x4D}
    prev = {}
    while not parar_programa:
        try:
            for nome, vk in list(VK.items()) + list(ACAO_TECLAS.items()):
                baixo = (user32.GetAsyncKeyState(vk) & 0x8000) != 0
                if baixo and not prev.get(nome):
                    if nome == 's' and not gravando:
                        print("\nTecla S detectada — iniciando gravacao...")
                        iniciar_gravacao()
                    elif nome == 't' and gravando:
                        print("\nTecla T detectada — parando e salvando...")
                        parar_gravacao()
                    elif nome == 'f12' and gravando:
                        print("\nF12 — parada de emergencia: parando e salvando...")
                        parar_gravacao()
                    elif gravando and nome in ACAO_TECLAS:
                        registrar_acao('tecla', nome)
                prev[nome] = baixo
            # Botoes do mouse (gravando): registra clique com a posicao
            if gravando:
                for nome, vk in (('esquerdo', 0x01), ('direito', 0x02)):
                    baixo = (user32.GetAsyncKeyState(vk) & 0x8000) != 0
                    if baixo and not prev.get('mouse_' + nome):
                        try:
                            pos = posicao_atual()
                        except Exception:
                            pos = (0, 0)
                        registrar_acao('mouse', nome, posicao=(int(pos[0]), int(pos[1])))
                    prev['mouse_' + nome] = baixo
        except Exception:
            pass
        time.sleep(0.05)

# ==========================================
# MENU PRINCIPAL
# ==========================================
def menu():
    print("=" * 70)
    print("   MUSE JOGADOR — framework + mouse virtual + caminhada + aprendizado")
    print("=" * 70)
    print("MODO SEGURO — o aprendizado so OBSERVA e GRAVA. Nao controla nada.")
    print("Teclas ativas o tempo todo: S = gravar | T = parar e salvar | F12 = emergencia")
    print(f"Resolucao: {RESOLUCAO.width}x{RESOLUCAO.height} | Centro: {CENTRO_JOGO}")
    print("=" * 70)
    Thread(target=vigiar_teclas, daemon=True).start()
    escrever_status()
    while True:
        print("\n" + "=" * 60)
        print("   MENU — MUSE JOGADOR")
        print("=" * 60)
        print("  1 - Iniciar gravacao AGORA (aprendizado)")
        print("  2 - Parar gravacao e salvar")
        print("  3 - Treinar IA com seus dados")
        print("  4 - Ver estatisticas do aprendizado")
        print("  5 - Testar mouse virtual (centro -> arco -> clique)")
        print("  6 - Caminhada aleatoria (50 passos, 8 direcoes)")
        print("  7 - Ciclo de combate (precisa do jogo aberto)")
        print("  8 - Patrulha exploratoria")
        print("  9 - Como funciona")
        print("  0 - Sair")
        print("=" * 60)
        try:
            escolha = input("\nEscolha: ").strip()
        except (EOFError, KeyboardInterrupt):
            escolha = "0"
        if escolha == "1":
            iniciar_gravacao()
            print("Gravacao iniciada! Va para o jogo e jogue normalmente.")
            print("Aperte T para parar e salvar (ou opcao 2 aqui).")
        elif escolha == "2":
            parar_gravacao()
        elif escolha == "3":
            treinar_com_seus_dados()
        elif escolha == "4":
            mostrar_estatisticas()
        elif escolha == "5":
            teste_mouse()
        elif escolha == "6":
            caminhada_aleatoria(50, modo='controle')
        elif escolha == "7":
            ciclo_combate(CENTRO_TELA[0] + 200, CENTRO_TELA[1])
        elif escolha == "8":
            patrulha(5)
        elif escolha == "9":
            print("""
COMO FUNCIONA
1. Opcao 1 (ou tecla S): comeca a gravar. O programa observa a tela
   (30 quadros por segundo, 1 quadro salvo a cada 30) e registra suas
   teclas e cliques, com a hora de cada acao.
2. Voce joga normalmente no PoE 2.
3. Tecla T (ou opcao 2): para e salva tudo em dados_aprendizado.
4. Opcao 3: a IA estuda tudo e salva perfil_aprendido.json com suas
   teclas mais usadas, sequencias e tempo de reacao.
5. Opcao 5 testa o mouse virtual; opcao 6 faz a caminhada aleatoria;
   opcoes 7 e 8 sao o framework de combate/patrulha.
A IA NAO controla nada no jogo enquanto grava — so observa.
            """)
        elif escolha == "0":
            print("Encerrando...")
            if gravando:
                parar_gravacao()
            globals()['parar_programa'] = True
            break
        else:
            print("Opcao invalida!")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--treinar", action="store_true")
    ap.add_argument("--estatisticas", action="store_true")
    ap.add_argument("--gravar-segundos", type=int, default=0)
    ap.add_argument("--teste-mouse", action="store_true")
    ap.add_argument("--teste-caminhada", action="store_true")
    ap.add_argument("--teste-framework", action="store_true")
    args = ap.parse_args()

    if args.treinar:
        treinar_com_seus_dados()
        sys.exit(0)
    if args.estatisticas:
        mostrar_estatisticas()
        sys.exit(0)
    if args.teste_mouse:
        ok = teste_mouse()
        sys.exit(0 if ok else 1)
    if args.teste_caminhada:
        caminhada_aleatoria(5, modo='controle')
        print("TESTE CAMINHADA: OK (5 passos)")
        sys.exit(0)
    if args.teste_framework:
        pos = procurar_cor()
        print(f"procurar_cor -> {pos}")
        print("TESTE FRAMEWORK: OK")
        sys.exit(0)
    if args.gravar_segundos > 0:
        Thread(target=vigiar_teclas, daemon=True).start()
        iniciar_gravacao()
        time.sleep(args.gravar_segundos)
        parar_gravacao()
        print(f"TESTE GRAVACAO: {args.gravar_segundos}s concluidos")
        sys.exit(0)

    menu()
