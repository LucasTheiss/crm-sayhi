from fastapi import FastAPI

from app.modules.activities.controller import controller as activities_controller
from app.modules.companies.controller import controller as companies_controller
from app.modules.contacts.controller import controller as contacts_controller
from app.modules.deals.controller import controller as deals_controller
from app.modules.users.controller import controller as users_controller

app = FastAPI(title="CRM")

app.include_router(users_controller, prefix="/users", tags=["users"])
app.include_router(companies_controller, prefix="/companies", tags=["companies"])
app.include_router(contacts_controller, prefix="/contacts", tags=["contacts"])
app.include_router(deals_controller, prefix="/deals", tags=["deals"])
app.include_router(activities_controller, prefix="/activities", tags=["activities"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
