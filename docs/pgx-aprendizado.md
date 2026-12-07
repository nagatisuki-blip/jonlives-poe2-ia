# PGX — o que aprendemos e o que dá para usar no PoE 2

Fonte: https://github.com/sotetsuk/pgx (Koyamada et al., NeurIPS 2023,
"PGX: Hardware-Accelerated Parallel Game Simulators for Reinforcement
Learning", Apache 2.0). Estudado em 07/12/2026: README, documentação
(sotetsuk.github.io/pgx), exemplos `examples/alphazero` (Gumbel AlphaZero
com mctx) e `examples/minatar-ppo` (PPO nos 5 MinAtar), e o artigo
(arXiv 2303.17503). Não foi instalado JAX/PGX nem rodado treino pesado,
e não mexi no controle do jogo (outro agente jogando no PC).

## O que é o PGX (resumo)

O PGX é uma coleção de simuladores de jogos de tabuleiro e arcade
escritos em JAX, feitos para treinar RL em GPU/TPU: xadrez, shogi, Go
(9x9 e 19x19), gamão, bridge, pôquer, Othello, 2048 e a suíte MinAtar
(Asterix, Breakout, Freeway, Seaquest, Space Invaders) — mais de 20
ambientes. A ideia central: **o ambiente é uma função JAX pura e
compilável (`jax.jit` + `jax.vmap`)**, então dá para rodar milhares de
partidas em paralelo num acelerador — 10 a 100x mais rápido que
implementações Python comuns (PettingZoo, OpenSpiel), segundo o artigo.
É o equivalente do PySC2 para jogos discretos, mas sem precisar do jogo
real: o simulador É o jogo. A diferença central para o nosso caso:
**o PGX simula o jogo dentro do código — o PoE 2 NÃO tem simulador nem
API: a nossa IA só tem a visão da tela (print + OpenCV) e o controle
virtual ViGEm, em tempo real, uma partida por vez.** Tudo o que o PGX
roda em lote e em paralelo, nós temos que viver uma decisão por vez.

## As 8 técnicas principais e como se aplicam ao PoE 2

### 1. Vetorização: milhares de ambientes em paralelo (`vmap` + `jit`) — NÃO SE APLICA DIRETO (a lição sim)
- **PGX:** `env = pgx.make("go_19x19")`, `init = jax.jit(jax.vmap(env.init))`,
  `step = jax.jit(jax.vmap(env.step))`, batch de 1024 partidas com
  `keys = jax.random.split(PRNGKey(42), 1024)`. O mesmo código roda 1 ou
  1024 partidas — a velocidade vem do acelerador, não de otimizar o loop.
- **PoE 2:** não dá para rodar 1024 Darkmaisters em paralelo — há 1 jogo,
  1 personagem, em tempo real, sem API. **Lição:** o que dá para
  paralelizar é a **avaliação**: rodar a mesma mudança de regra sobre
  vários logs/prints gravados (nossos "replays") e comparar pontos, em
  vez de testar só 1 rodada ao vivo e concluir qualquer coisa. E manter
  o loop de decisão barato (o nosso já é: ~60–70 ms por decisão, visão
  por OpenCL na RX 570).

### 2. Estado imutável + `legal_action_mask` — APLICA JÁ (é o nosso EXPLORAR/ATACAR)
- **PGX:** cada `State` carrega `current_player`, `observation`,
  `legal_action_mask`, `rewards` (um por jogador), `terminated` e
  `truncated`. O modelo recebe
  `model(state.current_player, state.observation, state.legal_action_mask)`
  e a máscara zera os logits das ações inválidas
  (`logits = jnp.where(mask, logits, -inf)`). O espaço de ações do Go
  19x19 teria 361 jogadas, quase todas ilegais num dado turno — a
  máscara é o que torna o problema tratável.
- **PoE 2:** não existe máscara do jogo, então a nossa é construída pela
  IA: EXPLORAR (só andar, nenhuma ação de ataque válida) ↔ ATACAR (só
  com inimigo confirmado: barra vermelha, dano no HP ou aproximação
  agressiva). O contador `ataques_sem_inimigo` (tem que ficar 0) é o
  nosso medidor de "ação fora da máscara". **Lição:** a máscara vem
  ANTES da escolha da ação — toda decisão nova deve primeiro dizer o
  que NÃO pode fazer naquele estado. É a mesma lição do PySC2, agora
  confirmada por um segundo projeto independente.

### 3. `terminated` vs `truncated`: por que o episódio acabou — APLICADO AGORA
- **PGX:** o loop é `while not (state.terminated | state.truncated).all()`.
  `terminated` = o jogo acabou de verdade (vitória/derrota); `truncated`
  = acabou o tempo/passo limite, sem vencedor. Separar os dois importa
  para o treino: no `terminated` o valor futuro é 0; no `truncated` o
  episódio foi cortado, não perdido — e o exemplo AlphaZero faz
  `value = jnp.where(state.terminated, 0.0, value)` e
  `discount = jnp.where(state.terminated, 0.0, discount)`.
- **PoE 2:** aplicado em 07/12/2026 no `ia-visual-poe2.py`
  (`salvar_resumo()`): o resumo agora registra `"termino"` —
  `"terminated"` se a rodada acabou com morte, `"truncated"` se acabou
  com os 600 s e ele vivo, `"parado"` se foi PARAR/erro. É só avaliação,
  não muda nenhuma decisão. **Lição:** uma rodada de 600 s sem morrer
  (truncated, +10 de sobrevivência) é um resultado bom e diferente de
  uma rodada que acabou em morte (terminated) — comparar pontos sem
  saber como terminou mistura vitória com derrota. Antes, as duas
  pareciam iguais no resumo.

### 4. Recompensa por jogador e desconto negativo em jogo de soma zero — APLICA (parcial)
- **PGX:** `state.rewards` tem um valor por jogador (ex.: Go: +1/-1).
  No AlphaZero, `discount = -1.0` — o valor do próximo estado é o valor
  DO OPONENTE, com sinal trocado: o que é bom para mim é ruim para ele.
  A recompensa é do jogador que acabou de agir
  (`rewards[arange(batch), current_player]`).
- **PoE 2:** não há oponente com recompensa — é 1 jogador contra o
  ambiente (PvE). O nosso equivalente já existe na pontuação estilo
  PySC2 (`calcular_pontos()`: +1 golpe confirmado, -10 morte, -5
  ataque sem inimigo, -1 travada, +10 sem morrer). **Lição do PGX:**
  a morte tem que valer MUITO mais que um golpe (+10 de morte contra
  +1 de golpe já faz isso), porque morte custa ~8% do XP do nível —
  e, como no AlphaZero, o valor de um estado depois de morrer é 0:
  não adianta contar ataques de uma rodada que terminou em morte como
  se fossem de uma rodada boa. **A fazer:** um dia, o resumo pode
  mostrar "pontos sem contar rodadas terminadas em morte" separado.

### 5. MinAtar: observação em canais binários 10x10 — APLICA JÁ (nossa versão por cor)
- **PGX/MinAtar:** em vez de pixels RGB 160x210, o agente recebe uma
  grade 10x10 com um canal booleano por tipo de objeto — ex.:
  Seaquest `(10, 10, 10)`: submarino (frente/trás), tiro amigo,
  rastro, tiro inimigo, peixe inimigo, submarino inimigo, oxigênio,
  mergulhador. Space Invaders `(10, 10, 6)`: canhão, alienígena,
  alienígena-esquerda/direita (a direção é um canal!), tiro amigo,
  tiro inimigo. Só 4–6 ações: no-op, mover, atirar. O PPO treina um
  MinAtar em ~1 minuto numa GPU.
- **PoE 2:** a nossa IA já faz o equivalente "na unha" com canais por
  cor: orbes de HP/mana, barra vermelha de inimigo, barra larga do
  chefe, bordas para parede, minimapa. **Lição do MinAtar:** um canal
  pode guardar DIREÇÃO ou HISTÓRICO, não só presença — o "rastro"
  (onde o inimigo estava) reduz a observabilidade parcial, e o canal
  de direção do alienígena diz para onde ele vai. **A fazer:** uma
  camada "rastro" (onde o inimigo estava 1 s atrás) para saber se ele
  está se aproximando ou fugindo, e uma camada "direção da rajada do
  chefe" — hoje só reagimos ao dano depois que ele chega.

### 6. Self-play + MCTS (Gumbel AlphaZero) e PPO — NÃO SE APLICA AINDA (o caminho está mapeado)
- **PGX:** dois exemplos prontos. AlphaZero: self-play em lote
  (`selfplay_batch_size` 1024), MCTS com Gumbel (mctx:
  `gumbel_muzero_policy`, `num_simulations`), rede com saída de
  política (prior) + valor, perda com `softmax_cross_entropy`,
  baseline `pgx.make_baseline_model(model_id)` para avaliar. PPO
  (MinAtar): treino completo em ~1 min. O artigo treinou Gumbel
  AlphaZero em Go 9x9 com esses ambientes.
- **PoE 2:** não dá para fazer self-play — não há simulador do PoE 2,
  nem oponente, nem como rodar milhares de partidas. O que o PGX
  ensina é a **ordem certa**: (1) agente scriptado bom (é onde estamos),
  (2) baseline gravado para comparar (nossos pontos por rodada já são
  isso), (3) só depois, se um dia houver um simulador/offline, MCTS
  ou PPO. **Lição:** não pular etapas — o AlphaZero só funciona porque
  o ambiente é rápido e exato; no PoE 2 o gargalo é a detecção, não o
  algoritmo. **Futuro possível (fora do jogo):** treinar PPO num
  MinAtar-like simplificado do Vale dos Titãs (grade 10x10 com canais
  parede/inimigo/chefe/HP) para aprender a política de desviar de
  rajada — e depois traduzir a política em regras para a IA visual.

### 7. Aleatoriedade explícita com chave (`PRNGKey`) e reprodutibilidade — APLICA (parcial)
- **PGX:** na API v2, `step(state, action, key)` recebe a chave
  explicitamente — ambientes estocásticos (2048, gamão, MinAtar) não
  escondem a aleatoriedade dentro do estado, para não "vazar"
  informação para algoritmos de planejamento. Versão de cada ambiente
  (`v0`/`v1`/`v2`) sobe quando muda o desempenho dos agentes.
- **PoE 2:** o jogo é estocástico de verdade (mapa procedural, spawn,
  rajadas) e não controlamos a seed. O nosso equivalente é registrar
  a versão: `sabedoria_versao` já vai no resumo, e cada mudança de
  regra devia ter versão. **Lição:** nunca comparar pontos de rodadas
  de versões diferentes da IA como se fossem o mesmo agente — e
  registrar a seed/versão junto com o score. **A fazer:** versionar
  cada mudança da IA visual (ex.: `ia-visual v2.3`) no resumo e no
  overlay, como o PGX versiona ambientes.

### 8. Baseline pronto para comparar (`make_baseline_model`) — APLICA JÁ
- **PGX:** `pgx.make_baseline("minatar-seaquest_v0")` devolve um modelo
  já treinado (PPO, 20M passos) que joga razoavelmente — serve para
  medir se o seu agente é melhor ou pior que "o mínimo aceitável",
  sem treinar nada.
- **PoE 2:** o nosso baseline é a **rodada de referência**: a rodada
  das 14:13 (149 ataques, 0 mortes, 2 travadas = 157 pontos) e a
  rodada das 14:20 (667 ataques, 0 mortes, 600 s). Toda mudança nova
  tem que bater o baseline no mesmo mapa/rumo, ou é regressão.
  **Lição:** guardar 2–3 resumos de referência como baseline fixo e
  comparar sempre contra eles — nunca contra "a última rodada", que
  pode ter sido sorte ou azar do mapa.

## O que NÃO se aplica ao PoE 2
- **Simulação em lote/JAX/GPU (`vmap` + `jit`, 1024 partidas):** não há
  simulador do PoE 2; 1 jogo, 1 personagem, tempo real. O PC do João
  tem RX 570 (sem CUDA/TPU) e o jogo é online.
- **Self-play e MCTS no jogo real:** sem simulador, sem oponente, sem
  reset rápido — cada "episódio" custa 600 s de jogo real.
- **Ações discretas pequenas (4–6 ações do MinAtar):** no PoE 2 o
  movimento é analógico contínuo (direção + força) e há 8 botões de
  habilidade + frascos + escudo — o espaço de ações é maior e
  contínuo, não 4 botões.
- **Observação exata (grade 10x10 booleana):** no PoE 2 tudo é visão
  de tela com erro de detecção — sem posição exata, sem HP exato do
  inimigo.
- **Atenção:** automação em jogo online tem risco de banimento (aviso
  no README do projeto). PGX é um ambiente oficial de pesquisa; o
  PoE 2 não é — usar com cautela e só com autorização do João.

## Resumo rápido (para o João)
| Técnica PGX | No PoE 2 |
|---|---|
| Milhares de partidas em paralelo | Não dá — 1 jogo real; paralelize a avaliação nos logs |
| `legal_action_mask` | EXPLORAR/ATACAR — só ataca com inimigo confirmado |
| `terminated` vs `truncated` | Novo: resumo diz se acabou por morte ou por tempo |
| Recompensa por jogador / desconto -1 | Morte vale -10, golpe +1; estado após morte vale 0 |
| MinAtar: canais 10x10 por objeto | Já fazemos por cor; falta canal de rastro/direção |
| AlphaZero self-play + MCTS / PPO | Só depois de baseline + simulador; ordem certa é regra → baseline → RL |
| Chave de aleatoriedade explícita | Versionar a IA no resumo, comparar só mesma versão |
| Baseline pronto | Guardar 2–3 rodadas de referência e comparar sempre |

## Arquivos
- Código: `~/workspace/pc-access/ia-visual-poe2.py` — campo `"termino"`
  (`terminated`/`truncated`/`parado`) em `salvar_resumo()`, só avaliação,
  não muda decisões. Sintaxe verificada (`py_compile` OK).
  **Ainda NÃO sincronizado para o PC** — a rodada atual usa a cópia
  antiga; sincronizar na próxima rodada, com o jogo parado.
- Este arquivo: `~/workspace/poe2/pgx-aprendizado.md`
