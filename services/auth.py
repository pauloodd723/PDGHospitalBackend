"""
Autenticación — versión copia de trabajo independiente.
Solo verifica contra lista_blanca de hudn_pys_dev.
Contraseña fija: 123 para todos los usuarios.
No requiere conexión a SQL Server (DGEMPRES_NEXUS).
"""

from fastapi import APIRouter, HTTPException, Request, Depends
from pydantic import BaseModel
import aiomysql

from database import get_pool_app
from security import create_token, get_current_user

router = APIRouter()

CONTRASENA = "123"


class LoginIn(BaseModel):
    usunombre: str
    usuclave:  str


@router.post("/login")
async def login(body: LoginIn, request: Request):
    usunombre = body.usunombre.strip()

    print(f"\n[LOGIN] ─────────────────────────────────────────")
    print(f"[LOGIN] Usuario : '{usunombre}'")

    # ── Verificar contraseña fija ─────────────────────────────────────────────
    if body.usuclave != CONTRASENA:
        print(f"[LOGIN] FALLO: contraseña incorrecta")
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")

    # ── Verificar lista blanca en hudn_pys_dev ────────────────────────────────
    try:
        pool_app = await get_pool_app()
    except Exception as e:
        raise HTTPException(status_code=503, detail="SIN_CONEXION")

    async with pool_app.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                """
                SELECT lb.usunombre, lb.usuemail, lb.nombre, lb.avatar,
                       lb.rol, lb.area_id,
                       a.nombre      AS area_nombre,
                       a.orden       AS area_orden,
                       a.responsable AS area_responsable
                FROM lista_blanca lb
                LEFT JOIN areas a ON a.id = lb.area_id
                WHERE lb.usunombre = %s AND lb.activo = TRUE
                """,
                (usunombre,),
            )
            entrada_blanca = await cur.fetchone()

    if not entrada_blanca:
        print(f"[LOGIN] FALLO: '{usunombre}' no está en lista_blanca o está inactivo")
        raise HTTPException(
            status_code=403,
            detail="Usuario no autorizado para usar esta aplicación"
        )

    print(f"[LOGIN] Lista blanca: OK — rol='{entrada_blanca['rol']}' ✓")

    # ── Registrar acceso ───────────────────────────────────────────────────────
    ip = request.client.host if request.client else None
    async with pool_app.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO log_accesos (usunombre, nombre, rol, accion, ip) VALUES (%s,%s,%s,'LOGIN',%s)",
                (entrada_blanca["usunombre"], entrada_blanca["nombre"], entrada_blanca["rol"], ip),
            )
            await cur.execute(
                "UPDATE usuarios_app SET ultimo_login=NOW(), total_logins=total_logins+1 WHERE usunombre=%s",
                (entrada_blanca["usunombre"],),
            )
        await conn.commit()

    # ── Emitir JWT ─────────────────────────────────────────────────────────────
    nombre_completo = entrada_blanca["nombre"]

    token = create_token({
        "usunombre":       entrada_blanca["usunombre"],
        "usuemail":        entrada_blanca["usuemail"],
        "nombre":          entrada_blanca["nombre"],
        "nombre_completo": nombre_completo,
        "avatar":          entrada_blanca["avatar"],
        "rol":             entrada_blanca["rol"],
        "area_id":         entrada_blanca["area_id"],
        "area_nombre":     entrada_blanca["area_nombre"],
        "area_orden":      entrada_blanca["area_orden"],
        "area_responsable": entrada_blanca.get("area_responsable") or "",
    })

    print(f"[LOGIN] JWT emitido para '{usunombre}' — rol='{entrada_blanca['rol']}' ✓")

    return {
        "token": token,
        "user": {
            "usunombre":      entrada_blanca["usunombre"],
            "usuemail":       entrada_blanca["usuemail"],
            "nombre":         entrada_blanca["nombre"],
            "nombreCompleto": nombre_completo,
            "avatar":         entrada_blanca["avatar"],
            "rol":            entrada_blanca["rol"],
            "areaId":           entrada_blanca["area_id"],
            "areaNombre":       entrada_blanca["area_nombre"],
            "areaOrden":        entrada_blanca["area_orden"],
            "areaResponsable":  entrada_blanca.get("area_responsable") or "",
        },
    }


@router.post("/logout")
async def logout(request: Request, current_user: dict = Depends(get_current_user)):
    pool_app = await get_pool_app()
    ip = request.client.host if request.client else None
    async with pool_app.acquire() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "INSERT INTO log_accesos (usunombre, nombre, rol, accion, ip) VALUES (%s,%s,%s,'LOGOUT',%s)",
                (current_user["usunombre"], current_user["nombre"], current_user["rol"], ip),
            )
        await conn.commit()
    return {"ok": True}


@router.get("/me")
async def me(current_user: dict = Depends(get_current_user)):
    return current_user
