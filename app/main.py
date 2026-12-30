from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg.errors import DeadlockDetected
from sqlalchemy.exc import DataError, OperationalError

from app.core.rate_limit import limit_by_ip
from app.modules.companies.controller import controller as companies_controller
from app.modules.contacts.controller import controller as contacts_controller
from app.modules.custom_fields.controller import controller as custom_fields_controller
from app.modules.history.controller import controller as history_controller
from app.modules.leads.controller import controller as leads_controller
from app.modules.loss_reasons.controller import controller as loss_reasons_controller
from app.modules.pipeline_stages.controller import controller as pipeline_stages_controller
from app.modules.pipelines.controller import controller as pipelines_controller
from app.modules.taggings.controller import controller as taggings_controller
from app.modules.tags.controller import controller as tags_controller
from app.modules.tasks.controller import controller as tasks_controller
from app.modules.users.controller import controller as users_controller

# limite geral, soma de todas as rotas; rota sensível põe um mais apertado no próprio decorator
app = FastAPI(title="CRM", dependencies=[limit_by_ip("all", 3000)])

app.include_router(users_controller, prefix="/users", tags=["users"])
app.include_router(companies_controller, prefix="/companies", tags=["companies"])
app.include_router(contacts_controller, prefix="/contacts", tags=["contacts"])
app.include_router(custom_fields_controller, prefix="/custom_fields", tags=["custom_fields"])
app.include_router(history_controller, prefix="/history", tags=["history"])
app.include_router(leads_controller, prefix="/leads", tags=["leads"])
app.include_router(loss_reasons_controller, prefix="/loss_reasons", tags=["loss_reasons"])
app.include_router(pipeline_stages_controller, prefix="/pipeline_stages", tags=["pipeline_stages"])
app.include_router(pipelines_controller, prefix="/pipelines", tags=["pipelines"])
app.include_router(taggings_controller, prefix="/taggings", tags=["taggings"])
app.include_router(tags_controller, prefix="/tags", tags=["tags"])
app.include_router(tasks_controller, prefix="/tasks", tags=["tasks"])


@app.exception_handler(RequestValidationError)
def invalid_request(_: Request, exc: RequestValidationError) -> JSONResponse:
    # sem `input`: devolveria a senha digitada, e texto que não vira UTF-8 daria 500
    errors = [{k: v for k, v in error.items() if k != "input"} for error in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


# O Postgres recusou o valor: id maior que o inteiro da coluna ou texto com \u0000.
@app.exception_handler(DataError)
def invalid_value(_: Request, exc: DataError) -> JSONResponse:
    return JSONResponse(
        status_code=422, content={"detail": "Valor inválido, revise os dados enviados"}
    )


# Num deadlock o Postgres desfaz um dos pedidos por inteiro, então repetir resolve.
@app.exception_handler(OperationalError)
def deadlock(_: Request, exc: OperationalError) -> JSONResponse:
    if not isinstance(exc.orig, DeadlockDetected):
        raise exc
    return JSONResponse(
        status_code=409,
        content={"detail": "Outro pedido mexeu nos mesmos dados ao mesmo tempo, tente de novo"},
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
