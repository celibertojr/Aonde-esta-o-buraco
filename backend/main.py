"""
"Onde está o buraco" — API + servidor do frontend.

Privacidade por desenho: não existe nenhuma rota que receba imagem. O navegador
lê a coordenada no EXIF da foto (única fonte de localização) e envia SOMENTE
lat/lon. A foto nunca trafega nem é armazenada.

Rodar localmente:
    cd backend
    pip install -r requirements.txt
    uvicorn main:app --reload
Depois abra http://127.0.0.1:8000  (a API fica em /api e a doc em /docs).
"""
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta
from math import radians, sin, cos, asin, sqrt
from pathlib import Path

from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from sqlalchemy import or_, and_
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from database import criar_tabelas, migrar, get_session
from models import Usuario, Buraco, Confirmacao, Contestacao, UsuarioCriar, BuracoCriar
from security import hash_senha, conferir_senha, criar_token, usuario_atual
import ibge
import renda

@asynccontextmanager
async def lifespan(app: FastAPI):
    # startup: cria/migra as tabelas e aquece os caches do IBGE (falham em silêncio).
    criar_tabelas()
    migrar()
    ibge.carregar_populacao()
    renda.carregar()          # renda per capita por município (camada do mapa)
    yield
    # shutdown: nada a fazer por enquanto.


app = FastAPI(title="Onde está o buraco", version="1.0", lifespan=lifespan)

# CORS liberado para facilitar o desenvolvimento. Em produção, restrinja
# allow_origins ao domínio do seu site.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)

RAIO_DEDUP_M = 15.0            # relatos a menos de 15 m são tratados como o mesmo buraco
JANELA_ATIVIDADE_DIAS = 180   # buraco "some" após ~6 meses sem nova confirmação
LIMITE_RELATOS_DIA = 10       # máx. de buracos NOVOS por usuário a cada 24 h (anti-flood)
CONTESTACOES_OCULTAR = 3      # 3+ votos "não existe" ocultam buraco não confirmado


# --------------------------- utilidades ---------------------------
def distancia_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância de Haversine, em metros, entre dois pontos (sem PostGIS)."""
    R = 6_371_000.0
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * R * asin(sqrt(a))


def _buracos_ativos(session: Session):
    """
    Buracos com atividade nos últimos JANELA_ATIVIDADE_DIAS dias. Sem apagar nada:
    o que passou do prazo apenas deixa de aparecer (no mapa e nas estatísticas).
    Uma nova confirmação renova a atividade e traz o buraco de volta.

    O filtro roda direto no SQL (nada de varrer a tabela inteira em Python).
    O SQLite guarda os datetimes em UTC sem fuso ("naive"), então o limite
    também vai naive para a comparação ficar consistente.
    """
    limite = (datetime.now(timezone.utc) - timedelta(days=JANELA_ATIVIDADE_DIAS)).replace(tzinfo=None)
    return session.exec(
        select(Buraco).where(
            or_(
                and_(Buraco.atualizado_em.is_not(None), Buraco.atualizado_em >= limite),
                and_(Buraco.atualizado_em.is_(None), Buraco.criado_em >= limite),
            ),
            # anti-fake: buraco ainda não confirmado com 3+ votos "não existe"
            # sai do mapa (nada é apagado; 3 confirmações o trazem de volta).
            or_(Buraco.status != "reportado", Buraco.contestacoes < CONTESTACOES_OCULTAR),
        )
    ).all()


def _confirmar_buraco(session: Session, buraco: Buraco, usuario: Usuario,
                      *, silencioso: bool) -> Buraco:
    """
    Registra a confirmação de `usuario` no `buraco` — no máximo 1 por usuário
    (tabela `confirmacao`; o criador do relato conta como a 1ª). Regras:
      - buraco "consertado" REABRE: alguém está dizendo que o problema voltou
        (novo ciclo: status "reportado", confirmações zeradas, consertado_em limpo);
      - usuário repetido não soma voto, apenas renova a atividade. No fluxo de
        relato (dedup) isso é silencioso; na rota /confirmar devolve 409.
    """
    if buraco.status == "consertado":
        # reabre o ciclo: as confirmações antigas eram do ciclo anterior
        for c in session.exec(select(Confirmacao).where(Confirmacao.buraco_id == buraco.id)).all():
            session.delete(c)
        session.flush()
        buraco.status = "reportado"
        buraco.consertado_em = None
        buraco.confirmacoes = 0

    repetida = session.get(Confirmacao, (buraco.id, usuario.id)) is not None
    if not repetida:
        session.add(Confirmacao(buraco_id=buraco.id, user_id=usuario.id))
        buraco.confirmacoes += 1
        if buraco.confirmacoes >= 3 and buraco.status == "reportado":
            buraco.status = "confirmado"   # 3+ pessoas => confirmado pela comunidade

    buraco.atualizado_em = datetime.now(timezone.utc)   # qualquer sinal renova a atividade
    session.add(buraco)
    session.commit()
    session.refresh(buraco)

    if repetida and not silencioso:
        raise HTTPException(status.HTTP_409_CONFLICT, "Você já confirmou este buraco")
    return buraco


# --------------------------- autenticação ---------------------------
@app.post("/api/cadastro")
def cadastro(dados: UsuarioCriar, session: Session = Depends(get_session)):
    """Cria uma conta e já devolve um token de acesso."""
    if session.exec(select(Usuario).where(Usuario.email == dados.email)).first():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "E-mail já cadastrado")
    usuario = Usuario(email=dados.email, senha_hash=hash_senha(dados.senha))
    session.add(usuario)
    try:
        session.commit()
    except IntegrityError:
        # corrida: dois cadastros simultâneos com o mesmo e-mail — o índice
        # unique garante um só; devolvemos o mesmo 400 da checagem acima.
        session.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "E-mail já cadastrado")
    session.refresh(usuario)
    return {"token": criar_token(usuario.id), "email": usuario.email}


@app.post("/api/login")
def login(form: OAuth2PasswordRequestForm = Depends(), session: Session = Depends(get_session)):
    """Login padrão OAuth2 (campos 'username' e 'password')."""
    usuario = session.exec(select(Usuario).where(Usuario.email == form.username)).first()
    if not usuario or not conferir_senha(form.password, usuario.senha_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou senha inválidos")
    return {"token": criar_token(usuario.id), "email": usuario.email}


# --------------------------- buracos ---------------------------
@app.get("/api/buracos")
def listar_buracos(session: Session = Depends(get_session)):
    """Mapa público: leitura aberta. Só buracos ativos (últimos ~6 meses)."""
    return _buracos_ativos(session)


@app.post("/api/buracos")
def criar_buraco(
    dados: BuracoCriar,
    usuario: Usuario = Depends(usuario_atual),
    session: Session = Depends(get_session),
):
    """
    Registra um relato (exige login). Antes de inserir, procura um buraco já
    existente a menos de RAIO_DEDUP_M metros: se houver, apenas soma uma
    confirmação (deduplicação espacial sem PostGIS).
    """
    # 1) Pré-filtro barato por uma "caixa" de ~33 m, para não varrer a tabela toda.
    margem = 0.0003   # ~33 m em latitude
    candidatos = session.exec(
        select(Buraco).where(
            Buraco.lat.between(dados.lat - margem, dados.lat + margem),
            Buraco.lon.between(dados.lon - margem, dados.lon + margem),
        )
    ).all()
    # 2) Confirma a distância real e deduplica: o relato vira uma confirmação
    #    (e reabre o buraco se ele estava marcado como "consertado").
    for b in candidatos:
        if distancia_m(dados.lat, dados.lon, b.lat, b.lon) <= RAIO_DEDUP_M:
            return _confirmar_buraco(session, b, usuario, silencioso=True)
    # 3) Anti-flood: no máximo LIMITE_RELATOS_DIA buracos novos por usuário/24 h
    #    (confirmações não contam — já são limitadas a 1 por usuário por buraco).
    limite_24h = (datetime.now(timezone.utc) - timedelta(days=1)).replace(tzinfo=None)
    criados_24h = len(session.exec(
        select(Buraco.id).where(Buraco.user_id == usuario.id, Buraco.criado_em >= limite_24h)
    ).all())
    if criados_24h >= LIMITE_RELATOS_DIA:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Limite de {LIMITE_RELATOS_DIA} relatos novos por dia atingido. Tente amanhã.",
        )
    # 4) Buraco novo.
    buraco = Buraco(
        lat=dados.lat, lon=dados.lon,
        municipio=dados.municipio, uf=dados.uf,
        gravidade=dados.gravidade, user_id=usuario.id,
    )
    session.add(buraco)
    session.commit()          # gera o id do buraco
    # o criador conta como a 1ª confirmação (impede autoconfirmação depois)
    session.add(Confirmacao(buraco_id=buraco.id, user_id=usuario.id))
    session.commit()
    session.refresh(buraco)   # por último: cada commit expira a instância
    return buraco


@app.post("/api/buracos/{buraco_id}/confirmar")
def confirmar(buraco_id: int, usuario: Usuario = Depends(usuario_atual),
              session: Session = Depends(get_session)):
    buraco = session.get(Buraco, buraco_id)
    if not buraco:
        raise HTTPException(404, "Buraco não encontrado")
    return _confirmar_buraco(session, buraco, usuario, silencioso=False)


@app.post("/api/buracos/{buraco_id}/contestar")
def contestar(buraco_id: int, usuario: Usuario = Depends(usuario_atual),
              session: Session = Depends(get_session)):
    """
    "Não existe buraco aqui" — anti-fake comunitário, 1 voto por usuário.
    3+ contestações em buraco ainda não confirmado o tiram do mapa (nada é
    apagado; 3 confirmações de usuários distintos o trazem de volta como
    "confirmado"). Buraco já confirmado/consertado não pode ser contestado.
    """
    buraco = session.get(Buraco, buraco_id)
    if not buraco:
        raise HTTPException(404, "Buraco não encontrado")
    if buraco.status != "reportado":
        raise HTTPException(400, "Só é possível contestar um buraco ainda não confirmado")
    if session.get(Contestacao, (buraco.id, usuario.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Você já contestou este buraco")
    session.add(Contestacao(buraco_id=buraco.id, user_id=usuario.id))
    buraco.contestacoes += 1   # de propósito NÃO renova atualizado_em
    session.add(buraco)
    session.commit()
    session.refresh(buraco)
    return buraco


@app.post("/api/buracos/{buraco_id}/consertado")
def marcar_consertado(buraco_id: int, usuario: Usuario = Depends(usuario_atual),
                      session: Session = Depends(get_session)):
    buraco = session.get(Buraco, buraco_id)
    if not buraco:
        raise HTTPException(404, "Buraco não encontrado")
    if buraco.status != "consertado":
        buraco.status = "consertado"
        buraco.consertado_em = datetime.now(timezone.utc)
    buraco.atualizado_em = datetime.now(timezone.utc)   # renova a atividade
    session.add(buraco)
    session.commit()
    session.refresh(buraco)
    return buraco


# --------------------- estatísticas + camadas IBGE ---------------------
@app.get("/api/estatisticas")
def estatisticas(session: Session = Depends(get_session)):
    """Resumo geral + agregação por município (população e renda do IBGE)."""
    buracos = _buracos_ativos(session)   # coerente com o mapa
    total = len(buracos)
    confirmados = sum(1 for b in buracos if b.status == "confirmado")
    consertados = sum(1 for b in buracos if b.status == "consertado")

    # agrega a contagem por (município, uf)
    por_mun: dict[tuple[str, str], int] = {}
    for b in buracos:
        if b.municipio:
            chave = (b.municipio, b.uf or "")
            por_mun[chave] = por_mun.get(chave, 0) + 1

    ranking = []
    for (municipio, uf), n in por_mun.items():
        pop = ibge.populacao(municipio, uf)          # IBGE/SIDRA (cacheado)
        renda_mun = renda.renda_por_nome(municipio, uf)
        ranking.append({
            "municipio": municipio,
            "uf": uf,
            "buracos": n,
            "populacao": pop,
            "por_100k": round(n / pop * 100_000, 1) if pop else None,
            "renda": int(round(renda_mun)) if renda_mun is not None else None,   # comparação indireta
        })
    ranking.sort(key=lambda r: r["buracos"], reverse=True)

    return {
        "total": total,
        "confirmados": confirmados,
        "consertados": consertados,
        "taxa_conserto": round(consertados / total * 100, 1) if total else 0,
        "por_municipio": ranking,
        "fonte_populacao": "IBGE, Censo 2022 — tabela SIDRA 4714, variável 93",
        "fonte_renda": renda.status()["fonte"],
    }


# --------------------- camada de renda (IBGE, por município) ---------------------
@app.get("/api/renda")
def renda_por_municipio():
    """
    Renda média per capita por município (para colorir o mapa).
    Retorna um dicionário {codigo_ibge: renda}. Leitura pública, cacheada.
    """
    d = renda.dados()
    return {
        "ok": bool(d),
        "n": len(d),
        "fonte": renda.status()["fonte"],
        "dados": {cod: v["renda"] for cod, v in d.items()},
    }


# --------------------------- frontend ---------------------------
# Serve os arquivos estáticos do site. Fica por último para que as rotas /api
# tenham precedência. html=True faz o "/" entregar o index.html.
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
