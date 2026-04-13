"""
Servicio de correo.
Los destinatarios se leen siempre de la BD (lista_blanca / areas),
nunca de constantes hardcodeadas.
"""

import smtplib
import asyncio
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from config import settings
from database import get_pool_app
import aiomysql


# ── Envío ─────────────────────────────────────────────────────────────────────

async def send_mail(to: str, subject: str, html: str) -> bool:
    if not settings.mail_host or not settings.mail_user:
        print(f"[MAIL] SMTP no configurado — correo para {to} no enviado.")
        return False
    msg = MIMEMultipart("alternative")
    msg["From"]    = settings.mail_from or settings.mail_user
    msg["To"]      = to
    msg["Subject"] = subject
    msg.attach(MIMEText(html, "html", "utf-8"))
    try:
        loop = asyncio.get_event_loop()
        await loop.run_in_executor(None, _send_sync, msg, to)
        return True
    except Exception as e:
        print(f"[MAIL ERROR] {to}: {e}")
        raise


def _send_sync(msg: MIMEMultipart, to: str):
    with smtplib.SMTP(settings.mail_host, settings.mail_port) as srv:
        srv.ehlo()
        srv.starttls()
        srv.login(settings.mail_user, settings.mail_pass)
        srv.sendmail(msg["From"], to, msg.as_string())


# ── Log ───────────────────────────────────────────────────────────────────────

async def log_email(
    ps_id: Optional[int],
    area_id: Optional[int],
    destinatario: str,
    asunto: str,
    estado: str,
    error_msg: str = None,
):
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO email_log
                    (ps_id, area_id, destinatario, asunto, estado, error_msg)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (ps_id, area_id, destinatario, asunto, estado, error_msg),
            )
        await conn.commit()


async def log_email_pc(
    pc_id: Optional[int],
    destinatario: str,
    asunto: str,
    estado: str,
    error_msg: str = None,
):
    """Log de correo para permisos y claves."""
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                """
                INSERT INTO email_log
                    (pc_id, destinatario, asunto, estado, error_msg)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (pc_id, destinatario, asunto, estado, error_msg),
            )
        await conn.commit()


# ── Template correo de validación de Paz y Salvo ─────────────────────────────

def build_email_ps(ps: dict, area: dict, link: str, orden: int, nombre_completo: str = "") -> str:
    fecha_retiro = str(ps.get("fecha_retiro", ""))

    # ── Texto invisible anti-Gmail-clipping ───────────────────────────────────
    # Gmail corta correos que superen ~102KB o que detecta como repetitivos.
    # Este bloque de texto invisible fuerza a Gmail a mostrar el correo completo
    # sin activar el botón de "..." que oculta el botón de acción.
    anti_clip = (
        "&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;"
        "&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;"
        "&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;"
        "&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;"
        "&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;"
        "&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;"
    ) * 6

    return f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="x-apple-disable-message-reformatting">
  <title>Validación Paz y Salvo — HUDN</title>
</head>
<body style="margin:0;padding:0;background:#f0f4f8;font-family:Arial,Helvetica,sans-serif;">

  <!--[if mso]><table width="100%"><tr><td><![endif]-->

  <!-- Anti-clip invisible — evita que Gmail muestre "..." y oculte el botón -->
  <div style="display:none;max-height:0;overflow:hidden;mso-hide:all;font-size:1px;color:#f0f4f8;line-height:1px;">
    {anti_clip}
  </div>

  <table width="100%" cellpadding="0" cellspacing="0" border="0"
         style="background:#f0f4f8;padding:32px 16px;">
    <tr>
      <td align="center">
        <table width="100%" cellpadding="0" cellspacing="0" border="0"
               style="max-width:560px;background:#ffffff;border-radius:14px;
                      box-shadow:0 4px 24px rgba(0,0,0,0.09);overflow:hidden;">

          <!-- HEADER -->
          <tr>
            <td style="background:linear-gradient(135deg,#0284c7,#0369a1);
                       padding:28px 32px;text-align:center;">
              <p style="margin:0 0 6px;font-size:13px;color:rgba(255,255,255,0.75);
                         letter-spacing:1px;text-transform:uppercase;">
                Hospital Universitario Departamental de Nariño E.S.E.
              </p>
              <h1 style="margin:0;font-size:20px;font-weight:800;color:#ffffff;
                          letter-spacing:-0.3px;">
                Solicitud de Validación
              </h1>
              <p style="margin:6px 0 0;font-size:13px;color:rgba(255,255,255,0.85);">
                Sistema de Paz y Salvos
              </p>
            </td>
          </tr>

          <!-- SALUDO -->
          <tr>
            <td style="padding:28px 32px 0;">
              <p style="margin:0;font-size:14px;color:#475569;line-height:1.6;">
                Estimado(a) <strong style="color:#0f172a;">{nombre_completo or area['responsable']}</strong>,
              </p>
              <p style="margin:8px 0 0;font-size:14px;color:#475569;line-height:1.6;">
                Se requiere su validación como responsable del area 
                <strong style="color:#0f172a;">{area['responsable']}</strong>
                para el siguiente Paz y Salvo:
              </p>
            </td>
          </tr>

          <!-- INFO DEL PS -->
          <tr>
            <td style="padding:20px 32px 0;">
              <table width="100%" cellpadding="0" cellspacing="0" border="0"
                     style="background:#f8fafc;border:1px solid #e2e8f0;
                            border-radius:10px;overflow:hidden;">
                <tr>
                  <td style="padding:16px 20px;">

                    <table width="100%" cellpadding="0" cellspacing="0" border="0">
                      <tr>
                        <td style="padding:5px 0;font-size:12px;color:#64748b;
                                   font-weight:700;width:38%;vertical-align:top;">
                          Funcionario
                        </td>
                        <td style="padding:5px 0;font-size:13px;color:#0f172a;
                                   font-weight:600;vertical-align:top;">
                          {ps['nombre']}
                        </td>
                      </tr>
                      <tr>
                        <td style="padding:5px 0;font-size:12px;color:#64748b;
                                   font-weight:700;vertical-align:top;">
                          Identificación
                        </td>
                        <td style="padding:5px 0;font-size:13px;color:#0f172a;
                                   font-weight:600;vertical-align:top;">
                          {ps['identificacion']}
                        </td>
                      </tr>
                      <tr>
                        <td style="padding:5px 0;font-size:12px;color:#64748b;
                                   font-weight:700;vertical-align:top;">
                          Cargo
                        </td>
                        <td style="padding:5px 0;font-size:13px;color:#0f172a;
                                   font-weight:600;vertical-align:top;">
                          {ps['cargo']}
                        </td>
                      </tr>
                      <tr>
                        <td style="padding:5px 0;font-size:12px;color:#64748b;
                                   font-weight:700;vertical-align:top;">
                          Dependencia
                        </td>
                        <td style="padding:5px 0;font-size:13px;color:#0f172a;
                                   font-weight:600;vertical-align:top;">
                          {ps['dependencia']}
                        </td>
                      </tr>
                      <tr>
                        <td style="padding:5px 0;font-size:12px;color:#64748b;
                                   font-weight:700;vertical-align:top;">
                          Fecha de retiro
                        </td>
                        <td style="padding:5px 0;font-size:13px;color:#0f172a;
                                   font-weight:600;vertical-align:top;">
                          {fecha_retiro}
                        </td>
                      </tr>
                    </table>

                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- BOTÓN PRINCIPAL -->
          <tr>
            <td style="padding:28px 32px 0;text-align:center;">
              <a href="{link}"
                 style="display:inline-block;background:linear-gradient(135deg,#0284c7,#0369a1);
                        color:#ffffff !important;text-decoration:none;font-weight:800;
                        font-size:16px;letter-spacing:0.2px;padding:16px 40px;
                        border-radius:10px;box-shadow:0 4px 14px rgba(2,132,199,0.4);">
                &#10003;&nbsp;&nbsp;Validar Paz y Salvo
              </a>
            </td>
          </tr>

          <!-- NOTA LINK ALTERNATIVO -->
          <tr>
            <td style="padding:16px 32px 0;text-align:center;">
              <p style="margin:0;font-size:11px;color:#94a3b8;line-height:1.6;">
                Si el botón no funciona, copia y pega este enlace en tu navegador:
              </p>
              <p style="margin:6px 0 0;font-size:10px;color:#94a3b8;
                         word-break:break-all;line-height:1.5;">
                {link}
              </p>
            </td>
          </tr>

          <!-- FOOTER -->
          <tr>
            <td style="padding:24px 32px 28px;">
              <table width="100%" cellpadding="0" cellspacing="0" border="0"
                     style="border-top:1px solid #e2e8f0;padding-top:20px;">
                <tr>
                  <td style="font-size:11px;color:#94a3b8;line-height:1.7;
                              text-align:center;">
                    Este enlace es personal e intransferible. Válido por
                    <strong style="color:#64748b;">72 horas</strong>.<br>
                    No reenvíe este correo a otras personas.<br><br>
                    <strong style="color:#64748b;">
                      Hospital Universitario Departamental de Nariño E.S.E.
                    </strong><br>
                    Sistema de Gestión de Paz y Salvos
                  </td>
                </tr>
              </table>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>

  <!--[if mso]></td></tr></table><![endif]-->

</body>
</html>"""


# ── Enviar correos del turno actual de un PS ──────────────────────────────────

async def enviar_correos_turno(ps_id: int):
    """
    Lee de la BD las áreas con validaciones PENDIENTE en el orden más bajo,
    obtiene el correo del validador desde lista_blanca, y envía el link.
    """
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:

            # Datos del PS
            await cur.execute("SELECT * FROM paz_salvos WHERE id = %s", (ps_id,))
            ps = await cur.fetchone()
            if not ps:
                return

            # Mínimo orden con pendientes
            await cur.execute(
                """
                SELECT MIN(a.orden) AS min_orden
                FROM validaciones v
                JOIN areas a ON a.id = v.area_id
                WHERE v.ps_id = %s AND v.estado = 'PENDIENTE'
                """,
                (ps_id,),
            )
            row = await cur.fetchone()
            if not row or row["min_orden"] is None:
                return
            orden = row["min_orden"]

            # Áreas de ese orden con sus validadores en lista_blanca
            await cur.execute(
                """
                SELECT a.id AS area_id, a.nombre AS area_nombre,
                       a.responsable, a.orden,
                       lb.usuemail, lb.usunombre
                FROM validaciones v
                JOIN areas a ON a.id = v.area_id
                JOIN lista_blanca lb ON lb.area_id = a.id AND lb.activo = TRUE
                WHERE v.ps_id = %s AND v.estado = 'PENDIENTE' AND a.orden = %s
                """,
                (ps_id, orden),
            )
            areas_con_validador = await cur.fetchall()

    from security import create_validacion_token
    from database import query_sqlserver

    for area in areas_con_validador:
        token = create_validacion_token(area["area_id"], ps_id, area["usunombre"])
        link  = f"{settings.frontend_url}/validar?token={token}&ps={ps_id}"

        # Traer nombre completo del validador desde SQL Server (USUDESCRI)
        nombre_completo = area["responsable"]  # fallback al responsable del área
        try:
            rows_ss = await query_sqlserver(
                "SELECT USUDESCRI FROM genusuario WHERE USUNOMBRE = ?",
                (area["usunombre"],),
            )
            if rows_ss and rows_ss[0].get("USUDESCRI"):
                nombre_completo = rows_ss[0]["USUDESCRI"].strip()
        except Exception:
            pass  # Si falla SQL Server, usar el responsable del área como fallback

        area_dict = {
            "responsable": area["responsable"],
            "nombre":      area["area_nombre"],
        }
        html   = build_email_ps(ps, area_dict, link, orden, nombre_completo)
        asunto = f"Validación requerida — Paz y Salvo: {ps['nombre']}"

        try:
            await send_mail(area["usuemail"], asunto, html)
            await log_email(ps_id, area["area_id"], area["usuemail"], asunto, "ENVIADO")
        except Exception as e:
            await log_email(ps_id, area["area_id"], area["usuemail"], asunto, "ERROR", str(e))
