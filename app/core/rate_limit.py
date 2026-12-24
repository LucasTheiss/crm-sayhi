import time
from collections import Counter
from threading import Lock
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request

from app.core.auth import get_current_user
from app.modules.users.model import User

WINDOW_SECONDS = 15 * 60

# shortcut: conta na memória de um processo, trocar por Redis ou tabela com 2+ workers.
_lock = Lock()
_hits: Counter[str] = Counter()
_window = 0


def check_rate_limit(key: str, limit: int) -> None:
    global _window
    now = time.time()
    with _lock:
        window = int(now // WINDOW_SECONDS)
        if window != _window:
            _hits.clear()
            _window = window
        _hits[key] += 1
        exceeded = _hits[key] > limit
    if exceeded:
        retry_after = WINDOW_SECONDS - int(now % WINDOW_SECONDS)
        raise HTTPException(
            status_code=429,
            detail="Muitas tentativas, aguarde alguns minutos",
            headers={"Retry-After": str(retry_after)},
        )


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "desconhecido"


# Em `dependencies=[...]`, da rota ou do FastAPI.
# Roda antes de validar o body: pedido com 422 também conta.
def limit_by_ip(name: str, limit: int) -> Any:
    def check(request: Request) -> None:
        check_rate_limit(f"{name}:{client_ip(request)}", limit)

    return Depends(check)


def limit_by_user(name: str, limit: int) -> Any:
    def check(current: Annotated[User, Depends(get_current_user)]) -> None:
        check_rate_limit(f"{name}:{current.id}", limit)

    return Depends(check)
