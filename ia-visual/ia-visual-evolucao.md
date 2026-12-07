# IA Visual PoE 2 — Registro de evolução (aprendizado por rodada)

Fonte: `~/workspace/pc-access/ia-visual-poe2.py` (cópia no PC:
`C:\Users\SEU_USUARIO\Muse\ia-visual-poe2\ia_visual.py`).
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
