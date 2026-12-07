# PySC2 — o que aprendemos e o que dá para usar no PoE 2

Fonte: https://github.com/google-deepmind/pysc2 (DeepMind + Blizzard, StarCraft II
Learning Environment, Apache 2.0). Estudado em 07/12/2026: README, `docs/environment.md`,
`docs/maps.md`, `docs/mini_games.md`, `pysc2/agents/{base,random,scripted}_agent.py`.
Não foi instalado StarCraft 2 nem rodado treino pesado.

## O que é o PySC2 (resumo)

O PySC2 expõe a API oficial de machine learning do StarCraft 2 como um ambiente
de reinforcement learning (RL) em Python: o agente recebe uma observação, devolve
uma ação (`FunctionCall`), recebe uma recompensa, e o loop se repete. É o ambiente
que deu origem ao AlphaStar. A diferença central para o nosso caso: **o StarCraft 2
tem API — o jogo entrega os dados prontos (unidades, vida, posição, ações válidas).
O PoE 2 NÃO tem API: a nossa IA só tem a visão da tela (print + OpenCV) e o
controle virtual ViGEm.** Tudo o que o PySC2 recebe de graça, nós temos que
detectar por cor/movimento na tela — e aceitar o erro dessa detecção.

## As 8 técnicas principais e como se aplicam ao PoE 2

### 1. Observação em camadas (feature layers) — APLICA JÁ
- **PySC2:** em vez de só pixels RGB, o jogo entrega ~25 camadas separadas por
  significado: `height_map`, `visibility`, `player_relative` (0=fundo, 1=eu,
  2=aliado, 3=neutro, 4=inimigo), `unit_type`, `hit_points`, `unit_density`,
  separadas em tela (`feature_screen`) e minimapa (`feature_minimap`).
- **PoE 2:** nossa IA já faz o equivalente "na unha": camadas derivadas do print —
  orbes de HP/mana (vermelho/azul), barra vermelha de inimigo, barra larga do
  chefe no topo, bordas da tela para parede, minimapa no canto. **Lição:** manter
  a observação separada por camada (cada detector devolve um fato, não um pixel)
  e nunca misturar camadas — foi o que permitiu corrigir o falso inimigo
  (movimento sem barra vermelha não é inimigo).
- **A fazer:** uma camada "densidade de inimigos" (quantos pixels vermelhos de
  barra há na tela) para decidir entre lutar contra 1 ou fugir de grupo.

### 2. Máscara de ações válidas (`available_actions`) — APLICA JÁ (é o nosso EXPLORAR/ATACAR)
- **PySC2:** cada observação lista só as ações válidas naquele frame. O
  `RandomAgent` só sorteia dentro de `available_actions` — nunca tenta uma ação
  impossível. O espaço de ações achatado teria bilhões de opções, quase todas
  inválidas; as `FunctionCall`s com argumentos tipados resolvem isso.
- **PoE 2:** não existe lista do jogo, então a nossa máscara é construída pela IA:
  EXPLORAR (só andar, nenhuma ação de ataque válida) ↔ ATACAR (só com inimigo
  confirmado: barra vermelha, dano no HP ou aproximação agressiva). O contador
  `ataques_sem_inimigo` (tem que ficar 0) é o nosso medidor de "ação fora da
  máscara". A varredura Y no vazio foi removida por isso — era ataque fora da
  máscara. **Lição:** toda decisão nova deve primeiro dizer o que NÃO pode fazer
  naquele estado, antes de escolher o que fazer.

### 3. Agentes scriptados antes de RL (scripted_agent) — APLICA JÁ
- **PySC2:** os agentes de exemplo são regras simples e legíveis: `MoveToBeacon`
  (acha o pixel neutro e anda até ele), `CollectMineralShards` (acha o mineral
  mais perto e anda até ele), `DefeatRoaches` (acha o pixel inimigo e ataca o
  de maior Y). Nada de rede neural: `mask.nonzero()` → centroide → ação.
- **PoE 2:** é exatamente a nossa arquitetura atual: regras sobre detecção
  (barra vermelha → combo Y→RB→X; parede à frente → desviar 45°; travado →
  sair do canto). **Lição:** não pular para RL/treino pesado enquanto as regras
  ainda têm bugs visíveis (ataque sem parar, travar na parede). O scriptado é
  o "chão" que o aprendizado depois só refina. O `Movimentacao` (aprende com
  cada manobra: evita setor que travou, alterna lado do desvio) já é o passo
  seguinte nessa direção.

### 4. Recompensa por evento e score de mini-game — APLICADO AGORA (pontuação)
- **PySC2:** cada mini-game tem recompensa explícita e curta (120–900 s):
  MoveToBeacon +1 por beacon, CollectMineralShards +1 por fragmento,
  FindAndDefeatZerglings +1 por zergling / **-1 por marine perdido**,
  DefeatRoaches **+10 por roach / -1 por marine perdido**,
  BuildMarines = nº de marines construídos. O `BaseAgent` acumula
  `self.reward += obs.reward` a cada passo. O score serve para diferenciar
  agente ruim (aleatório) de agente bom — e para medir se uma mudança ajudou.
- **PoE 2:** aplicado em 07/12/2026 no `ia-visual-poe2.py` (`calcular_pontos()`):
  **+1 por golpe confirmado, -10 por morte, -5 por ataque sem inimigo,
  -1 por travada, +10 se terminar a rodada sem morrer.** É só avaliação —
  não muda nenhuma decisão — e aparece no `status.json` e no resumo da rodada.
  Exemplo: rodada das 14:13 (149 ataques, 0 mortes, 2 travadas) = **157 pontos**.
  **Lição:** sem score não dá para saber se a IA melhorou; o score tem que
  punir morte muito mais do que premiar ataque (morte custa ~8% do XP do nível).
- **Não dá para copiar:** XP exato por abate não é legível no overlay — por isso
  o golpe confirmado é o proxy do abate, não o abate em si.

### 5. Mini-games: treinar uma habilidade por vez, com tempo fixo — APLICA
- **PySC2:** em vez de treinar no jogo completo, há mapas de 120 s para UMA
  habilidade: mover, coletar, achar-e-derrotar, construir. Config de mapa define
  duração, nº de jogadores e como pontuar (`pysc2/maps/*.py`). Curto, repetível,
  mensurável — e o score diferencia agente ruim de bom.
- **PoE 2:** nossas rodadas de 600 s já são "episódios" com tempo fixo, mas
  misturam tudo (andar + lutar + chefe + item). **Lição:** criar rodadas de
  treino focadas, uma habilidade por vez, em zona segura: (a) só andar sem
  travar 600 s no Vale dos Titãs (score = distância/desvios); (b) só desviar de
  rajada de chefe sem atacar; (c) só pegar item único no chão. Medir cada uma
  com a pontuação antes de juntar tudo no JOGAR.

### 6. Limite de APM / ritmo humano (fairness) — APLICA JÁ
- **PySC2:** humanos fazem 30–500 APM; bots passam de 5000 APM e são
  considerados injustos/quebrados. A recomendação é limitar: 1 ação por
  observação, `step_mul` (pular observações — 16 = ~1 ação/segundo) e contar
  só ações efetivas (EPM, não APM).
- **PoE 2:** nossa IA já tem ritmo humano por construção: ~1 decisão a cada
  100 ms (~60–70 ms medidos), 1 ação por decisão, pausa de 0,8 s entre combos
  (2 s contra chefe). **Lição:** nunca acelerar sem limite — o "ataque sem
  parar" (1,7 ataque/s com "Inimigo: não") foi exatamente esse erro, corrigido
  com a pausa entre combos. Manter o ritmo ~10 decisões/s e 1 ação/decisão.

### 7. Replays: gravar observação + ação para rever e aprender — APLICA (parcial)
- **PySC2:** toda partida salva replay (setup + seed + lista de ações); dá para
  rever, ver o que cada jogador viu e fez, e reprocessar muitos replays em
  paralelo (`replay_actions`). Replays são a base do aprendizado por imitação
  (foi assim que o AlphaStar começou: assistindo humanos).
- **PoE 2:** não há replay do jogo; o nosso equivalente são os logs
  (`ia-visual-log.txt`, `ia-visual-status.json`, resumo por rodada) + prints
  da tela. Já usamos isso para diagnosticar (ex.: foto do João com atq=69 em
  43 s provou o ataque sem parar). **Lição:** guardar por rodada, sempre: pontos,
  ataques, ataques sem inimigo, mortes, HP mínimo, tempo — e comparar rodadas
  antes/depois de cada mudança. É o nosso "replay" até termos algo melhor.
- **A fazer (futuro):** gravar sequências curtas (observação resumida + ação a
  cada decisão) num arquivo por rodada, para treinar/rever depois sem depender
  de print.

### 8. `step_mul` / pular frames e wrappers de ambiente — NÃO SE APLICA DIRETO
- **PySC2:** a API deixa o agente controlar o relógio (rodar 10x mais rápido que
  o tempo real, pular frames sem renderizar) e há wrappers de ambiente
  (`available_actions_printer`).
- **PoE 2:** o jogo roda em tempo real, sem pausa e sem API — não dá para
  acelerar o tempo nem pular frames do jogo. O equivalente que já temos: a
  decisão vale por uma duração (`dur_ms`, 200–350 ms) e a IA não redecide a
  cada frame — é o nosso `step_mul` manual. Treino acelerado só seria possível
  fora do jogo (simulador), não no PoE 2 online.

## O que NÃO se aplica ao PoE 2
- **API do jogo / `feature_units` / `raw_units`:** não existe no PoE 2. Tudo é
  visão de tela (mss + OpenCV) — com erro de detecção, sem posição exata.
- **Treino RL com rede neural (AlphaStar):** precisa de milhares de partidas,
  GPU e ambiente controlado. No PC do João (RX 570, sem API) o caminho é
  regras + aprendizado por registro (Movimentacao) + pontuação por rodada.
- **Ações com ponto na tela/minimapa (`Move_screen`, `Attack_minimap`):** no
  PoE 2 o movimento é analógico (direção + força), não clique em coordenada.
  O "alvo" é uma direção (rumo) + distância estimada, não um pixel.
- **Controle de várias unidades / `select_army`:** só há 1 personagem.
- **Atenção:** automação em jogo online tem risco de banimento (aviso no
  README do projeto). O PySC2 é um ambiente oficial de pesquisa; o PoE 2 não
  é — usar com cautela e só com autorização do João.

## Resumo rápido (para o João)
| Técnica PySC2 | No PoE 2 |
|---|---|
| Camadas de observação | Já fazemos por cor (HP, barra vermelha, chefe, parede, minimapa) |
| Máscara de ações válidas | EXPLORAR/ATACAR — só ataca com inimigo confirmado |
| Agente scriptado primeiro | Nossa IA é de regras; RL só depois, se um dia |
| Recompensa por evento | Pontuação nova: +1 golpe, -10 morte, -5 ataque no vazio |
| Mini-game de 1 habilidade | Rodadas de treino focadas (andar / desviar / pegar item) |
| Limite de APM | 1 ação por decisão, pausa entre combos |
| Replays | Logs + prints + resumo por rodada |
| Acelerar o tempo (`step_mul`) | Não dá — jogo em tempo real, sem API |

## Arquivos
- Código: `~/workspace/pc-access/ia-visual-poe2.py` — `calcular_pontos()`,
  `"pontos"` no status e no resumo (só avaliação, não muda decisões).
  **Ainda NÃO sincronizado para o PC** — a rodada atual usa a cópia antiga;
  sincronizar na próxima rodada, com o jogo parado.
- Este arquivo: `~/workspace/poe2/pysc2-aprendizado.md`
