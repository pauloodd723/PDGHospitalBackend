"""
Seguridad: autenticación y JWT.

La función MD5 del sistema hospitalario (VB.NET) usa:
  - UnicodeEncoding  →  UTF-16 Little Endian (2 bytes por carácter)
  - MD5CryptoServiceProvider.ComputeHash()
  - Convert.ToBase64String()   →  Base64 estándar del hash binario

Reproducción en Python:
  hashlib.md5(password.encode('utf-16-le')).digest()  →  Base64
"""

import hashlib
import base64
from datetime import datetime, timedelta, timezone

import jwt as pyjwt
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from config import settings

bearer_scheme = HTTPBearer(auto_error=False)


# ── Hash MD5 compatible con VB.NET ────────────────────────────────────────────

def md5_vbnet(password: str) -> str:
    """
    Reproduce exactamente la función MD5 de VB.NET del sistema hospitalario.
    UnicodeEncoding.GetBytes()  →  UTF-16 LE
    MD5CryptoServiceProvider   →  hashlib.md5
    Convert.ToBase64String()   →  base64.b64encode
    """
    raw = password.encode("utf-16-le")
    digest = hashlib.md5(raw).digest()
    return base64.b64encode(digest).decode("ascii")


# ── JWT ───────────────────────────────────────────────────────────────────────

def create_token(payload: dict, expire_hours: int | None = None) -> str:
    hours = expire_hours or settings.jwt_expire_hours
    exp   = datetime.now(timezone.utc) + timedelta(hours=hours)
    data  = {**payload, "exp": exp}
    return pyjwt.encode(data, settings.jwt_secret, algorithm="HS256")


def decode_token(token: str) -> dict:
    try:
        return pyjwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except pyjwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expirado")
    except pyjwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token inválido")


# ── Dependencias FastAPI ──────────────────────────────────────────────────────

def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> dict:
    if not credentials:
        raise HTTPException(status_code=401, detail="No autenticado")
    return decode_token(credentials.credentials)


def require_role(*roles: str):
    """Dependencia que verifica que el usuario tenga uno de los roles indicados."""
    def _checker(user: dict = Depends(get_current_user)) -> dict:
        print(f"[ROLE CHECK] user={user.get('usunombre')} rol='{user.get('rol')}' required={roles}")
        if user.get("rol") not in roles:
            raise HTTPException(
                status_code=403,
                detail=f"Se requiere uno de los roles: {', '.join(roles)}",
            )
        return user
    return _checker


def create_firma_token(pc_id: int, firmante_cfg_id: int, usunombre: str) -> str:
    """Token de corta duración para el link que se envía por correo al firmador."""
    return create_token(
        {"pc_id": pc_id, "firmante_cfg_id": firmante_cfg_id,
         "usunombre": usunombre, "tipo": "firma_pc"},
        expire_hours=72,
    )


# ── Token de validación (link por correo) ─────────────────────────────────────

def create_validacion_token(area_id: int, ps_id: int, usunombre: str) -> str:
    """Token de corta duración para el link que se envía por correo a los validadores."""
    return create_token(
        {"area_id": area_id, "ps_id": ps_id, "usunombre": usunombre, "tipo": "validacion"},
        expire_hours=72,
    )
