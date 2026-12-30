import re

from sqlalchemy import ColumnElement, and_, or_

from app.core.search import digits, has, has_all, split_words
from app.modules.contacts.model import Contact


def search_contacts(search: str) -> list[ColumnElement[bool]]:
    words = split_words(search)
    if not words:
        return []
    found = and_(
        or_(has(Contact.name, words[0]), has(Contact.email, words[0])),
        has_all(words[1:], Contact.name, Contact.email),
    )
    # \u202a a \u202e são invisíveis: os Contatos do Mac e do iPhone põem em volta do número copiado
    number = re.sub(r"[\s()+.\u202a-\u202e-]", "", search)
    if number.isdecimal():
        if len(number) in (12, 13):  # com DDD são 10 ou 11: o que passa disso é o 55 do Brasil
            number = number.removeprefix("55")
        found = or_(found, digits(Contact.phone).contains(number))
    return [found]
