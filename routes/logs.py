from fastapi import APIRouter, Depends
import aiomysql

from database import get_pool_app
from security import require_role

router = APIRouter()


@router.get("/accesos")
async def log_accesos(
    limit: int = 200,
    current_user: dict = Depends(require_role("paz_salvo", "permisos", "admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT * FROM log_accesos ORDER BY fecha_hora DESC LIMIT %s",
                (limit,),
            )
            rows = await cur.fetchall()
    for r in rows:
        r["fecha_hora"] = str(r["fecha_hora"])
    return rows


@router.get("/correos")
async def log_correos(
    limit: int = 200,
    current_user: dict = Depends(require_role("paz_salvo", "permisos", "admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT * FROM email_log ORDER BY fecha_hora DESC LIMIT %s",
                (limit,),
            )
            rows = await cur.fetchall()
    for r in rows:
        r["fecha_hora"] = str(r["fecha_hora"])
    return rows


@router.get("/estadisticas")
async def estadisticas(
    current_user: dict = Depends(require_role("paz_salvo", "permisos", "admin")),
):
    """
    Resumen de actividad: logins por día, validaciones por área,
    paz y salvos completados, correos enviados/error.
    """
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:

            # Últimos 30 días de logins
            await cur.execute(
                """
                SELECT DATE(fecha_hora) AS dia, COUNT(*) AS total
                FROM log_accesos
                WHERE accion = 'LOGIN'
                  AND fecha_hora >= DATE_SUB(NOW(), INTERVAL 30 DAY)
                GROUP BY DATE(fecha_hora)
                ORDER BY dia
                """
            )
            logins_por_dia = await cur.fetchall()
            for r in logins_por_dia:
                r["dia"] = str(r["dia"])

            # Validaciones por área
            await cur.execute(
                """
                SELECT a.nombre AS area, COUNT(v.id) AS validaciones
                FROM validaciones v
                JOIN areas a ON a.id = v.area_id
                WHERE v.estado = 'VALIDADO'
                GROUP BY a.id, a.nombre
                ORDER BY validaciones DESC
                """
            )
            validaciones_por_area = await cur.fetchall()

            # Totales de PS
            await cur.execute(
                """
                SELECT estado, COUNT(*) AS total
                FROM paz_salvos
                GROUP BY estado
                """
            )
            ps_por_estado = await cur.fetchall()

            # Correos del último mes
            await cur.execute(
                """
                SELECT estado, COUNT(*) AS total
                FROM email_log
                WHERE fecha_hora >= DATE_SUB(NOW(), INTERVAL 30 DAY)
                GROUP BY estado
                """
            )
            correos = await cur.fetchall()

    return {
        "logins_por_dia":       logins_por_dia,
        "validaciones_por_area": validaciones_por_area,
        "ps_por_estado":        ps_por_estado,
        "correos":              correos,
    }
