"""
Modelos de dados (SQLModel = SQLAlchemy + Pydantic numa classe só).

IMPORTANTE — privacidade: repare que NÃO existe nenhum campo de imagem ou
caminho de foto. O sistema é projetado para que a foto jamais chegue ao
servidor: o navegador extrai a coordenada e descarta a imagem localmente.
O backend só conhece latitude, longitude e o município.
"""
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import field_serializer, field_validator, model_validator
from sqlmodel import SQLModel, Field


def _agora_utc() -> datetime:
    """Horário atual em UTC (timezone-aware)."""
    return datetime.now(timezone.utc)


# As 27 unidades federativas — usadas para validar a UF dos relatos.
UFS = {
    "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO", "MA", "MT", "MS",
    "MG", "PA", "PB", "PR", "PE", "PI", "RJ", "RN", "RS", "RO", "RR", "SC",
    "SP", "SE", "TO",
}


class Usuario(SQLModel, table=True):
    """Pessoa cadastrada que pode reportar buracos."""
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    senha_hash: str
    criado_em: datetime = Field(default_factory=_agora_utc)


class Buraco(SQLModel, table=True):
    """Um buraco reportado em via pública."""
    id: Optional[int] = Field(default=None, primary_key=True)
    lat: float
    lon: float
    municipio: Optional[str] = Field(default=None, index=True)
    uf: Optional[str] = Field(default=None, index=True)
    gravidade: str = Field(default="nao_informado")   # pequeno|médio|grande|nao_informado
    status: str = Field(default="reportado")          # reportado|confirmado|consertado
    confirmacoes: int = Field(default=1)              # votos da comunidade (1 = o próprio relato)
    contestacoes: int = Field(default=0)              # votos "não existe" (anti-fake)
    user_id: int = Field(foreign_key="usuario.id")
    criado_em: datetime = Field(default_factory=_agora_utc)
    atualizado_em: datetime = Field(default_factory=_agora_utc)  # última atividade (nova confirmação)
    consertado_em: Optional[datetime] = Field(default=None)      # quando virou "consertado"

    @field_serializer("criado_em", "atualizado_em", "consertado_em", when_used="json")
    def _serializar_utc(self, dt: Optional[datetime]):
        """
        Gravamos tudo em UTC, mas o SQLite devolve datetimes "naive" (sem fuso).
        Sem este serializer o JSON sairia sem o "Z" e o navegador interpretaria
        a data como hora LOCAL, desviando o filtro de período do mapa em horas.
        """
        if dt is None:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.isoformat().replace("+00:00", "Z")


class Confirmacao(SQLModel, table=True):
    """
    Quem confirmou cada buraco — no máximo 1 confirmação por usuário por buraco
    (a chave primária composta garante). O criador do relato conta como a 1ª;
    isso impede que uma pessoa sozinha leve o buraco a "confirmado".
    """
    buraco_id: int = Field(foreign_key="buraco.id", primary_key=True)
    user_id: int = Field(foreign_key="usuario.id", primary_key=True)
    criado_em: datetime = Field(default_factory=_agora_utc)


class Contestacao(SQLModel, table=True):
    """
    Quem contestou ("não existe buraco aqui") — no máximo 1 voto por usuário
    por buraco. 3+ contestações em um buraco ainda não confirmado o tiram do
    mapa (nada é apagado). É o espelho da confirmação: a comunidade valida e
    a comunidade também limpa os relatos falsos ou equivocados.
    """
    buraco_id: int = Field(foreign_key="buraco.id", primary_key=True)
    user_id: int = Field(foreign_key="usuario.id", primary_key=True)
    criado_em: datetime = Field(default_factory=_agora_utc)


# --------- esquemas de entrada (o que a API aceita receber) ---------
class UsuarioCriar(SQLModel):
    email: str
    senha: str


class BuracoCriar(SQLModel):
    """
    Nenhum campo de foto — só localização e gravidade opcional.

    Tudo o que chega aqui é dado NÃO CONFIÁVEL e acaba no mapa de todo mundo:
    lat/lon têm faixa validada, gravidade é lista fechada, a UF precisa ser uma
    das 27 e o município tem tamanho limitado e não aceita '<' ou '>' (defesa
    extra contra XSS; o frontend também escapa tudo antes de renderizar).
    """
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    municipio: Optional[str] = Field(default=None, max_length=120)
    uf: Optional[str] = Field(default=None, max_length=2)
    gravidade: Literal["pequeno", "médio", "grande", "nao_informado"] = "nao_informado"

    @field_validator("municipio")
    @classmethod
    def _municipio_sem_html(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        if "<" in v or ">" in v:
            raise ValueError("município não pode conter '<' ou '>'")
        return v or None

    @field_validator("uf")
    @classmethod
    def _uf_conhecida(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return v
        v = v.strip().upper()
        if v not in UFS:
            raise ValueError("UF inválida")
        return v

    @model_validator(mode="after")
    def _dentro_do_brasil(self):
        """Caixa aproximada do território brasileiro (inclui ilhas oceânicas).
        Barra coordenadas plausíveis mas fora do país (anti-fake barato)."""
        if not (-34.5 <= self.lat <= 5.8 and -74.5 <= self.lon <= -28.0):
            raise ValueError("coordenada fora do Brasil")
        return self
