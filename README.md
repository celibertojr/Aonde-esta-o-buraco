# Onde está o buraco

Plataforma colaborativa para mapear buracos em vias públicas no Brasil.
Qualquer pessoa vê o mapa; usuários cadastrados reportam. A localização é
obtida no navegador (GPS do aparelho ou EXIF da foto) e **a foto nunca é
enviada nem armazenada** — só a coordenada chega ao servidor.

## Arquitetura

```
onde-esta-o-buraco/
├── backend/                   # API em FastAPI + SQLModel + SQLite
│   ├── main.py                # rotas da API e serviço do frontend (lifespan)
│   ├── models.py              # Usuario, Buraco (sem nenhum campo de foto)
│   ├── database.py            # engine SQLite (buracos.db)
│   ├── security.py            # bcrypt + JWT
│   ├── ibge.py                # população municipal (Censo 2022, SIDRA 4714) + cache
│   ├── check_requirements.py  # verifica Python, dependências e compatibilidades
│   ├── requirements.txt       # dependências de runtime
│   ├── requirements-dev.txt   # runtime + testes
│   ├── pytest.ini             # config dos testes
│   └── tests/test_smoke.py    # testes de fumaça (offline, mockam o IBGE)
├── frontend/                  # HTML/CSS/JS puro + Leaflet
│   ├── index.html
│   ├── style.css
│   └── app.js                 # mapa, reportar, EXIF no cliente, reverse geocoding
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
| `GET`  | `/api/estatisticas` | — | resumo + ranking por município (por 100 mil hab.) |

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
- Trocar o leitor de EXIF caseiro pela biblioteca `exifr` (cobre HEIC do iPhone).
- Cruzar com vulnerabilidade socioeconômica por setor censitário (IBGE) e
  IPVS/SEADE.
