import sys
from getpass import getpass

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.modules.users.model import User

ROLE = "admin"  # varchar(5): "superadmin" não cabe sem ampliar users.role


def main() -> None:
    email = input("Email: ").strip().lower()
    name = input("Nome: ").strip()
    password = getpass("Senha: ")
    if len(password) < 8:
        sys.exit("Senha precisa de pelo menos 8 caracteres")

    engine = create_engine(settings.database_url)
    with Session(engine) as db:
        if db.scalar(select(User).where(User.email == email)) is not None:
            sys.exit("E-mail já cadastrado")
        user = User(name=name, email=email, company_id=None, role=ROLE)
        user.set_password(password)
        db.add(user)
        db.commit()
        print(f"Superadmin criado: id={user.id} email={user.email}")


if __name__ == "__main__":
    main()
