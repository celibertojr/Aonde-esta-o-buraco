# MEMORY.md — Onde está o buraco

Decisões de arquitetura e histórico de raciocínio (não vai para o GitHub).

## Decisões

- **Escopo simplificado:** sem visão computacional. O que importa é a
  localização, não o tamanho do buraco. Reconhecimento = relato humano +
  validação colaborativa (modelo Waze).
- **Localização: só por foto (decisão de 2026-06-25).** A coordenada vem do
  EXIF/GPS da imagem (tirada na hora ou enviada), lida no navegador com `exifr`
  (JPEG+HEIC). Removidos a Geolocation API e o toque no mapa nesta fase.
  Foto sem coordenada => nenhum envio, só um erro explicando o motivo.
  (Antes a Geolocation API era a fonte principal; invertido a pedido do dono.)
- **Atenção:** fotos reenviadas por WhatsApp/Instagram perdem o EXIF — o erro do
  app cita isso como uma das causas de "foto sem coordenada".
- **Foto nunca trafega:** EXIF lido no cliente e imagem descartada. Backend sem
  rota/campo de imagem (requisito de privacidade/LGPD).
- **Banco:** SQLite para simplicidade de execução (zero infraestrutura).
  Deduplicação por Haversine em Python (raio 15 m) em vez de PostGIS.
- **Auth:** e-mail/senha com bcrypt + JWT (HS256, validade 7 dias).
- **Confirmação:** cada relato próximo (≤15 m) soma uma confirmação; 3+ =>
  status "confirmado". Botão "consertado" encerra o ciclo.

## Camada IBGE (v1)

- Único dado consumido: **população residente por município, Censo 2022**.
  - API SIDRA: `https://apisidra.ibge.gov.br/values/t/4714/n6/all/v/93/p/2022`
  - (equivalente na API de Agregados v3: agregado 4714, variável 93, período
    2022, nível N6).
- Uso: normalizar a contagem em **buracos por 100 mil habitantes**.
- Município de cada ponto: **reverse geocoding via Nominatim (OSM)** feito no
  cliente; o nome+UF é enviado junto com o relato.
- **Não** baixar malhas/shapefiles de setor censitário nesta fase (arquivos
  pesados) — fica para a fase 2, junto com IPVS/SEADE.

## Foco e objetivo social (revisto em 2026-06-30)

- **Prioridade: mostrar e registrar buracos.** Sistema simples, leve e barato de
  hospedar. Evitar complexidade que gere custo.
- **Quantidade de buracos × renda, de forma INDIRETA.** A tela Dados mostra, lado
  a lado, buracos/100 mil hab e a renda média per capita do município — sem
  afirmações diretas. Renda cruzada por **nome+UF** (relatos não guardam código
  IBGE); a camada colorida do mapa usa o **código** (malha do IBGE).
- **Tempo de conserto: baixa prioridade.** Removemos a análise de tempo até o
  reparo. O campo `consertado_em` e a ação "marcar consertado" continuam (baratos),
  mas sem estatística em cima — nem sempre o usuário vai atualizar.
- **Expiração por inatividade (feito):** buraco sem nova confirmação por ~6 meses
  deixa de aparecer no mapa e nas estatísticas (campo `atualizado_em`, janela de
  180 dias). Não apaga nada; nova confirmação renova. Simples e barato. Ideia
  futura (só se leve): pedir feedback ao usuário antes de sumir.

## Revisão de código (2026-07-01)

- **Confirmação única por usuário:** nova tabela `confirmacao` (PK composta
  buraco_id+user_id). O criador do relato conta como a 1ª confirmação; o mesmo
  usuário repetindo não soma (409 na rota /confirmar; silencioso no fluxo de
  relato deduplicado, renovando só a atividade). Sem isso uma pessoa sozinha
  levava o buraco a "confirmado" — quebrava o modelo de validação comunitária.
- **Relato em buraco "consertado" REABRE:** novo ciclo (status "reportado",
  confirmações=1, `consertado_em` limpo, confirmações antigas apagadas). Antes o
  guard de status engolia o relato e o buraco ficava "consertado" para sempre.
- **Entrada é dado hostil:** lat/lon com faixa validada, gravidade `Literal`,
  UF na lista das 27 (normalizada p/ maiúsculas), município ≤120 chars sem
  `<`/`>`. No frontend, `esc()` escapa TUDO que vem da API antes do `innerHTML`
  (havia XSS armazenado via município/gravidade).
- **Datas:** serializer no modelo emite ISO com "Z"; `tsUTC()` no JS cobre o
  caso sem fuso. (SQLite devolve naive; sem isso o filtro de período desviava.)
- **Armadilha SQLAlchemy:** `session.commit()` expira a instância — commit da
  `confirmacao` depois do `refresh` fazia a rota devolver `{}`. Refresh sempre
  por último.
- **401 => logout automático** no frontend (o token JWT expira em 7 dias e a UI
  ficava "logada" para sempre).

## Anti-fake (2026-07-01) — decisão de fechamento da v1

Pergunta do dono: como evitar falso positivo (foto qualquer, engano ou má-fé)
sem visão computacional e sem a foto sair do aparelho? Resposta: camadas baratas.

- **Foto recente:** data do EXIF ≤ 30 dias, checada no navegador junto com o
  GPS. Sem data => passa (não punir câmeras que não gravam; o GPS já filtra).
  É barreira de UX contra engano, não segurança — quem bate direto na API cai
  nas camadas do servidor.
- **Servidor:** coordenada precisa cair no bbox do Brasil (422) e cada usuário
  cria no máx. 10 buracos novos/24 h (429).
- **Contestação ("Não existe"):** espelho da confirmação — tabela própria com
  PK composta (1 voto/usuário), 3 votos ocultam buraco AINDA NÃO confirmado.
  Regras finas: só status "reportado" pode ser contestado (confirmado/consertado
  => 400); o próprio autor pode contestar ("enviei errado"); contestação não
  renova `atualizado_em`; nada é apagado — se 3 pessoas confirmarem, o buraco
  volta como "confirmado" e fica imune a ocultação.
- **Descartado (escolha do dono):** encurtar a expiração de não confirmados
  para 60 dias — janela única de 180 dias mantida.

## Fase 2 (futuro)

- PostgreSQL + PostGIS (`ST_DWithin` para proximidade nativa).
- ~~Biblioteca `exifr` no lugar do leitor caseiro~~ — **feito** (JPEG+HEIC). O
  leitor caseiro de JPEG ficou como fallback caso o CDN do `exifr` não carregue.
- Vulnerabilidade socioeconômica por setor censitário (IBGE) + IPVS (SEADE).
- Mapa de calor por densidade já está esboçado no frontend (toggle).
