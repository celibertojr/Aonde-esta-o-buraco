"""
Testes de fumaça ("smoke tests") — rodam OFFLINE, sem tocar na rede.

Cobrem o essencial do MVP:
  - cadastro / login (bcrypt + JWT) e proteção de rota (401 sem token);
  - deduplicação espacial por Haversine (raio 15 m) e confirmação coletiva
    (3+ USUÁRIOS DIFERENTES => status "confirmado"; autoconfirmação não soma);
  - validação de entrada (lat/lon com faixa, gravidade fechada, UF real,
    município sem HTML) — defesa contra XSS e dados inválidos;
  - relato novo em buraco "consertado" REABRE o ciclo;
  - datas serializadas em UTC com "Z" (filtro de período do mapa);
  - agregação de /api/estatisticas com normalização por população (IBGE);
  - parsing da resposta da API SIDRA e cache em disco do módulo `ibge`;
  - expiração por inatividade (~6 meses).

Como rodar (a partir de backend/):
    pip install -r requirements-dev.txt
    python -m pytest tests/ -q
"""
import pytest
from sqlmodel import create_engine
from fastapi.testclient import TestClient

# Amostra de população (chaves já normalizadas: minúsculas, sem acento).
POP_FAKE = {
    ("santo andre", "SP"): 748919,
    ("sao paulo", "SP"): 11451245,
}


@pytest.fixture()
def client(monkeypatch, tmp_path):
    """Sobe a app com banco temporário e cache de população mockado (sem rede)."""
    import database
    import ibge
    import renda
    import main

    # Banco isolado por teste (arquivo novo no tmp do pytest).
    engine_teste = create_engine(
        f"sqlite:///{tmp_path/'test.db'}",
        connect_args={"check_same_thread": False},
    )
    monkeypatch.setattr(database, "engine", engine_teste)

    # Evita qualquer chamada de rede ao IBGE durante o startup.
    ibge._cache.clear()
    ibge._cache.update(POP_FAKE)
    monkeypatch.setattr(ibge, "carregar_populacao", lambda forcar=False: len(ibge._cache))
    renda._cache.clear()
    monkeypatch.setattr(renda, "carregar", lambda forcar=False: 0)

    with TestClient(main.app) as c:   # o "with" dispara os eventos de startup
        yield c


def _token(client, email="a@b.com") -> str:
    r = client.post("/api/cadastro", json={"email": email, "senha": "123456"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _auth(client, email) -> dict:
    return {"Authorization": f"Bearer {_token(client, email)}"}


def test_cadastro_login_e_protecao(client):
    _token(client)

    # login no formato OAuth2 (campos 'username' e 'password')
    r = client.post("/api/login", data={"username": "a@b.com", "password": "123456"})
    assert r.status_code == 200
    assert "token" in r.json()

    # e-mail duplicado é rejeitado
    r = client.post("/api/cadastro", json={"email": "a@b.com", "senha": "x"})
    assert r.status_code == 400

    # QUALQUER alteração de relato exige usuário cadastrado (401 sem token)
    assert client.post("/api/buracos", json={"lat": -23.5, "lon": -46.6}).status_code == 401
    assert client.post("/api/buracos/1/confirmar").status_code == 401
    assert client.post("/api/buracos/1/contestar").status_code == 401
    assert client.post("/api/buracos/1/consertado").status_code == 401
    # token forjado/inválido também não passa
    falso = {"Authorization": "Bearer token-falso"}
    assert client.post("/api/buracos/1/confirmar", headers=falso).status_code == 401

    # leitura é pública
    assert client.get("/api/buracos").status_code == 200


def test_dedup_e_confirmacao_coletiva(client):
    a1 = _auth(client, "u1@b.com")
    a2 = _auth(client, "u2@b.com")
    a3 = _auth(client, "u3@b.com")
    ponto = {"lat": -23.6639, "lon": -46.5383, "municipio": "Santo André", "uf": "SP"}
    perto = {"lat": -23.66397, "lon": -46.53830, "municipio": "Santo André", "uf": "SP"}

    # 1º relato
    b = client.post("/api/buracos", headers=a1, json=ponto).json()
    id1 = b["id"]
    assert b["confirmacoes"] == 1 and b["status"] == "reportado"

    # ~8 m => deduplica; mas o MESMO usuário repetindo NÃO soma confirmação
    b = client.post("/api/buracos", headers=a1, json=perto).json()
    assert b["id"] == id1 and b["confirmacoes"] == 1

    # usuários DIFERENTES somam: 2ª e 3ª confirmações => "confirmado"
    b = client.post("/api/buracos", headers=a2, json=perto).json()
    assert b["id"] == id1 and b["confirmacoes"] == 2 and b["status"] == "reportado"
    b = client.post("/api/buracos", headers=a3, json=perto).json()
    assert b["id"] == id1 and b["confirmacoes"] == 3 and b["status"] == "confirmado"

    # ponto distante (São Paulo) => NÃO deduplica (novo id)
    r = client.post("/api/buracos", headers=a1, json={
        "lat": -23.5505, "lon": -46.6333, "municipio": "São Paulo", "uf": "SP",
    })
    assert r.json()["id"] != id1


def test_confirmacao_unica_por_usuario(client):
    a1 = _auth(client, "c1@b.com")
    a2 = _auth(client, "c2@b.com")
    b = client.post("/api/buracos", headers=a1, json={"lat": -23.9, "lon": -46.9}).json()

    # o criador já conta como 1ª confirmação => confirmar de novo dá 409
    assert client.post(f"/api/buracos/{b['id']}/confirmar", headers=a1).status_code == 409

    # outro usuário confirma uma vez (200), a repetição dá 409
    r = client.post(f"/api/buracos/{b['id']}/confirmar", headers=a2)
    assert r.status_code == 200 and r.json()["confirmacoes"] == 2
    assert client.post(f"/api/buracos/{b['id']}/confirmar", headers=a2).status_code == 409


def test_validacao_de_entrada(client):
    auth = _auth(client, "v@b.com")
    ok = {"lat": -23.0, "lon": -46.0}

    # lat/lon fora da faixa => 422
    assert client.post("/api/buracos", headers=auth, json={"lat": 999, "lon": -46}).status_code == 422
    assert client.post("/api/buracos", headers=auth, json={"lat": -23, "lon": -500}).status_code == 422
    # coordenada plausível mas fora do Brasil => 422 (anti-fake)
    assert client.post("/api/buracos", headers=auth, json={"lat": 40.4, "lon": -3.7}).status_code == 422   # Madri
    assert client.post("/api/buracos", headers=auth, json={"lat": -23.0, "lon": 20.0}).status_code == 422  # África
    # gravidade fora da lista fechada => 422 (bloqueia HTML injetado)
    assert client.post("/api/buracos", headers=auth, json={**ok, "gravidade": "<script>"}).status_code == 422
    # UF que não é uma das 27 => 422
    assert client.post("/api/buracos", headers=auth, json={**ok, "uf": "<x"}).status_code == 422
    # município com HTML ou gigante => 422
    assert client.post("/api/buracos", headers=auth, json={**ok, "municipio": "<img src=x>"}).status_code == 422
    assert client.post("/api/buracos", headers=auth, json={**ok, "municipio": "x" * 300}).status_code == 422

    # nome legítimo (com acento/apóstrofo) passa; UF é normalizada p/ maiúsculas
    r = client.post("/api/buracos", headers=auth,
                    json={**ok, "municipio": "Santa Bárbara d'Oeste", "uf": "sp"})
    assert r.status_code == 200
    assert r.json()["uf"] == "SP" and r.json()["municipio"] == "Santa Bárbara d'Oeste"


def test_relato_novo_reabre_consertado(client):
    a1 = _auth(client, "r1@b.com")
    a2 = _auth(client, "r2@b.com")
    ponto = {"lat": -23.95, "lon": -46.95}

    b = client.post("/api/buracos", headers=a1, json=ponto).json()
    client.post(f"/api/buracos/{b['id']}/consertado", headers=a1)

    # relato novo no mesmo lugar => o buraco REABRE (novo ciclo de confirmação)
    r = client.post("/api/buracos", headers=a2, json=ponto).json()
    assert r["id"] == b["id"]
    assert r["status"] == "reportado" and r["consertado_em"] is None
    assert r["confirmacoes"] == 1


def test_limite_diario_de_relatos(client):
    """Anti-flood: no máximo 10 buracos NOVOS por usuário a cada 24 h."""
    auth = _auth(client, "flood@b.com")
    for i in range(10):   # pontos afastados entre si (não deduplicam)
        r = client.post("/api/buracos", headers=auth, json={"lat": -23.0 - i * 0.01, "lon": -46.0})
        assert r.status_code == 200, r.text
    r = client.post("/api/buracos", headers=auth, json={"lat": -24.5, "lon": -47.5})
    assert r.status_code == 429
    # confirmação de buraco existente segue permitida (não é relato novo)
    outro = _auth(client, "flood2@b.com")
    r = client.post("/api/buracos", headers=outro, json={"lat": -23.0, "lon": -46.0})
    assert r.status_code == 200 and r.json()["confirmacoes"] == 2


def test_contestacao_comunitaria(client):
    """Anti-fake: 3 votos "não existe" ocultam buraco não confirmado (sem apagar)."""
    a1 = _auth(client, "f1@b.com")
    a2 = _auth(client, "f2@b.com")
    a3 = _auth(client, "f3@b.com")
    b = client.post("/api/buracos", headers=a1, json={"lat": -22.5, "lon": -45.5}).json()

    # 1 voto por usuário; repetir dá 409; 1 voto ainda não oculta
    assert client.post(f"/api/buracos/{b['id']}/contestar", headers=a2).status_code == 200
    assert client.post(f"/api/buracos/{b['id']}/contestar", headers=a2).status_code == 409
    assert any(x["id"] == b["id"] for x in client.get("/api/buracos").json())

    # o próprio autor pode contestar ("enviei errado"); 3º voto oculta do mapa
    assert client.post(f"/api/buracos/{b['id']}/contestar", headers=a3).status_code == 200
    assert client.post(f"/api/buracos/{b['id']}/contestar", headers=a1).status_code == 200
    assert not any(x["id"] == b["id"] for x in client.get("/api/buracos").json())

    # nada foi apagado do banco
    from sqlmodel import Session
    import database, models
    with Session(database.engine) as s:
        oculto = s.get(models.Buraco, b["id"])
        assert oculto is not None and oculto.contestacoes == 3

    # buraco confirmado (3 usuários) não pode ser contestado
    ponto2 = {"lat": -22.6, "lon": -45.6}
    b2 = client.post("/api/buracos", headers=a1, json=ponto2).json()
    client.post("/api/buracos", headers=a2, json=ponto2)
    client.post("/api/buracos", headers=a3, json=ponto2)
    r = client.post(f"/api/buracos/{b2['id']}/contestar", headers=_auth(client, "f4@b.com"))
    assert r.status_code == 400


def test_datas_serializadas_em_utc(client):
    auth = _auth(client, "d@b.com")
    client.post("/api/buracos", headers=auth, json={"lat": -23.1, "lon": -46.1})
    b = client.get("/api/buracos").json()[0]
    # sem o "Z" o navegador leria a data como hora local (filtro de período errado)
    assert b["criado_em"].endswith("Z")
    assert b["atualizado_em"].endswith("Z")


def test_estatisticas_normaliza_por_populacao(client):
    auth = _auth(client, "e@b.com")
    client.post("/api/buracos", headers=auth, json={
        "lat": -23.6639, "lon": -46.5383, "municipio": "Santo André", "uf": "SP",
    })

    r = client.get("/api/estatisticas")
    dados = r.json()
    assert dados["total"] == 1
    sa = next(x for x in dados["por_municipio"] if x["municipio"] == "Santo André")
    assert sa["populacao"] == POP_FAKE[("santo andre", "SP")]
    # 1 buraco / 748919 hab * 100k ≈ 0,1
    assert sa["por_100k"] == round(1 / 748919 * 100_000, 1)


# --------------------- camada IBGE isolada (parsing + cache) ---------------------
class _FakeResp:
    """Imita o objeto de resposta do httpx só com o que o módulo usa."""
    def __init__(self, dados):
        self._dados = dados

    def raise_for_status(self):
        pass

    def json(self):
        return self._dados


def test_ibge_parsing_e_cache_em_disco(monkeypatch, tmp_path):
    import ibge

    # Payload no formato da API SIDRA: [cabeçalho, ...municípios].
    payload = [
        {"D1N": "Município (Código)", "V": "Valor"},                 # cabeçalho
        {"D1N": "São Paulo - SP", "V": "11451245"},
        {"D1N": "Santo André - SP", "V": "748919"},
        {"D1N": "Linha inválida sem traço", "V": "x"},               # ignorada
    ]
    monkeypatch.setattr(ibge.httpx, "get", lambda *a, **k: _FakeResp(payload))
    monkeypatch.setattr(ibge, "_ARQUIVO_CACHE", tmp_path / "pop.json")
    ibge._cache.clear()

    # força baixar da "API" mockada
    assert ibge.carregar_populacao(forcar=True) == 2
    assert ibge.populacao("São Paulo", "SP") == 11451245
    assert ibge.populacao("Santo André", "SP") == 748919          # casa com acento
    assert ibge.populacao("Cidade Inexistente", "SP") is None

    # o cache em disco foi gravado e recarrega sem rede
    assert (tmp_path / "pop.json").exists()
    ibge._cache.clear()
    assert ibge._carregar_cache_disco() is True
    assert ibge.populacao("Sao Paulo", "SP") == 11451245          # casa sem acento


# --------------------- camada de renda (/api/renda) ---------------------
def test_api_renda(client, monkeypatch):
    import renda
    monkeypatch.setattr(renda, "_cache", {
        "3550308": {"nome": "São Paulo", "uf": "SP", "renda": 1500.0},
        "3547809": {"nome": "Santo André", "uf": "SP", "renda": 1720.0},
    })
    r = client.get("/api/renda")
    assert r.status_code == 200
    j = r.json()
    assert j["ok"] is True and j["n"] == 2
    assert j["dados"]["3550308"] == 1500.0 and j["dados"]["3547809"] == 1720.0


def test_renda_num_conversao():
    """_num aceita ponto decimal, vírgula decimal e milhar; lixo vira None."""
    import renda
    assert renda._num("767.02") == 767.02
    assert renda._num("767,02") == 767.02
    assert renda._num("1.234,56") == 1234.56
    assert renda._num("...") is None and renda._num("-") is None and renda._num(None) is None


# --------------------- marcar consertado (ação simples) ---------------------
def test_marcar_consertado(client):
    auth = _auth(client, "m@b.com")
    b = client.post("/api/buracos", headers=auth, json={"lat": -23.66, "lon": -46.53,
                    "municipio": "Santo André", "uf": "SP"}).json()
    r = client.post(f"/api/buracos/{b['id']}/consertado", headers=auth).json()
    assert r["status"] == "consertado"
    d = client.get("/api/estatisticas").json()
    assert d["consertados"] == 1
    sa = next(x for x in d["por_municipio"] if x["municipio"] == "Santo André")
    assert sa["buracos"] == 1 and "renda" in sa


# --------------------- expiração ~6 meses sem confirmação ---------------------
def test_expiracao_por_inatividade(client):
    from datetime import datetime, timezone, timedelta
    from sqlmodel import Session
    import database, models
    auth = _auth(client, "x@b.com")
    b = client.post("/api/buracos", headers=auth, json={"lat": -23.7, "lon": -46.7}).json()
    assert any(x["id"] == b["id"] for x in client.get("/api/buracos").json())   # aparece novo
    # envelhece a última atividade para 200 dias atrás
    with Session(database.engine) as s:
        obj = s.get(models.Buraco, b["id"])
        obj.atualizado_em = datetime.now(timezone.utc) - timedelta(days=200)
        s.add(obj); s.commit()
    assert not any(x["id"] == b["id"] for x in client.get("/api/buracos").json())   # some
