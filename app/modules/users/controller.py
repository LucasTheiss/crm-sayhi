from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import (
    SESSION_COOKIE,
    TOKEN_TTL,
    access_token,
    assert_company_access,
    get_current_user,
    is_superadmin,
    require_admin,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.email import send_email
from app.core.rate_limit import check_rate_limit, client_ip, limit_by_ip, limit_by_user
from app.core.shared_db import (
    Page,
    commit_or_409,
    get_company_scoped,
    get_or_404,
    list_company_scoped,
)
from app.modules.companies.model import Company
from app.modules.users.enums import TokenType
from app.modules.users.model import UNKNOWN_USER_HASH, User
from app.modules.users.service import (
    assert_active,
    change_email,
    change_password,
    confirm_current_password,
    consume_token,
    issue_token,
    revoke_tokens,
)
from app.modules.users.view import (
    EmailChangeConfirm,
    EmailChangeRequest,
    ForgotPassword,
    LoginBody,
    MessageView,
    ResetPassword,
    TokenView,
    UserCreate,
    UserUpdate,
    UserView,
)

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
    return user


@controller.post(
    "/login",
    response_model=TokenView,
    dependencies=[limit_by_ip("login", 100)],  # uma senha testada em muitas contas
)
def login(
    body: LoginBody,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> TokenView:
    # muitas senhas numa conta
    check_rate_limit(f"login:{client_ip(request)}:{body.email}", 10)
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None:
        user = User(password_hash=UNKNOWN_USER_HASH)
    if not user.verify_password(body.password):
        raise HTTPException(status_code=401, detail="E-mail ou senha inválidos")
    assert_active(user)  # depois da senha: quem erra não descobre que a conta existe
    token = access_token(user)
    response.headers["Cache-Control"] = "no-store"  # o token também vai no corpo
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(TOKEN_TTL.total_seconds()),
        httponly=True,  # nenhum script lê
        secure=True,  # só em HTTPS (e em localhost)
        samesite="strict",  # não vai em pedido de outro site
    )
    return TokenView(access_token=token)


@controller.post("/logout", status_code=204)
def logout(response: Response, _: Annotated[User, Depends(get_current_user)]) -> None:
    # sem Secure, o navegador recusa mexer num cookie __Host-, e a sessão seguiria aberta
    response.delete_cookie(SESSION_COOKIE, secure=True)


def _send_reset_link(db: Session, email: str) -> None:
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active:
        return
    token = issue_token(db, user, TokenType.PASSWORD_RESET)
    db.commit()  # sem commit_or_409: a resposta já saiu
    # O token vai depois do #: o navegador não manda essa parte ao servidor, nem ao log dele.
    send_email(
        user.email,
        "Redefinir senha",
        "Para criar uma nova senha, abra o link em até 1 hora:\n\n"
        f"{settings.app_url}/reset-password#token={token}\n\n"
        "Se você não pediu, ignore este e-mail.",
    )


@controller.post(
    "/forgot-password", response_model=MessageView, dependencies=[limit_by_ip("forgot", 20)]
)
def forgot_password(
    body: ForgotPassword,
    background: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
) -> MessageView:
    check_rate_limit(f"forgot:{body.email}", 5)
    # Procurar o e-mail só depois da resposta: antes, o tempo revelaria quem tem conta.
    background.add_task(_send_reset_link, db, body.email)
    return MessageView(detail="Se o e-mail estiver cadastrado, enviaremos o link em instantes")


@controller.post("/reset-password", status_code=204, dependencies=[limit_by_ip("reset", 20)])
def reset_password(body: ResetPassword, db: Annotated[Session, Depends(get_db)]) -> None:
    used = consume_token(db, body.token, TokenType.PASSWORD_RESET)
    user = get_or_404(db, User, used.user_id)
    assert_active(user)  # o link pode ter saído no mesmo instante da desativação
    change_password(db, user, body.password)
    commit_or_409(db, "Não foi possível trocar a senha, tente de novo")


@controller.get("/me", response_model=UserView)
def me(current: Annotated[User, Depends(get_current_user)]) -> User:
    return current


@controller.post(
    "/me/email/change-request",
    response_model=MessageView,
    dependencies=[limit_by_user("email-change", 5)],
)
def request_email_change(
    body: EmailChangeRequest,
    background: BackgroundTasks,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> MessageView:
    confirm_current_password(current, body.current_password)
    if db.scalar(select(User.id).where(User.email == body.email)) is not None:
        raise HTTPException(status_code=409, detail=integrity_detail)
    token = issue_token(db, current, TokenType.EMAIL_CHANGE, new_email=body.email)
    commit_or_409(db, "Não foi possível gerar o link, tente de novo")
    background.add_task(
        send_email,
        body.email,
        "Confirmar novo e-mail",
        "Para confirmar este e-mail na sua conta, abra o link em até 1 hora:\n\n"
        f"{settings.app_url}/confirm-email#token={token}\n\n"
        "Se você não pediu, ignore este e-mail.",
    )
    return MessageView(detail="Enviamos um link de confirmação para o novo e-mail")


@controller.post(
    "/me/email/confirm",
    response_model=UserView,
    dependencies=[limit_by_user("email-confirm", 20)],
)
def confirm_email_change(
    body: EmailChangeConfirm,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> User:
    used = consume_token(db, body.token, TokenType.EMAIL_CHANGE)
    if used.user_id != current.id or used.new_email is None:
        raise HTTPException(status_code=400, detail="Link de outra conta, entre com a conta certa")
    change_email(db, current, used.new_email)
    commit_or_409(db, integrity_detail)
    return current


@controller.get("", response_model=list[UserView])
def list_users(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    company_id: int | None = None,
) -> list[User]:
    return list_company_scoped(db, current, User, page, company_id)


@controller.get("/{user_id}", response_model=UserView)
def get_user(
    user_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> User:
    return get_company_scoped(db, current, User, user_id)


ALL_USER_FIELDS = frozenset({"name", "email", "password", "role", "is_active"})


def _allowed_user_fields(current: User, target: User) -> frozenset[str]:
    if is_superadmin(current):
        return ALL_USER_FIELDS
    if current.id == target.id:
        return frozenset({"password"})  # e-mail só por /me/email/change-request
    if current.role == "admin":
        # admin não desativa outro admin, igual a excluir
        return frozenset({"name"} if target.role == "admin" else {"name", "is_active"})
    raise HTTPException(status_code=403, detail="Sem permissão para editar este usuário")


@controller.patch("/{user_id}", response_model=UserView)
def update_user(
    user_id: int,
    body: UserUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> User:
    user = get_company_scoped(db, current, User, user_id, lock=True)
    fields = body.model_dump(exclude_unset=True, exclude={"current_password"})
    changes = {k: v for k, v in fields.items() if v is not None}
    if not set(changes) <= _allowed_user_fields(current, user):
        raise HTTPException(status_code=403, detail="Campo não permitido para este usuário")
    if current.id == user.id and changes.get("role", user.role) != user.role:
        raise HTTPException(status_code=400, detail="Você não pode mudar o próprio papel")
    if current.id == user.id and changes.get("is_active") is False:
        raise HTTPException(status_code=400, detail="Você não pode desativar a própria conta")
    if user.company_id is None and changes.get("role") == "user":
        # sem empresa, o usuário comum passaria no filtro dos superadmins
        raise HTTPException(
            status_code=400, detail="Superadmin não pode virar usuário comum, desative a conta"
        )
    if "password" in changes and current.id == user.id:
        confirm_current_password(user, body.current_password)
    password = changes.pop("password", None)
    email = changes.pop("email", None)
    for field, value in changes.items():
        setattr(user, field, value)
    if changes.get("is_active") is False:
        revoke_tokens(db, user)
    if password is not None:
        change_password(db, user, password)
    if email is not None:
        change_email(db, user, email)
    commit_or_409(db, integrity_detail)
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
    user = get_company_scoped(db, current, User, user_id, lock=True)
    if user.role == "admin" and not is_superadmin(current):
        raise HTTPException(
            status_code=403,
            detail="Sem permissão para excluir admins, entre em contato com o suporte",
        )
    # quem pede um link segura o antigo e espera o usuário: excluir sem travar os links dá deadlock
    revoke_tokens(db, user)
    db.delete(user)
    commit_or_409(db, "Usuário em uso, desative em vez de excluir")
