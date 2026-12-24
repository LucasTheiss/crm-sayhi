from fastapi import FastAPI

from app.core.rate_limit import limit_by_ip
from app.modules.companies.controller import controller as companies_controller
from app.modules.contacts.controller import controller as contacts_controller
from app.modules.leads.controller import controller as leads_controller
from app.modules.users.controller import controller as users_controller

# limite geral, soma de todas as rotas; rota sensível põe um mais apertado no próprio decorator
app = FastAPI(title="CRM", dependencies=[limit_by_ip("all", 3000)])

app.include_router(users_controller, prefix="/users", tags=["users"])
app.include_router(companies_controller, prefix="/companies", tags=["companies"])
app.include_router(contacts_controller, prefix="/contacts", tags=["contacts"])
app.include_router(leads_controller, prefix="/leads", tags=["leads"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
