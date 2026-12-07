# Jonlives — IA no Path of Exile 2

Projeto do canal [Jonlives](https://kick.com/jonlives): uma IA que joga **Path of Exile 2**
com o Guerreiro **Darkmaister** (Ato 2), lendo a tela do jogo e controlando um
controle virtual (ViGEm) no PC com Windows.

> ⚠️ **Aviso importante:** automatizar o jogo pode violar os Termos de Uso do
> Path of Exile 2 e trazer risco de punição/banimento da conta. Este projeto é
> publicado para estudo e aprendizado — use por sua conta e risco, de preferência
> em ambiente de testes, e nunca em contas que você não possa perder.

## O que tem aqui

| Pasta | Conteúdo |
|---|---|
| `ia-visual/` | **IA visual** — o programa principal. Lê a tela (HP/mana, inimigos, minimapa), decide a ação e mostra um overlay com HP, mana, inimigo e ação. Inclui as ações **Desviar Antecipado**, **Sair do Canto**, **Parar e Reavaliar** e **Pegar Item Único**, a base de sabedoria (`sabedoria-poe2.json`) e o log de evolução (`ia-visual-evolucao.md`). |
| `piloto-v2/` | **Piloto v2.1** — programa reescrito do zero (`muse_piloto_v2.py`, ~1.380 linhas). Visão em ~24 ms/frame, máquina de estados EXPLORAR/APROXIMAR/ATACAR/RECUAR/RECUPERAR/FUGIR/PARAR. Modos `--selftest`, `--benchmark`, `--observar N`, `--rodar N`. |
| `piloto-v1/` | Piloto original (`muse_piloto.py`) e seu LEIA-ME. Mantido como referência histórica. |
| `controle-virtual/` | Controle virtual ViGEm via IOCTL (relatório XUSB de 20 bytes), feeder persistente, piloto de combate em PowerShell, revive e scripts de Steam Input / modo gamepad. |
| `scripts/` | Framework de aprendizado, programa unificado `muse-jogador.py`, mouse virtual e utilitários. |
| `docs/` | Guia de aprendizado de PoE 2 (build, rotas, missões, itens únicos) e comandos/config do jogo. |

## Como funciona

1. O **ViGEmBus** cria um controle Xbox 360 virtual no Windows.
2. A IA captura a tela (MSS + OpenCV, com aceleração OpenCL na GPU quando disponível)
   e lê vida/mana pelos orbes, inimigos pela barra de vida e o rumo pelo minimapa.
3. As decisões viram comandos no controle virtual: analógico esquerdo anda,
   botões atacam (Y → RB → X), D-pad usa frascos, LB pula, RT bloqueia.
4. Regras de sobrevivência: frasco de vida cedo, recuo ao tomar dano em rajada,
   parada automática com HP crítico e revive com D-pad para cima + A.

Detalhes da build do Darkmaister e da rota (Keth → Cidade Perdida → Santuários
Enterrados → Azarian → Essência da Água): ver `docs/guia-aprendizado.md`.

## Requisitos

- Windows 11, Python 3.12, [ViGEmBus](https://github.com/ViGEm/ViGEmBus) 1.22
- `pip install mss opencv-python numpy pynput pyautogui`
- Path of Exile 2 na Steam, com **Steam Input desativado só para o PoE 2**
  (ver `controle-virtual/desativar-steam-input-poe2.ps1`) e modo de entrada
  do jogo em **Controle** (`user_input_mode=gamepad`).

## Como rodar

```powershell
# 1. Plugar o controle virtual (tarefa persistente)
.\controle-virtual\controle-virtual.ps1

# 2. Rodar a IA visual (observar 60 s, sem jogar)
python ia-visual\ia-visual-poe2.py --observar 60

# 3. Jogar de verdade (rodada de 150 s)
python ia-visual\ia-visual-poe2.py --rodar 150

# Ou o piloto v2.1
python piloto-v2\muse_piloto_v2.py --rodar 150
```

## O que NÃO está neste repositório (de propósito)

- **Binários `.exe`** (~70 MB cada — recompile com PyInstaller a partir do código-fonte).
- **Chaves SSH, senhas, tokens, stream keys e dados pessoais** — nunca foram
  incluídos; caminhos de usuário e o ID da Steam foram substituídos por
  `SEU_USUARIO` / `SEU_STEAM_USER_ID`.
- **Prints, logs e vídeos de gameplay** (~290 MB de evidências de depuração),
  bibliotecas vendadas (`pylibs/`) e scripts de diagnóstico avulsos.

## Licença

MIT — veja `LICENSE`.
