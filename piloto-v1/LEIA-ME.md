# Muse Piloto — Path of Exile 2 (.exe para Windows 11)

Piloto do Darkmaister (Guerreiro Nv. 26, Ato 2: Keth) que roda **direto no PC**,
sem o atraso do controle remoto por SSH+print. Lê a tela por GDI, controla o
personagem pelo controle virtual ViGEmBus (Xbox 360) e reage em ~100 ms.

## Arquivos

- `MusePilotoPoE2.exe` — o programa (na pasta `dist` depois do build, e
  copiado para `C:\Users\SEU_USUARIO\Muse\piloto-exe\`)
- `muse_piloto.py` — código-fonte (Python 3.12, só biblioteca padrão)

## Framework do João (integrado 06/12/2026)

Diagrama dele: Captura (mss) → Visão (OpenCV, cor/barra de vida) →
Decisão → Controle (pyautogui/pynput). Funções: `mover_para`,
`usar_habilidade`, `desviar_para`, `beber_pocao`, `girar_visao`,
`capturar_tela`, `procurar_cor`, `ciclo_combate`, `patrulha`.
**F12 = parada de emergência.**

O piloto tem dois modos (escolha na janela):
- **Controle virtual (ViGEm)** — o modo original, jogo em modo Controle.
- **Mouse+Teclado (framework)** — mira com o cursor no inimigo
  detectado pelo OpenCV e clica/tecla; requer o jogo em modo
  Mouse/Teclado. O input local via pyautogui/pynput foi testado no
  jogo em 06/12/2026 (ver relatório do teste).

## Aprendizado com o João (integrado 06/12/2026)

`aprendizado-ia.py` (no PC: `C:\Users\SEU_USUARIO\Muse\aprendizado-ia.py`)
só observa e grava — não controla nada. O João joga, aperta **S** para
gravar e **T** para parar e salvar em `dados_aprendizado/sessao_*.json`
(tela ~30 FPS + teclas/cliques). Depois, o treino analisa frequências,
sequências e tempo de reação e salva `perfil_aprendido.json`.

O piloto lê esse perfil ao ligar e usa a ordem de habilidades que o
João mais usa e o ritmo mediano dele na decisão (modo Mouse+Teclado).
Sem sessões gravadas, usa os padrões normais.

```
python aprendizado-ia.py --treinar        (gera o perfil)
python aprendizado-ia.py --estatisticas   (mostra os dados)
MusePilotoPoE2.exe --aprendizado-treinar
MusePilotoPoE2.exe --aprendizado-estatisticas
```

Correções feitas no script do João: o `T` para parar não funcionava
(`keyboard.is_pressed` não existe no pynput — agora o listener para
ao apertar T) e o contador tinha erro de nome (`contador_quadro`).

## Como usar

1. Abra o Path of Exile 2 no PC.
2. No jogo: Opções > Entrada > Método de Entrada = **Controle**,
   Dispositivo de Controle = **Xbox Controller #1**.
3. Clique duas vezes em `MusePilotoPoE2.exe`.
4. Clique em **LIGAR**. Para parar, clique em **PARAR** (o controle é zerado).
5. A janela mostra Vida, Mana, se há inimigo visível e a ação atual, com log.

Regras do piloto (a pedido do João):
- Só ataca com inimigo **visível** na tela (ou tomando dano). Nunca bate no
  nada nem gasta mana à toa.
- **Correção 06/12 ~23h:** trava fora do jogo — sem PoE 2 em primeiro plano
  e sem orbes válidos, não move, não ataca e não usa frasco.
- **Mira e distância:** detecção devolve a posição do inimigo (amostragem
  fina); aproxima se longe, mira com o analógico direito, para de andar
  antes de atacar e só ataca de perto (alcance corpo a corpo).
- **Mouse virtual humano do João** (curva, aceleração, circular, aleatório,
  clique, arrastar) — para menus; no modo Controle o jogo ignora clique
  dentro do jogo.
- **Caminhada aleatória humana:** 8 direções, força/duração variadas.
- Desvia sozinho ao travar numa parede/ruína.
- Poção de vida (tecla "1") quando a vida cai abaixo de 70%; poção de mana
  (tecla "2") quando a mana cai abaixo de 30%.
- Para sozinho se a vida ficar crítica (<15%) ou zerar várias vezes.
- Máximo de 30 minutos por rodada.
- Não mexe em menus, itens, habilidades ou equipamentos. Não troca o Anel
  "Pecado Original".

Modo seguro para testar: marque **"Só observar"** antes de ligar — o piloto
só lê a tela e mostra vida/mana/inimigo, sem mover nem atacar.

## Testes sem janela (linha de comando)

```
MusePilotoPoE2.exe --selftest      (pluga o controle, lê a tela 3x, despluga)
MusePilotoPoE2.exe --observar 30   (só observa a tela por 30 s)
MusePilotoPoE2.exe --teste-mouse   (mouse virtual: centro 720,450 -> arco
                                    até um botão -> clique)
```

## Como foi construído

No próprio PC (Windows 11, Python 3.12.7):

```
pip install pyinstaller
pyinstaller --clean --onefile --windowed --name MusePilotoPoE2 muse_piloto.py
```

Para reconstruir depois de editar o `.py`, rode `build_no_pc.bat`.
