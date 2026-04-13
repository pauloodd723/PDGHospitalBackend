from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional
from datetime import date
import aiomysql

from database import get_pool_app
from security import get_current_user, require_role
from services.email_service import enviar_correos_turno

router = APIRouter()


class NuevoPSIn(BaseModel):
    identificacion: str
    nombre:         str
    cargo:          str
    dependencia:    str
    coordinador:    str
    fechaRetiro:    date


class UpdateEstadoIn(BaseModel):
    estado:        str
    observaciones: Optional[str] = None


# ── Helper interno ────────────────────────────────────────────────────────────

async def _get_ps_con_validaciones(cur, ps_id: int) -> Optional[dict]:
    await cur.execute("SELECT * FROM paz_salvos WHERE id = %s", (ps_id,))
    ps = await cur.fetchone()
    if not ps:
        return None
    ps["fecha_retiro"]   = str(ps["fecha_retiro"])
    ps["fecha_creacion"] = str(ps["fecha_creacion"])

    await cur.execute(
        """
        SELECT v.*, a.nombre AS area_nombre, a.responsable, a.orden
        FROM validaciones v
        JOIN areas a ON a.id = v.area_id
        WHERE v.ps_id = %s
        ORDER BY a.orden, a.id
        """,
        (ps_id,),
    )
    vals = await cur.fetchall()
    for v in vals:
        v["fecha"] = str(v["fecha"]) if v["fecha"] else None
    ps["validaciones"] = vals
    return ps


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("")
async def listar(
    archivado: bool = False,
    current_user: dict = Depends(get_current_user),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT * FROM paz_salvos WHERE archivado = %s ORDER BY fecha_creacion DESC",
                (archivado,),
            )
            rows = await cur.fetchall()
            result = []
            for ps in rows:
                ps["fecha_retiro"]   = str(ps["fecha_retiro"])
                ps["fecha_creacion"] = str(ps["fecha_creacion"])
                await cur.execute(
                    """
                    SELECT v.area_id, v.estado, v.fecha,
                           a.nombre AS area_nombre, a.orden
                    FROM validaciones v
                    JOIN areas a ON a.id = v.area_id
                    WHERE v.ps_id = %s ORDER BY a.orden, a.id
                    """,
                    (ps["id"],),
                )
                vals = await cur.fetchall()
                for v in vals:
                    v["fecha"] = str(v["fecha"]) if v["fecha"] else None
                ps["validaciones"] = vals
                result.append(ps)
    return result


@router.get("/estadisticas/resumen")
async def estadisticas(current_user: dict = Depends(get_current_user)):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                """
                SELECT estado, COUNT(*) AS total
                FROM paz_salvos
                WHERE archivado = FALSE
                GROUP BY estado
                """
            )
            rows = await cur.fetchall()
    return {r["estado"]: r["total"] for r in rows}


@router.get("/{ps_id}")
async def detalle(
    ps_id: int,
    current_user: dict = Depends(get_current_user),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            ps = await _get_ps_con_validaciones(cur, ps_id)
    if not ps:
        raise HTTPException(status_code=404, detail="Paz y Salvo no encontrado")
    return ps


@router.post("")
async def crear(
    body: NuevoPSIn,
    current_user: dict = Depends(require_role("paz_salvo", "admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:

            # Insertar el PS
            await cur.execute(
                """
                INSERT INTO paz_salvos
                    (identificacion, nombre, cargo, dependencia,
                     coordinador, fecha_retiro, creado_por)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    body.identificacion, body.nombre, body.cargo,
                    body.dependencia, body.coordinador,
                    body.fechaRetiro, current_user["usunombre"],
                ),
            )
            ps_id = cur.lastrowid

            # Crear validaciones para todas las áreas activas
            await cur.execute("SELECT id FROM areas WHERE activa = TRUE")
            areas = await cur.fetchall()
            for a in areas:
                await cur.execute(
                    "INSERT INTO validaciones (ps_id, area_id) VALUES (%s, %s)",
                    (ps_id, a["id"]),
                )

        await conn.commit()

    # Enviar correos al primer turno (no bloquea la respuesta)
    import asyncio
    asyncio.create_task(enviar_correos_turno(ps_id))

    # Devolver el PS recién creado
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            ps = await _get_ps_con_validaciones(cur, ps_id)
    return ps


@router.patch("/{ps_id}/archivar")
async def archivar(
    ps_id: int,
    current_user: dict = Depends(require_role("paz_salvo", "admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "UPDATE paz_salvos SET archivado = TRUE WHERE id = %s",
                (ps_id,),
            )
        await conn.commit()
    return {"ok": True}


@router.patch("/{ps_id}/estado")
async def cambiar_estado(
    ps_id: int,
    body: UpdateEstadoIn,
    current_user: dict = Depends(require_role("paz_salvo", "admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "UPDATE paz_salvos SET estado = %s WHERE id = %s",
                (body.estado, ps_id),
            )
        await conn.commit()
    return {"ok": True}
