from pydantic_settings import BaseSettings
from functools import lru_cache

class Settings(BaseSettings):
    # ── BD Principal (SQL Server — autenticación genusuario) ──────────────────
    db_main_server:   str = "localhost"
    db_main_instance: str = ""
    db_main_port:     int = 1433
    db_main_user:     str = "sa"
    db_main_pass:     str = ""
    db_main_name:     str = "bd_principal"

    # ── BD Firmas (SQL Server — SGC_HUDN — firmas escaneadas) ─────────────────
    # Misma IP/instancia que la principal, solo cambia la BD
    db_sgc_name:      str = "SGC_HUDN"

    # ── BD Aplicación (MySQL — hudn_pys_dev) ──────────────────────────────────────
    db_app_host:  str = "127.0.0.1"
    db_app_port:  int = 3306
    db_app_user:  str = "root"
    db_app_pass:  str = ""
    db_app_name:  str = "hudn_pys_dev"

    # ── JWT ───────────────────────────────────────────────────────────────────
    jwt_secret:       str = "hudn_secret_cambiar_en_produccion"
    jwt_expire_hours: int = 8

    # ── Correo SMTP ───────────────────────────────────────────────────────────
    mail_host: str = "smtp.gmail.com"
    mail_port: int = 587
    mail_user: str = ""
    mail_pass: str = ""
    mail_from: str = ""

    # ── App ───────────────────────────────────────────────────────────────────
    frontend_url: str = "http://localhost:5173"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"

@lru_cache()
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
