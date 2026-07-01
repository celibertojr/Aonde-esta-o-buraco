"""
Modelos de dados (SQLModel = SQLAlchemy + Pydantic numa classe só).

IMPORTANTE — privacidade: repare que NÃO existe nenhum campo de imagem ou
caminho de foto. O sistema é projetado para que a foto jamais chegue ao
servidor: o navegador extrai a coordenada e descarta a imagem localmente.
O backend só conhece latitude, longitude e o município.
"""
from datetime import datetime, timezone
from typing import Optional
from sqlmodel import SQLModel, Field


def _agora_utc() -> datetime:
    """Horário atual em UTC (timezone-aware)."""
    return datetime.now(timezone.utc)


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
    gravidade: str = Field(default="nao_informado")   # opcional: pequeno|médio|grande
    status: str = Field(default="reportado")          # reportado|confirmado|consertado
    confirmacoes: int = Field(default=1)              # votos da comunidade
    user_id: int = Field(foreign_key="usuario.id")
    criado_em: datetime = Field(default_factory=_agora_utc)
    atualizado_em: datetime = Field(default_factory=_agora_utc)  # última atividade (nova confirmação)
    consertado_em: Optional[datetime] = Field(default=None)      # quando virou "consertado"


# --------- esquemas de entrada (o que a API aceita receber) ---------
class UsuarioCriar(SQLModel):
    email: str
    senha: str


class BuracoCriar(SQLModel):
    """Note: nenhum campo de foto. Só a localização e a gravidade opcional."""
    lat: float
    lon: float
    municipio: Optional[str] = None
    uf: Optional[str] = None
    gravidade: str = "nao_informado"
