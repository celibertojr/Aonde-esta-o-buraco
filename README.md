# Onde está o buraco

Plataforma colaborativa para mapear buracos em vias públicas no Brasil.
Qualquer pessoa vê o mapa; usuários cadastrados reportam. Por enquanto, o único
jeito de reportar é por **foto** (tirada na hora ou enviada): a coordenada vem
do **EXIF/GPS da própria imagem**, lida no navegador. **A foto nunca é enviada
nem armazenada** — só a coordenada chega ao servidor. Se a foto não tiver
coordenadas, o app não envia nada e mostra um erro explicando o motivo.

## Arquitetura

```
onde-esta-o-buraco/
├── backend/                   # API em FastAPI + SQLModel + SQLite
│   ├── main.py                # rotas da API e serviço do frontend (lifespan)
│   ├── models.py              # Usuario, Buraco (sem nenhum campo de foto)
│   ├── database.py            # engine SQLite (buracos.db)
│   ├── security.py            # bcrypt + JWT
│   ├── ibge.py                # população municipal (Censo 2022, SIDRA 4714) + cache
│   ├── renda.py               # renda média per capita por município (SIDRA) + cache
│   ├── check_requirements.py  # verifica Python, dependências e compatibilidades
│   ├── requirements.txt       # dependências de runtime
│   ├── requirements-dev.txt   # runtime + testes
│   ├── pytest.ini             # config dos testes
│   └── tests/test_smoke.py    # testes de fumaça (offline, mockam o IBGE)
├── frontend/                  # HTML/CSS/JS puro + Leaflet
│   ├── index.html
│   ├── style.css
│   └── app.js                 # mapa, reportar (só foto: exifr lê GPS), reverse geocoding
├── dev.bat / dev.ps1 / dev.sh # script de desenvolvimento (menu + subcomandos)
└── publicar.bat               # commit + push para o GitHub via SSH (Windows)
```

- **Sem visão computacional.** O "reconhecimento" é o relato humano, validado
  pela comunidade (confirmar / marcar como consertado). 3 relatos próximos =
  status "confirmado".
- **Deduplicação espacial** por distância de Haversine (raio de 15 m), sem
  necessidade de PostGIS.
- **Camada IBGE (v1):** apenas a população municipal do Censo 2022 (consulta
  HTTP simples à API SIDRA), usada para normalizar em "buracos por 100 mil
  habitantes". Sem shapefiles de setor censitário nesta versão.

## Como rodar

A forma mais simples é pelo script de desenvolvimento, que cria a `.venv`,
instala as dependências, verifica tudo e sobe o servidor.

**Windows (cmd):** dê duplo-clique no `dev.bat` ou rode no terminal:

```bat
dev.bat            abre o menu numerado (1=verificar, 2=setup, 3=testes, 4=servidor, 5=tudo)
dev.bat setup      cria a .venv, instala as dependências e verifica
dev.bat serve      sobe a API + frontend em http://127.0.0.1:8000
```

**Windows (PowerShell):** `.\dev.ps1` (mesmos subcomandos). Se a execução de
scripts estiver bloqueada: `powershell -ExecutionPolicy Bypass -File .\dev.ps1`.

**Linux / macOS / WSL / Git Bash:** `./dev.sh` (mesmos subcomandos).

**Manual**, sem script:

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # no Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Abra **http://127.0.0.1:8000** — a documentação interativa da API fica em
**http://127.0.0.1:8000/docs**.

> O backend serve o frontend automaticamente (StaticFiles montado em `/`),
> então é um único processo. O banco `buracos.db` é criado sozinho no primeiro
> arranque.

## Testes e verificação de requisitos

```bat
dev.bat test       roda a suíte de testes (pytest)
dev.bat doctor     verifica Python, dependências e compatibilidades
dev.bat check      doctor + testes
```

Ou diretamente, com a `.venv` ativa, dentro de `backend/`:

```bash
pip install -r requirements-dev.txt
python -m pytest tests/ -q
python check_requirements.py
```

Os testes rodam **offline** (mockam a API do IBGE) e cobrem: cadastro/login e
proteção por token (401), deduplicação de 15 m, confirmação coletiva
(3 relatos → "confirmado"), estatísticas normalizadas por população e o parsing
da resposta da SIDRA. O `check_requirements.py` ainda valida a compatibilidade
**bcrypt × passlib** (veja a nota abaixo).

## Endpoints da API

| Método | Rota | Auth | Descrição |
|--------|------|------|-----------|
| `POST` | `/api/cadastro` | — | cria conta e devolve um token |
| `POST` | `/api/login` | — | login OAuth2 (`username`/`password`) |
| `GET`  | `/api/buracos` | — | lista pública dos buracos |
| `POST` | `/api/buracos` | token | registra um relato (deduplica em 15 m) |
| `POST` | `/api/buracos/{id}/confirmar` | token | +1 confirmação |
| `POST` | `/api/buracos/{id}/consertado` | token | marca como consertado |
| `GET`  | `/api/estatisticas` | — | resumo + ranking por município (por 100 mil hab., renda e tempo médio de conserto) |
| `GET`  | `/api/renda` | — | renda média per capita por município (para colorir o mapa) |

## Como reportar (só foto, por enquanto)

No painel **Reportar** há duas opções, ambas baseadas em foto:

- **Tirar foto** — abre a câmera (no celular) para fotografar o buraco na hora;
- **Enviar foto** — escolhe uma imagem da galeria/disco.

A foto precisa ter **coordenadas de GPS no EXIF**. A leitura usa a biblioteca
[`exifr`](https://github.com/MikeKovarik/exifr), que cobre **JPEG e HEIC**
(iPhone). Se a imagem não tiver coordenadas — localização desligada ao tirar,
reenvio por WhatsApp/Instagram (que apagam o EXIF), ou aparelho que não grava a
posição — o app **não envia nada** e exibe um erro explicando o motivo e como
corrigir.

## No mapa e na análise

O foco é simples: **mostrar e registrar** buracos.

- **Filtros:** botão *Filtros* para ver só um status (reportado/confirmado/
  consertado) ou um período (7/30 dias).
- **Compartilhar e reclamar:** no popup de um buraco dá para copiar um **link
  direto** (`?b=<id>`) e um **texto de reclamação** pronto (com coordenadas e
  link do Google Maps) para enviar à ouvidoria/156 da prefeitura.
- **Marcar consertado:** é uma ação opcional do usuário — nem sempre vai
  acontecer, e o sistema não depende disso.
- Na tela **Dados**, o ranking por município traz a contagem de buracos, o valor
  por 100 mil habitantes e a **renda média per capita** ao lado — uma comparação
  *indireta* entre quantidade de buracos e renda, sem afirmações diretas.
- **Mapa sempre atual:** um buraco sem nenhuma nova confirmação por ~6 meses
  deixa de aparecer (nada é apagado — uma nova confirmação o traz de volta). Isso
  mantém o mapa leve e barato de rodar, sem precisar de tela extra.

## Camada de renda no mapa

No mapa há o botão **Renda**, que sobrepõe um choropleth colorindo os
**municípios** por **renda média per capita** (pobre → rico), na área visível.
É a camada leve prevista pelo princípio nº 3 (só dado municipal por API): a
renda vem do backend (`/api/renda`, cacheado da SIDRA) e os contornos dos
municípios da [API de malhas do IBGE](https://servicodados.ibge.gov.br/api/docs/malhas?versao=3)
(GeoJSON), carregada por UF conforme você navega. As faixas de cor são os
quintis da renda, com legenda.

> **Ajuste da tabela SIDRA.** O `renda.py` usa, por padrão, uma tabela de renda
> per capita municipal que já retorna dados de imediato. Para trocar (ex.: fixar
> a tabela do Censo 2022 quando confirmar o número no SIDRA), defina as
> variáveis de ambiente `SIDRA_RENDA_TABELA` e `SIDRA_RENDA_PERIODO` — sem
> editar código. Se a tabela vier vazia, a camada **avisa** em vez de quebrar.
>
> Zonas *dentro* da cidade (por setor censitário) exigem a malha pesada de
> setores (shapefile) e ficam para a Fase 2.

## Privacidade (LGPD)

A foto é lida **apenas no navegador** para extrair as coordenadas do EXIF e é
**descartada na hora**. O backend não possui nenhuma rota que aceite imagem e
nenhum campo de foto no banco — é impossível, por desenho, uma foto ser
armazenada.

## Publicar no GitHub

Versionamento via **SSH** (sem tokens HTTPS). No Windows, basta rodar:

```bat
publicar.bat                       commit com mensagem padrão
publicar.bat "minha mensagem"      commit com mensagem própria
```

O script inicializa o repositório (se preciso), registra a pasta como
`safe.directory`, configura o remoto, testa a chave SSH, mostra o que vai entrar
no commit, pede confirmação e faz o `push`. Manualmente:

```bash
git init
git add .
git commit -m "primeiro commit"
git branch -M main
git remote add origin git@github.com:celibertojr/Aonde-esta-o-buraco.git
git push -u origin main
```

## Notas de produção

- **`bcrypt` fixado em `4.0.1`** no `requirements.txt`: o `passlib 1.7.4` é
  incompatível com `bcrypt >= 4.1`/`5.0` (erro "password cannot be longer than
  72 bytes"), que derruba cadastro/login. O `check_requirements.py` detecta isso.
- **`SECRET_KEY`**: defina a variável de ambiente em produção (o `security.py`
  avisa no arranque quando está usando o valor placeholder). Gere uma com
  `python -c "import secrets; print(secrets.token_urlsafe(64))"`.
- **Nominatim** (reverse geocoding) tem limite de ~1 req/s e pede identificação
  do app em produção.

## Próximos passos (fase 2)

- Migrar para PostgreSQL + PostGIS (buscas espaciais nativas, `ST_DWithin`).
- Reavaliar fontes de localização além da foto (ex.: GPS do aparelho), se fizer
  sentido para o produto.
- Cruzar com vulnerabilidade socioeconômica por setor censitário (IBGE) e
  IPVS/SEADE.
