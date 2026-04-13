from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional
import aiomysql

from database import get_pool_app
from security import get_current_user, require_role, decode_token
from services.email_service import enviar_correos_turno

router = APIRouter()


class ValidarIn(BaseModel):
    observacion: Optional[str] = None


class RechazarIn(BaseModel):
    motivo: str


@router.post("/{ps_id}")
async def validar(
    ps_id: int,
    body: ValidarIn,
    current_user: dict = Depends(require_role("validador", "admin")),
):
    area_id = current_user.get("area_id")
    if not area_id:
        raise HTTPException(
            status_code=403,
            detail="Este usuario no tiene área de validación asignada",
        )

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:

            # Verificar que esta área tiene una validación pendiente en este PS
            await cur.execute(
                "SELECT id, estado FROM validaciones WHERE ps_id = %s AND area_id = %s",
                (ps_id, area_id),
            )
            val = await cur.fetchone()
            if not val:
                raise HTTPException(
                    status_code=404,
                    detail="Validación no encontrada para esta área",
                )
            if val["estado"] == "VALIDADO":
                raise HTTPException(
                    status_code=400,
                    detail="Ya validaste este Paz y Salvo",
                )

            # Obtener el orden de esta área
            await cur.execute(
                "SELECT orden FROM areas WHERE id = %s", (area_id,)
            )
            area_row = await cur.fetchone()
            area_orden = area_row["orden"]

            # Verificar que es el turno de esta área
            await cur.execute(
                """
                SELECT MIN(a.orden) AS min_orden
                FROM validaciones v
                JOIN areas a ON a.id = v.area_id
                WHERE v.ps_id = %s AND v.estado = 'PENDIENTE'
                """,
                (ps_id,),
            )
            turno_row = await cur.fetchone()
            orden_actual = turno_row["min_orden"] if turno_row else None

            if orden_actual != area_orden:
                raise HTTPException(
                    status_code=400,
                    detail="Aún no es el turno de tu área",
                )

            # Marcar como validado
            await cur.execute(
                """
                UPDATE validaciones
                SET estado = 'VALIDADO', fecha = NOW(), observacion = %s
                WHERE ps_id = %s AND area_id = %s
                """,
                (body.observacion, ps_id, area_id),
            )

            # ¿Quedan pendientes en MI mismo orden?
            await cur.execute(
                """
                SELECT COUNT(*) AS n
                FROM validaciones v
                JOIN areas a ON a.id = v.area_id
                WHERE v.ps_id = %s AND v.estado = 'PENDIENTE' AND a.orden = %s
                """,
                (ps_id, area_orden),
            )
            quedan = (await cur.fetchone())["n"]

            if quedan == 0:
                # Esta etapa terminó — ver si hay siguiente
                await cur.execute(
                    """
                    SELECT MIN(a.orden) AS next_orden
                    FROM validaciones v
                    JOIN areas a ON a.id = v.area_id
                    WHERE v.ps_id = %s AND v.estado = 'PENDIENTE'
                    """,
                    (ps_id,),
                )
                nxt = await cur.fetchone()

                if nxt and nxt["next_orden"] is not None:
                    # Hay siguiente etapa → enviar correos
                    import asyncio
                    asyncio.create_task(enviar_correos_turno(ps_id))
                else:
                    # Todo validado → marcar PS como VALIDADO
                    await cur.execute(
                        "UPDATE paz_salvos SET estado = 'VALIDADO' WHERE id = %s",
                        (ps_id,),
                    )

        await conn.commit()

    return {"ok": True, "mensaje": "Validación registrada correctamente"}


@router.get("/mis-pendientes")
async def mis_pendientes(
    current_user: dict = Depends(require_role("validador", "admin")),
):
    """Devuelve los PS donde le toca validar al usuario actual."""
    area_id = current_user.get("area_id")
    if not area_id:
        return []

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                """
                SELECT p.*, v.estado AS mi_estado, v.fecha AS mi_fecha,
                       a.orden AS mi_orden
                FROM paz_salvos p
                JOIN validaciones v ON v.ps_id = p.id AND v.area_id = %s
                JOIN areas a ON a.id = v.area_id
                WHERE p.archivado = FALSE
                  AND p.estado != 'CANCELADO'
                  AND v.estado = 'PENDIENTE'
                ORDER BY p.fecha_creacion DESC
                """,
                (area_id,),
            )
            rows = await cur.fetchall()
            for r in rows:
                r["fecha_retiro"]   = str(r["fecha_retiro"])
                r["fecha_creacion"] = str(r["fecha_creacion"])
    return rows


@router.get("/por-token")
async def ps_por_token(token: str):
    """
    Endpoint público: el validador llega con el token del correo.
    Devuelve los datos del PS y confirma que el token es válido.
    """
    try:
        payload = decode_token(token)
    except Exception:
        raise HTTPException(status_code=401, detail="Token inválido o expirado")

    if payload.get("tipo") != "validacion":
        raise HTTPException(status_code=400, detail="Token no válido para validación")

    ps_id   = payload["ps_id"]
    area_id = payload["area_id"]

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM paz_salvos WHERE id = %s", (ps_id,))
            ps = await cur.fetchone()
            if not ps:
                raise HTTPException(status_code=404, detail="PS no encontrado")
            ps["fecha_retiro"]   = str(ps["fecha_retiro"])
            ps["fecha_creacion"] = str(ps["fecha_creacion"])

            await cur.execute(
                """
                SELECT v.*, a.nombre AS area_nombre, a.orden
                FROM validaciones v
                JOIN areas a ON a.id = v.area_id
                WHERE v.ps_id = %s ORDER BY a.orden, a.id
                """,
                (ps_id,),
            )
            vals = await cur.fetchall()
            for v in vals:
                v["fecha"] = str(v["fecha"]) if v["fecha"] else None
            ps["validaciones"] = vals

    return {
        "ps":       ps,
        "area_id":  area_id,
        "token_ok": True,
    }


@router.post("/{ps_id}/rechazar")
async def rechazar(
    ps_id: int,
    body: RechazarIn,
    current_user: dict = Depends(require_role("validador", "admin")),
):
    area_id = current_user.get("area_id")
    if not area_id:
        raise HTTPException(status_code=403, detail="Este usuario no tiene área de validación asignada")

    if not body.motivo or not body.motivo.strip():
        raise HTTPException(status_code=400, detail="Debe indicar el motivo del rechazo")

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id, estado FROM validaciones WHERE ps_id = %s AND area_id = %s",
                (ps_id, area_id),
            )
            val = await cur.fetchone()
            if not val:
                raise HTTPException(status_code=404, detail="Validación no encontrada para esta área")
            if val["estado"] in ("VALIDADO", "RECHAZADO"):
                raise HTTPException(status_code=400, detail=f"Esta validación ya fue procesada: {val['estado']}")

            # Verificar turno
            await cur.execute(
                """
                SELECT MIN(a.orden) AS min_orden
                FROM validaciones v JOIN areas a ON a.id = v.area_id
                WHERE v.ps_id = %s AND v.estado = 'PENDIENTE'
                """,
                (ps_id,),
            )
            turno_row = await cur.fetchone()
            await cur.execute("SELECT orden FROM areas WHERE id = %s", (area_id,))
            area_row = await cur.fetchone()
            if not turno_row or turno_row["min_orden"] != area_row["orden"]:
                raise HTTPException(status_code=400, detail="Aún no es el turno de tu área")

            # Marcar como rechazado y guardar motivo
            await cur.execute(
                """
                UPDATE validaciones
                SET estado = 'RECHAZADO', fecha = NOW(), observacion = %s
                WHERE ps_id = %s AND area_id = %s
                """,
                (body.motivo.strip(), ps_id, area_id),
            )

            # Marcar el PS como RECHAZADO
            await cur.execute(
                "UPDATE paz_salvos SET estado = 'RECHAZADO' WHERE id = %s",
                (ps_id,),
            )

            # Obtener datos para el correo al funcionario
            await cur.execute(
                "SELECT nombre, identificacion, correo FROM paz_salvos WHERE id = %s", (ps_id,)
            )
            ps_row = await cur.fetchone()

            await cur.execute("SELECT nombre, responsable FROM areas WHERE id = %s", (area_id,))
            area_nombre_row = await cur.fetchone()
            area_nombre      = area_nombre_row["nombre"]      if area_nombre_row else "un área"
            area_responsable = area_nombre_row["responsable"] if area_nombre_row else ""

            # Correo del funcionario: primero desde paz_salvos, luego solicitudes_ps
            correo_funcionario = ps_row.get("correo") if ps_row else None
            if not correo_funcionario:
                await cur.execute(
                    """
                    SELECT correo FROM solicitudes_ps
                    WHERE identificacion = %s AND correo IS NOT NULL AND correo != ''
                    ORDER BY fecha_creacion DESC LIMIT 1
                    """,
                    (ps_row["identificacion"],),
                )
                sol_row = await cur.fetchone()
                correo_funcionario = sol_row["correo"] if sol_row else None

        await conn.commit()

    # Enviar correo al funcionario si tiene correo registrado
    if correo_funcionario and ps_row:
        import asyncio
        asyncio.create_task(
            _notificar_rechazo_funcionario(
                correo=correo_funcionario,
                nombre=ps_row["nombre"],
                area=area_nombre,
                responsable=area_responsable,
                motivo=body.motivo.strip(),
            )
        )

    return {"ok": True, "mensaje": "Paz y Salvo rechazado"}


@router.post("/{ps_id}/revalidar")
async def revalidar(
    ps_id: int,
    current_user: dict = Depends(require_role("validador", "admin")),
):
    """Cambia una validación de RECHAZADO a VALIDADO y reactiva el flujo."""
    area_id = current_user.get("area_id")
    if not area_id:
        raise HTTPException(status_code=403, detail="Este usuario no tiene área de validación asignada")

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT id, estado FROM validaciones WHERE ps_id = %s AND area_id = %s",
                (ps_id, area_id),
            )
            val = await cur.fetchone()
            if not val:
                raise HTTPException(status_code=404, detail="Validación no encontrada para esta área")
            if val["estado"] != "RECHAZADO":
                raise HTTPException(status_code=400, detail="Esta validación no está en estado RECHAZADO")

            # Cambiar la validación a VALIDADO
            await cur.execute(
                "UPDATE validaciones SET estado='VALIDADO', fecha=NOW(), observacion=NULL WHERE ps_id=%s AND area_id=%s",
                (ps_id, area_id),
            )

            # Restaurar el PS a EN_TRAMITE si estaba RECHAZADO
            await cur.execute(
                "UPDATE paz_salvos SET estado='EN_TRAMITE' WHERE id=%s AND estado='RECHAZADO'",
                (ps_id,),
            )

            # Verificar si quedan pendientes o avanzar al siguiente orden
            await cur.execute("SELECT orden FROM areas WHERE id=%s", (area_id,))
            area_row = await cur.fetchone()
            area_orden = area_row["orden"]

            await cur.execute(
                """
                SELECT COUNT(*) AS n FROM validaciones v
                JOIN areas a ON a.id = v.area_id
                WHERE v.ps_id=%s AND v.estado='PENDIENTE' AND a.orden=%s
                """,
                (ps_id, area_orden),
            )
            quedan = (await cur.fetchone())["n"]

            if quedan == 0:
                await cur.execute(
                    """
                    SELECT MIN(a.orden) AS next_orden FROM validaciones v
                    JOIN areas a ON a.id = v.area_id
                    WHERE v.ps_id=%s AND v.estado='PENDIENTE'
                    """,
                    (ps_id,),
                )
                nxt = await cur.fetchone()
                if nxt and nxt["next_orden"] is not None:
                    import asyncio
                    asyncio.create_task(enviar_correos_turno(ps_id))
                else:
                    await cur.execute(
                        "UPDATE paz_salvos SET estado='VALIDADO' WHERE id=%s", (ps_id,)
                    )

        await conn.commit()

    return {"ok": True, "mensaje": "Validación cambiada a VALIDADO"}


# ── Notificación de rechazo al funcionario ────────────────────────────────────

async def _notificar_rechazo_funcionario(correo: str, nombre: str, area: str, responsable: str, motivo: str):
    """Envía un correo al funcionario cuando su Paz y Salvo es rechazado."""
    from services.email_service import send_mail, log_email

    asunto = f"Tu Paz y Salvo fue rechazado — HUDN"

    html = f"""
    <!DOCTYPE html>
    <html lang="es">
    <head><meta charset="UTF-8"/></head>
    <body style="margin:0;padding:0;background:#f1f5f9;font-family:Arial,sans-serif;">
      <table width="100%" cellpadding="0" cellspacing="0" style="background:#f1f5f9;padding:32px 0;">
        <tr><td align="center">
          <table width="560" cellpadding="0" cellspacing="0"
            style="background:#ffffff;border-radius:14px;overflow:hidden;
                   box-shadow:0 2px 12px rgba(0,0,0,0.08);">

            <!-- Cabecera roja -->
            <tr>
              <td style="background:#dc2626;padding:28px 32px;text-align:center;">
                <p style="margin:0;color:#ffffff;font-size:11px;letter-spacing:1.5px;
                           text-transform:uppercase;font-weight:700;">
                  Hospital Universitario Departamental de Nariño E.S.E.
                </p>
                <h1 style="margin:10px 0 0;color:#ffffff;font-size:22px;font-weight:800;">
                  ✕ Paz y Salvo Rechazado
                </h1>
              </td>
            </tr>

            <!-- Cuerpo -->
            <tr>
              <td style="padding:32px;">
                <p style="font-size:15px;color:#1e293b;font-weight:700;margin:0 0 8px;">
                  Estimado/a {nombre},
                </p>
                <p style="font-size:14px;color:#475569;line-height:1.7;margin:0 0 24px;">
                  Le informamos que su trámite de <strong>Paz y Salvo</strong> en el
                  Hospital Universitario Departamental de Nariño fue
                  <strong style="color:#dc2626;">rechazado</strong>.
                </p>

                <!-- Área que rechazó -->
                <table width="100%" cellpadding="0" cellspacing="0" style="margin-bottom:16px;">
                  <tr>
                    <td style="background:#f8fafc;border:1px solid #e2e8f0;
                               border-radius:10px;padding:14px 18px;">
                      <table width="100%" cellpadding="0" cellspacing="0">
                        <tr>
                          <td style="width:50%;padding-right:12px;">
                            <p style="margin:0 0 3px;font-size:10px;font-weight:700;
                                       color:#64748b;text-transform:uppercase;letter-spacing:0.7px;">
                              Área
                            </p>
                            <p style="margin:0;font-size:14px;font-weight:700;color:#1e293b;">
                              {area}
                            </p>
                          </td>
                          <td style="width:50%;">
                            <p style="margin:0 0 3px;font-size:10px;font-weight:700;
                                       color:#64748b;text-transform:uppercase;letter-spacing:0.7px;">
                              Responsable
                            </p>
                            <p style="margin:0;font-size:14px;font-weight:700;color:#1e293b;">
                              {responsable}
                            </p>
                          </td>
                        </tr>
                      </table>
                    </td>
                  </tr>
                </table>

                <!-- Motivo -->
                <table width="100%" cellpadding="0" cellspacing="0">
                  <tr>
                    <td style="background:#fef2f2;border:1px solid #fecaca;
                               border-radius:10px;padding:18px 20px;">
                      <p style="margin:0 0 6px;font-size:11px;font-weight:700;
                                 color:#991b1b;text-transform:uppercase;letter-spacing:0.8px;">
                        Motivo del rechazo
                      </p>
                      <p style="margin:0;font-size:14px;color:#7f1d1d;line-height:1.6;">
                        {motivo}
                      </p>
                    </td>
                  </tr>
                </table>

                <p style="font-size:13px;color:#64748b;line-height:1.7;margin:24px 0 0;">
                  Para continuar con su proceso de retiro, por favor comuníquese con el
                  área de <strong>Talento Humano</strong> o directamente con
                  <strong>{responsable}</strong> del área de <strong>{area}</strong>
                  para resolver la situación pendiente.
                </p>
              </td>
            </tr>

            <!-- Pie -->
            <tr>
              <td style="background:#f8fafc;padding:18px 32px;border-top:1px solid #e2e8f0;
                          text-align:center;">
                <p style="margin:0;font-size:11px;color:#94a3b8;">
                  Este es un mensaje automático del sistema de Paz y Salvos — HUDN.<br/>
                  Por favor no responda este correo.
                </p>
              </td>
            </tr>

          </table>
        </td></tr>
      </table>
    </body>
    </html>
    """

    try:
        await send_mail(correo, asunto, html)
        await log_email(None, None, correo, asunto, "ENVIADO")
        print(f"[RECHAZO] Correo enviado a funcionario: {correo}")
    except Exception as e:
        await log_email(None, None, correo, asunto, "ERROR", str(e))
        print(f"[RECHAZO] Error enviando correo a {correo}: {e}")
