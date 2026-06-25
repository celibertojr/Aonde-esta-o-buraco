# Onde está o buraco

Plataforma colaborativa para mapear buracos em vias públicas no Brasil.
Qualquer pessoa vê o mapa; usuários cadastrados reportam. A localização é
obtida no navegador (GPS do aparelho ou EXIF da foto) e **a foto nunca é
enviada nem armazenada** — só a coordenada chega ao servidor.

## Arquitetura

```
onde-esta-o-buraco/
├── backend/                 # API em FastAPI + SQLModel + SQLite
│   ├── main.py              # rotas da API e serviço do frontend
│   ├── models.py            # Usuario, Buraco (sem nenhum campo de foto)
│   ├── database.py          # engine SQLite (buracos.db)
│   ├── security.py          # bcrypt + JWT
│   ├── ibge.py              # população municipal (Censo 2022, SIDRA 4714)
│   └── requirements.txt
└── frontend/                # HTML/CSS/JS puro + Leaflet
    ├── index.html
    ├── style.css
    └── app.js               # mapa, reportar, EXIF no cliente, reverse geocoding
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

```bash
cd backend
python -m venv .venv && source .venv/bin/activate   # opcional
pip install -r requirements.txt
uvicorn main:app --reload
```

Abra **http://127.0.0.1:8000**
A documentação interativa da API fica em **http://127.0.0.1:8000/docs**

> O backend serve o frontend automaticamente (StaticFiles montado em `/`),
> então é um único processo. O banco `buracos.db` é criado sozinho no primeiro
> arranque.

## Privacidade (LGPD)

A foto é lida **apenas no navegador** para extrair as coordenadas do EXIF e é
**descartada na hora**. O backend não possui nenhuma rota que aceite imagem e
nenhum campo de foto no banco — é impossível, por desenho, uma foto ser
armazenada.

## Próximos passos (fase 2)

- Migrar para PostgreSQL + PostGIS (buscas espaciais nativas, `ST_DWithin`).
- Trocar o leitor de EXIF caseiro pela biblioteca `exifr` (cobre HEIC do iPhone).
- Cruzar com vulnerabilidade socioeconômica por setor censitário (IBGE) e
  IPVS/SEADE.

## Repositório

Clonar e versionar via **SSH** (sem tokens HTTPS):
```bash
git clone git@github.com:USUARIO/onde-esta-o-buraco.git
```
