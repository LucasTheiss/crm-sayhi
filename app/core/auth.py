from datetime import UTC, datetime, timedelta
from hashlib import sha256
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.modules.users.model import User

_bearer = HTTPBearer(auto_error=False)
TOKEN_TTL = timedelta(hours=12)
# com __Host-, o navegador não deixa um subdomínio irmão gravar outro cookie de mesmo nome
SESSION_COOKIE = "__Host-session"


def _password_mark(user: User) -> str:
    # muda a cada troca de senha, então derruba os tokens emitidos antes dela
    return sha256(user.password_hash.encode()).hexdigest()[:16]


def access_token(user: User) -> str:
    payload = {
        "sub": str(user.id),
        "pwd": _password_mark(user),
        "active": user.is_active,
        "exp": datetime.now(UTC) + TOKEN_TTL,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


# request.cookies apara o nome: "\xa0__Host-session", que o irmão consegue gravar, viraria o nosso
def _session_token(request: Request) -> str | None:
    pairs = (pair.partition("=") for pair in request.headers.get("cookie", "").split("; "))
    return next((value for name, _, value in pairs if name == SESSION_COOKIE), None)


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    # shortcut: token only proves the user exists, add roles when profiles differ.
    # integração manda o token no cabeçalho, e o cookie nem é lido; o navegador só manda o cookie
    token = credentials.credentials if credentials else _session_token(request)
    if token is None:
        raise HTTPException(status_code=401, detail="Não autenticado")
    # o cookie vai sozinho, até em pedido disparado por outro site: com ele, só a nossa tela grava
    if (
        credentials is None
        and request.method != "GET"
        and request.headers.get("origin") != settings.app_url
    ):
        raise HTTPException(
            status_code=403, detail=f"Gravação recusada, abra o CRM por {settings.app_url}"
        )
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp"]},
        )
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Token inválido") from None
    user = db.get(User, user_id)
    # compara com o banco a cada pedido: trocar a senha ou desativar derruba a sessão aberta
    if (
        user is None
        or payload.get("pwd") != _password_mark(user)
        or not (payload.get("active") and user.is_active)
    ):
        raise HTTPException(status_code=401, detail="Token inválido")
    db.info["author_id"] = user.id  # o autor dos eventos que esta sessão gravar no histórico
    return user


def require_admin(current: Annotated[User, Depends(get_current_user)]) -> User:
    if current.role != "admin":
        raise HTTPException(status_code=403, detail="Sem permissão")
    return current


def require_superadmin(current: Annotated[User, Depends(get_current_user)]) -> User:
    if not is_superadmin(current):
        raise HTTPException(status_code=403, detail="Sem permissão")
    return current


def is_superadmin(current: User) -> bool:
    return current.role == "admin" and current.company_id is None


def assert_company_access(current: User, target: int) -> None:
    if not is_superadmin(current) and current.company_id != target:
        raise HTTPException(status_code=404, detail="Registro não encontrado")
