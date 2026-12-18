from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.modules.users.model import User
from app.modules.users.view import LoginBody, TokenView, UserCreate, UserUpdate, UserView

controller = APIRouter()
_bearer = HTTPBearer(auto_error=False)


def _access_token(user_id: int) -> str:
    return jwt.encode({"sub": str(user_id)}, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    # shortcut: token only proves the user exists, add roles when profiles differ.
    if credentials is None:
        raise HTTPException(status_code=401, detail="Não autenticado")
    try:
        payload = jwt.decode(
            credentials.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Token inválido") from None
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=401, detail="Token inválido")
    return user

def require_admin(current: Annotated[User, Depends(get_current_user)]) -> User:
    if current.role != "admin":
        raise HTTPException(status_code=403, detail="Sem permissão")
    return current

def require_superadmin(current: Annotated[User, Depends(get_current_user)]) -> User:
    if current.role != "admin" or current.company_id is not None:
        raise HTTPException(status_code=403, detail="Sem permissão")
    return current

def _get_or_404(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Usuário não encontrado")
    return user


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="E-mail já cadastrado") from None

@controller.post("", response_model=UserView, status_code=201)
def create_user(
    body: UserCreate, 
    db: Annotated[Session, Depends(get_db)], 
    current: Annotated[User, Depends(require_admin)]
    ) -> User:
    
    if current.company_id != body.company_id and current.company_id is not None:
        raise HTTPException(status_code=405, detail="Sem permissão")
    user = User(name=body.name, email=body.email, company_id=body.company_id)
    user.set_password(body.password)
    db.add(user)
    _commit(db)
    db.refresh(user)
    return user


@controller.post("/login", response_model=TokenView)
def login(body: LoginBody, db: Annotated[Session, Depends(get_db)]) -> TokenView:
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not user.verify_password(body.password):
        raise HTTPException(status_code=401, detail="E-mail ou senha inválidos")
    return TokenView(access_token=_access_token(user.id))


@controller.get("/me", response_model=UserView)
def me(current: Annotated[User, Depends(get_current_user)]) -> User:
    return current


@controller.get("", response_model=list[UserView])
def list_users(
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> list[User]:
    return list(db.scalars(select(User).order_by(User.id)))


@controller.get("/{user_id}", response_model=UserView)
def get_user(
    user_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> User:
    return _get_or_404(db, user_id)


@controller.patch("/{user_id}", response_model=UserView)
def update_user(
    user_id: int,
    body: UserUpdate,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> User:
    user = _get_or_404(db, user_id)
    if body.name is not None:
        user.name = body.name
    if body.email is not None:
        user.email = body.email
    if body.password is not None:
        user.set_password(body.password)
    _commit(db)
    db.refresh(user)
    return user


@controller.delete("/{user_id}", status_code=204)
def delete_user(
    user_id: int,
    db: Annotated[Session, Depends(get_db)],
    _: Annotated[User, Depends(get_current_user)],
) -> None:
    db.delete(_get_or_404(db, user_id))
    db.commit()
