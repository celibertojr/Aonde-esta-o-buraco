# CLAUDE.md — Onde está o buraco

Contexto e diretrizes para o Claude Code trabalhar neste projeto.

## O que é

Plataforma colaborativa para mapear buracos em vias públicas no Brasil.
Mapa público; usuários cadastrados reportam. Objetivo social de longo prazo:
cruzar a densidade de buracos com indicadores de vulnerabilidade socioeconômica.

## Princípios inegociáveis

1. **Nenhuma foto é enviada ou armazenada.** A extração de coordenada acontece
   no navegador (EXIF) e a imagem é descartada. Não criar nenhuma rota ou campo
   que receba/guarde imagem. Isso é requisito de proteção/LGPD.
2. **Sem visão computacional.** O reconhecimento é humano + validação da
   comunidade. Não introduzir YOLO/modelos de detecção.
3. **IBGE só de fácil consulta por API.** Nesta fase, apenas população municipal
   (Censo 2022, SIDRA 4714 / variável 93). Nada de baixar shapefiles pesados.
4. **Localização: só por foto (por enquanto).** A coordenada vem do EXIF/GPS da
   imagem (tirada na hora ou enviada), lida no navegador com `exifr` (JPEG+HEIC).
   Sem Geolocation API e sem toque no mapa nesta fase. Foto sem coordenada =>
   nenhum envio, apenas um erro explicando o motivo.
   (Decisão de 2026-06-25, substitui a priorização anterior da Geolocation API.)

## Stack

- Backend: FastAPI + SQLModel + SQLite. Auth com bcrypt + JWT.
- Frontend: HTML/CSS/JS puro + Leaflet + OpenStreetMap + `exifr` (leitura de
  EXIF/GPS de JPEG e HEIC, via CDN).
- Deduplicação por Haversine (raio 15 m), sem PostGIS por enquanto.

## Convenções

- Código e comentários em **português**.
- Respostas e commits objetivos.
- **Git via SSH** (sem tokens HTTPS).
- Arquivos de memória (`CLAUDE.md`, `MEMORY.md`, `STATUS.md`) **não vão para o
  GitHub** (ver `.gitignore`). O `PROMPT_INICIAL.md` foi aposentado em
  2026-07-01 (superado por estes três).

## Rodar

```bash
cd backend && pip install -r requirements.txt && uvicorn main:app --reload
# http://127.0.0.1:8000  (API em /api, docs em /docs)
```

## Roadmap

- Fase 2: PostgreSQL + PostGIS; setor censitário + IPVS/SEADE.
- Feito: `exifr` (JPEG+HEIC) já adotado no fluxo de foto.
