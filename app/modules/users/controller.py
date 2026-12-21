from typing import Annotated, cast

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import (
    access_token,
    check_own_company,
    get_current_user,
    is_superadmin,
    require_admin,
)
from app.core.database import get_db
from app.core.shared_db import commit_or_409, get_company_scoped, list_company_scoped
from app.modules.companies.model import Company
from app.modules.users.model import User
from app.modules.users.view import LoginBody, TokenView, UserCreate, UserUpdate, UserView

controller = APIRouter()
integrity_detail: str = "E-mail já cadastrado"

@controller.post("", response_model=UserView, status_code=201)
def create_user(
    body: UserCreate, 
    db: Annotated[Session, Depends(get_db)], 
    current: Annotated[User, Depends(require_admin)]
    ) -> User:
    check_own_company(current, body.company_id)
    # apenas superadmins consegueriam tentar cadastrar com empresa que não existe
    if is_superadmin(current):
        if (db.get(Company, body.company_id) is None):
            raise HTTPException(status_code=404, detail="Empresa não encontrada")
    user = User(name=body.name, email=body.email, password=body.password, company_id=body.company_id)
    db.add(user)
    commit_or_409(db, integrity_detail)
    db.refresh(user)
    return user


@controller.post("/login", response_model=TokenView)
def login(body: LoginBody, db: Annotated[Session, Depends(get_db)]) -> TokenView:
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not user.verify_password(body.password):
        raise HTTPException(status_code=401, detail="E-mail ou senha inválidos")
    return TokenView(access_token=access_token(user.id))


@controller.get("/me", response_model=UserView)
def me(current: Annotated[User, Depends(get_current_user)]) -> User:
    return current


@controller.get("", response_model=list[UserView])
def list_users(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    company_id: int | None = None
) -> list[User]:
    return list_company_scoped(db, current, User, company_id)


@controller.get("/{user_id}", response_model=UserView)
def get_user(
    user_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> User:
    return get_company_scoped(db, current, User, user_id)


ALL_USER_FIELDS = frozenset({"name", "email", "password", "role"})


def _allowed_user_fields(current: User, target: User) -> frozenset[str]:
    if is_superadmin(current):
        return ALL_USER_FIELDS
    if current.id == target.id:
        return frozenset({"email", "password"})
    if current.role == "admin":
        return frozenset({"email"})
    raise HTTPException(status_code=403, detail="Sem permissão para editar este usuário")


@controller.patch("/{user_id}", response_model=UserView)
def update_user(
    user_id: int,
    body: UserUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> User:
    user = get_company_scoped(db, current, User, user_id)
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if not set(changes) <= _allowed_user_fields(current, user):
        raise HTTPException(status_code=403, detail="Campo não permitido para este usuário")
    password = changes.pop("password", None)
    for field, value in changes.items():
        setattr(user, field, value)
    if password is not None:
        user.set_password(password)
    commit_or_409(db, integrity_detail)
    db.refresh(user)
    return user


@controller.delete("/{user_id}", status_code=204)
def delete_user(
    user_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> None:
    user = get_company_scoped(db, current, User, user_id)
    if user.role == "admin" and not is_superadmin(current):
        raise HTTPException(status_code=403, detail="Sem permissão para excluir admins, solicite ao suporte")
    db.delete(user)
    commit_or_409(db, "Erro de integridade dos dados, valide dependências")
