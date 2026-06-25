"""
Autenticação: hashing de senha com bcrypt e emissão/validação de tokens JWT.

Em produção:
  - leia SECRET_KEY de uma variável de ambiente (os.environ) e NUNCA a versione;
  - sirva tudo sob HTTPS (obrigatório, inclusive para a Geolocation API do site).
"""
import os
from datetime import datetime, timedelta, timezone

from jose import jwt, JWTError
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlmodel import Session

from database import get_session
from models import Usuario

_CHAVE_PLACEHOLDER = "troque-esta-chave-em-producao-por-uma-aleatoria"
SECRET_KEY = os.environ.get("SECRET_KEY", _CHAVE_PLACEHOLDER)
ALGORITMO = "HS256"
EXPIRA_MINUTOS = 60 * 24 * 7   # 7 dias

# Em produção a chave DEVE vir do ambiente. Se ainda estiver no placeholder,
# qualquer pessoa que conheça o valor consegue forjar tokens — então avisamos
# alto e claro no arranque. Gere uma com:  python -c "import secrets;print(secrets.token_urlsafe(64))"
if SECRET_KEY == _CHAVE_PLACEHOLDER:
    print("[SEGURANÇA] SECRET_KEY usando valor PLACEHOLDER. Defina a variável "
          "de ambiente SECRET_KEY antes de ir para produção.")

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Diz ao FastAPI onde o cliente obtém o token (rota de login). Habilita também
# o botão "Authorize" na documentação automática em /docs.
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/login")


def hash_senha(senha: str) -> str:
    return pwd.hash(senha)


def conferir_senha(senha: str, senha_hash: str) -> bool:
    return pwd.verify(senha, senha_hash)


def criar_token(user_id: int) -> str:
    """Gera um JWT assinado com o id do usuário e prazo de validade."""
    payload = {"sub": str(user_id), "exp": datetime.now(timezone.utc) + timedelta(minutes=EXPIRA_MINUTOS)}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITMO)


def usuario_atual(token: str = Depends(oauth2), session: Session = Depends(get_session)) -> Usuario:
    """Dependência que valida o token e devolve o usuário autenticado."""
    erro = HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessão inválida ou expirada")
    try:
        dados = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITMO])
        user_id = int(dados["sub"])
    except (JWTError, KeyError, ValueError):
        raise erro
    usuario = session.get(Usuario, user_id)
    if usuario is None:
        raise erro
    return usuario
