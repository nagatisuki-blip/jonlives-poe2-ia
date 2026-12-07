# Path of Exile 2 — comandos do João (lidos do arquivo de configuração do PC)

Arquivo: `C:\Users\SEU_USUARIO\Documents\My Games\Path of Exile 2\poe2_production_Config.ini`
Lido em 06/12/2026.

## Modo de controle atual

- `use_wasd_to_move=false` — andar é com o mouse (clique esquerdo).
- `user_input_mode=mouse_and_keyboard`
- `confine_mouse_to_window=false`

## Andar e atacar

- Andar: segurar/clicar com o botão esquerdo do mouse.
- Habilidade 1 (ataque principal): botão esquerdo.
- Habilidade 2: botão do meio.
- Habilidade 3: botão direito.
- Habilidade 4: Q.
- Habilidade 5: W.
- Habilidade 6: E.
- Habilidade 7: R.
- Habilidade 8: T (verificar no jogo).
- Atacar parado: Shift.
- Trocar arma: X.

## Outros

- Esquiva (dodge roll): Espaço.
- Frascos: 1, 2, 3, 4, 5.
- Pegar item: F.
- Destacar itens: Alt; alternar destaque: Z.
- Inventário: I.
- Personagem: C.
- Árvore passiva: P.
- Painel de habilidades: G.
- Mapa: Tab.
- Opções: O.
- Chat: Enter.

## Se mudar para WASD

No modo WASD, mover é W/A/S/D e as habilidades mudam de tecla:
Q, E, R, T e F ficam nas habilidades 4 a 8.

## Limite encontrado em 06/12/2026

Cliques e teclas remotos do Muse (SendInput, mouse_event e PostMessage)
não moveram o personagem nem dispararam habilidade visível no jogo,
mesmo com o clique confirmado na posição certa e a janela do jogo em
primeiro plano. O mouse digital funciona no Windows (SetCursorPos ok
com powershell direto; `conhost.exe --headless` quebra o mouse).
Próximo teste: modo WASD, que usa só teclado.
