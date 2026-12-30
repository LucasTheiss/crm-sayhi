from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import get_current_user, require_admin
from app.core.database import get_db
from app.core.shared_db import (
    Page,
    assert_responsible,
    commit_or_409,
    get_company_scoped,
    get_or_404,
    list_company_scoped,
    resolve_company_id,
)
from app.core.types import Search
from app.modules.contacts.model import Contact
from app.modules.contacts.service import search_contacts
from app.modules.contacts.view import ContactCreate, ContactUpdate, ContactView
from app.modules.custom_fields.service import get_with_new_values, new_values
from app.modules.users.model import User

controller = APIRouter()

duplicate_detail = "Já existe um contato com esse e-mail"
in_use_detail = "Contato em uso, troque o contato dos negócios antes de excluir"


@controller.post("", response_model=ContactView, status_code=201)
def create_contact(
    body: ContactCreate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Contact:
    company_id = resolve_company_id(db, current, body.company_id)
    assert_responsible(get_or_404(db, User, body.responsible_user_id), company_id)
    contact = Contact(
        company_id=company_id,
        custom_fields=new_values(db, Contact, company_id, body.custom_fields),
        **body.model_dump(exclude={"company_id", "custom_fields"}),
    )
    db.add(contact)
    commit_or_409(db, duplicate_detail)
    return contact


@controller.get("", response_model=list[ContactView])
def list_contacts(
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
    page: Annotated[Page, Depends()],
    company_id: int | None = None,
    search: Search = "",
) -> list[Contact]:
    return list_company_scoped(
        db, current, Contact, page, company_id, Contact.id.desc(), search=search_contacts(search)
    )


@controller.get("/{contact_id}", response_model=ContactView)
def get_contact(
    contact_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Contact:
    return get_company_scoped(db, current, Contact, contact_id)


@controller.patch("/{contact_id}", response_model=ContactView)
def update_contact(
    contact_id: int,
    body: ContactUpdate,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(get_current_user)],
) -> Contact:
    contact = get_with_new_values(db, current, Contact, contact_id, body.custom_fields)
    if body.responsible_user_id is not None:
        assert_responsible(get_or_404(db, User, body.responsible_user_id), contact.company_id)
    nullable = {"phone", "email"}
    changes = body.model_dump(exclude_unset=True, exclude={"custom_fields"})
    for field, value in changes.items():
        if value is not None or field in nullable:
            setattr(contact, field, value)
    commit_or_409(db, duplicate_detail)
    return contact


@controller.delete("/{contact_id}", status_code=204)
def delete_contact(
    contact_id: int,
    db: Annotated[Session, Depends(get_db)],
    current: Annotated[User, Depends(require_admin)],
) -> None:
    db.delete(get_company_scoped(db, current, Contact, contact_id, lock=True))
    commit_or_409(db, in_use_detail)
