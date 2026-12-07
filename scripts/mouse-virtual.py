import time
import math
import random
from pynput.mouse import Controller, Button
from pynput import keyboard
import pyautogui
import numpy as np

# ==========================================
# INICIALIZAÇÃO
# ==========================================
mouse = Controller()
screen_width, screen_height = pyautogui.size()

print("=" * 55)
print("   MOUSE VIRTUAL — CONTROLE TOTAL")
print("=" * 55)
print(f"Resolucao da tela: {screen_width}x{screen_height}")
print("\nComandos disponiveis:")
print("  1 — Mover para posicao absoluta")
print("  2 — Mover com suavidade (curva)")
print("  3 — Mover com aceleracao")
print("  4 — Movimento circular")
print("  5 — Movimento aleatorio")
print("  6 — Clique + duplo clique")
print("  7 — Arrastar")
print("  8 — Sair")
print("=" * 55)

# ==========================================
# FUNÇÕES PRINCIPAIS
# ==========================================

def posicao_atual():
    """Retorna a posicao atual do mouse"""
    return mouse.position

def mover_absoluto(x, y, suavidade=0.0):
    """Move para uma posicao EXATA na tela"""
    if suavidade <= 0:
        mouse.position = (x, y)
        return
    
    inicio_x, inicio_y = mouse.position
    passos = max(1, int(suavidade * 60))
    
    for i in range(passos + 1):
        progresso = i / passos
        progresso = progresso * progresso  # Suavidade quadrática
        atual_x = inicio_x + (x - inicio_x) * progresso
        atual_y = inicio_y + (y - inicio_y) * progresso
        mouse.position = (int(atual_x), int(atual_y))
        time.sleep(1 / 60)
    
    mouse.position = (x, y)

def mover_relativo(dx, dy, velocidade=1.0):
    """Move em relacao a posicao atual"""
    inicio_x, inicio_y = mouse.position
    mover_absoluto(inicio_x + dx, inicio_y + dy, velocidade)

def mover_curva(x_alvo, y_alvo, altura_arco=100, duracao=0.5):
    """Move em um arco curvo entre dois pontos"""
    inicio_x, inicio_y = mouse.position
    passos = int(duracao * 60)
    
    for i in range(passos + 1):
        t = i / passos
        t2 = t * t
        t1 = 1 - t
        
        # Equacao de parabola
        x = inicio_x + (x_alvo - inicio_x) * t
        arco = altura_arco * 4 * t1 * t  # Curva para cima
        y = inicio_y + (y_alvo - inicio_y) * t - arco
        
        mouse.position = (int(x), int(y))
        time.sleep(1 / 60)
    
    mouse.position = (x_alvo, y_alvo)

def mover_circular(centro_x, centro_y, raio, passos=60, duracao=1.0):
    """Desenha um circulo com o mouse"""
    for i in range(passos + 1):
        angulo = (i / passos) * 2 * math.pi
        x = centro_x + raio * math.cos(angulo)
        y = centro_y + raio * math.sin(angulo)
        mouse.position = (int(x), int(y))
        time.sleep(duracao / passos)

def mover_com_aceleracao(destino_x, destino_y, tempo_total=1.0):
    """Comeca devagar, acelera no meio e desacelera no fim"""
    inicio_x, inicio_y = mouse.position
    passos = int(tempo_total * 60)
    
    for i in range(passos + 1):
        t = i / passos
        # Funcao de suavizacao: suave em inicio e fim
        progresso = (math.sin((t - 0.5) * math.pi) + 1) / 2
        
        x = inicio_x + (destino_x - inicio_x) * progresso
        y = inicio_y + (destino_y - inicio_y) * progresso
        mouse.position = (int(x), int(y))
        time.sleep(1 / 60)
    
    mouse.position = (destino_x, destino_y)

def mover_aleatorio(quantidade=10, alcance=300):
    """Faz movimentos aleatorios dentro de um alcance"""
    centro_x, centro_y = mouse.position
    for _ in range(quantidade):
        dx = random.randint(-alcance, alcance)
        dy = random.randint(-alcance, alcance)
        mover_relativo(dx, dy, 0.15)
        time.sleep(random.uniform(0.05, 0.2))

def clique(botao='esquerdo', duplo=False):
    """Executa clique do mouse"""
    btn = Button.left if botao == 'esquerdo' else Button.right if botao == 'direito' else Button.middle
    if duplo:
        mouse.click(btn, 2)
    else:
        mouse.click(btn)

def arrastar(destino_x, destino_y, segurar=0.3):
    """Clica, segura, move e solta"""
    mouse.press(Button.left)
    time.sleep(0.1)
    mover_absoluto(destino_x, destino_y, segurar)
    mouse.release(Button.left)

# ==========================================
# MENU PRINCIPAL
# ==========================================
while True:
    try:
        escolha = input("\nEscolha uma opcao (1-8): ")
        
        if escolha == '1':
            print(f"Posicao atual: {posicao_atual()}")
            x = int(input(f"Digite X (0 a {screen_width}): "))
            y = int(input(f"Digite Y (0 a {screen_height}): "))
            suav = float(input("Suavidade em segundos (0 = instantaneo): ") or "0")
            mover_absoluto(x, y, suav)
            print(f"Mouse em: {mouse.position}")
        
        elif escolha == '2':
            print(f"De: {posicao_atual()}")
            x = int(input("Digite X alvo: "))
            y = int(input("Digite Y alvo: "))
            alt = int(input("Altura do arco em pixels (ex: 150): "))
            mover_curva(x, y, alt)
            print("Movimento curvo concluido!")
        
        elif escolha == '3':
            print(f"De: {posicao_atual()}")
            x = int(input("Digite X alvo: "))
            y = int(input("Digite Y alvo: "))
            mover_com_aceleracao(x, y)
            print("Movimento suave concluido!")
        
        elif escolha == '4':
            cx = int(input("Centro X: "))
            cy = int(input("Centro Y: "))
            r = int(input("Raio em pixels: "))
            mover_circular(cx, cy, r)
            print("Circulo concluido!")
        
        elif escolha == '5':
            qtd = int(input("Quantidade de movimentos: "))
            mover_aleatorio(qtd)
            print("Movimentos aleatorios concluidos!")
        
        elif escolha == '6':
            op = input("Esquerdo (e) / Direito (d) / Duplo esquerdo (de): ").lower()
            if op == 'de':
                clique('esquerdo', duplo=True)
                print("Duplo clique!")
            else:
                clique('esquerdo' if op == 'e' else 'direito')
                print("Clique!")
        
        elif escolha == '7':
            print(f"De: {posicao_atual()}")
            x = int(input("Arrastar ate X: "))
            y = int(input("Arrastar ate Y: "))
            arrastar(x, y)
            print("Arrastado!")
        
        elif escolha == '8':
            print("Saindo...")
            break
        
        else:
            print("Opcao invalida!")
    
    except KeyboardInterrupt:
        print("\nInterrompido pelo usuario")
        break
    except Exception as e:
        print(f"Erro: {e}")
