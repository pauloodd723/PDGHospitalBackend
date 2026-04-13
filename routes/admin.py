"""
Rutas de administración — solo accesibles por rol 'admin'.
Permite gestionar lista_blanca y areas directamente desde la UI.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional
import aiomysql

from database import get_pool_app
from security import require_role

router = APIRouter()

ROLES_VALIDOS = ("paz_salvo", "permisos", "validador", "admin")


# ── Schemas ───────────────────────────────────────────────────────────────────

class ListaBlancaUpdate(BaseModel):
    usunombre:  Optional[str] = None
    usuemail:   Optional[str] = None
    nombre:     Optional[str] = None
    avatar:     Optional[str] = None
    rol:        Optional[str] = None
    area_id:    Optional[int] = None
    activo:     Optional[bool] = None


class ListaBlancaCreate(BaseModel):
    usunombre:  str
    usuemail:   str
    nombre:     str
    avatar:     str = "US"
    rol:        str
    area_id:    Optional[int] = None


class AreaUpdate(BaseModel):
    nombre:      Optional[str] = None
    responsable: Optional[str] = None
    activa:      Optional[bool] = None


# ── Lista Blanca ──────────────────────────────────────────────────────────────

@router.get("/lista-blanca")
async def get_lista_blanca(
    current_user: dict = Depends(require_role("admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("""
                SELECT lb.id, lb.usunombre, lb.usuemail, lb.nombre,
                       lb.avatar, lb.rol, lb.area_id, lb.activo,
                       lb.created_at,
                       a.nombre AS area_nombre
                FROM lista_blanca lb
                LEFT JOIN areas a ON a.id = lb.area_id
                ORDER BY lb.rol, lb.nombre
            """)
            rows = await cur.fetchall()
    for r in rows:
        r["created_at"] = str(r["created_at"]) if r["created_at"] else None
    return rows


@router.post("/lista-blanca")
async def crear_usuario_blanca(
    body: ListaBlancaCreate,
    current_user: dict = Depends(require_role("admin")),
):
    if body.rol not in ROLES_VALIDOS:
        raise HTTPException(status_code=400, detail=f"Rol invalido. Validos: {', '.join(ROLES_VALIDOS)}")

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            try:
                await cur.execute(
                    "INSERT INTO lista_blanca (usunombre, usuemail, nombre, avatar, rol, area_id) VALUES (%s,%s,%s,%s,%s,%s)",
                    (body.usunombre, body.usuemail, body.nombre, body.avatar, body.rol, body.area_id),
                )
                new_id = cur.lastrowid
            except Exception as e:
                if "Duplicate" in str(e):
                    raise HTTPException(status_code=409, detail="El usuario ya existe en la lista blanca")
                raise HTTPException(status_code=500, detail=str(e))
        await conn.commit()
    return {"ok": True, "id": new_id}


@router.patch("/lista-blanca/{lb_id}")
async def actualizar_usuario_blanca(
    lb_id: int,
    body: ListaBlancaUpdate,
    current_user: dict = Depends(require_role("admin")),
):
    cambios = body.model_dump(exclude_none=True)
    if not cambios:
        raise HTTPException(status_code=400, detail="Sin cambios")
    if "rol" in cambios and cambios["rol"] not in ROLES_VALIDOS:
        raise HTTPException(status_code=400, detail=f"Rol invalido. Validos: {', '.join(ROLES_VALIDOS)}")

    sets = ", ".join(f"{k} = %s" for k in cambios)
    vals = list(cambios.values()) + [lb_id]

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(f"UPDATE lista_blanca SET {sets} WHERE id = %s", vals)
        await conn.commit()
    return {"ok": True}


@router.delete("/lista-blanca/{lb_id}")
async def eliminar_usuario_blanca(
    lb_id: int,
    current_user: dict = Depends(require_role("admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT usunombre FROM lista_blanca WHERE id = %s", (lb_id,))
            row = await cur.fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Usuario no encontrado")
        if row["usunombre"] == current_user.get("usunombre"):
            raise HTTPException(status_code=400, detail="No puedes eliminarte a ti mismo")
        async with conn.cursor() as cur:
            await cur.execute("DELETE FROM lista_blanca WHERE id = %s", (lb_id,))
        await conn.commit()
    return {"ok": True}


# ── Areas ─────────────────────────────────────────────────────────────────────

@router.get("/areas")
async def get_areas(
    current_user: dict = Depends(require_role("admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM areas ORDER BY orden, id")
            rows = await cur.fetchall()
    return rows


@router.patch("/areas/{area_id}")
async def actualizar_area(
    area_id: int,
    body: AreaUpdate,
    current_user: dict = Depends(require_role("admin")),
):
    cambios = body.model_dump(exclude_none=True)
    if not cambios:
        raise HTTPException(status_code=400, detail="Sin cambios")

    sets = ", ".join(f"{k} = %s" for k in cambios)
    vals = list(cambios.values()) + [area_id]

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(f"UPDATE areas SET {sets} WHERE id = %s", vals)
        await conn.commit()
    return {"ok": True}


# ── Firmantes Config (para Permisos y Claves) ─────────────────────────────────

class FirmanteConfigCreate(BaseModel):
    lb_id:     int
    rol_label: str
    orden:     int


class FirmanteConfigUpdate(BaseModel):
    lb_id:     Optional[int]  = None
    rol_label: Optional[str]  = None
    orden:     Optional[int]  = None
    activo:    Optional[bool] = None


@router.get("/firmantes-config")
async def get_firmantes_config(
    current_user: dict = Depends(require_role("admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("""
                SELECT fc.id, fc.lb_id, fc.rol_label, fc.orden, fc.activo,
                       lb.nombre, lb.usunombre, lb.usuemail, lb.avatar
                FROM firmantes_config fc
                JOIN lista_blanca lb ON lb.id = fc.lb_id
                ORDER BY fc.orden, fc.id
            """)
            rows = await cur.fetchall()
    return rows


@router.post("/firmantes-config")
async def crear_firmante_config(
    body: FirmanteConfigCreate,
    current_user: dict = Depends(require_role("admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            try:
                await cur.execute(
                    "INSERT INTO firmantes_config (lb_id, rol_label, orden) VALUES (%s,%s,%s)",
                    (body.lb_id, body.rol_label, body.orden),
                )
                new_id = cur.lastrowid
            except Exception as e:
                if "Duplicate" in str(e):
                    raise HTTPException(status_code=409, detail="Este usuario ya está como firmante")
                raise HTTPException(status_code=500, detail=str(e))
        await conn.commit()
    return {"ok": True, "id": new_id}


@router.patch("/firmantes-config/{cfg_id}")
async def actualizar_firmante_config(
    cfg_id: int,
    body: FirmanteConfigUpdate,
    current_user: dict = Depends(require_role("admin")),
):
    cambios = body.model_dump(exclude_none=True)
    if not cambios:
        raise HTTPException(status_code=400, detail="Sin cambios")
    sets = ", ".join(f"{k} = %s" for k in cambios)
    vals = list(cambios.values()) + [cfg_id]
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(f"UPDATE firmantes_config SET {sets} WHERE id = %s", vals)
        await conn.commit()
    return {"ok": True}


@router.delete("/firmantes-config/{cfg_id}")
async def eliminar_firmante_config(
    cfg_id: int,
    current_user: dict = Depends(require_role("admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute("DELETE FROM firmantes_config WHERE id = %s", (cfg_id,))
        await conn.commit()
    return {"ok": True}


# ── Catálogos desde SQL Server (para formularios) ─────────────────────────────

@router.get("/catalogos/cargos")
async def get_cargos(
    current_user: dict = Depends(require_role("paz_salvo", "permisos", "admin")),
):
    """
    Trae cargos desde DGEMPRES_NEXUS.GENCARGO (columna GCANOMBRE).
    Accesible por cualquier usuario autenticado con rol de gestión.
    """
    from database import query_sqlserver
    from config import settings
    try:
        rows = await query_sqlserver(
            "SELECT GCANOMBRE FROM GENCARGO ORDER BY GCANOMBRE",
            db_name=settings.db_main_name,
        )
        return [r["GCANOMBRE"].strip() for r in rows if r.get("GCANOMBRE")]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error consultando cargos: {str(e)}")


@router.get("/catalogos/dependencias")
async def get_dependencias(
    current_user: dict = Depends(require_role("paz_salvo", "permisos", "admin")),
):
    """
    Trae dependencias desde SGC_HUDN.JurDependencia (columna dependencia).
    """
    from database import query_sqlserver
    from config import settings
    try:
        rows = await query_sqlserver(
            "SELECT dependencia FROM JurDependencia ORDER BY dependencia",
            db_name=settings.db_sgc_name,
        )
        return [r["dependencia"].strip() for r in rows if r.get("dependencia")]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error consultando dependencias: {str(e)}")


@router.get("/catalogos/coordinadores")
async def get_coordinadores(
    current_user: dict = Depends(require_role("paz_salvo", "permisos", "admin")),
):
    """
    Trae coordinadores desde SGC_HUDN.jur_correos_firmas (columna nombre_usuario).
    """
    from database import query_sqlserver
    from config import settings
    try:
        rows = await query_sqlserver(
            "SELECT DISTINCT nombre_usuario FROM jur_correos_firmas WHERE nombre_usuario IS NOT NULL ORDER BY nombre_usuario",
            db_name=settings.db_sgc_name,
        )
        return [r["nombre_usuario"].strip() for r in rows if r.get("nombre_usuario")]
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error consultando coordinadores: {str(e)}")
