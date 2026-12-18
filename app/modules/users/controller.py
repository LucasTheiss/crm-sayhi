from typing import Annotated
from app.core.auth import access_token, check_own_company, is_superadmin, get_current_user, require_admin
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.modules.companies.model import Company
from app.modules.users.model import User
from app.modules.users.view import LoginBody, TokenView, UserCreate, UserUpdate, UserView

controller = APIRouter()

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
    check_own_company(current, body.company_id)
    # apenas superadmins consegueriam tentar cadastrar com empresa que não existe
    if is_superadmin(current):
        if (db.get(Company, body.company_id == None)):
            raise HTTPException(status_code=404, detail="Empresa não encontrada")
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
    return TokenView(access_token=access_token(user.id))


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
    current: Annotated[User, Depends(get_current_user)],
) -> None:
    user = _get_or_404(db, user_id)
    check_own_company(current, user.company_id)
    db.delete(user)
    db.commit()
