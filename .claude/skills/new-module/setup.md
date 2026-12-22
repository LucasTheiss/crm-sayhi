# Helpers do primeiro módulo (uma vez só)

No mesmo commit do módulo:

1. Em `app/core/shared_db.py`, torne genéricos `get_or_404`, `get_company_scoped` e `list_company_scoped`: `def get_or_404[T: Base](db: Session, model: type[T], target: int) -> T:`. Sem isso o mypy recusa o retorno das rotas; `cast` e `-> Base` só escondem o erro.
2. No mesmo arquivo, importe `Company` de `app.modules` e adicione as duas funções abaixo.
3. Apague o item "Tipagem" de `docs/TODO.md`. Os 3 erros de `company_id` em `shared_db.py` são de outro item e continuam.

```python
def resolve_company_id(db: Session, current: User, company_id: int | None) -> int:
    if company_id is None:
        if current.company_id is None:
            raise HTTPException(status_code=400, detail="Informe company_id")
        return current.company_id
    assert_company_access(current, company_id)
    get_or_404(db, Company, company_id)
    return company_id


def assert_same_company(db: Session, model: type[Base], target: int, company_id: int) -> None:
    if getattr(get_or_404(db, model, target), "company_id", None) != company_id:
        raise HTTPException(status_code=404, detail=f"Registro de {model.__name__} não encontrado")
```
