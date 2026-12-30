from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, EmailStr, StringConstraints, model_validator

# tira os espaços das pontas antes de medir: nome só com espaços dá 422
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# Ana@x.com e ana@x.com são a mesma caixa: grava e compara em minúscula
Email = Annotated[EmailStr, AfterValidator(str.lower)]
HEX_COLOR = r"^#[0-9a-fA-F]{6}$"
# vazia é a lista inteira: é o que a tela manda quando a pessoa apaga o texto
Search = Annotated[str, StringConstraints(max_length=100)]


# schema do que é de um lead ou de um contato, nunca dos dois
class LeadOrContact(BaseModel):
    lead_id: int | None = None
    contact_id: int | None = None

    @model_validator(mode="after")
    def lead_or_contact(self) -> Self:
        if (self.lead_id is None) == (self.contact_id is None):
            raise ValueError("Informe lead_id ou contact_id, só um dos dois")
        return self
