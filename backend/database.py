"""
Configuração do banco de dados.

Usamos SQLite por simplicidade: é um único arquivo (buracos.db), não exige
instalar nem rodar um servidor de banco. Para produção/escala, basta trocar a
DATABASE_URL por um PostgreSQL (idealmente com a extensão PostGIS, que traria
buscas espaciais nativas — aqui fazemos a deduplicação por cálculo de distância
em Python, o que é suficiente para o volume inicial).
"""
from sqlmodel import SQLModel, create_engine, Session
from sqlalchemy import text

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


def migrar() -> None:
    """
    Migrações leves e idempotentes para SQLite (sem Alembic nesta fase).
    Adiciona colunas novas a bancos já existentes, para não perder dados.
    """
    with engine.connect() as con:
        colunas = [linha[1] for linha in con.execute(text("PRAGMA table_info(buraco)"))]
        if colunas:
            if "consertado_em" not in colunas:
                con.execute(text("ALTER TABLE buraco ADD COLUMN consertado_em DATETIME"))
            if "atualizado_em" not in colunas:
                con.execute(text("ALTER TABLE buraco ADD COLUMN atualizado_em DATETIME"))
                # registros antigos: última atividade = data de criação
                con.execute(text("UPDATE buraco SET atualizado_em = criado_em WHERE atualizado_em IS NULL"))
            if "contestacoes" not in colunas:
                # votos "não existe" (anti-fake); registros antigos começam com 0
                con.execute(text("ALTER TABLE buraco ADD COLUMN contestacoes INTEGER NOT NULL DEFAULT 0"))
            con.commit()


def get_session():
    """Dependência do FastAPI: entrega uma sessão de banco por requisição."""
    with Session(engine) as session:
        yield session
