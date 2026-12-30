import secrets
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.rate_limit import check_rate_limit
from app.modules.users.enums import TokenType
from app.modules.users.model import User, UserToken

TOKEN_TTL = timedelta(hours=1)


def _hash(token: str) -> str:
    # sha256 basta: o token já tem 256 bits aleatórios, não é senha escolhida por gente
    return sha256(token.encode()).hexdigest()


def revoke_tokens(db: Session, user: User, type: TokenType | None = None) -> None:
    query = update(UserToken).where(UserToken.user_id == user.id, UserToken.used_at.is_(None))
    if type is not None:
        query = query.where(UserToken.type == type)
    db.execute(query.values(used_at=datetime.now(UTC)))


def issue_token(db: Session, user: User, type: TokenType, new_email: str | None = None) -> str:
    revoke_tokens(db, user, type)
    token = secrets.token_urlsafe(32)
    db.add(
        UserToken(
            user_id=user.id,
            type=type,
            token_hash=_hash(token),
            new_email=new_email,
            expires_at=datetime.now(UTC) + TOKEN_TTL,
        )
    )
    return token


def consume_token(db: Session, token: str, type: TokenType) -> UserToken:
    # trava a pessoa antes do link, a ordem de PATCH e DELETE /users: ao contrário dá deadlock
    owner = select(User.id).join(UserToken).where(UserToken.token_hash == _hash(token))
    db.execute(owner.with_for_update(of=User, key_share=True))
    now = datetime.now(UTC)
    # um UPDATE só: dois pedidos ao mesmo tempo não usam o mesmo token
    used: UserToken | None = db.scalar(
        update(UserToken)
        .where(
            UserToken.token_hash == _hash(token),
            UserToken.type == type,
            UserToken.used_at.is_(None),
            UserToken.expires_at > now,
        )
        .values(used_at=now)
        .returning(UserToken)
    )
    if used is None:
        raise HTTPException(status_code=400, detail="Link inválido ou expirado, peça outro")
    return used


def assert_active(user: User) -> None:
    if not user.is_active:
        raise HTTPException(
            status_code=403, detail="Conta desativada, fale com o administrador da empresa"
        )


def confirm_current_password(user: User, password: str | None) -> None:
    if password is None:
        raise HTTPException(status_code=400, detail="Informe a senha atual")
    # sem limite, quem roubou um token testaria senhas até acertar
    check_rate_limit(f"current-password:{user.id}", 10)
    if not user.verify_password(password):
        raise HTTPException(status_code=400, detail="Senha atual incorreta")


def change_password(db: Session, user: User, password: str) -> None:
    user.set_password(password)
    revoke_tokens(db, user)


def change_email(db: Session, user: User, email: str) -> None:
    user.email = email
    revoke_tokens(db, user)
