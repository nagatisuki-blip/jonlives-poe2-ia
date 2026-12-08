# Processo de desenvolvimento — IA visual PoE 2
Fonte: Reel Gabriel Ventura @gabrielventurads (02/12/2026) — Ponytail, gstack, Claude Code Setup.
Aplicado a partir de 08/12/2026, por decisão do João ("ok pode começar").
Não usamos Claude Code aqui: nada disso é plugin instalado — é processo manual.

## 1. Ponytail — a regra de código (já em uso)
Reutilizar o que existe → stdlib → mínimo que funciona.
- Nunca adicionar dependência para poucas linhas.
- Nunca cortar validação em fronteira de confiança, tratamento de erro que evita perda de dados, segurança ou acessibilidade.
- Ao fim de cada mudança, dizer o que foi pulado/não conferido e o risco.

## 2. gstack — o loop de cada mudança
Think → Plan → Build → Review → Test → Ship → Reflect
- **Think:** qual é o problema medido (print/log/número), não achismo.
- **Plan:** o que muda, em que arquivo, qual o teste que prova.
- **Build:** a menor mudança que resolve.
- **Review:** reler a mudança com olhos frescos (papel de revisor).
- **Test:** rodar `test_novo.py` local; só sincronizar ao PC se passar.
- **Ship:** sincronizar ao PC, conferir SHA local = PC, verificar ao vivo com print.
- **Reflect:** registrar no `ia-visual-evolucao.md` o que funcionou e o que ficou pendente.

Papéis (checklist mental, sem instalar nada):
- CEO: o escopo é a história do Darkmaister, não farmar no mesmo lugar.
- Eng Manager: arquitetura, fluxo de dados, casos de borda.
- Reviewer: bug de produção, cobertura de teste.
- QA: teste ao vivo, print, número.
- CSO (segurança): nunca expor chave/senha/token; nunca mexer por dentro do jogo; nunca comprar com dinheiro real; nunca tocar no Pecado Original sem o João pedir.

## 3. Claude Code Setup — auditoria read-only (antes de cada sync)
Skill `claude-automation-recommender`, só leitura: analisa e recomenda, não muda nada sem permissão.
Checklist desta auditoria, aplicada ao projeto:
- [ ] Hooks: teste roda antes de sincronizar ao PC? (sim — `test_novo.py` antes do sync)
- [ ] Skills: o que já existe e pode ser reutilizado? (sabedoria, guia, evolução)
- [ ] Subagentes: revisor paralelo conferiu a mudança?
- [ ] Sensíveis: nenhum arquivo com chave SSH, senha, token, Pix ou Steam ID entra no GitHub ou no sync? (conferir `git status` + grep)
- [ ] Slash commands: qual sequência repetida merece virar comando? (ex.: sync + SHA + print)

## Histórico de auditorias
- 08/12/2026: primeira auditoria manual (ver `auditoria-2026-12-08.md` / relatório do agente). Ponytail já em uso; gstack e Claude Code Setup aplicados como processo, sem instalação.

- 08/12/2026 (aplicação): processo criado; auditoria read-only rodada: `py_compile` OK em ia-visual-poe2.py, test_novo.py e analisador; testes locais **461 PASS, FALHAS: nenhuma**; grep de segredos: só falso positivo em `ssh_pc.py` (usa `p.password` de variável, sem valor) e em `pylibs` (lexer); chave SSH `muse_pc_key` com permissão 600 e fora do repo GitHub (grep por `muse_pc_key` e Steam ID no repo: nada); `git status` mostra mudanças locais não enviadas ao GitHub (guia, evolução, IA, sabedoria + arquivos novos) — push pendente, fora desta tarefa.
