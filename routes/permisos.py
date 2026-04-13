"""
Permisos y Claves — flujo de firma secuencial por orden.
Orden 1: Funcionario a contratar
Orden 2: Coordinador del área + Responsable contratista + Coordinador gestión información (paralelo)
Orden 3: VBO Coordinador Talento Humano
"""
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List
from datetime import date
import aiomysql
import json

from database import get_pool_app, get_firma_sgc
from security import get_current_user, require_role, decode_token, create_firma_token
from config import settings

router = APIRouter()


class NuevoPCIn(BaseModel):
    identificacion:              str
    nombre:                      str
    lugar_expedicion:            Optional[str] = None
    direccion_residencia:        Optional[str] = None
    tel_celular:                 Optional[str] = None
    correo_personal:             Optional[str] = None
    tel_fijo:                    Optional[str] = None
    cargo:                       Optional[str] = None
    tipo_vinculacion:            Optional[str] = None
    area_servicios:              Optional[str] = None
    fecha_inicio:                Optional[date] = None
    fecha_fin:                   Optional[date] = None
    num_registro:                Optional[str] = None
    empresa_contratista:         Optional[str] = None
    direccion_contratista:       Optional[str] = None
    tel_contratista:             Optional[str] = None
    permisos:                    Optional[List[str]] = []
    fecha_diligenciamiento:      Optional[date] = None
    fecha_entrenamiento:         Optional[date] = None
    hora_inicio:                 Optional[str] = None
    hora_fin:                    Optional[str] = None
    responsable_entrenamiento:   Optional[str] = None
    entrenamiento_en:            Optional[List[str]] = []
    fecha_recepcion_th:          Optional[date] = None
    borrador:                    bool = False
    # correo_funcionario: el correo del funcionario a contratar viene aquí
    # (no tiene cuenta en el sistema, solo recibe el correo)
    correo_funcionario:          Optional[str] = None


# ── Helper: armar PC con firmas ───────────────────────────────────────────────

async def _get_pc_con_firmas(cur, pc_id: int) -> Optional[dict]:
    await cur.execute("SELECT * FROM permisos_claves WHERE id = %s", (pc_id,))
    pc = await cur.fetchone()
    if not pc:
        return None
    for campo in ("permisos", "entrenamiento_en"):
        val = pc.get(campo)
        if isinstance(val, str):
            try:
                pc[campo] = json.loads(val)
            except Exception:
                pc[campo] = []
    for campo in ("fecha_inicio", "fecha_fin", "fecha_diligenciamiento",
                  "fecha_entrenamiento", "fecha_recepcion_th", "fecha_creacion"):
        if pc.get(campo):
            pc[campo] = str(pc[campo])
    await cur.execute(
        """
        SELECT f.id, f.pc_id, f.firmante_cfg_id, f.lb_id,
               f.orden, f.rol_label, f.estado, f.fecha,
               f.firma_imagen IS NOT NULL AS tiene_firma,
               lb.nombre AS firmante_nombre, lb.usunombre, lb.usuemail
        FROM firmas_pc f
        JOIN lista_blanca lb ON lb.id = f.lb_id
        WHERE f.pc_id = %s
        ORDER BY f.orden, f.id
        """,
        (pc_id,),
    )
    firmas = await cur.fetchall()
    for f in firmas:
        f["fecha"] = str(f["fecha"]) if f["fecha"] else None
        f["tiene_firma"] = bool(f["tiene_firma"])
    pc["firmas"] = firmas
    return pc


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
                "SELECT * FROM permisos_claves WHERE archivado = %s ORDER BY fecha_creacion DESC",
                (archivado,),
            )
            rows = await cur.fetchall()
            result = []
            for pc in rows:
                for campo in ("permisos", "entrenamiento_en"):
                    val = pc.get(campo)
                    if isinstance(val, str):
                        try:
                            pc[campo] = json.loads(val)
                        except Exception:
                            pc[campo] = []
                for campo in ("fecha_inicio", "fecha_fin", "fecha_diligenciamiento",
                              "fecha_entrenamiento", "fecha_recepcion_th", "fecha_creacion"):
                    if pc.get(campo):
                        pc[campo] = str(pc[campo])
                await cur.execute(
                    """
                    SELECT f.firmante_cfg_id, f.lb_id, f.orden, f.rol_label,
                           f.estado, f.fecha,
                           lb.nombre AS firmante_nombre
                    FROM firmas_pc f
                    JOIN lista_blanca lb ON lb.id = f.lb_id
                    WHERE f.pc_id = %s ORDER BY f.orden
                    """,
                    (pc["id"],),
                )
                firmas = await cur.fetchall()
                for f in firmas:
                    f["fecha"] = str(f["fecha"]) if f["fecha"] else None
                pc["firmas"] = firmas
                result.append(pc)
    return result


@router.get("/firmantes-config")
async def get_firmantes_config(
    current_user: dict = Depends(get_current_user),
):
    """Lista los firmantes configurados (para el admin y para armar el formulario)."""
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("""
                SELECT fc.id, fc.lb_id, fc.rol_label, fc.orden, fc.activo,
                       lb.nombre, lb.usunombre, lb.usuemail, lb.avatar
                FROM firmantes_config fc
                JOIN lista_blanca lb ON lb.id = fc.lb_id
                WHERE fc.activo = TRUE
                ORDER BY fc.orden, fc.id
            """)
            rows = await cur.fetchall()
    return rows


@router.get("/{pc_id}")
async def detalle(
    pc_id: int,
    current_user: dict = Depends(get_current_user),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            pc = await _get_pc_con_firmas(cur, pc_id)
    if not pc:
        raise HTTPException(status_code=404, detail="Permiso no encontrado")
    return pc


@router.post("")
async def crear(
    body: NuevoPCIn,
    current_user: dict = Depends(require_role("permisos", "admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            estado = "BORRADOR" if body.borrador else "EN_TRAMITE"

            # Guardar correo del funcionario en correo_personal si viene
            correo_func = body.correo_funcionario or body.correo_personal

            await cur.execute(
                """
                INSERT INTO permisos_claves
                    (identificacion, nombre, lugar_expedicion,
                     direccion_residencia, tel_celular, correo_personal,
                     tel_fijo, cargo, tipo_vinculacion, area_servicios,
                     fecha_inicio, fecha_fin, num_registro,
                     empresa_contratista, direccion_contratista, tel_contratista,
                     permisos, fecha_diligenciamiento, fecha_entrenamiento,
                     hora_inicio, hora_fin, responsable_entrenamiento,
                     entrenamiento_en, fecha_recepcion_th,
                     estado, creado_por)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    body.identificacion, body.nombre, body.lugar_expedicion,
                    body.direccion_residencia, body.tel_celular, correo_func,
                    body.tel_fijo, body.cargo, body.tipo_vinculacion, body.area_servicios,
                    body.fecha_inicio, body.fecha_fin, body.num_registro,
                    body.empresa_contratista, body.direccion_contratista, body.tel_contratista,
                    json.dumps(body.permisos or []),
                    body.fecha_diligenciamiento, body.fecha_entrenamiento,
                    body.hora_inicio, body.hora_fin, body.responsable_entrenamiento,
                    json.dumps(body.entrenamiento_en or []),
                    body.fecha_recepcion_th,
                    estado, current_user["usunombre"],
                ),
            )
            pc_id = cur.lastrowid

            # Crear firmas desde firmantes_config activos
            await cur.execute("""
                SELECT fc.id, fc.lb_id, fc.orden, fc.rol_label
                FROM firmantes_config fc
                WHERE fc.activo = TRUE
                ORDER BY fc.orden, fc.id
            """)
            firmantes = await cur.fetchall()

            if not firmantes:
                raise HTTPException(
                    status_code=400,
                    detail="No hay firmantes configurados. El admin debe configurarlos primero."
                )

            for f in firmantes:
                await cur.execute(
                    """
                    INSERT INTO firmas_pc
                        (pc_id, firmante_cfg_id, lb_id, orden, rol_label)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (pc_id, f["id"], f["lb_id"], f["orden"], f["rol_label"]),
                )

        await conn.commit()

    # Enviar correos al primer turno (orden 1) si no es borrador
    if not body.borrador:
        import asyncio
        asyncio.create_task(enviar_correos_turno_pc(pc_id))

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            pc = await _get_pc_con_firmas(cur, pc_id)
    return pc


@router.patch("/{pc_id}/archivar")
async def archivar(
    pc_id: int,
    current_user: dict = Depends(require_role("permisos", "admin")),
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "UPDATE permisos_claves SET archivado = TRUE WHERE id = %s",
                (pc_id,),
            )
        await conn.commit()
    return {"ok": True}


# ── Endpoint de firma (público — llega por link del correo) ───────────────────

@router.get("/firmar/por-token")
async def pc_por_token(token: str):
    """
    Endpoint público: el firmador llega con el token del correo.
    Devuelve los datos del PC y la firma escaneada del usuario.
    """
    try:
        payload = decode_token(token)
    except Exception:
        raise HTTPException(status_code=401, detail="Token inválido o expirado")

    if payload.get("tipo") != "firma_pc":
        raise HTTPException(status_code=400, detail="Token no válido para firma de PC")

    pc_id           = payload["pc_id"]
    firmante_cfg_id = payload["firmante_cfg_id"]
    usunombre       = payload["usunombre"]

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            pc = await _get_pc_con_firmas(cur, pc_id)
            if not pc:
                raise HTTPException(status_code=404, detail="Permiso no encontrado")

            # Verificar que la firma todavía está pendiente
            await cur.execute(
                "SELECT * FROM firmas_pc WHERE pc_id=%s AND firmante_cfg_id=%s",
                (pc_id, firmante_cfg_id),
            )
            firma_row = await cur.fetchone()

    if not firma_row:
        raise HTTPException(status_code=404, detail="Firma no encontrada")

    # Traer firma escaneada de SGC_HUDN
    firma_imagen = await get_firma_sgc(usunombre)

    return {
        "pc":             pc,
        "firmante_cfg_id": firmante_cfg_id,
        "usunombre":      usunombre,
        "firma_estado":   firma_row["estado"],
        "firma_imagen":   firma_imagen,
        "token_ok":       True,
    }


@router.post("/firmar/{pc_id}")
async def firmar(
    pc_id: int,
    token: str,
    current_user: dict = Depends(require_role("firmador", "admin")),
):
    """
    El firmador confirma su firma. Se valida el token del correo y se registra.
    La firma escaneada se copia de SGC_HUDN y se guarda en firmas_pc.firma_imagen.
    """
    try:
        payload = decode_token(token)
    except Exception:
        raise HTTPException(status_code=401, detail="Token inválido o expirado")

    if payload.get("tipo") != "firma_pc":
        raise HTTPException(status_code=400, detail="Token no válido")

    firmante_cfg_id = payload["firmante_cfg_id"]
    usunombre       = current_user["usunombre"]

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                "SELECT * FROM firmas_pc WHERE pc_id=%s AND firmante_cfg_id=%s",
                (pc_id, firmante_cfg_id),
            )
            firma_row = await cur.fetchone()
            if not firma_row:
                raise HTTPException(status_code=404, detail="Firma no encontrada")
            if firma_row["estado"] == "FIRMADO":
                raise HTTPException(status_code=400, detail="Ya firmaste este documento")

            orden_actual = firma_row["orden"]

            # Verificar que es su turno (el mínimo orden pendiente del PC)
            await cur.execute(
                """
                SELECT MIN(orden) AS min_orden
                FROM firmas_pc
                WHERE pc_id = %s AND estado = 'PENDIENTE'
                """,
                (pc_id,),
            )
            turno = await cur.fetchone()
            if not turno or turno["min_orden"] != orden_actual:
                raise HTTPException(status_code=400, detail="Aún no es tu turno para firmar")

            # Leer firma escaneada de SGC_HUDN
            firma_imagen = await get_firma_sgc(usunombre)

            # Marcar como firmado
            await cur.execute(
                """
                UPDATE firmas_pc
                SET estado='FIRMADO', fecha=NOW(), firma_imagen=%s
                WHERE pc_id=%s AND firmante_cfg_id=%s
                """,
                (firma_imagen, pc_id, firmante_cfg_id),
            )

            # ¿Quedan pendientes en este mismo orden?
            await cur.execute(
                "SELECT COUNT(*) AS n FROM firmas_pc WHERE pc_id=%s AND estado='PENDIENTE' AND orden=%s",
                (pc_id, orden_actual),
            )
            quedan = (await cur.fetchone())["n"]

            if quedan == 0:
                # Ver si hay siguiente orden
                await cur.execute(
                    "SELECT MIN(orden) AS next_orden FROM firmas_pc WHERE pc_id=%s AND estado='PENDIENTE'",
                    (pc_id,),
                )
                nxt = await cur.fetchone()

                if nxt and nxt["next_orden"] is not None:
                    import asyncio
                    asyncio.create_task(enviar_correos_turno_pc(pc_id))
                else:
                    # Todo firmado
                    await cur.execute(
                        "UPDATE permisos_claves SET estado='VALIDADO' WHERE id=%s",
                        (pc_id,),
                    )

        await conn.commit()

    return {"ok": True, "mensaje": "Firma registrada correctamente"}


# ── Envío de correos por turno ────────────────────────────────────────────────

async def enviar_correos_turno_pc(pc_id: int):
    """
    Lee de firmas_pc el mínimo orden pendiente y envía correo a cada firmador de ese orden.
    Para orden 1 (funcionario) usa correo_personal del PC.
    Para órdenes 2 y 3 usa usuemail de lista_blanca.
    """
    from services.email_service import send_mail, log_email_pc

    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute("SELECT * FROM permisos_claves WHERE id=%s", (pc_id,))
            pc = await cur.fetchone()
            if not pc:
                return

            await cur.execute(
                "SELECT MIN(orden) AS min_orden FROM firmas_pc WHERE pc_id=%s AND estado='PENDIENTE'",
                (pc_id,),
            )
            row = await cur.fetchone()
            if not row or row["min_orden"] is None:
                return
            orden = row["min_orden"]

            await cur.execute(
                """
                SELECT f.id AS firma_id, f.firmante_cfg_id, f.lb_id, f.rol_label,
                       lb.usunombre, lb.usuemail, lb.nombre AS firmante_nombre
                FROM firmas_pc f
                JOIN lista_blanca lb ON lb.id = f.lb_id
                WHERE f.pc_id=%s AND f.estado='PENDIENTE' AND f.orden=%s
                """,
                (pc_id, orden),
            )
            firmantes_turno = await cur.fetchall()

    from security import create_firma_token
    from database import query_sqlserver

    for firmante in firmantes_turno:
        token = create_firma_token(pc_id, firmante["firmante_cfg_id"], firmante["usunombre"])
        link  = f"{settings.frontend_url}/firmar-pc?token={token}&pc={pc_id}"

        # Para orden 1 (funcionario a contratar) el correo viene del campo correo_personal del PC
        if orden == 1:
            correo_dest = pc.get("correo_personal") or firmante["usuemail"]
        else:
            correo_dest = firmante["usuemail"]

        if not correo_dest:
            print(f"[PC_MAIL] Sin correo para {firmante['firmante_nombre']} — omitiendo")
            continue

        # Nombre completo desde SQL Server si existe
        nombre_dest = firmante["firmante_nombre"]
        if orden != 1:
            try:
                rows_ss = await query_sqlserver(
                    "SELECT USUDESCRI FROM genusuario WHERE USUNOMBRE=?",
                    (firmante["usunombre"],),
                )
                if rows_ss and rows_ss[0].get("USUDESCRI"):
                    nombre_dest = rows_ss[0]["USUDESCRI"].strip()
            except Exception:
                pass

        html   = _build_email_pc(pc, firmante["rol_label"], nombre_dest, link, orden)
        asunto = f"Firma requerida — Permisos y Claves: {pc['nombre']}"

        try:
            await send_mail(correo_dest, asunto, html)
            await log_email_pc(pc_id, correo_dest, asunto, "ENVIADO")
        except Exception as e:
            await log_email_pc(pc_id, correo_dest, asunto, "ERROR", str(e))


def _build_email_pc(pc: dict, rol_label: str, nombre_dest: str, link: str, orden: int) -> str:
    anti_clip = ("&nbsp;&zwnj;" * 30) * 4
    accion = "firmar" if orden > 0 else "revisar"
    return f"""<!DOCTYPE html>
<html lang="es">
<head><meta charset="UTF-8"><title>Firma Permisos y Claves — HUDN</title></head>
<body style="margin:0;padding:0;background:#f0f4f8;font-family:Arial,Helvetica,sans-serif;">
  <div style="display:none;max-height:0;overflow:hidden;">{anti_clip}</div>
  <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background:#f0f4f8;padding:32px 16px;">
    <tr><td align="center">
      <table width="100%" cellpadding="0" cellspacing="0" border="0"
             style="max-width:560px;background:#fff;border-radius:14px;box-shadow:0 4px 24px rgba(0,0,0,.09);overflow:hidden;">
        <tr>
          <td style="background:linear-gradient(135deg,#7c3aed,#6d28d9);padding:28px 32px;text-align:center;">
            <p style="margin:0 0 6px;font-size:13px;color:rgba(255,255,255,.75);letter-spacing:1px;text-transform:uppercase;">
              Hospital Universitario Departamental de Nariño E.S.E.
            </p>
            <h1 style="margin:0;font-size:20px;font-weight:800;color:#fff;">Solicitud de Firma</h1>
            <p style="margin:6px 0 0;font-size:13px;color:rgba(255,255,255,.85);">
              Asignación de Permisos y Claves
            </p>
          </td>
        </tr>
        <tr>
          <td style="padding:28px 32px 0;">
            <p style="margin:0;font-size:14px;color:#475569;line-height:1.6;">
              Estimado(a) <strong style="color:#0f172a;">{nombre_dest}</strong>,
            </p>
            <p style="margin:8px 0 0;font-size:14px;color:#475569;line-height:1.6;">
              Se requiere su firma como <strong style="color:#7c3aed;">{rol_label}</strong>
              para el siguiente documento de Permisos y Claves:
            </p>
          </td>
        </tr>
        <tr>
          <td style="padding:20px 32px 0;">
            <table width="100%" cellpadding="0" cellspacing="0" border="0"
                   style="background:#f8fafc;border:1px solid #e2e8f0;border-radius:10px;overflow:hidden;">
              <tr><td style="padding:16px 20px;">
                <table width="100%" cellpadding="0" cellspacing="0" border="0">
                  <tr>
                    <td style="padding:5px 0;font-size:12px;color:#64748b;font-weight:700;width:38%;">Funcionario</td>
                    <td style="padding:5px 0;font-size:13px;color:#0f172a;font-weight:600;">{pc['nombre']}</td>
                  </tr>
                  <tr>
                    <td style="padding:5px 0;font-size:12px;color:#64748b;font-weight:700;">Identificación</td>
                    <td style="padding:5px 0;font-size:13px;color:#0f172a;font-weight:600;">{pc['identificacion']}</td>
                  </tr>
                  <tr>
                    <td style="padding:5px 0;font-size:12px;color:#64748b;font-weight:700;">Cargo</td>
                    <td style="padding:5px 0;font-size:13px;color:#0f172a;font-weight:600;">{pc.get('cargo','—')}</td>
                  </tr>
                  <tr>
                    <td style="padding:5px 0;font-size:12px;color:#64748b;font-weight:700;">Área</td>
                    <td style="padding:5px 0;font-size:13px;color:#0f172a;font-weight:600;">{pc.get('area_servicios','—')}</td>
                  </tr>
                </table>
              </td></tr>
            </table>
          </td>
        </tr>
        <tr>
          <td style="padding:28px 32px 0;text-align:center;">
            <a href="{link}"
               style="display:inline-block;background:linear-gradient(135deg,#7c3aed,#6d28d9);
                      color:#fff !important;text-decoration:none;font-weight:800;
                      font-size:16px;padding:16px 40px;border-radius:10px;
                      box-shadow:0 4px 14px rgba(124,58,237,.4);">
              ✍&nbsp;&nbsp;Firmar documento
            </a>
          </td>
        </tr>
        <tr>
          <td style="padding:16px 32px 0;text-align:center;">
            <p style="margin:0;font-size:11px;color:#94a3b8;">
              Si el botón no funciona, copia y pega en tu navegador:
            </p>
            <p style="margin:6px 0 0;font-size:10px;color:#94a3b8;word-break:break-all;">{link}</p>
          </td>
        </tr>
        <tr>
          <td style="padding:24px 32px 28px;">
            <table width="100%" cellpadding="0" cellspacing="0" border="0"
                   style="border-top:1px solid #e2e8f0;padding-top:20px;">
              <tr><td style="font-size:11px;color:#94a3b8;line-height:1.7;text-align:center;">
                Enlace personal e intransferible. Válido por <strong style="color:#64748b;">72 horas</strong>.<br>
                <strong style="color:#64748b;">Hospital Universitario Departamental de Nariño E.S.E.</strong><br>
                Sistema de Gestión de Permisos y Claves
              </td></tr>
            </table>
          </td>
        </tr>
      </table>
    </td></tr>
  </table>
</body>
</html>"""
