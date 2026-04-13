"""
Autenticación:
1. Consulta genusuario en SQL Server (usuario + MD5 de contraseña)
2. Verifica que el usuario esté en lista_blanca de hudn_pys (MySQL)
3. Devuelve JWT
"""

from fastapi import APIRouter, HTTPException, Request, Depends
from pydantic import BaseModel
import aiomysql

from database import query_sqlserver, get_pool_app
from security import md5_vbnet, create_token, get_current_user

router = APIRouter()


class LoginIn(BaseModel):
    usunombre: str
    usuclave:  str


@router.post("/login")
async def login(body: LoginIn, request: Request):
    usunombre  = body.usunombre.strip()
    clave_hash = md5_vbnet(body.usuclave)

    print(f"\n[LOGIN] ─────────────────────────────────────────")
    print(f"[LOGIN] Usuario   : '{usunombre}'")
    print(f"[LOGIN] Hash MD5  : '{clave_hash}'")

    # ── 1. SQL Server: verificar usuario + contraseña ─────────────────────────
    try:
        rows = await query_sqlserver(
            "SELECT USUNOMBRE, USUCLAVE, USUEMAIL, USUDESCRI FROM genusuario WHERE USUNOMBRE = ?",
            (usunombre,),
        )
    except Exception as e:
        print(f"[LOGIN] ERROR SQL Server: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"No se pudo conectar al servidor principal: {str(e)}"
        )

    if not rows:
        print(f"[LOGIN] FALLO: '{usunombre}' no existe en genusuario")
        raise HTTPException(status_code=401, detail="Usuario no encontrado en el sistema")

    usuario = rows[0]
    print(f"[LOGIN] Usuario encontrado en SQL Server: OK")
    print(f"[LOGIN] Hash en BD     : '{usuario['USUCLAVE']}'")
    print(f"[LOGIN] Hash calculado : '{clave_hash}'")
    print(f"[LOGIN] ¿Coinciden?    : {usuario['USUCLAVE'] == clave_hash}")

    if usuario["USUCLAVE"] != clave_hash:
        print(f"[LOGIN] FALLO: contraseña incorrecta")
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")

    print(f"[LOGIN] SQL Server: autenticación exitosa ✓")

    # ── 2. MySQL hudn_pys: verificar lista blanca ─────────────────────────────
    try:
        pool_app = await get_pool_app()
    except Exception as e:
        print(f"[LOGIN] ERROR MySQL hudn_pys: {e}")
        raise HTTPException(status_code=500, detail=f"No se pudo conectar a la BD local: {str(e)}")

    async with pool_app.acquire() as conn:
        async with conn.cursor(aiomysql.DictCursor) as cur:
            await cur.execute(
                """
                SELECT lb.usunombre, lb.usuemail, lb.nombre, lb.avatar,
                       lb.rol, lb.area_id,
                       a.nombre AS area_nombre,
                       a.orden  AS area_orden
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

    # ── 3. Registrar acceso + actualizar usuarios_app ────────────────────────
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

    # ── 4. Emitir JWT ─────────────────────────────────────────────────────────
    usudescri = (usuario.get("USUDESCRI") or "").strip()

    token = create_token({
        "usunombre":      entrada_blanca["usunombre"],
        "usuemail":       entrada_blanca["usuemail"],
        "nombre":         entrada_blanca["nombre"],
        "nombre_completo": usudescri,
        "avatar":         entrada_blanca["avatar"],
        "rol":            entrada_blanca["rol"],
        "area_id":        entrada_blanca["area_id"],
        "area_nombre":    entrada_blanca["area_nombre"],
        "area_orden":     entrada_blanca["area_orden"],
    })

    print(f"[LOGIN] JWT emitido. Login exitoso para '{usunombre}' — rol='{entrada_blanca['rol']}' ✓")

    return {
        "token": token,
        "user": {
            "usunombre":      entrada_blanca["usunombre"],
            "usuemail":       entrada_blanca["usuemail"],
            "nombre":         entrada_blanca["nombre"],
            "nombreCompleto": usudescri,
            "avatar":         entrada_blanca["avatar"],
            "rol":            entrada_blanca["rol"],
            "areaId":         entrada_blanca["area_id"],
            "areaNombre":     entrada_blanca["area_nombre"],
            "areaOrden":      entrada_blanca["area_orden"],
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