"""
Configuração do banco de dados.

Usamos SQLite por simplicidade: é um único arquivo (buracos.db), não exige
instalar nem rodar um servidor de banco. Para produção/escala, basta trocar a
DATABASE_URL por um PostgreSQL (idealmente com a extensão PostGIS, que traria
buscas espaciais nativas — aqui fazemos a deduplicação por cálculo de distância
em Python, o que é suficiente para o volume inicial).
"""
from sqlmodel import SQLModel, create_engine, Session

DATABASE_URL = "sqlite:///./buracos.db"

# check_same_thread=False é necessário para o SQLite cooperar com o FastAPI,
# que pode atender requisições em threads diferentes.
engine = create_engine(
    DATABASE_URL,
    echo=False,
    connect_args={"check_same_thread": False},
)


def criar_tabelas() -> None:
    """Cria as tabelas na primeira execução (idempotente)."""
    SQLModel.metadata.create_all(engine)


def get_session():
    """Dependência do FastAPI: entrega uma sessão de banco por requisição."""
    with Session(engine) as session:
        yield session
