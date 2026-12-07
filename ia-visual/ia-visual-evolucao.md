# IA Visual PoE 2 — Registro de evolução (aprendizado por rodada)

Fonte: `~/workspace/pc-access/ia-visual-poe2.py` (cópia no PC:
`C:\Users\joaoluiz\Muse\ia-visual-poe2\ia_visual.py`).
Atualizado em 07/12/2026 ~11:00. Personagem: Darkmaister, Guerreiro Nv. 27,
Ato 2, Caravana Ardura (não chegou a Keth — ver "Travamentos").

## Rodada 1 — observar 60 s (07/12 09:42)
- 598 decisões; tempo/decisão média 33,5 ms, p50 33,1 ms, p95 40,1 ms, máx 157,4 ms.
- HP mín 70,4%; mana 97,8%; 0 mortes; 1 frasco de vida; 6 desvios de parede; 0 ataques.
- Overlay funcionando (HP/mana/inimigo/ação/ms).

### Erros registrados (rodada 1)
1. **Frasco tarde.** Regra: beber aos 85% de HP. O frasco só saiu com HP em 70%.
   Causa: o HP usado na decisão é suavizado (`0,7*antigo + 0,3*novo`) e o
   contador exige 2 leituras seguidas < 85% — numa queda brusca (rajada) o
   HP real já está em ~70% quando o suavizado cruza 85%.
2. **Desvios de parede em excesso.** 6 "travadas" em 60 s (1 a cada 10 s).
   Parte pode ser falso positivo do detector de borda (mudança nas bordas
   causada pelo próprio movimento/UI, não por parede real). Cada desvio
   custa 4 s andando 90° para o lado.

## Rodada 2 — jogar 164 s (07/12 10:51:50–10:54:21, interrompida)
- 250 ataques; HP mín 96,2%; mana ~98%; 0 mortes; 0 frascos; 0 recuos;
  1 desvio; tempo/decisão média ~38,6 ms, p95 45,4 ms.
- **Interrompida aos 164 s de 600 s** (tarefa parou sem deixar "PARANDO" no
  log — parada externa, sem ERRO; resumo.json ficou com o ERRO da tentativa
  anterior às 10:50). Personagem ficou na Caravana, vivo, HP 99,7%.

### Erros registrados (rodada 2)
3. **Ataque no vazio (o maior).** 250 ataques em 164 s (~1,5/s) dentro da
   Caravana, onde NÃO há inimigos. Quase todos vieram de detecção por
   "movimento" (NPCs, aves Rhoa, ambiente) a distâncias de 130–650 px, e
   da varredura Y automática (a cada ~1 s enquanto explora, com mana > 40%).
   Causa: alcance de ataque 260 px (longe demais p/ corpo a corpo) +
   varredura incondicional + "movimento" sem confirmação por barra vermelha.
4. **Detecção por "barra" distante e duvidosa.** Barras vermelhas detectadas
   a 626–645 px (ex.: x=84, y=497/557) — longe demais para serem inimigos
   reais de combate; provavelmente UI/elemento distante. O piloto tentou
   "APROXIMAR LB salto" atrás delas, gastando salto à toa.
5. **Frasco não testado.** HP nunca caiu abaixo de 96% (cidade segura), então
   o frasco não foi exercitado nesta rodada.

## Ajustes aplicados (após rodada 2, validados offline)
1. **GPU na visão (RX 570, OpenCL).** `analisar()` agora usa UMat/OpenCL
   (cvtColor, inRange p/ orbes e barra, resize, absdiff, threshold,
   bitwise_and) com fallback automático p/ CPU se não houver OpenCL.
   - Benchmark (30 iterações, frames reais 1440x900, mesmas saídas):
     CPU 26,53 ms (p50 27,22 / p95 30,20) → GPU 12,64 ms (p50 12,90 / p95 14,16)
     = **ganho de 52,4%** na visão. Saídas idênticas (HP/mana/diálogo/pausado/
     inimigo conferidos frame a frame; 1 px de diferença no centroide de
     movimento num frame).
   - Correção feita durante a validação: divisão por `crop.size` contava os
     3 canais (erro 3x no HP/mana); corrigido p/ `shape[0]*shape[1]`.
   - Também corrigido: `gray` usado antes de ser definido (UnboundLocalError
     que matou a 1ª tentativa de jogar às 10:50) e `pausado` lido antes de ser
     calculado em `sem_controle` (KeyError latente só na tela sem controle).
   - Ressalva honesta: o laço de decisão é limitado a ~100 ms por iteração
     (sleep), então a taxa de decisões não muda; o ganho é menor latência
     por decisão (~35–39 ms → ~21 ms esperados no ao vivo) e menos carga de
     CPU, com folga p/ visão mais pesada no futuro. Medição ao vivo do
     tempo/decisão com GPU fica p/ a próxima rodada (jogo estava ocupado).
2. **Ataque só de perto: 260 px → 180 px.** Longe disso, só APROXIMA
   (anda/salta). Reduz ataque no vazio contra movimento distante.
3. **Varredura Y só com inimigo recente.** Antes varria a cada 1 s ao explorar
   (mana > 40%). Agora só varre se viu inimigo nos últimos 3 s
   (`ult_inimigo_visto`).
4. **Frasco usa HP bruto (sem suavização).** O HP suavizado continua p/
   exibição/recuo/crítico, mas o contador do frasco usa `hp_raw`, p/ o
   frasco sair aos 85% e não aos 70%.

## Travamentos (não resolvidos — bloqueiam o teste em Keth)
- **Mapa do waypoint não navega.** O mapa abre com A sobre o waypoint, mas
  qualquer analógico/D-pad/mouse o fecha; setas do teclado e clique não
  viajaram. O Darkmaister ficou andando na Caravana (mercado/waypoint) sem
  conseguir selecionar Keth. Candidatos no mapa: (530,610) e (810,700).
  Alternativa p/ a próxima rodada: sair da Caravana a pé (OSO) p/ o deserto/
  Keth e deixar a IA explorar, em vez de insistir no waypoint.
- **Feeder morria sozinho.** `MuseControlePersistente` reiniciava (~10 min) e
  `MuseFeederIA` morreu às 10:15:54 derrubando o jogo ("controle
  desconectado"). Causa: `StopOnIdleEnd=true` (padrão) nas tarefas.
  Corrigido: `StopOnIdleEnd=false` + gatilho de repetição a cada 2 min na
  `MuseFeederIA` — desde 10:21:02 está Running sem reinício.
- **Instalação do driver AMD (26.12.1) matou o jogo 1x.** O
  `AMDSoftwareInstaller` rodou ~10:22–10:26 e o processo do jogo sumiu no
  meio (log termina sem "disconnect", só a tela de loading). Não mexer no
  driver; só não testar durante instalação.
- **Foco roubado pelos próprios comandos SSH.** Cada comando SSH abre um
  powershell que rouba o foco do jogo; a IA ignora o controle sem foco.
  Contorno: scripts de tarefa com `sleep 3s` + `SetForegroundWindow` antes
  do input; e a IA já refoca a cada 10 s. O menu do jogo abriu sozinho 1x
  (travou todos os inputs até fechar com B) — origem não confirmada
  (provável relatório XInput obsoleto com Start).
- **Jogo caiu 2x por "controle desconectado"** (feeder, acima) e 1x pelo
  driver AMD. Nenhuma morte do Darkmaister em nenhuma rodada.

## Próxima rodada (quando o jogo estiver livre)
- Confirmar que nenhum piloto/feeder está plugado; plugar só a IA visual.
- Rodar jogar 600 s com o build GPU + decisões novas; medir tempo/decisão
  ao vivo e comparar com CPU (média 33–39 ms, p95 ~45 ms).
- Contar: ataques no vazio (meta: cair de ~1,5/s p/ < 0,3/s em cidade),
  frasco (tem que sair aos 85%, não 70%), desvios (meta: < 1/30 s).
- Resolver a ida p/ Keth (waypoint ou saída a pé OSO) p/ medir progresso
  na rota leste / Shrine / Kabala.
- NÃO trocar equipamento nem comprar nada; anel "Pecado Original" equipado.

## Rodada 3 — treino NPC (11:36:47–11:38:47, observar 120s, Shambrin/loja)
- 1.197 decisões, média 57,3 ms, p95 64,8 ms, 0 ataques, 0 mortes.
- Máquina NPC ABORTOU: A apertado 3x, diálogo nunca abriu — o detector
  antigo de diálogo não enxergava o layout do Shambrin (título dourado fora
  da faixa). Corrigido depois: detector NPC (painel escuro + barra clara
  inferior) validado em prints reais (11:32 aberto / 11:36 fechado).
- Menu do jogo abriu ~11:37:26 e ficou aberto o resto da rodada; IA esperou
  (guarda de leitura inválida funcionou — HP leu 1%/0% sem "morte").
- Falsos positivos: item_unico no telhado da caravana (y~359), arvore_passiva
  na vila. Corrigidos: unico só y>420 e dist<300 + 2ª confirmação; árvore só
  com tela escura + >80 nós.

## Rodada 4 — jogar 600s (11:43:56–11:47:47, interrompida por PARAR)
- Menu abriu e ficou aberto; B aos 60s (11:45:06) fechou com atraso (~11:45:12–18)
  e o menu REABRIU sozinho ~11:45:18. Padrão se repetiu o dia todo: menu fecha
  e reabre em segundos. A IA nunca aperta Start. Suspeito: outro agente ativo
  (relog/urgente/piloto-v2) ou relatório XInput obsoleto com Start.
- dialogo disparou 2x com o menu aberto (detector NPC casa com o menu) —
  corrigido: menu_aberto => dialogo=False e inimigo/item=None na visão.
- 1 ataque na vila (ruído do orbe na transição do menu criou hostilidade).

## Rodada 5 — correção do falso inimigo (11:48:06–11:56:32, jogar)
- **Reclamação do João (foto do overlay):** "Inimigo: SIM 360px LS
  (movimento)" com MENU ABERTO. Correção urgente aplicada e verificada:
  - inimigo só é quem ATACA: barra vermelha, dano CONFIRMADO no HP, ou
    aproximação agressiva. Dano leve (≥2%) e queda ≥5% só valem com 2
    leituras seguidas; queda ≥10% de uma vez com mana válida também vale;
    queda ≥20% COM mana zero = leitura inválida (transição), não dano.
  - com MENU ABERTO (ou pausado): visão zera inimigo e item; overlay mostra
    "Inimigo: não"; IA fica parada aguardando, sem atacar. B fecha o menu
    após 60s (1x por abertura).
  - varredura Y só após inimigo DE VERDADE (hostil) — nunca por movimento.
  - item_unico: campo exclui a coluna da direita (x>1100) — a lista de
    missões dourada disparava falso positivo; limites apertados
    (área 20–600, 8–120 x 2–12 px).
  - overlay/status/log mostram só o inimigo hostil; movimento ignorado
    aparece como "IGNORADO(movimento sem ataque)".
- **Verificação ao vivo (print 11:49):** menu fechado, Darkmaister no waypoint,
  overlay "Inimigo: não" + "Sabedoria: movimento sem ataque — nao e inimigo".
  **Print 11:55:** ele saiu da caravana a pé rumo OSO (deserto), HP 76,8% no
  print, overlay "Inimigo: não", atq=0. HP voltou a 97,2% sozinho (sem frasco)
  — a queda foi ruído do orbe na transição do menu e/ou dano leve com regen;
  recuo de segurança disparou corretamente ("dano sem inimigo visível").
- Números da rodada 5 (resumo): 151,9 s, 1.514 decisões, média 57,5 ms,
  p50 57,3, p95 65,4, **ataques: 0**, frascos 0, mortes 0, hp_min 76,8%.
- **Parada externa às 11:56:32:** "controle externo PARAR" — o arquivo
  ia-visual-controle.txt foi escrito com PARAR por outro agente/pai (não por
  mim; meu PARAR de 11:53 foi apagado pelo RODANDO do início da rodada).
  Não religuei para não brigar pelo controle — aguardar decisão do pai.
- Testes: 18 grupos, 44+ checks, todos passando (`/tmp/test_ia_visual.py`).

## Pendente
- Investigar quem reabre o menu do jogo sozinho (Start) — verificar se há
  outro agente (relog/urgente/piloto-v2) enviando input ou escrevendo em
  controle-estado.txt; a IA nunca aperta Start.
- Retreino NPC com o detector corrigido (Shambrin, --npc-acao loja, X abre
  a loja) quando o jogo estiver livre.
- Restaurar `MuseControlePersistente` (re-enable + start) e parar
  `MuseFeederIA` quando o trabalho da IA visual terminar.

## 07/12/2026 ~12:00 — CAUSA RAIZ das paradas: falso positivo de menu/pausa
- Sintoma: IA dizia "MENU DO JOGO aberto" por horas (11:48–11:56) com HP em
  97–99% o tempo todo, esperando 60 s, fechando com B, e detectando de novo.
  O personagem ficava parado na Caravana; o Joao via ele parado.
- Prova: com o menu DE VERDADE aberto os orbes escurecem e o HP lido vai a
  ~0 (comentario do proprio codigo). HP 97% + "menu aberto" = deteccao
  falsa. Medido nos prints: a cupula DOURADA da carrocaria entra na faixa
  do banner (y125–170, x590–860) quando o personagem esta ao sul do vagao
  (fracao dourada 0,0118 no print das 11:52, limiar era 0,02 — cruza com
  pouco movimento de camera). O mesmo vale para "pausado" (faixa 95–145).
- Correcao: `menu_aberto` e `pausado` agora exigem HP < 0.5 (orbes
  escurecidos) ALEM do dourado; limiares subidos (menu 0,02 -> 0,04;
  pausado 0,03 -> 0,05). Arquivo corrigido e sincronizado no PC.
- Outras causas de parada no mesmo periodo: rodada 1 parada externamente
  as 11:53:47 por outro agente (PARAR); rodada 2 relancada as 11:54 por
  outro agente; e outro agente mandando toques manuais no mesmo
  controle-estado.txt enquanto a IA rodava (briga pelo controle). A partir
  de 12:00 o Joao decidiu: SO este agente controla o jogo.
- Bloqueio secundario (nao corrigido ainda): "dialogo de instancia"
  disparou 5x em 7 s as 11:53:31–38 perto do vagao (caixa central escura);
  cada ciclo trava ~2 s + B. Observar na proxima rodada.

## 07/12/2026 ~12:10 — REGRA DE FUGA DE CANTO (Joao)
- Sintoma: personagem perdido num canto sozinho na Caravana, batendo no
  vagao em loop por ~7 min (12:03–12:10): andava OSO, batia na parede,
  desviava 90° por 4 s, voltava para o mesmo rumo OSO e batia de novo.
  `atq=41` no overlay (ataques no vazio na vila — o jogo responde "Nao
  quero comecar uma briga") e `desv=` crescendo sem sair do lugar.
- Causa: `desviar()` so fazia 90° e o `explorar()` voltava ao rumo base
  OSO, que aponta para dentro do vagao. O setor punido (30 s) nao
  adiantava porque o rumo base continuava apontando para a parede.
- Correcao (Movimentacao.desviar): 1a travada -> 90° por 4 s; 2a travada
  em <10 s -> volta 180° por 3 s (caminho de volta); 3a travada -> rumo
  girado 135° e usado por 20 s. Contador zera se ficar 10 s sem travar.
  `explorar()` passa a usar o rumo de fuga enquanto ativo.
- Bloqueios secundarios vistos na mesma rodada (nao corrigidos ainda):
  "dialogo de instancia" dispara varias vezes perto da porta do vagao
  (caixa central escura + dourado) e "ITEM UNICO no chao" repete na vila
  (provavel falso positivo do brilho do waypoint) — cada um trava ~2 s.

## 07/12/2026 ~12:20 — DESVIO ANTECIPADO DE PAREDE (Joao)
- Reclamacao: "voce ainda nao aprendeu a parar de esbarrar nas coisas".
  Antes a IA so percebia a parede DEPOIS de 2 s empurrando (borda_diff
  < 5,0) e so entao desviava 90°. Na Caravana ela esbarrava no vagao,
  na grade e nos objetos sem parar.
- Correcao (Visao.analisar + IAVisual.decidir):
  1. Bordas separadas por lado (topo/esquerda/direita) — o lado com mais
     mudanca e o lado aberto, e e para la que o desvio vai.
  2. Parede A FRENTE: retangulo 120x120 a ~190 px do personagem na
     direcao do movimento (analogico -> tela: sx=LX+LY, sy=LY-LX);
     escuro (media < 115) e uniforme (desvio < 14) = parede/madeira.
  3. Desvio antecipado 45° por 1,5 s para o lado mais aberto quando ha
     parede a frente OU borda_diff na faixa de aviso (5–12), com
     cooldown de 2,5 s — sem esperar travar.
  4. Confirmacao de travado encurtada de 2,0 s para 1,2 s (menos tempo
     empurrando parede quando o antecipado falhar).
- Medicao ao vivo fica para a proxima rodada (jogo estava com a IA
  parada no momento da correcao).

## 07/12/2026 ~12:27 — 4 acoes novas no overlay (Joao: "em Ação coloque mais 3 opções... e mais uma que ativa quando aparece um item único")
Foto do overlay dele: HP 100%, Mana 97,8%, Inimigo: não, Ação: EXPLORAR andar, 282 s, atq=21. Pediu mais opcoes em Ação para nao ter conflito entre explorar/atacar/desviar + uma para item unico.
1) DESVIAR ANTECIPADO — ja existia o veer de 45° (12:20); agora o rotulo no overlay e "DESVIAR ANTECIPADO" (antes "DESVIAR parede") enquanto o veer esta ativo.
2) SAIR DO CANTO — fuga de canto (volta 180° / nova direcao 135°) agora mostra "SAIR DO CANTO" no overlay em vez de "DESVIAR parede".
3) PARAR E REAVALIAR — implementado de ponta a ponta: analisar() calcula `abertura` (media+desvio das 4 diagonais NE/SE/SW/NW); decidir() dispara na 3a travada seguida OU com 4 desvios antecipados em 15 s; _iniciar_reavaliar() para 2 s (estado zero), escolhe a direcao mais livre e usa como `rumo_fuga` por 20 s; rotulo "PARAR E REAVALIAR" no overlay; log "PARAR E REAVALIAR (motivo): novo rumo ...".
4) PEGAR ITEM ÚNICO — Equipamento.passo ja detectava o nome laranja e ia ate ele; agora os rotulos do overlay sao "ITEM ÚNICO — indo até ele" e "ITEM ÚNICO — pegando" (antes "IR ATE UNICO"/"PEGAR UNICO A"), e apos 3 tentativas de A sem pegar no mesmo lugar ignora o ponto por 30 s (evita ficar apertando A num falso positivo ou item inalcançavel perto de NPCs). A acao tem prioridade sobre explorar/desviar/atacar (retorna antes), mas nao sobre inimigo com barra de vida (sobrevivencia primeiro) nem com menu/dialogo aberto.
O overlay mostra o rotulo retornado por decidir() na linha Ação — as 4 opcoes aparecem quando ativas. Sem mudança de layout (400x224, Consolas 12: os rotulos cabem).

## 07/12/2026 ~12:45 — Gerenciador de Instancia: a IA chegou na saida, mas nao entrava
O que aconteceu: a rodada das 12:20 ANDOU — o Darkmaister saiu da Caravana rumo OSO e chegou na saida para o VALE DOS TITÃS. O jogo abriu o GERENCIADOR DE INSTÂNCIA ("VOCÊ ESTÁ PRESTES A ENTRAR EM VALE DOS TITÃS — NOVA INSTÂNCIA") e pausou. A IA travou ali: o detector de dialogo nao via o dialogo real (faixa do titulo 220:260 nao pegava o titulo em y~255-280) e caia em "LEITURA invalida — aguardando" (orbes escurecidos pelo dialogo, HP lido 0%); e o ramo de dialogo fechava com B — ele ficaria preso na saida para sempre. HP real estava cheio (orbes cheios no print); o "CRITICO HP=24%" das 12:30:12 foi leitura transitoria da tela escurecendo.
Correcoes:
1) Faixa do titulo do dialogo alargada (220:300, x550:890) + novo sinal `instancia`: linha "NOVA INSTÂNCIA" (borda dourada y~365-430, x~470-970, fracao dourada > 0,01). Sem a linha e falso positivo de cenario — nunca aperta A nele.
2) Novo ramo em decidir() antes do dialogo generico: com `instancia`, espera 1 s e aperta A uma vez ("ENTRAR instancia A", cooldown 30 s) para entrar na zona nova. O overlay mostra "ENTRAR instancia A".
3) Aquecimento de 5 s: ignora RAJADA e nao dispara o recuo do CRITICO (so levanta o escudo RT) — leituras dos primeiros segundos apos reiniciar sao transitorias.
Diagnostico do A manual: 3 tentativas de A (toque.py 300/400 ms e hold de 2 s pelo arquivo) NAO entraram — o feeder (PID 9976, desde 10:21, controle Xbox 360 virtual OK) estava vivo e o jogo em primeiro plano (fg=True), mas cada comando SSH abre um powershell que rouba o foco e o jogo ignora o controle sem foco. A IA refoca o jogo a cada 10 s de dentro do proprio loop — por isso a entrada tem que ser feita pela IA, nao por comando manual.

## 07/12/2026 ~13:15 — Frasco em spam travando o movimento (Vale dos Titãs)
Na rodada das 13:11 (jogo novo + controle novo), o HP ficou parado em 83-84% e o frasco disparou 69x em 198 s (fr=69 no overlay) sem o HP subir. Cada "1" de teclado troca o modo de entrada (controle -> teclado) e o analógico para de andar — por isso o personagem mal se movia (borda_diff=0,7, "travado" toda hora) e a barra mostrava Q/W/E/R/T (teclado) em vez de LT/LB/A/X/Y/B/RB/RT. Correção: guarda de eficácia do frasco — após beber, espera 5 s; se o HP não subir >=2%, conta como sem efeito; após 3 sem efeito, suprime o frasco por 60 s (log "FRASCO sem efeito 3x"). Causa raiz do HP parado: a confirmar (frasco vazio, tecla não chegando, ou orbe lido errado na luz vermelha do cânion) — o guarda resolve o sintoma (spam) qualquer que seja a causa.
## 07/12/2026 ~13:05 — Jogo antigo travado (soft-lock) no Gerenciador de Instância
A instância antiga do jogo (PID 1660, desde 10:26) parou de aceitar TODO input no diálogo do Gerenciador: A/B/analógico do controle virtual, ENTER do teclado e clique do mouse — tudo sem efeito, com o jogo renderizando e o chat atualizando. Prova de que o controle estava bom: XInputGetState leu btn=4096 com o feeder segurando A (driver/feeder OK). Steam Input continuava desligado (UseSteamControllerConfig=0). Solução: matei o processo e relancei o jogo — o jogo novo aceitou o clique em CONECTAR e JOGAR de primeira. Detalhe: ao entrar, o Darkmaister já estava no VALE DOS TITÃS (o A anterior deve ter criado a instância no servidor, ou o jogo salvou a posição na saída) — progresso real: saiu da Caravana. Lição: se o jogo parar de responder a todos os inputs com a tela viva, reiniciar o jogo (não o feeder).
## 07/12/2026 ~13:13 — 4 ações verificadas AO VIVO no Vale dos Titãs
DESVIAR ANTECIPADO ("parede a frente — desvio antecipado 45° esquerda"), SAIR DO CANTO ("travado, volta 180° (caminho de volta)") e PARAR E REAVALIAR ("3a travada seguida no canto: novo rumo (0,-19000) (abertura=88)" + "REAVALIADO: novo rumo por 20 s") — todos no log da rodada das 13:11. PEGAR ITEM ÚNICO ainda não apareceu ao vivo (nenhum item único no chão no Vale dos Titãs até aqui); rótulos "ITEM ÚNICO — indo até ele" / "ITEM ÚNICO — pegando" no código + regra de desistir após 3 tentativas.

## 07/12/2026 ~14:10 — Destrave do loop de instância: jogo em soft-lock + 4 correções na IA
O que estava na tela (print 13:52, via MuseCapturarTela): o Gerenciador de Instância REAL estava aberto ("VOCÊ ESTÁ PRESTES A ENTRAR EM VALE DOS TITÃS", linha "NOVA INSTÂNCIA", "JOGO PAUSADO") — não era falso positivo. A IA ficou 13:40–13:53 no loop "INSTANCIA — entrar" sem apertar nada: o limite de 3 tentativas de A (13:45:36/41/46) se esgotou e o ramo virou no-op para sempre; o detector piscava e caía em "LEITURA invalida — aguardando" (HP/mana 0% com os orbes escurecidos pelo diálogo).
Causa raiz (confirmada com 6 testes): o processo do jogo (PID 8524, desde 13:32) estava em SOFT-LOCK — ignorou TUDO: A, B, analógico e D-pad do controle virtual (com foco confirmado no jogo), clique do mouse na linha (710,400), Enter e Esc do teclado — com o jogo renderizando e o chat atualizando. Não era feeder (XInputGetState v2 leu btn=4096 e LX=20000 com o feeder segurando — driver/feeder OK, e o restart do feeder às 14:00 não mudou nada), nem foco, nem Steam Input (UseSteamControllerConfig=0 mantido), nem modo de entrada (user_input_mode=gamepad). Mesmo soft-lock já tinha acontecido com o jogo anterior (PID 1660, ~13:05) e a solução foi a mesma: matar o processo e relançar. Após o relog, o A funcionou de primeira (CONECTAR → seleção do Darkmaister Nv. 27 → entrou no mundo). Respawn: A Gruta do Titã, na saída para o Vale dos Titãs, HP/mana cheios, barra em modo Controle (LT/LB/A/X/Y/B/RB/RT). Lição: se o jogo parar de responder a todos os inputs com a tela viva, reiniciar o jogo (não o feeder).
Correções aplicadas na IA (14:10, sincronizado no PC):
1) Gerenciador de Instância: A a cada 5 s SEM limite de tentativas enquanto o diálogo persistir (fecha sozinho ao entrar); trava de 3 s (latch) cobrindo piscadas do detector; aviso no log a cada 10 tentativas persistindo.
2) trazer_jogo() agora VERIFICA o foco (GetForegroundWindow) e, se o SetForegroundWindow for ignorado (processo em segundo plano), usa a tarefa interativa MuseTrazerJogo (máx. 1x/30 s).
3) Detector de "pausado": faixa corrigida do topo (y95:145, que pegava o banner dourado da zona "A GRUTA DO TITÃ") para o texto real "JOGO PAUSADO" embaixo (y750:800, x600:850).
4) Leitura do controle PARAR com utf-8-sig (o PowerShell grava com BOM e o PARAR era ignorado — foi o que aconteceu às 13:53).
Detalhe de diagnóstico: print via SSH (CopyFromScreen) sai todo preto — o SSH não enxerga o desktop; o print real é via tarefa interativa MuseCapturarTela (muse-print.jpg). E o primeiro teste XInput em PowerShell deu zeros falsos por marshaling de struct ([ref] em struct copia o valor); a versão com a lógica toda em C# mostrou o estado real (idx0 ret=0, btn=4096 com A).

## 07/12/2026 ~14:25 — SEM VARREDURA + EXPLORAR x ATACAR (Joao)
- Pedido: "só deve ATACAR quando tiver inimigo de verdade" e "no modo JOGAR, coloque mais uma opção EXPLORAR — em EXPLORAR ele só anda/explora e NÃO ataca nada".
- O que era: a varredura `EXPLORAR varredura Y` (Pancada Giratória enquanto andava, até 3 s depois de ver um inimigo, já sem ninguém na tela) era a única fonte de ataque no vazio; o combo Y→RB→X já só disparava com hostil confirmado (barra vermelha, dano no HP, aproximação agressiva).
- Mudanças em `ia-visual-poe2.py`:
  1) Varredura removida — em EXPLORAR só anda, nunca ataca.
  2) Máquina de estados EXPLORAR ↔ ATACAR: `em_explorar` (True por padrão); hostil confirmado → ATACAR; sem hostil → EXPLORAR na hora, sem carência. Bloco de combate com trava `not em_explorar` + guarda que conta `n_ataques_sem_inimigo` (tem que ficar 0).
  3) Rótulos no overlay: `ATACAR COMBO Y/RB/X`, `ATACAR APROXIMAR...`; em EXPLORAR a B1 mostra "▶ B1 Explorar/Atacar: EXPLORAR — só anda (sem ataques)". Status/resumo ganharam `estado_acao` e `ataques_sem_inimigo`.
  4) Overlay alargado 400→470 px (os textos das barras eram cortados na borda).
- Verificação ao vivo (rodada 14:31:50, Vale dos Titãs, pós-revive): log da rodada nova com 0x "varredura Y", 0x "ATAQUE BLOQUEADO", COMBOs amostrados só com fonte 'barra'; `ataques_sem_inimigo: 0`; print 14:33:29 mostra Ação "EXPLORAR andar" + B1 "EXPLORAR — só anda (sem a..." com HP 97,2% e mana 72,3%, sem inimigo por perto.
- 3 barras de Ação (14:20): B1 Explorar/Atacar, B2 Desviar/Canto/Reavaliar, B3 Item único/Frasco/Recuperar — cada uma guarda a última ação do grupo; a do grupo ativo ganha "▶". Confirmadas no print 14:22 (B1 "ATACAR COMBO X Golpe", B2 "DESVIAR ANTECIPADO", B3 "—").
- Morte no meio da validação: às 14:26:56 o Darkmaister morreu para o chefe Maraketh Renascido (rajadas -15%, -22%, -23% num tick; a IA recuou com LB+RT e bebeu frasco, mas não resistiu). Revive: o `MuseReviver` antigo FALHOU — ele pluga um SEGUNDO controle (índice 1) e o jogo só escuta o do feeder (índice 0). Novo `reviver-feeder.ps1` + tarefa `MuseReviverFeeder`: D-pad cima + A escritos em `controle-estado.txt`, aplicados pelo feeder — funcionou (vivo no Vale dos Titãs, vida/mana cheias, 14:31). Lição: revive sempre pelo feeder, nunca por segundo controle.
- Observação (não corrigido): na rodada 14:20 a mana leu 0,0% com 64-73 frascos de mana em ~240 s — a leitura do orbe de mana ou o consumo do combo precisa ser investigada; após remover a varredura a mana voltou a 90,7% no início da rodada 14:25.

## 07/12/2026 ~14:50 — MODO CHEFE (Joao: "Não é pra desviar dos chefes e sim aprimorar a batalha")
- Mortes para o Maraketh Renascido no Vale dos Titãs: 14:26 (-15%, -22%, -23%/tick), 14:39 (-18%, HP 1% → 0), 14:43 (-12%, -37%, depois -93% num tick). Causa: após a rajada a IA só reposicionava 1,5 s e voltava a atacar — direto na próxima rajada.
- Mudanças em `ia-visual-poe2.py` (sincronizado no PC 14:50:17, SHA-256 conferido):
  1) Detecção de chefe na visão: barra larga vermelha no topo (y50-115, x420-1020), latch 3 s (`chefe_ativo`).
  2) Após rajada >= 10% num tick: afastar 4 s com escudo (RT), sem atacar; só re-engaja com HP >= 70%; se HP < 70% e chefe ativo, estende +2 s (máx. 10 s).
  3) Frasco mais cedo contra chefe ou hostil perto: vida aos 90% (antes 85%); frasco urgente logo após a rajada; supressão "3x sem efeito → 60 s" ignorada com HP < 50%.
  4) Janela de ataque curta contra chefe: após 1 ciclo Y→RB→X, respirar 2 s de lado com escudo.
  5) HP crítico < 25%: não para mais a rodada (só HP < 12% por > 10 s); foge com LB + RT + frasco no mesmo estado.
  6) B2 do overlay passa a mostrar CHEFE/RAJADA/AFASTAR/RESPIRAR.
- Testes headless com visão simulada: 13/13 passando (`/tmp/test_chefe.py`).
- Rodada relight 14:50:25 (600 s): às 14:51:38 HP 97,2%, mana 74,6%, 121 ataques, 0 mortes, 311 desvios (acumulado — ver abaixo).

## 07/12/2026 ~15:10 — ATAQUE SEM PARAR: causa raiz + correção + 4ª morte (Joao: "ele ainda fica atacando sem parar")
- Prova do João (foto do overlay ~14:51): HP 97,2%, Mana 61,1%, Inimigo: NÃO, B1 EXPLORAR, Modo JOGAR 43 s, atq=69, desv=307. Ou seja: sem inimigo, em EXPLORAR, e mesmo assim 69 ataques em 43 s.
- Causa raiz (confirmada no código + log): o portão de ataque aceitava "dano confirmado" e "aproximação agressiva" como inimigo. O orbe de HP tem ruído (±2-5%) que marcava "dano" sozinho, e o próprio golpe da IA criava "movimento" no anel de visão — o combo se auto-alimentava: movimento + ruído de HP = "hostil" = mais combo = mais movimento. `ataques_sem_inimigo` ficou 0 porque o guarda nunca via o caso (todo combo já entrava com hostil=True). O `desv=307` era acumulado do JSON (todas as rodadas do dia), não da rodada — enganou a leitura.
- 4ª morte (14:53, mesma rodada 14:50): 20 s lutando com HP 13-30% no canto — o frasco curava (28% → 54%) mas o dano voltava; às 14:52:52 o PARAR E REAVALIAR parou ele 2 s parado no canto com HP 28%; rajada -12% às 14:52:58, HP 0% às 14:52:59, MORTO 14:53:00. O afastar de 4 s não salvou porque o HP já estava ~13% — faltava fugir PARA LONGE e recuperar antes de voltar.
- Correções aplicadas (sincronizado no PC 15:04, SHA-256 2dda6504... conferido; 27/27 testes em `/tmp/test_chefe.py`):
  1) Ataque SÓ com barra vermelha visível (ou, contra chefe, movimento perto com a barra do topo confirmando). Dano/aproximação agora só servem para DEFESA (recuo/frasco) — `v["ameaca"]` separado de `v["hostil"]`.
  2) Pausa de 0,8 s entre combos (reposiciona de lado); contra chefe continua o respiro de 2 s.
  3) RECUPERAR LONGE: HP < 35% corre para longe do inimigo (escudo + frasco, sem atacar) e só volta com HP >= 70% E 4 s sem dano.
  4) PARAR E REAVALIAR nunca com HP < 50% ou em luta/chefe (a pausa de 2 s parado matou); sem condição, só desvia 90°/180°.
  5) Fuga crítica: 1º tick salta LB, depois CORRE para trás com escudo (o salto sem mira caía no lugar).
  6) Desvio antecipado fixa o rumo desviado por 6 s (antes voltava ao rumo OSO e batia na mesma parede em loop) e não zera mais o contador de travado; afastamento pós-rajada estendido para máx. 20 s.
  7) Contadores do overlay (atq/desv/saltos) zerados por rodada; contadores novos `combo_barra` / `combo_movimento` no status/resumo (diagnóstico da fonte do combo).
- Revive bloqueado 14:55-15:09: o João estava no PC usando o Chrome (GitHub) e o jogo perdia o foco — o trazer focava e ele clicava de volta; o revive via feeder só funciona com o jogo focado. O revive das 15:06:32 acabou funcionando (a rodada das 15:10 nasceu com ele vivo, HP 70% → 97%).
- Relight 15:10:04 (600 s, código corrigido): às 15:10:28 HP 97,2%, mana 36,1%, atq=29, combo_barra=10, combo_movimento=0 (todos os combos com barra de verdade — correção confirmada ao vivo), desvios=0 (por rodada), 0 mortes. Print 15:10:59: vivo no Vale dos Titãs, HP 76,8%, mana 97,9%, B1 "ATACAR pausa entre combos", B2 "DESVIAR parede", cadáveres ao redor — andando e lutando. Rodada termina ~15:20:04.
- ViGEmBus confirmado Xbox 360 (Joao, 15:02): feeder usa IOCTL XUSB, PLUGIN_TARGET Type=0 Xbox360, Vendor 0x045E, Product 0x028E; no PC o dispositivo aparece como "Xbox 360 Controller for Windows — OK"; o controle físico (Wireless Controller) está com Error = desativado, como deve ser. NÃO trocar de tipo: o jogo mostra "Xbox Controller #1" e a barra LT/LB/A/X/Y/B/RB/RT.
- Pendente: empurrar as mudanças (modo chefe + ataque sem parar) para o GitHub (repo jonlives-poe2-ia) — decisão do agente principal.

## 07/12/2026 ~15:15 — Vídeo do João: frame azul de 1 s no meio da luta
- O João filmou o monitor (15 s, rodada 15:10): o Darkmaister vivo no Vale dos Titãs, andando e lutando, HP 97%, overlay saudável (atq 60 → 78, fr=2, desv=1, decisão ~65 ms). No segundo ~9 o mundo 3D ficou AZUL SÓLIDO por ~1 frame (UI intacta: overlay, orbes, missões) e voltou sozinho — falha transitória de render (device), não crash: o jogo não fechou, a IA não parou, o HP ficou 97%.
- Achado no frame azul: o overlay mostrava "Inimigo: SIM 125px (barra)" numa tela sem inimigo nenhum — falso positivo da barra vermelha num frame sem mundo (fragmento vermelho da UI). A ação naquele instante era "DESVIAR parede" (não atacou), então não houve dano — mas é um furo no "só atacar com barra".
- Correção (sincronizado no PC 15:15, SHA-256 2579cba7... conferido; vale na PRÓXIMA rodada — a atual segue com o módulo já carregado): guarda de frame anômalo em `Visao.analisar` — se > 50% do campo central for azul-dominante (B>120, B>R+40, B>G+40), marca `frame_anomalo` e zera inimigo/chefe/item único nesse tick (os orbes continuam válidos); log 1x por episódio ("FRAME ANOMALO: mundo azul/uniforme").
- Testes: 31/31 passando (`/tmp/test_chefe.py` — 13 modo chefe + 14 ataque sem parar + 4 frame azul: azul = anômalo/sem inimigo/sem chefe; frame com barra vermelha = não-anômalo).
- Estado ao vivo na hora do print (15:14, 270 s de rodada): HP 76,8% após "RAJADA CHEFE recuar" (o afastamento pós-rajada funcionando ao vivo), mana 97,9%, atq=328, combo_barra=117, combo_movimento=0, 0 mortes. Rodada 15:10 termina ~15:20:04 — religar depois pega o código novo.

## 07/12/2026 ~15:30 — 4 barras de Ação: B1 só EXPLORAR, B4 ATACAR (João: "o B1 está sendo ativo toda hora")
- Observação do João: a B1 ficava com "▶" o tempo todo. Causa: a B1 juntava EXPLORAR + ATACAR — as duas atividades mais frequentes — então o marcador quase nunca saía dela. Não era bug de marcação presa: o "▶" sempre ia para o grupo da ação atual; o problema era o agrupamento.
- Mudança em `ia-visual-poe2.py` (Overlay): 4 barras — B1 Explorar, B2 Desviar/Canto/Reavaliar, B3 Item único/Frasco/Recuperar, B4 Atacar. Cada barra guarda a última ação do seu grupo; "▶" só no grupo da ação atual. Classificação: B1 = EXPLORAR/ANDAR; B4 = APROXIMAR/ATACAR/COMBO/PERSEGUIR/IR ATE; B2 e B3 sem mudança. Ramo EXPLORAR (early return) atualizado para as 4 barras. Janela do overlay 470x290 → 470x312.
- Testes: 16/16 casos de classificação passando (EXPLORAR→B1, ATACAR COMBO→B4, DESVIAR→B2, FRASCO→B3, ITEM ÚNICO→B3).
- Sincronizado no PC (SHA-256 73d450fa... conferido); vale na próxima rodada.
- Verificação ao vivo (rodada 15:29, antes da mudança): aos 142 s HP 99,9%, mana 48,6%, atq=187, combo_barra=68, combo_movimento=0, ataques_sem_inimigo=0, pontos 197, 0 mortes — a correção do ataque sem parar continua valendo (todos os combos com barra de verdade; o rótulo "ATACAR COMBO" com "Inimigo: não" no print é o ciclo do combo em andamento depois que o inimigo morreu no meio dele).
- 5ª morte: a rodada das 15:10 terminou com o Darkmaister morto ("VOCÊ MORREU", print 15:27). Revive via MuseReviverFeeder funcionou de primeira; nova rodada 15:29 com HP/mana cheios.

## 07/12/2026 ~16:10 — Volta após queda de energia: acesso restaurado, jogo relançado, 4 barras confirmadas ao vivo
- Queda de energia desligou o PC; SSH/Tailscale fora desde ~15:39. João ligou o PC e avisou ~16:02.
- Acesso SSH confirmado 16:03 (TESTE-OK). Jogo FECHADO (sem processo PathOfExileSteam; Steam rodando); IA parada; feeder parado.
- Relançado via MuseRelancarPoE2 (PID 3892, 16:03:42). Primeiro A não conectou (jogo sem foco) — trazer com MuseTrazerJogo + A 600 ms funcionou: tela de seleção Darkmaister Guerreiro Nv. 27, Ato 2: Vale dos Titãs; A de novo entrou no jogo vivo (orbes cheios, "JOGO PAUSADO").
- Feeder MuseFeederIA reiniciado (controle Xbox 360 Controller for Windows — OK). Código no PC conferido: SHA-256 73d450fa... = local (4 barras).
- Nova rodada JOGAR 600 s iniciada 16:08:29 (pythonw PID 10388, rumo OSO), termina ~16:18:29.
- Print 85 s confirma as 4 barras ao vivo: B1 Explorar ("EXPLORAR — só anda"), B2 Desviar/Canto/Reavaliar ("DESVIAR ANTECIPADO"), B3 Item único/Frasco/Recuperar ("FRASCO mana"), ▶ B4 Atacar ("ATACAR COMBO X Golpe"). Print salvo em `~/workspace/your_files/print-ia-4barras.jpg`.
- Status aos 102,9 s: HP 97,2%, mana 81,4%, atq=150, combo_barra=50, combo_movimento=0, ataques_sem_inimigo=0, pontos 160, frascos 2, desvios 1, 0 mortes, hp_min 84,9%. Item único detectado no chão (682,520) e tentativa de pegar com A registrada no log.
- Não foi preciso reviver: o personagem não morreu — o jogo só estava fechado pela queda de energia.

## 07/12/2026 ~16:22 — Sensor de inimigos ESTAVEL (flicker SIM/NAO) + sobrevivencia: 6a morte investigada
- Joao: "o sensor de inimigos fica SIM e NAO toda hora" e "voce ta fazendo o personagem morrer toda hora".
- FLICKER — causa: a barra vermelha some/aparece entre frames (inimigo se move/ataca, some atras de efeito, sai do tamanho 8-90 x 2-9 px) e o codigo ligava/desligava hostil/EXPLORAR no mesmo tick (~65 ms), sem trava; o combo zerava a cada piscada. Correcao (histerese/debounce, em `decidir`): SIM so com 2 leituras seguidas confirmadas; desliga so apos 2,5 s sem confirmacao; overlay mostra a ultima posicao confirmada no gap. Regra final do SIM (Joao 16:18): (barra vermelha PERTO, <= 250 px) OU (dano confirmado: 2 quedas seguidas >= 5% no HP). Barra longe e ignorada. Dano sem posicao liga o sensor (fonte "dano") mas NAO ataca no vazio — o combate cai para o explorar.
- Testes locais: 19/19 + 8 novos casos passando (barra longe nao liga, barra perto 2x liga, gap segura SIM, dano 2x liga sem atacar, frasco de mana suprimido, chefe + HP 50% foge). `py_compile` OK.
- 6a MORTE (16:15:23, rodada 16:08, boss Maraketh Renascido): HP 97% as 16:15:02 -> 6% as 16:15:11 (rajadas fora da tela), RECUPERAR LONGE as 16:15:15 (HP 32%), frascos 16:15:16-21 (HP 30% -> 45%), rajada -48% as 16:15:21 -> HP 2% -> 0%. Regras ensinadas ESTAVAM ativas (frasco 90% vs chefe, recuo 4 s pos-rajada, critico LB+RT+frasco, recuperar longe, modo chefe) — mas FALHARAM 3 pontos: (1) mana travada em 0% por ~2 min com frasco de mana bebido a cada 2,5 s sem efeito (frasco vazio; a guarda "3x sem efeito -> suprime 60 s" so existia para vida, NAO para mana) — sem mana o Salto LB de fuga nao funciona; (2) RECUPERAR LONGE so disparava com HP < 35%, mas rajada de chefe tira -48% — a 45% ele ja estava morto antes de fugir; (3) o flicker deixava a posicao do inimigo instavel (estado "IGNORADO(movimento sem ataque)") e a fuga ia para direcao incerta. Correcoes aplicadas (so regras ja ensinadas): guarda de eficacia no frasco de MANA (3x sem efeito -> suprime 60 s); RECUPERAR LONGE contra chefe ja com HP < 60%; portao de re-engaje no chefe: sem HP >= 70% ou mana >= 30% nao volta a atacar o chefe ("nunca entrar no chefe com frascos pela metade").
- Sincronizado no PC (SHA-256 3ef92ca2cf847c569bd01eb18e60a0ba46481edf3441b10aaa0358b40da305e2 conferido). Revive via MuseReviverFeeder funcionou (print: vivo, orbes cheios, Vale dos Titas).
- Nova rodada JOGAR 600 s iniciada 16:22:01 (termina ~16:32:01 — religar depois). Verificacao ao vivo aos 85 s: HP 97,6%, mana 87,1% (frasco de mana voltou a funcionar: 47% -> 98%), atq=126, combo_barra=42, combo_movimento=0, ataques_sem_inimigo=0, **trocas_inimigo=3 em 85 s** (antes piscava a cada tick), 0 mortes, hp_min 97,2%. Log: "INIMIGO CONFIRMADO (2 leituras seguidas) — sensor travado em SIM (barra)" e "sem confirmacao ha 2,5 s — sensor volta para NAO". Print: `~/workspace/your_files/print-ia-sensor-estavel.jpg` (HP 98,6%, Inimigo: nao, B4 ATACAR APROXIMAR — rotulo do ciclo em andamento, sensor estavel).
- Mortes hoje: 6 (14:26, 14:39, 14:53, ~15:2x, 16:15 e a 5a da rodada 15:10) — todas para o Maraketh Renascido por rajadas (-15% a -93% por tick). Nivel continua 27, sem level-up observado.

## 07/12/2026 ~16:28 — Barra de inimigo DESATIVADA do overlay (Joao) + problema restante investigado
- Joao: "Ainda está com problema" e depois "desativa a barra inimigo".
- Investigacao ao vivo na rodada 16:22 (print 16:26:42, `~/workspace/your_files/print-problema.jpg`): overlay dizia "Inimigo: SIM 106px S (barra)" mas NENHUM inimigo visivel na tela — so pedra vermelha. Provavel falso positivo: o terreno vermelho do Vale dos Titas confunde o detector de barra vermelha. HP nesse print 76,8% (rajadas de chefe -15% as 16:24:49 e -13% as 16:25:57, fora da tela). Rodada 16:22 terminou com 0 mortes, hp_min 76,8%, mas **10 travadas** (desvio 90° repetido as 16:24:29, 16:25:15, 16:25:32, 16:25:44, 16:25:55) — ele fica batendo em parede/canto no mesmo setor (travadas_setor [1,0,1,0,0,1,0,0]) e o ITEM UNICO tentado 4x ("tentativa 1/3" as 16:22:56, 16:24:28, 16:24:46, 16:25:30) sem nunca concluir — no print seguinte o item no chao era "GEMA DE HABILIDADE BRUTA (NIVEL 7)".
- O que foi desativado (Joao, 16:26): APENAS a linha "Inimigo: SIM/NAO" do overlay (removida das linhas + do `atualizar()`; janela 470x312 -> 470x292). A deteccao INTERNA de inimigo continua ativa e inalterada: so ataca com inimigo confirmado (barra perto <=250px ou dano confirmado), com trava de 2 leituras + 2,5 s. Se o Joao quiser desativar o SENSOR inteiro (e nao so a exibicao), e decisao dele — avisar que ai o B4 so atacaria por dano.
- Sincronizado no PC (SHA-256 ad7b1c4c89ea5a5f4eeaba0f8e7f50392e0b5d4903fa4f0e09e5b91b34ef6b9b conferido). Rodada 16:22 parada via PARAR (0 mortes) e nova rodada JOGAR 600 s iniciada 16:28:03 (termina ~16:38:03 — religar depois). Verificacao ao vivo aos 51 s (print `~/workspace/your_files/print-sem-barra-inimigo.jpg`): overlay SEM a linha Inimigo (HP, Mana, Acao, B1-B4, Sabedoria, Decisao, Modo), HP 97,2%, mana 61,3%, atq=95, fr=1, rec=0, desv=0, 0 mortes, trocas_inimigo=1 em 44 s.

## 07/12/2026 16:28–17:29 — Falso positivo da pedra + travadas; REVIDAR; foco no combo; equipar; auditoria "tudo que aprendeu"; sem novas barras; precisão; plugin OpenCL; config editável; sensores; mapas; mouse virtual; monitor virtual; latência do ataque; multi-inimigo
- **Falso positivo (pedra vermelha):** medido em ~300 prints — pedra w 8-14, h 7-9, aspecto ~1,0-1,4, fill 0,26-0,48; barra de verdade w 23-27, h 2-5, aspecto 4,8-13,5, fill 0,59-0,98. Correção: `validar_barra_inimigo` (w 16-90, h 2-6, área 20-600, fill ≥ 0,55, aspecto ≥ 4,0) + estabilidade de posição (barra só conta a ≤ 80 px da última vista). Teste: pedra sozinha não liga o sensor.
- **Travadas (10 na rodada 16:22):** causas — contador de travadas consecutivas zerava após 10 s (travadas vinham a cada 11-46 s, sempre caía no 1º desvio de 90°) e o desvio não fixava o rumo. Correção: janela 60 s; cada desvio fixa `rumo_fuga` (1º 90°/12 s, 2º 180°/10 s + salto LB, 3º 135°/60 s + salto LB); punição de setor 60 s × nº de punições (máx. 300 s), persistente entre rodadas em `ia-visual-movimento.json`; explorar usa o rumo da maior abertura quando todos os rumos caem em setores punidos. Ao vivo (rodada 17:26): 2 travadas, 2ª com volta 180° + salto LB ("SAIR DO CANTO: salto LB na fuga").
- **REVIDAR / ATACAR SOB ATAQUE:** dano confirmado (2 quedas ≥ 5% ou ≥ 10% num tick) + hostil + HP ≥ 50% + mana ≥ 15% → combo Y→RB→X imediato, sem esperar a pausa. Verificado ao vivo 17:29:19 ("REVIDAR sob ataque (HP=91% mana=99%) — combo imediato"; B4 "REVIDAR COMBO X Golpe" no print).
- **Foco no combo:** durante Y→RB→X não interrompe para explorar/desviar/trocar de alvo (`_combo_lock`); rajada, HP crítico, RECUPERAR LONGE e afastar de chefe quebram o foco.
- **Equipar melhor:** máquina de estados abrir → confirmar → navegar → verificar → equipar → fechar; compara por tier + tamanho na grade + requisito vermelho; NUNCA 1x1 (pode ser anel — Pecado Original), nunca 2H, 1 tentativa/rodada (config), só sem inimigo, HP ≥ 70%, sem chefe. Print prova (16:42): View abre o MAPA ("JOGO PAUSADO"), não o inventário — correção: detector `tela_pausa`, fallback tecla I (`open_inventory_panel=73`) + mouse virtual (botão direito) no estado `abrir_teclado`; `verificar` não aperta A em modo mouse (espera) e `equipar` tem fallback `mouse_falhou` → A. Pickup só confirmado quando o item some da visão por 2 s após o A (célula 120 px); diálogo/instância no meio aborta. Ao vivo: pickup confirmado 3x na rodada 17:12 ("sumiu após o A — pickup confirmado"); equipar abortado 2x por diálogo/requisito vermelho — nada equipado (correto: item com requisito vermelho não cumpre).
- **Auditoria "com tudo que aprendeu":** grep confirmou cada lição no código (barra, estabilidade, REVIDAR, foco, equipar, Pecado Original, frame anômalo, pontos, término, RECUPERAR LONGE, afastar, frasco suprimido, rumo_fuga, setor punido, PARAR/REAVALIAR, DESVIAR ANTECIPADO, SAIR DO CANTO, instância, utf-8-sig, DPAD_CIMA, Goldrim).
- **Precisão:** frasco vida 1,0 s → 3,0 s, mana 2,5 s → 5,0 s (não crítico; crítico mantém 1,0/2,5 s); parede exige 2 frames seguidos (`cont_parede`). Ao vivo: frascos a cada 3-4 s (antes 1-2 s).
- **Plugin:** OpenCL já implementado e ativo (cv2 5.1.0, OpenCL True; visão 26,53 ms → 12,64 ms, 52,4% mais rápido). Nenhum outro plugin seguro (torch CPU-only, AMF só encoder). `gpu_opencl: true` no status.json.
- **Config editável:** `C:\Users\joaoluiz\Muse\ia-visual-poe2\ia-config.json` (lido a cada rodada; mescla com padrão, ajusta fora do limite, ignora chaves desconhecidas, volta ao padrão se inválido). Seções: geral, sensor, frascos, sobrevivência, combo, movimento, equipar, mouse.
- **Sensores:** linha "Sensores" no overlay + log 15 s + status.json (`INI | RAJ | PAR | ITM | HP | MN | CHF`, + `MUL n` quando grupo). Janela 470x310 → 600x310 (a linha era cortada na borda com 470 px — visto nos prints da rodada 17:12; confirmado inteira no print 17:29:20).
- **Mapas:** notas de Vale dos Titãs + Keth em `sabedoria-poe2.json` (seção `mapas`: terreno, marcos, rota, perigos) + memória persistente de setores (acima).
- **Mouse virtual:** classe `MouseVirtual` (pynput, curva com easing, 60 Hz; comandos editáveis em `mouse.comandos`: mover/clicar/duplo/botão direito/rolar) + `mouse_virtual: true` no status; usado no equipar via tecla I.
- **Monitor virtual:** avaliado, NÃO instalado (não instalar driver sem o João pedir). Veredicto: não resolve o problema real (foco — o jogo pausa e ignora o controle sem foco); exigiria recaptura para o display virtual + confiança em certificado raiz de terceiro. Arquivo `~/workspace/poe2/monitor-virtual-avaliacao.md`.
- **7ª morte (16:51:04, rodada 16:42):** rajadas -22/-13/-25/-20/-28/-30% do Maraketh; frascos curaram 11% → 40% mas as rajadas venceram. **8ª morte (17:13:37, rodada 17:12, 87 s):** rajadas -13/-10/-15/-17/-14/-16% e -44% final; 0 ataques. **9ª morte (17:20:56, rodada 17:19, 81 s):** rajadas -13/-25/-43/-20%; 0 ataques. Padrão: 0 ataques nas 2 rodadas — investigado abaixo (latência).
- **Reviver:** `MuseReviverFeeder` (D-pad + A) falhou 3x após a 8ª morte e A sozinho 2x; Y funcionava (alternar tela da morte) — o input chegava, o foco do controle não estava no botão REVIVER. Correção: **D-pad BAIXO + A** (reviveu na 1ª tentativa às 17:19 e 17:26). Script `reviver-feeder.ps1` atualizado e sincronizado.
- **LATÊNCIA DO ATAQUE (João 17:21 — "por que demora para atacar?"):** MEDIDO — a trava de 2 leituras é rápida: 2 ticks × ~70 ms/tick (ms_media 69-80 ao vivo) = **~140 ms** (barra) / 3 ticks ~210 ms (dano). NÃO era a trava. A causa real: o afastar de chefe (4 s) renovado a cada rajada (rajadas a cada 1-2 s) + RAJADA retornando antes do combate = **0 ataques em 168 s de luta**. Correções: (1) **janela de ataque dentro do afastar** — HP ≥ 70%, mana ≥ 30%, hostil perto, ≥ 1,5 s desde a rajada (`sobrevivencia.janela_ataque_s`, config), ≥ 2 s desde o último ciclo → 1 ciclo Y→RB→X e volta a respirar 2 s; sem HP/mana segue afastado; (2) **detector de chefe corrigido** — o vermelho vivo (r>170) NUNCA disparava (barra do chefe é vermelho escuro, frac=0,0000 no print da morte; modo chefe nunca ligava, CHF nao nas 2 rodadas). Novo detector: maior corrida horizontal de vermelho no topo (208 px com chefe vs 78/54/4 px sem chefe, medido em 4 prints; limiar 150 px, `max_corrida_horizontal`).
- **MULTI-INIMIGO (João 17:21 — "tem vários inimigos"):** visão conta barras válidas perto (`n_barras`) + centro do grupo (`grupo_xy`); com ≥ 2 confirmados mira no CENTRO do grupo (Y/RB em área pegam vários), primeiro Y até 250 px (sozinho: 180 px), pausa entre combos 0,3 s (`combo.pausa_multi_s`, config) em vez de 0,8 s. Sensores mostram `MUL n`; status.json tem `multi`/`ciclos_multi`.
- **Testes:** `test_novo.py` recriado (o /tmp foi limpo) — **88/88 passando local e no PC** (barra/pedra, estabilidade, fuga, REVIDAR, foco, equipar incl. View→mapa→tecla I→mouse, pickup, config, frascos, parede 2 frames, sensores, mouse, mapa, hp_min, latência em ticks, janela de chefe, detector de chefe, multi-inimigo). `test_chefe.py` (cv2 real) segue pendente de rodar no PC.
- **Verificação ao vivo (rodada 17:26, código novo, SHA-256 75b76fe2... conferido):** aos 130 s HP 97,2%, mana 97,9%, **atq=51** (era 0), 17 ciclos de combo, **CHF SIM** (chefe "Espreitador das Dunas" no print), "CHEFE: ciclo de combo completo — respirar 2 s" repetido no log (janela funcionando), REVIDAR ao vivo às 17:29:19, **0 mortes**, frascos 0, travadas 2 (2ª com 180° + LB), desvios 12, trocas_inimigo 5, ataques_sem_inimigo 0, ms_media 79,6/p95 85,6. Print 17:29:20: overlay 600 px com sensores inteiros, B4 "REVIDAR COMBO X Golpe". hp_min 5,6% no status — leitura transitória no início (nenhuma linha de estado da rodada mostra HP abaixo de 91%). Multi-inimigo testado, ainda sem verificação ao vivo (nenhum grupo com ≥ 2 barras apareceu até 150 s).
- Sincronizado no PC (SHA-256 75b76fe2ddeff9aa04cc48d90f0380a6b69f8508e5b6936d7aeb1fa9c0e3a33c conferido) e testes no PC passando. Rodada 17:26 segue rodando (600 s, termina ~17:36:50) — NÃO parar para verificar.

## 07/12/2026 17:32–17:43 — B5 Rolar e Atacar + B4 Inimigo Muito Próximo

- **B5 ROLAR E ATACAR (João, 17:32):** com 3+ inimigos confirmados, o ciclo é
  rolar (reposicionar de lado, 200 ms) → Y Pancada Giratória (área) → RB
  Esmaga-Ossos (área) → rolar de novo. Não usa o combo_passo (não desalinha
  o combo normal); usa a mesma trava de foco do combo. Só começa sem combo
  em andamento; no meio do ciclo continua mesmo sob dano (o Y/RB do B5 já é
  a resposta). Limiar editável: `combo.b5_min_inimigos` (padrão 3, 2–5).
  Overlay ganhou a linha B5 (janela 600x328) e `status.json` o campo
  `ciclos_b5`. Classificador da B5 é checado antes da B4 ("B5 ATACAR Y"
  contém "ATACAR").
- **B4 ATACAR INIMIGO MUITO PRÓXIMO (João, 17:36):** com o inimigo colado
  (dist ≤ `combo.dist_muito_proximo_px` = 150 px, editável 80–250), o B4
  ataca na hora pulando a pausa entre combos e o rótulo aparece explícito
  no overlay: "ATACAR INIMIGO MUITO PRÓXIMO Y/RB/X". A 160 px continua o
  combo normal com a pausa de 0,8 s.
- **Testes:** 105/105 passam local e no PC (antes 88; +11 B5, +6 B4 muito
  próximo). Correções no caminho: o teste do PC quebrava com o caractere
  "▶" no console cp1252 (trocado por texto ASCII); o INI de teste estava a
  100 px e virou "muito próximo" — movido para 170 px.
- **Rodada 17:26 (código anterior):** 152 ataques, 0 mortes, HP final 98%,
  REVIDAR 1x — a janela de ataque do chefe segurou. Travadas 10 na rodada
  (o desvio funciona — 25 desvios, 6 saltos — mas o terreno rochoso
  continua prendendo; punição de setor escalando).
- **10ª morte do dia (17:39:32):** o Darkmaister morreu parado entre as
  rodadas (17:36:50–17:39:29 sem piloto): estava com HP 70% quando a nova
  rodada começou e zerou em 2 s. Regra reforçada: nunca deixar parado sem
  piloto no Vale dos Titãs. Reviver (D-pad BAIXO + A) precisou de 2
  tentativas desta vez (a 1ª não pegou; a 2ª reviveu no checkpoint).
- **Ao vivo, rodada 17:41 (PID 3248, código B5 + muito próximo):** aos 44 s
  o status já mostrava `acao = "ATACAR INIMIGO MUITO PRÓXIMO X Golpe"`
  (inimigo a 141 px, chefe "Gigante Ambulante" — CHF SIM), HP 98,7%,
  9 ataques, 0 mortes; print 17:42:21 mostra no overlay
  "B4 Atacar: ATACAR INIMIGO MUITO PRÓXIMO X Golpe" e a linha
  "B5 Rolar e Atacar: —". B5 ainda sem grupo de 3+ até 60 s (ciclos_b5 0,
  multi 0) — dispara sozinho quando 3+ barras confirmarem.
- SHA-256 `ia-visual-poe2.py`: `922b847bb319cf411793a013db34ac6b0c34826b6aca9c15fd7f949306487b83`
  (local = PC, verificado).
