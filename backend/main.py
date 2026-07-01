"""
"Onde está o buraco" — API + servidor do frontend.

Privacidade por desenho: não existe nenhuma rota que receba imagem. O navegador
lê a localização (GPS do aparelho ou EXIF da foto) e envia SOMENTE a coordenada.
A foto nunca trafega nem é armazenada.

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
from sqlmodel import Session, select

from database import criar_tabelas, migrar, get_session
from models import Usuario, Buraco, UsuarioCriar, BuracoCriar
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


# --------------------------- utilidades ---------------------------
def distancia_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distância de Haversine, em metros, entre dois pontos (sem PostGIS)."""
    R = 6_371_000.0
    dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return 2 * R * asin(sqrt(a))


def _utc(dt):
    """Datetime timezone-aware em UTC (registros antigos podem ser naive)."""
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _buracos_ativos(session: Session):
    """
    Buracos com atividade nos últimos JANELA_ATIVIDADE_DIAS dias. Sem apagar nada:
    o que passou do prazo apenas deixa de aparecer (no mapa e nas estatísticas).
    Uma nova confirmação renova a atividade e traz o buraco de volta.
    """
    limite = datetime.now(timezone.utc) - timedelta(days=JANELA_ATIVIDADE_DIAS)
    ativos = []
    for b in session.exec(select(Buraco)).all():
        ref = _utc(b.atualizado_em or b.criado_em)
        if ref is None or ref >= limite:
            ativos.append(b)
    return ativos


# --------------------------- autenticação ---------------------------
@app.post("/api/cadastro")
def cadastro(dados: UsuarioCriar, session: Session = Depends(get_session)):
    """Cria uma conta e já devolve um token de acesso."""
    if session.exec(select(Usuario).where(Usuario.email == dados.email)).first():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "E-mail já cadastrado")
    usuario = Usuario(email=dados.email, senha_hash=hash_senha(dados.senha))
    session.add(usuario)
    session.commit()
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
    # 2) Confirma a distância real e deduplica.
    for b in candidatos:
        if distancia_m(dados.lat, dados.lon, b.lat, b.lon) <= RAIO_DEDUP_M:
            b.confirmacoes += 1
            b.atualizado_em = datetime.now(timezone.utc)   # renova a atividade
            if b.confirmacoes >= 3 and b.status == "reportado":
                b.status = "confirmado"   # 3+ relatos => confirmado pela comunidade
            session.add(b)
            session.commit()
            session.refresh(b)
            return b
    # 3) Buraco novo.
    buraco = Buraco(
        lat=dados.lat, lon=dados.lon,
        municipio=dados.municipio, uf=dados.uf,
        gravidade=dados.gravidade, user_id=usuario.id,
    )
    session.add(buraco)
    session.commit()
    session.refresh(buraco)
    return buraco


@app.post("/api/buracos/{buraco_id}/confirmar")
def confirmar(buraco_id: int, usuario: Usuario = Depends(usuario_atual),
              session: Session = Depends(get_session)):
    buraco = session.get(Buraco, buraco_id)
    if not buraco:
        raise HTTPException(404, "Buraco não encontrado")
    buraco.confirmacoes += 1
    buraco.atualizado_em = datetime.now(timezone.utc)   # renova a atividade
    if buraco.confirmacoes >= 3 and buraco.status == "reportado":
        buraco.status = "confirmado"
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
            "renda": round(renda_mun, 0) if renda_mun else None,   # comparação indireta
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
