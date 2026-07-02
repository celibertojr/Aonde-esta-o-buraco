<div align="center">

# 🕳️ Onde está o buraco

**Plataforma colaborativa para mapear buracos nas vias públicas do Brasil.**

*Qualquer pessoa vê o mapa. Quem se cadastra, reporta. A comunidade confirma.*

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)](https://sqlite.org/)
[![Leaflet](https://img.shields.io/badge/Leaflet-199900?logo=leaflet&logoColor=white)](https://leafletjs.com/)
[![OpenStreetMap](https://img.shields.io/badge/OpenStreetMap-7EBC6F?logo=openstreetmap&logoColor=white)](https://www.openstreetmap.org/)
[![Testes](https://img.shields.io/badge/testes-14%20passando-brightgreen)](#-testes)
[![Privacidade](https://img.shields.io/badge/fotos%20enviadas-ZERO-blueviolet)](#-privacidade-por-desenho-lgpd)

🔒 **Sua foto nunca sai do aparelho — só a coordenada viaja.**

</div>

---

## ✨ Como funciona

1. 📷 **Fotografe o buraco** (ou envie uma foto tirada no local).
2. 🧭 O navegador lê as **coordenadas de GPS gravadas na foto (EXIF)** — a imagem é descartada na hora, sem nunca ser enviada.
3. 📍 O buraco vira um **pino no mapa público**. Outras pessoas confirmam, e a prefeitura não tem mais desculpa.

```mermaid
flowchart LR
    A["📷 Foto do buraco"] --> B{"EXIF tem GPS?"}
    B -- "não" --> C["❌ Nada é enviado.<br/>Erro explica o motivo"]
    B -- "sim" --> D["🧭 Coordenada extraída<br/>no navegador"]
    D --> E["🗑️ Foto descartada:<br/>nunca sai do aparelho"]
    D --> F["API recebe só lat/lon"]
    F --> G{"Buraco a menos<br/>de 15 m?"}
    G -- "não" --> H["📍 Novo pino no mapa"]
    G -- "sim" --> I["👍 +1 confirmação<br/>máx. 1 por usuário"]
    I --> J{"3 usuários<br/>diferentes?"}
    J -- "sim" --> K["✅ Confirmado<br/>pela comunidade"]
```

---

## 🔒 Privacidade por desenho (LGPD)

A privacidade não é uma configuração — é **arquitetura**:

- A foto é lida **apenas no navegador** (biblioteca [`exifr`](https://github.com/MikeKovarik/exifr), JPEG e HEIC/iPhone) para extrair a coordenada, e **descartada em seguida**.
- O backend **não possui nenhuma rota que aceite imagem** e **nenhum campo de foto no banco**. É impossível, por desenho, uma foto ser armazenada.
- Foto sem GPS (localização desligada, reenvio por WhatsApp/Instagram que apaga o EXIF)? **Nada é enviado** — o app explica o motivo e como resolver.

---

## 🗺️ O que dá para fazer

| | Recurso | Descrição |
|---|---|---|
| 📍 | **Mapa público** | pinos por status: 🟡 reportado · 🔴 confirmado · 🟢 consertado |
| 🔥 | **Mapa de calor** | densidade de buracos, ponderada pelas confirmações |
| 🎛️ | **Filtros** | por status e por período (7/30 dias) |
| 💰 | **Camada de renda** | choropleth da renda média per capita por município (IBGE), carregado por UF conforme você navega |
| 🔗 | **Compartilhar** | link direto para um buraco (`?b=<id>`) |
| 📣 | **Reclamar** | texto pronto para a ouvidoria/156, com coordenadas e link do Google Maps |
| 📊 | **Dados** | ranking por município: buracos, **por 100 mil habitantes** (Censo 2022) e renda média lado a lado — comparação *indireta*, sem afirmações |
| 🔧 | **Consertado** | qualquer usuário pode marcar; se o buraco voltar, um novo relato **reabre o ciclo** |
| 🚫 | **"Não existe"** | contestação comunitária: 3 votos ocultam um relato ainda não confirmado |

---

## 🧠 Validação comunitária (modelo Waze, sem IA)

Sem visão computacional: o reconhecimento é **humano**, validado pela comunidade.

- Relatos a menos de **15 m** são o mesmo buraco (deduplicação por Haversine).
- Cada usuário confirma **uma única vez** por buraco — o autor do relato já conta como a 1ª.
- **3 usuários diferentes** ⇒ status **confirmado**.
- Novo relato onde havia um buraco "consertado" ⇒ o buraco **reabre** (ciclo novo).
- Buraco sem nenhuma confirmação nova por **~6 meses** sai do mapa — nada é apagado; uma confirmação o traz de volta. O mapa fica sempre atual e leve.

### 🛡️ Anti-fake (camadas simples, sem IA)

- **Foto recente**: além do GPS, o navegador lê a **data** da foto no EXIF — imagem tirada há mais de **30 dias** é recusada com explicação ("tire uma foto nova no local").
- **Só Brasil**: coordenadas fora do território brasileiro são rejeitadas (`422`).
- **Anti-flood**: no máximo **10 buracos novos por usuário por dia** (`429`).
- **Contestação**: botão **"Não existe"** (1 voto por usuário) — **3 contestações** em um relato ainda não confirmado o tiram do mapa. Nada é apagado: 3 confirmações o trazem de volta.
- E o de sempre: relato exige **login**, e um relato solitário aparece como 🟡 *reportado* — só vira 🔴 *confirmado* com a comunidade.

---

## 🏗️ Arquitetura

```
onde-esta-o-buraco/
├── backend/                   # API em FastAPI + SQLModel + SQLite
│   ├── main.py                # rotas da API + serviço do frontend
│   ├── models.py              # Usuario, Buraco, Confirmacao (nenhum campo de foto)
│   ├── database.py            # engine SQLite (buracos.db) + migrações leves
│   ├── security.py            # bcrypt + JWT
│   ├── ibge.py                # população municipal (Censo 2022, SIDRA 4714) + cache
│   ├── renda.py               # renda média per capita por município (SIDRA) + cache
│   ├── check_requirements.py  # doctor: Python, dependências, compatibilidades e smoke da app
│   └── tests/test_smoke.py    # 12 testes offline (mockam o IBGE)
├── frontend/                  # HTML/CSS/JS puro + Leaflet + exifr
├── dev.bat · dev.ps1 · dev.sh # script de desenvolvimento (menu + subcomandos)
└── publicar.bat               # commit + push via SSH (Windows)
```

| Camada | Tecnologia |
|---|---|
| API | [FastAPI](https://fastapi.tiangolo.com/) + [SQLModel](https://sqlmodel.tiangolo.com/) |
| Banco | SQLite (zero infraestrutura; PostGIS fica para a fase 2) |
| Auth | bcrypt + JWT (7 dias) |
| Mapa | [Leaflet](https://leafletjs.com/) + [OpenStreetMap](https://www.openstreetmap.org/) |
| EXIF | [exifr](https://github.com/MikeKovarik/exifr) (JPEG + HEIC, 100% no navegador) |
| Geocodificação | [Nominatim](https://nominatim.org/) (reverso, no cliente) |

---

## 🚀 Rodando localmente

O jeito mais fácil é pelo script de desenvolvimento — ele cria a `.venv`, instala tudo, verifica o ambiente e sobe o servidor:

| Sistema | Comando |
|---|---|
| Windows (cmd) | `dev.bat` *(duplo clique abre o menu)* |
| Windows (PowerShell) | `.\dev.ps1` |
| Linux / macOS / WSL | `./dev.sh` |

```bat
dev.bat            menu numerado (1=doctor, 2=setup, 3=testes, 4=servidor, 5=tudo)
dev.bat serve      sobe API + frontend em http://127.0.0.1:8000
dev.bat check      setup + testes — rode antes de qualquer teste prático
```

<details>
<summary><b>Prefere manual, sem script?</b></summary>

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

</details>

Abra **http://127.0.0.1:8000** — a documentação interativa da API fica em **/docs**.
O backend serve o frontend no mesmo processo, e o `buracos.db` é criado sozinho no primeiro arranque.

---

## 🧪 Testes

```bat
dev.bat check      doctor + pytest + sintaxe do frontend (node --check, se houver Node)
```

**14 testes**, todos **offline** (a API do IBGE é mockada): cadastro/login e proteção por token, deduplicação de 15 m, confirmação coletiva com 3 usuários, confirmação única por usuário (409), validação de entrada (lat/lon, só Brasil, gravidade, UF, município — 422), limite diário de relatos (429), contestação comunitária, reabertura de buraco consertado, datas em UTC, expiração por inatividade, estatísticas normalizadas e parsing da SIDRA.

---

## 🔌 API

| Método | Rota | Auth | Descrição |
|--------|------|:----:|-----------|
| `POST` | `/api/cadastro` | — | cria conta e devolve token |
| `POST` | `/api/login` | — | login OAuth2 (`username`/`password`) |
| `GET`  | `/api/buracos` | — | buracos ativos (público) |
| `POST` | `/api/buracos` | 🔑 | registra relato; deduplica em 15 m; validação (`422`); máx. 10/dia (`429`) |
| `POST` | `/api/buracos/{id}/confirmar` | 🔑 | +1 confirmação (1 por usuário; repetiu ⇒ `409`) |
| `POST` | `/api/buracos/{id}/contestar` | 🔑 | voto "não existe" (1 por usuário; 3 ocultam relato não confirmado) |
| `POST` | `/api/buracos/{id}/consertado` | 🔑 | marca como consertado |
| `GET`  | `/api/estatisticas` | — | resumo + ranking por município (por 100 mil hab. e renda) |
| `GET`  | `/api/renda` | — | renda média per capita por município (camada do mapa) |

---

## 📊 Dados públicos usados

- **População municipal** — IBGE, Censo 2022 ([SIDRA, tabela 4714](https://sidra.ibge.gov.br/tabela/4714), variável 93), com cache em disco. Normaliza o ranking em *buracos por 100 mil habitantes*.
- **Renda média per capita** — IBGE/SIDRA (tabela ajustável por `SIDRA_RENDA_TABELA` / `SIDRA_RENDA_PERIODO`, sem editar código).
- **Contornos dos municípios** — [API de malhas do IBGE v3](https://servicodados.ibge.gov.br/api/docs/malhas?versao=3) (GeoJSON, carregado por UF).
- **Nome do município** — reverse geocoding do [Nominatim/OSM](https://nominatim.org/) no cliente.

> Princípio do projeto: **só dados de fácil consulta por API** — nada de shapefiles pesados nesta fase.

---

## 📦 Publicar no GitHub

Versionamento via **SSH** (sem tokens HTTPS). No Windows:

```bat
publicar.bat                       commit com mensagem padrão
publicar.bat "minha mensagem"      commit com mensagem própria
```

O script inicializa o repositório se preciso, registra `safe.directory`, configura o remoto, confere a identidade do git e a chave SSH, mostra o que entra no commit, pede confirmação e faz o push.

---

## ⚠️ Notas de produção

- **`bcrypt` fixado em `4.0.1`**: o `passlib 1.7.4` quebra com `bcrypt >= 4.1` (erro dos "72 bytes"), derrubando cadastro/login. O `check_requirements.py` detecta.
- **`SECRET_KEY`**: defina a variável de ambiente (o app avisa no arranque quando está no placeholder). Gere com `python -c "import secrets; print(secrets.token_urlsafe(64))"`.
- **Nominatim**: limite de ~1 req/s e identificação do app obrigatória em produção.
- **CORS** está liberado para desenvolvimento — restrinja `allow_origins` ao seu domínio.

---

## 🛣️ Roadmap (fase 2)

- 🐘 PostgreSQL + **PostGIS** (`ST_DWithin` para proximidade nativa).
- 🏘️ Vulnerabilidade socioeconômica por **setor censitário** (IBGE) + **IPVS/SEADE**.
- ☁️ Deploy barato: frontend estático gratuito + backend pequeno.
- 🚦 Rate limiting no **cadastro** (o de relatos já existe: 10/dia por usuário).

---

<div align="center">

**Objetivo social de longo prazo:** cruzar a densidade de buracos com indicadores de
vulnerabilidade socioeconômica — onde o poder público demora mais para chegar?

🕳️ *Um buraco no mapa é um buraco a menos no escuro.*

</div>
