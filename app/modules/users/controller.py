from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import (
    access_token,
    assert_company_access,
    get_current_user,
    is_superadmin,
    require_admin,
)
from app.core.database import get_db
from app.core.rate_limit import check_rate_limit, client_ip
from app.core.shared_db import commit_or_409, get_company_scoped, get_or_404, list_company_scoped
from app.modules.companies.model import Company
from app.modules.users.model import UNKNOWN_USER_HASH, User
from app.modules.users.view import LoginBody, TokenView, UserCreate, UserUpdate, UserView

controller = APIRouter()
integrity_detail: str = "E-mail já cadastrado"


@controller.post("", response_model=UserView, status_code=201)
def create_user(
    body: UserCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> User:
    if body.company_id is not None:
        assert_company_access(current, body.company_id)
        get_or_404(db, Company, body.company_id)
    elif is_superadmin(current):
        raise HTTPException(status_code=400, detail="Campos faltantes na criação do usuário")
    company = current.company_id or body.company_id
    if not is_superadmin(current) and body.role == "admin":
        raise HTTPException(
            status_code=403, detail="Sem permissão para criar admins, contate o suporte"
        )
    user = User(
        name=body.name, email=body.email, password=body.password, company_id=company, role=body.role
    )
    db.add(user)
    commit_or_409(db, integrity_detail)
    db.refresh(user)
    return user


@controller.post("/login", response_model=TokenView)
def login(body: LoginBody, request: Request, db: Annotated[Session, Depends(get_db)]) -> TokenView:
    ip = client_ip(request)
    check_rate_limit(f"login:{ip}", 100)  # uma senha testada em muitas contas
    check_rate_limit(f"login:{ip}:{body.email}", 10)  # muitas senhas numa conta
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None:
        user = User(password_hash=UNKNOWN_USER_HASH)
    if not user.verify_password(body.password):
        raise HTTPException(status_code=401, detail="E-mail ou senha inválidos")
    return TokenView(access_token=access_token(user))


@controller.get("/me", response_model=UserView)
def me(current: Annotated[User, Depends(get_current_user)]) -> User:
    return current


@controller.get("", response_model=list[UserView])
def list_users(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    company_id: int | None = None,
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
        return frozenset({"name"})
    raise HTTPException(status_code=403, detail="Sem permissão para editar este usuário")


@controller.patch("/{user_id}", response_model=UserView)
def update_user(
    user_id: int,
    body: UserUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> User:
    user = get_company_scoped(db, current, User, user_id)
    fields = body.model_dump(exclude_unset=True, exclude={"current_password"})
    changes = {k: v for k, v in fields.items() if v is not None}
    if not set(changes) <= _allowed_user_fields(current, user):
        raise HTTPException(status_code=403, detail="Campo não permitido para este usuário")
    if current.id == user.id and changes.get("role", user.role) != user.role:
        raise HTTPException(status_code=400, detail="Você não pode mudar o próprio papel")
    if "password" in changes and current.id == user.id:
        if body.current_password is None:
            raise HTTPException(status_code=400, detail="Informe a senha atual")
        if not user.verify_password(body.current_password):
            raise HTTPException(status_code=400, detail="Senha atual incorreta")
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
    if current.id == user_id:
        raise HTTPException(
            status_code=400,
            detail="Você não pode excluir a própria conta, entre em contato com o suporte",
        )
    user = get_company_scoped(db, current, User, user_id)
    if user.role == "admin" and not is_superadmin(current):
        raise HTTPException(
            status_code=403,
            detail="Sem permissão para excluir admins, entre em contato com o suporte",
        )
    db.delete(user)
    commit_or_409(db, "Erro de integridade dos dados, valide dependências")
