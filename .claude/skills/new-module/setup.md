# Helpers do primeiro módulo (uma vez só)

No mesmo commit do módulo:

Em `app/core/shared_db.py`, importe `Company` de `app.modules` e adicione as duas funções abaixo.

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
