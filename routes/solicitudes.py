"""
Solicitudes públicas de Paz y Salvo.
Los archivos se guardan como LONGBLOB en la base de datos hudn_pys.
No requiere carpetas ni permisos de escritura en disco.
"""

from fastapi import APIRouter, HTTPException, UploadFile, File, Form, Depends
from fastapi.responses import Response
from typing import List
import aiomysql

from database import get_pool_app
from security import require_role

router = APIRouter()

MAX_ARCHIVO_MB = 10


# ── Endpoint público — recibir solicitud ──────────────────────────────────────

@router.post("/paz-salvo")
async def crear_solicitud_ps(
    nombre:         str               = Form(...),
    identificacion: str               = Form(...),
    correo:         str               = Form(''),
    archivos:       List[UploadFile]  = File(...),
):
    nombre         = nombre.strip()
    identificacion = identificacion.strip()
    correo         = correo.strip()

    if not nombre or not identificacion:
        raise HTTPException(status_code=400, detail="Nombre e identificación son obligatorios")

    if not identificacion.isdigit():
        raise HTTPException(status_code=400, detail="La identificación debe contener solo números")

    # Leer todos los archivos en memoria antes de abrir la conexión
    archivos_data = []
    for archivo in archivos:
        if not archivo.filename:
            continue
        ext = archivo.filename.rsplit('.', 1)[-1].lower()
        if ext not in ('pdf', 'png', 'jpg', 'jpeg'):
            continue
        contenido = await archivo.read()
        if len(contenido) > MAX_ARCHIVO_MB * 1024 * 1024:
            raise HTTPException(
                status_code=400,
                detail=f"El archivo {archivo.filename} supera {MAX_ARCHIVO_MB} MB"
            )
        mime = archivo.content_type or ('application/pdf' if ext == 'pdf' else f'image/{ext}')
        archivos_data.append({
            "nombre_original": archivo.filename,
            "contenido":       contenido,
            "tipo_mime":       mime,
        })

    if not archivos_data:
        raise HTTPException(status_code=400, detail="Adjunta al menos un archivo PDF o imagen válido")

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            # Crear solicitud
            await cur.execute(
                "INSERT INTO solicitudes_ps (nombre, identificacion, correo, estado) VALUES (%s, %s, %s, 'PENDIENTE')",
                (nombre, identificacion, correo or None),
            )
            sol_id = cur.lastrowid

            # Guardar archivos en BD
            for a in archivos_data:
                await cur.execute(
                    """
                    INSERT INTO solicitudes_ps_archivos
                        (solicitud_id, nombre_original, contenido, tipo_mime)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (sol_id, a["nombre_original"], a["contenido"], a["tipo_mime"]),
                )

        await conn.commit()

    return {
        "ok":          True,
        "solicitud_id": sol_id,
        "archivos":    [a["nombre_original"] for a in archivos_data],
        "mensaje":     "Solicitud recibida correctamente. El área de Talento Humano la procesará pronto.",
    }


# ── Listar solicitudes ────────────────────────────────────────────────────────

@router.get("")
async def listar_solicitudes(
    current_user: dict = Depends(require_role("paz_salvo", "admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                """
                SELECT s.id, s.nombre, s.identificacion, s.correo, s.estado,
                       s.fecha_creacion, s.procesado_por
                FROM solicitudes_ps s
                ORDER BY s.fecha_creacion DESC
                """
            )
            solicitudes = await cur.fetchall()
            for s in solicitudes:
                s["fecha_creacion"] = str(s["fecha_creacion"]) if s["fecha_creacion"] else None

            # Metadatos de archivos (sin el contenido binario — solo id, nombre y mime)
            await cur.execute(
                """
                SELECT id, solicitud_id, nombre_original, tipo_mime
                FROM solicitudes_ps_archivos
                ORDER BY id
                """
            )
            archivos = await cur.fetchall()

    arch_map = {}
    for a in archivos:
        sid = a["solicitud_id"]
        if sid not in arch_map:
            arch_map[sid] = []
        arch_map[sid].append(a)

    for s in solicitudes:
        s["archivos"] = arch_map.get(s["id"], [])

    return solicitudes


# ── Marcar procesada ──────────────────────────────────────────────────────────

@router.patch("/{sol_id}/procesar")
async def marcar_procesada(
    sol_id: int,
    current_user: dict = Depends(require_role("paz_salvo", "admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "UPDATE solicitudes_ps SET estado='PROCESADA', procesado_por=%s WHERE id=%s",
                (current_user["usunombre"], sol_id),
            )
        await conn.commit()
    return {"ok": True}


# ── Servir archivo desde la BD ────────────────────────────────────────────────

@router.get("/archivo/{archivo_id}")
async def servir_archivo(
    archivo_id: int,
    current_user: dict = Depends(require_role("paz_salvo", "admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT nombre_original, contenido, tipo_mime FROM solicitudes_ps_archivos WHERE id = %s",
                (archivo_id,),
            )
            row = await cur.fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="Archivo no encontrado")

    contenido = row["contenido"]
    if isinstance(contenido, (bytearray, memoryview)):
        contenido = bytes(contenido)

    return Response(
        content=contenido,
        media_type=row["tipo_mime"],
        headers={"Content-Disposition": f'inline; filename="{row["nombre_original"]}"'},
    )
