from typing import Annotated

from pydantic import AfterValidator, EmailStr, StringConstraints

# tira os espaços das pontas antes de medir: nome só com espaços dá 422
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# Ana@x.com e ana@x.com são a mesma caixa: grava e compara em minúscula
Email = Annotated[EmailStr, AfterValidator(str.lower)]
HEX_COLOR = r"^#[0-9a-fA-F]{6}$"
