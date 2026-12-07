import time
import random
import math
import pyautogui
from pynput.keyboard import Controller, Key, Listener
from pynput.mouse import Controller as MouseController, Button
import cv2
import numpy as np
from mss import mss

# ==========================================
# CONFIGURAÇÕES
# ==========================================
print("🎮 Iniciando framework de movimentos — Path of Exile 2")
print("⚠️  APENAS PARA ESTUDO — NÃO USE EM JOGO ONLINE!\n")

keyboard = Controller()
mouse = MouseController()

# TECLAS PADRÃO DO POE 2 — ajuste conforme seu jogo
TECLAS = {
    'mover_ataque': Button.left,       # Botão esquerdo = mover/atacar
    'habilidade_secundaria': Button.right,  # Botão direito = habilidade secundária
    'habilidade_q': 'q',               # Habilidade 1
    'habilidade_w': 'w',               # Habilidade 2
    'habilidade_e': 'e',               # Habilidade 3
    'habilidade_r': 'r',               # Habilidade 4
    'habilidade_f': 'f',               # Habilidade 5
    'pocao_vida': '1',                 # Poção de vida
    'pocao_mana': '2',                 # Poção de mana
    'desviar': Key.space,              # Rolamento/desvio
    'inventario': 'i',
    'mapa': 'm',
}

# Janela do jogo — ajuste se necessário
RESOLUCAO = pyautogui.size()
CENTRO_TELA = (RESOLUCAO.width // 2, RESOLUCAO.height // 2)

# SEGURANÇA — tecla de emergência
EMERGENCIA_KEY = Key.f12
executando = True

def parar_emergencia(key):
    """Parar tudo com F12 a qualquer momento"""
    global executando
    if key == EMERGENCIA_KEY:
        executando = False
        print("\n🛑 PARADA DE EMERGÊNCIA ATIVADA!")
    return True

listener = Listener(on_press=parar_emergencia)
listener.start()

# ==========================================
# FUNÇÕES DE MOVIMENTO — IGUAIS AO JOGADOR
# ==========================================

def mover_para(x, y, tempo=0.3):
    """Move o cursor suavemente e clica para andar"""
    if not executando: return
    pyautogui.moveTo(x, y, duration=tempo, tween=pyautogui.easeOutQuad)
    time.sleep(random.uniform(0.02, 0.06))  # Pequena variação = mais natural
    mouse.click(TECLAS['mover_ataque'])
    print(f"  📍 Movendo para ({x}, {y})")

def usar_habilidade(tecla, alvo_x=None, alvo_y=None, segurar=0.15):
    """Usa uma habilidade, opcionalmente mirando primeiro"""
    if not executando: return
    if alvo_x and alvo_y:
        pyautogui.moveTo(alvo_x, alvo_y, duration=0.15)
        time.sleep(0.05)
    keyboard.press(tecla)
    time.sleep(segurar)
    keyboard.release(tecla)
    print(f"  ⚡ Usou habilidade [{tecla}]")

def desviar_para(direcao_x, direcao_y):
    """Rola/desvia em uma direção — espaço + clique na direção"""
    if not executando: return
    pyautogui.moveTo(direcao_x, direcao_y, duration=0.1)
    keyboard.press(TECLAS['desviar'])
    time.sleep(0.07)  # Tempo curto = rolar, longo = correr
    keyboard.release(TECLAS['desviar'])
    mouse.click(TECLAS['mover_ataque'])
    print("  💨 Desviou!")

def beber_pocao(tipo='vida'):
    """Usa poção com pequena variação de tempo"""
    if not executando: return
    tecla = TECLAS['pocao_vida'] if tipo == 'vida' else TECLAS['pocao_mana']
    keyboard.press(tecla)
    time.sleep(random.uniform(0.05, 0.1))
    keyboard.release(tecla)
    print(f"  🧪 Bebeu poção de {tipo}")

def girar_visao(angulo_graus, passos=10):
    """Move o mouse em arco para girar a câmera/visão"""
    if not executando: return
    cx, cy = CENTRO_TELA
    raio = 150
    for i in range(passos + 1):
        t = i / passos
        angulo = math.radians(angulo_graus * t)
        x = cx + raio * math.cos(angulo)
        y = cy + raio * math.sin(angulo)
        pyautogui.moveTo(x, y, duration=0.02)
    print(f"  🔄 Girou {angulo_graus}°")

# ==========================================
# DETECÇÃO BÁSICA DE TELA — VISÃO COMPUTACIONAL
# ==========================================

def capturar_tela(regiao=None):
    """Captura a tela para análise"""
    with mss() as sct:
        if regiao:
            return np.array(sct.grab(regiao))
        return np.array(sct.grab(sct.monitors[1]))

def procurar_cor(cor_alvo, tolerancia=30):
    """Procura uma cor específica na tela (ex: barra de vida vermelha)"""
    frame = capturar_tela()
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGRA2BGR)
    hsv = cv2.cvtColor(hsv, cv2.COLOR_BGR2HSV)

    cor_baixa = np.clip(np.array(cor_alvo) - tolerancia, 0, 255)
    cor_alta = np.clip(np.array(cor_alvo) + tolerancia, 0, 255)

    mascara = cv2.inRange(hsv, cor_baixa, cor_alta)
    contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    if contornos:
        maior = max(contornos, key=cv2.contourArea)
        M = cv2.moments(maior)
        if M["m00"] > 0:
            cx = int(M["m10"] / M["m00"])
            cy = int(M["m01"] / M["m00"])
            return (cx, cy)
    return None

# ==========================================
# EXEMPLO DE SEQUÊNCIA — CICLO DE COMBATE
# ==========================================

def ciclo_combate(alvo_x, alvo_y):
    """Sequência de combate: aproxima → ataca → recua"""
    print("\n⚔️ Iniciando ciclo de combate...")

    # 1. Aproxima do alvo
    mover_para(alvo_x, alvo_y, tempo=0.4)
    time.sleep(0.3)

    # 2. Usa habilidade principal
    usar_habilidade(TECLAS['habilidade_q'], alvo_x, alvo_y)
    time.sleep(0.5)

    # 3. Usa habilidade secundária
    usar_habilidade(TECLAS['habilidade_w'], alvo_x, alvo_y)
    time.sleep(0.4)

    # 4. Recua um pouco
    recua_x = CENTRO_TELA[0] - 100
    recua_y = CENTRO_TELA[1] + 50
    mover_para(recua_x, recua_y, tempo=0.25)

    print("✅ Ciclo concluído")

def patrulha(quantos_pontos=4):
    """Move entre pontos aleatórios da tela — exploração básica"""
    print("\n🚶 Iniciando patrulha...")
    margem = 150

    for i in range(quantos_pontos):
        if not executando: break
        alvo_x = random.randint(margem, RESOLUCAO.width - margem)
        alvo_y = random.randint(margem, RESOLUCAO.height - margem)
        mover_para(alvo_x, alvo_y, tempo=random.uniform(0.4, 0.8))
        time.sleep(random.uniform(0.5, 1.2))

    print("✅ Patrulha concluída")

# ==========================================
# MENU PRINCIPAL
# ==========================================
if __name__ == "__main__":
    print("=" * 60)
    print("   🎮 POE2 — FRAMEWORK DE MOVIMENTO (ESTUDO)")
    print("=" * 60)
    print(f"📺 Resolução: {RESOLUCAO.width}x{RESOLUCAO.height}")
    print(f"⌨️  Tecla de emergência: F12 (PARAR TUDO)")
    print("\n⚠️  IMPORTANTE:")
    print("   - Use APENAS em modo offline/estudo")
    print("   - NÃO use em servidores oficiais")
    print("   - O anti-cheat do PoE2 detecta automação rapidamente")
    print("=" * 60)

    while executando:
        print("\nEscolha uma opção:")
        print("  1 — Testar movimento para centro da tela")
        print("  2 — Sequência de combate (simulada)")
        print("  3 — Patrulha exploratória")
        print("  4 — Desviar para os 4 lados")
        print("  5 — Sair")

        escolha = input("\n👉 Opção: ")

        if not executando: break

        if escolha == "1":
            mover_para(CENTRO_TELA[0], CENTRO_TELA[1])

        elif escolha == "2":
            ciclo_combate(CENTRO_TELA[0] + 200, CENTRO_TELA[1])

        elif escolha == "3":
            patrulha(5)

        elif escolha == "4":
            for dx, dy in [(-100,0), (100,0), (0,-100), (0,100)]:
                if not executando: break
                desviar_para(CENTRO_TELA[0]+dx, CENTRO_TELA[1]+dy)
                time.sleep(0.3)

        elif escolha == "5":
            print("👋 Saindo...")
            executando = False
            break

    print("\n✅ Encerrado com segurança")
    listener.stop()
