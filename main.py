from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import uvicorn

from database import init_db
from routes import auth, paz_salvos, permisos, validaciones, logs, admin
from routes import solicitudes


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="HUDN — Paz y Salvos API",
    description="Backend del sistema de Paz y Salvos y Permisos y Claves — Hospital Universitario Departamental de Nariño",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router,         prefix="/api/auth",         tags=["Auth"])
app.include_router(paz_salvos.router,   prefix="/api/paz-salvos",   tags=["Paz y Salvos"])
app.include_router(permisos.router,     prefix="/api/permisos",     tags=["Permisos y Claves"])
app.include_router(validaciones.router, prefix="/api/validar",      tags=["Validaciones"])
app.include_router(logs.router,         prefix="/api/logs",         tags=["Logs"])
app.include_router(admin.router,        prefix="/api/admin",        tags=["Admin"])
app.include_router(solicitudes.router,  prefix="/api/solicitudes",  tags=["Solicitudes"])


@app.get("/")
def root():
    return {"status": "ok", "app": "HUDN Paz y Salvos v2"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
