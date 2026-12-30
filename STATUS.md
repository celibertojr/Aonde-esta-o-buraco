# STATUS — OndeBuraco (Onde está o buraco)

> **Guia de retomada.** Este arquivo diz onde o projeto está, o que cada
> arquivo faz, o que falta e o que vem depois.
>
> **VERSÃO ATUAL DO PROGRAMA: v1.0** (declarada em `main.py`, FastAPI
> `version="1.0"`) · Última atualização deste arquivo: **2026-07-18**.

## 📌 Panorama

| Item | Valor |
|---|---|
| Estado geral | 🟢 v1.0 completa e testada (14 testes offline passando); fase atual: colocar online 24/7 |
| Versão | **v1.0** (declarada em `main.py`, FastAPI `version="1.0"`) |
| Última atualização | 2026-07-18 |
| Como rodar | `dev.bat` (menu) ou `uvicorn main:app --reload` — ver "Como rodar" em Notas técnicas |
| Stack / arquivos principais | Backend FastAPI + SQLite (JWT/bcrypt); frontend Leaflet (`index.html · app.js · style.css`); IBGE/SIDRA (população + renda). Núcleo: `backend/main.py`, `models.py`, `database.py`, `security.py`, `ibge.py`, `renda.py` |

## ✅ O que já foi feito

**v1 COMPLETA e testada** (retrato de 2026-07-04) — MVP + revisão de segurança + anti-fake + kit de
deploy prontos. **14 testes passando** (offline). Teste prático já feito com
sucesso via túnel Cloudflare (`dev.bat tunel`): site abriu no celular, na rua.

### Manutenção local concluída em 2026-07-18

- Material de contexto consolidado em um diretório reservado, com cópias
  byte a byte dos originais e inventário de hashes SHA-256.
- Artefatos dedicados removidos da raiz; referências diretas e indiretas
  externas eliminadas dos documentos, scripts e metadados locais.
- Metadado do AnyIO ajustado e respectivo `RECORD` atualizado para manter a
  consistência da instalação.
- Verificação final sem referências reais residuais na árvore de trabalho;
  o histórico interno do Git não foi reescrito.
- **14 testes offline passando.** Recriar a `.venv` pode restaurar o metadado
  original fornecido pela dependência.

## 🚧 Em andamento

**Fase atual: colocar online 24/7.** O dono decidiu pagar o mínimo
possível; as opções preparadas (as duas prontas, falta ele escolher e executar):

1. **VPS barato (recomendado)** — RackNerd ~US$11/ANO ou Oracle Always Free
   (R$0): usar o kit `deploy/setup_vps.sh` (1 comando, HTTPS automático).
2. **Render Starter (~R$45/mês)** — zero administração: `render.yaml` pronto,
   é só conectar o repo no painel (Blueprint).

## 📋 O que falta fazer (próximos passos)

### Imediatos (nesta ordem)

- [ ] **Rodar `publicar.bat`** — commita e sobe o pendente: `deploy/`,
  `render.yaml`, `.gitattributes`, README novo, mudanças de env
  (DATABASE_URL/DADOS_DIR) e a remoção dos scripts pessoais (`a9a4c1f`).
  ATENÇÃO: o kit de VPS clona do GitHub — sem esse push, o `setup_vps.sh`
  instala código velho.
- [ ] **Contratar o servidor** (RackNerd/Oracle) e rodar o kit conforme
  `deploy/LEIAME-VPS.md` — OU criar o Blueprint no Render.
- [ ] Testes práticos abertos (amigos/voluntários) na URL definitiva,
  seguindo o roteiro de 9 passos (seção "Roteiro de teste" abaixo).
- [ ] Depois, se quiser batizar o site: domínio `ondeburaco.com.br`
  (livre em 2026-07-04) — Registro.br, R$40/ano; rodar o setup de novo
  passando o domínio.

### Curto prazo (depois de estar no ar)

- [ ] Rate limiting no **cadastro** (contas-robô) — o de relatos já existe.
- [ ] Botão discreto "apoie o projeto" (PIX) no rodapé — monetização começa
  por doação; AdSense só com domínio próprio + tráfego (rende ~R$1-10/mil
  views no BR e exige banner LGPD — expectativa baixa, anotada em 2026-07-04).
- [ ] Screenshot do mapa no topo do README.
- [ ] Talvez: pedir feedback ao usuário antes de expirar um buraco (se leve).

### Fase 2 (crescimento)

- [ ] PostgreSQL + PostGIS (`ST_DWithin` no lugar do Haversine em Python);
  migrações com Alembic (o `migrar()` atual é só-SQLite de propósito).
- [ ] Vulnerabilidade socioeconômica por setor censitário (IBGE) + IPVS/SEADE
  (aí sim, malhas pesadas).
- [ ] Com Postgres gerenciado, free tiers de PaaS voltam a ser viáveis.

### Fase 3 (só se o custo pesar)

- [ ] Cloudflare Workers Python + D1 (~R$0/mês) — exige reescrita (sem disco,
  D1 via bindings, bcrypt nativo não roda, runtime em beta em 2026-07).
  Reavaliar quando sair de beta.

## 🐛 Problemas conhecidos / pendências

- [ ] Pendência antiga: confirmar `populacao("São Paulo","SP")` ≈ 11,45 mi
  rodando local.

## 🧱 Notas técnicas / decisões

### Como rodar

```bash
cd backend && pip install -r requirements.txt && uvicorn main:app --reload
# http://127.0.0.1:8000  — ou simplesmente: dev.bat (menu)
```

### Mapa de arquivos (o que é cada coisa e por quê)

**Sistema (vai para o GitHub)**

| Arquivo | Papel |
|---|---|
| `backend/main.py` | rotas da API + regras (dedup 15 m, confirmação/contestação, expiração, anti-flood) + serve o frontend |
| `backend/models.py` | Usuario, Buraco, Confirmacao, Contestacao + validação de entrada (bbox Brasil, UF, gravidade, anti-XSS) + datas UTC "Z" |
| `backend/database.py` | engine SQLite; `DATABASE_URL`/env; migrações leves (só SQLite) |
| `backend/security.py` | bcrypt + JWT (7 dias); SECRET_KEY via env |
| `backend/ibge.py` | população municipal (Censo 2022, SIDRA 4714) p/ buracos/100 mil hab; cache em `DADOS_DIR` |
| `backend/renda.py` | renda média per capita por município (SIDRA) p/ choropleth; cache em `DADOS_DIR` |
| `backend/check_requirements.py` | "doctor": Python, deps, bcrypt×passlib e smoke (`import main`) |
| `backend/tests/test_smoke.py` | **14 testes offline** (IBGE mockado) — rodar sempre antes de mexer |
| `backend/requirements*.txt`, `pytest.ini`, `conftest.py` | deps (bcrypt fixado em 4.0.1!) e config de teste |
| `frontend/index.html · app.js · style.css` | mapa Leaflet, relato só por foto (exifr lê EXIF no navegador), filtros, renda, Dados |
| `render.yaml` | Blueprint do Render (starter + disco /var/data + SECRET_KEY gerada) |
| `deploy/setup_vps.sh` | instalador de VPS: Caddy/HTTPS, systemd, env, firewall, backup diário |
| `deploy/atualizar.sh` | atualização no VPS: backup → git pull → pip → restart |
| `deploy/LEIAME-VPS.md` | manual do kit (inclui pegadinhas da Oracle) |
| `.gitignore` / `.gitattributes` | protege segredos/caches; força LF nos `.sh` |
| `README.md` | vitrine do GitHub (badges, mermaid, tabelas) — refletir mudanças de regra nele |

**Uso pessoal (NÃO vão para o GitHub — no .gitignore)**

| Arquivo | Papel |
|---|---|
| `dev.bat` (+ `dev.ps1`, `dev.sh`) | menu dev: 1 doctor · 2 setup · 3 test · 4 serve · 5 check · 6 **lan** (celular na mesma Wi-Fi) · 7 **tunel** (URL pública trycloudflare; baixa o cloudflared sozinho p/ `.venv\Scripts`) |
| `publicar.bat` | commit + push SSH com confirmação (checa identidade git) |
| `backend/.venv`, `buracos.db`, `populacao_2022.json`, `renda_municipios.json` | regeneráveis (venv, banco, caches IBGE) |

### Regras de produto ativas (referência rápida)

- Localização **só por foto** (EXIF no navegador; a imagem nunca sai do
  aparelho — LGPD por desenho; sem rota/campo de imagem no backend).
- Escrita exige **login** (4 rotas: relatar/confirmar/contestar/consertado);
  leitura é pública.
- Dedup 15 m (Haversine). **3 usuários distintos** ⇒ "confirmado"
  (1 confirmação por usuário; criador conta como a 1ª; repetiu ⇒ 409).
- Relato em buraco "consertado" ⇒ **reabre** (novo ciclo).
- **Anti-fake:** foto com mais de 30 dias ⇒ recusada no cliente; coordenada
  fora do Brasil ⇒ 422; máx. 10 buracos novos/usuário/dia ⇒ 429; botão
  **"Não existe"** — 3 votos ocultam relato não confirmado (nada é apagado).
- **Expiração:** 180 dias sem confirmação ⇒ sai do mapa (volta se confirmarem).
- IBGE: só APIs leves (população + renda municipal); nada de shapefile na v1.

### Roteiro de teste prático (usar na URL definitiva)

1. `dev.bat check` ⇒ 14 testes + [OK];
2. abrir o site no celular; 3. conta + foto real com GPS ⇒ pino amarelo;
4. foto antiga (>30 dias) ⇒ erro; 5. imagem do WhatsApp ⇒ erro "sem GPS";
6. 2ª/3ª contas confirmam ⇒ vermelho; 7. "Não existe" ×3 ⇒ some;
8. consertado ⇒ verde; novo relato ⇒ reabre; 9. tela Dados: /100 mil hab + renda.

### Observações permanentes

- `SECRET_KEY` via variável de ambiente em produção (o kit de VPS e o
  render.yaml já geram; local usa placeholder com aviso no arranque).
- `bcrypt==4.0.1` fixado — passlib 1.7.4 quebra com bcrypt ≥ 4.1.
- Nominatim: ~1 req/s e exige User-Agent identificado em produção.

## 🗓️ Histórico de sessões

### Versões — changelog ordenado

| Versão | Data | Mudanças principais | Testes | Ref. git |
|---|---|---|---|---|
| v0.1 | 2026-06-25 | MVP: API FastAPI completa (cadastro/login JWT, relatos, confirmação, consertado, estatísticas), mapa Leaflet, relato **só por foto** (EXIF no navegador), população IBGE/SIDRA, bcrypt fixado 4.0.1 | 5 | commits iniciais |
| v0.2 | 2026-06-30 | Filtros do mapa (status/período), compartilhar/reclamar (`?b=<id>`), renda no ranking (comparação indireta), removida análise de tempo de conserto | 7 | "Atualiza..." |
| v0.3 | 2026-07-01 | Expiração por inatividade: 180 dias sem confirmação ⇒ sai do mapa (nada é apagado) | 7 | "Atualiza..." |
| v0.9 | 2026-07-01 | **Revisão de segurança:** corrige XSS armazenado (validação backend + `esc()` no frontend), valida lat/lon, reabertura de "consertado", tabela `confirmacao` (1 voto/usuário; fim da autoconfirmação), datas UTC "Z", 401 desloga, filtro de atividade em SQL, corrida de cadastro | 12 | `d3a1c91` |
| **v1.0** | 2026-07-01→04 | **Anti-fake:** foto ≤30 dias, coordenada só Brasil (422), máx. 10 relatos/dia (429), contestação "Não existe" (3 votos ocultam; tabela `contestacao`). **Produção:** `DATABASE_URL`/`DADOS_DIR` via env, `render.yaml`, kit de VPS (`deploy/`), `.gitattributes` LF. Ferramentas: dev.bat (lan/tunel), README novo, scripts pessoais fora do repo (`a9a4c1f`), auditoria de privacidade do histórico | **14** | `a9a4c1f` + working tree (**push pendente**) |

Regra adotada: a versão em `main.py` acompanha este changelog; próximo
incremento (ex.: v1.1) quando entrar funcionalidade nova pós-deploy.

### Histórico resumido (detalhes no git log)

- **2026-06-25** — MVP funcional; bcrypt fixado 4.0.1; IBGE robusto (cache
  disco/retry); primeiros 5 testes; decisão "localização só por foto".
- **2026-06-30** — filtros do mapa; compartilhar/reclamar; renda discreta;
  removida análise de tempo de conserto; 7 testes.
- **2026-07-01 (manhã)** — expiração por inatividade (180 dias).
- **2026-07-01 (revisão de código, commit `d3a1c91`)** — XSS armazenado
  corrigido (validação no backend + `esc()` no frontend); lat/lon validados;
  reabertura de consertado; tabela `confirmacao` (fim da autoconfirmação);
  datas UTC "Z"; 401 desloga; filtro de atividade em SQL; 12 testes.
- **2026-07-01 (ferramentas)** — dev.bat robusto (exit codes, node --check);
  check_requirements com smoke da app; publicar.bat com checagem de
  identidade; README refeito (badges/mermaid); scripts pessoais removidos do
  repo (commit `a9a4c1f`); auditoria de privacidade do histórico (limpo; única
  exposição: autoria dos commits — e-mail UFABC; opção noreply anotada).
- **2026-07-01 (anti-fake, fecha a v1)** — foto ≤30 dias; bbox Brasil;
  10/dia; contestação "Não existe" (3 ocultam); 14 testes. Descartado (dono):
  encurtar expiração de não confirmados.
- **2026-07-01 (preparação p/ testes)** — limpeza (`__pycache__`, banco
  zerado); `dev.bat lan` (opção 6).
- **2026-07-04 (testes práticos + online)** — `dev.bat tunel` (opção 7,
  autoinstala cloudflared) **testado com sucesso pelo dono**; Render free
  descartado (disco efêmero apaga SQLite); código preparado p/ produção
  (`DATABASE_URL`/`DADOS_DIR` via env, migrar só-SQLite); `render.yaml`;
  **kit de VPS completo** (`deploy/`); `.gitattributes` (LF); pesquisa de
  preços: RackNerd ~US$11/ano, Oracle free (2 OCPU/12 GB desde jun/2026),
  domínio .com.br R$40/ano no Registro.br (`ondeburaco.com.br` livre;
  .app internacional é MAIS caro, R$70-130/ano).
