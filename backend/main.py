"""Дополнительный веб-интерфейс. Настольная версия не загружает этот модуль."""

import time
from typing import Literal

from fastapi import FastAPI, Request
from fastapi.responses import Response, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import data, service

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
BUILD_ID = data.build_id()
last_use = time.monotonic()


@app.exception_handler(service.ProjectError)
async def project_error(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=exc.status)


@app.middleware("http")
async def local(request: Request, call_next):
    global last_use
    host = request.headers.get("host", "")
    if host.split(":")[0] not in ("127.0.0.1", "localhost", "testserver") or (
        request.method != "GET" and request.headers.get("origin", "http://" + host) != "http://" + host
    ):
        return Response(status_code=403)
    last_use = time.monotonic()
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'"
    )
    return response


@app.get("/api/ping")
def ping():
    return {"app": "FormulaCost", "build": BUILD_ID}


app.get("/api/state")(service.state)
app.put("/api/state")(service.update)
app.post("/api/scenario")(service.scenario)
app.get("/api/experiment")(service.experiment)


@app.get("/api/report/{kind}/{fmt}")
def report(
    kind: Literal["recipe", "plan", "finance", "experiment"],
    fmt: Literal["xlsx", "csv", "pdf"],
    version: int | None = None,
):
    content, mime = service.report(kind, fmt, version)
    return Response(
        content,
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="FormulaCost-{kind}.{fmt}"'},
    )


app.mount("/", StaticFiles(directory=data.ROOT / "frontend", html=True), name="ui")
