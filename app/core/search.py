import re
from typing import Any

from sqlalchemy import ColumnElement, SQLColumnExpression, all_, func, text, true
from sqlalchemy.dialects.postgresql import array

type Text = SQLColumnExpression[Any] | str


# O índice só serve à expressão idêntica à dele. Por isso o model e a busca usam as funções daqui, e
# o que nelas é fixo vai escrito no SQL, não como parâmetro.
def _remove(characters: str, value: Text) -> ColumnElement[str]:
    return func.regexp_replace(value, text(f"'[{characters}]'"), text("''"), text("'g'"))


# "João", "JOÃO" e "joao" viram "joao": o NFD separa a letra do acento, e o acento sai
def fold(value: Text) -> ColumnElement[str]:
    return func.lower(_remove(r"\u0300-\u036f", func.normalize(value, text("NFD"))))


def digits(phone: Text) -> ColumnElement[str]:
    return _remove("^0-9", phone)


# a mais longa na frente: vai para `has`, porque é a que o índice mais ajuda
def split_words(search: str) -> list[str]:
    return sorted(search.split(), key=len, reverse=True)


def _pattern(word: str) -> ColumnElement[str]:
    return fold("%" + re.sub(r"([%_\\])", r"\\\1", word) + "%")


def has(column: Text, word: str) -> ColumnElement[bool]:
    return fold(column).like(_pattern(word))


# cada palavra em qualquer das colunas. Não usa índice, mas junta tudo num texto só por linha: com
# uma condição por palavra e por coluna, 50 palavras levariam segundos
def has_all(words: list[str], *columns: Text) -> ColumnElement[bool]:
    if not words:
        return true()
    together = fold(func.concat_ws(text("' '"), *columns))
    return together.like(all_(array([_pattern(word) for word in words])))
