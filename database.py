import aiomysql
import pyodbc
import asyncio
import base64
from config import settings

_pool_app = None   # MySQL — hudn_pys_dev


# ── Helpers SQL Server (síncrono en thread pool) ──────────────────────────────

def _build_conn_str(db_name: str) -> str:
    """Construye el connection string para SQL Server usando la config principal."""
    if settings.db_main_instance:
        server = f"{settings.db_main_server}\\{settings.db_main_instance}"
    else:
        server = f"{settings.db_main_server},{settings.db_main_port}"
    return (
        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
        f"SERVER={server};"
        f"DATABASE={db_name};"
        f"UID={settings.db_main_user};"
        f"PWD={settings.db_main_pass};"
        f"TrustServerCertificate=yes;"
        f"Connection Timeout=3;"
    )


def _get_sqlserver_connection(db_name: str = None):
    """Abre conexión a SQL Server. Por defecto usa db_main_name."""
    return pyodbc.connect(_build_conn_str(db_name or settings.db_main_name))


async def query_sqlserver(sql: str, params: tuple = (), db_name: str = None) -> list[dict]:
    """Ejecuta SELECT en SQL Server de forma async."""
    def _run():
        with _get_sqlserver_connection(db_name) as conn:
            cursor = conn.cursor()
            cursor.execute(sql, params)
            columns = [col[0] for col in cursor.description]
            return [dict(zip(columns, row)) for row in cursor.fetchall()]
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _run)


# ── Firma escaneada desde SGC_HUDN ────────────────────────────────────────────

async def get_firma_sgc(usunombre: str) -> str | None:
    """
    Lee la firma escaneada de SGC_HUDN.jur_correos_firmas para el usuario dado.
    La columna 'firma' viene encriptada como bytes (0x424...) que en realidad
    es la imagen en algún formato binario.
    Devuelve un data-URI base64 listo para <img src=...> o None si no existe.
    """
    try:
        rows = await query_sqlserver(
            "SELECT TOP 1 firma FROM jur_correos_firmas WHERE usunombre = ?",
            (usunombre,),
            db_name=settings.db_sgc_name,
        )
        if not rows or not rows[0].get("firma"):
            return None

        raw = rows[0]["firma"]

        # pyodbc puede devolver bytes o bytearray
        if isinstance(raw, (bytes, bytearray)):
            firma_bytes = bytes(raw)
        else:
            # Si viene como string hex tipo '0x424D...'
            hex_str = str(raw)
            if hex_str.startswith("0x") or hex_str.startswith("0X"):
                hex_str = hex_str[2:]
            firma_bytes = bytes.fromhex(hex_str)

        # Detectar formato por magic bytes
        # BMP  : 42 4D
        # PNG  : 89 50 4E 47
        # JPEG : FF D8 FF
        # GIF  : 47 49 46
        if firma_bytes[:2] == b'BM':
            mime = "image/bmp"
        elif firma_bytes[:4] == b'\x89PNG':
            mime = "image/png"
        elif firma_bytes[:2] == b'\xff\xd8':
            mime = "image/jpeg"
        elif firma_bytes[:3] == b'GIF':
            mime = "image/gif"
        else:
            # Asumir BMP (formato más común en sistemas VB.NET legacy)
            mime = "image/bmp"

        b64 = base64.b64encode(firma_bytes).decode("ascii")
        return f"data:{mime};base64,{b64}"

    except Exception as e:
        print(f"[SGC_FIRMA] Error leyendo firma de {usunombre}: {e}")
        return None


# ── Pool MySQL — hudn_pys_dev ─────────────────────────────────────────────────────

async def get_pool_app():
    global _pool_app
    if _pool_app is None:
        _pool_app = await aiomysql.create_pool(
            host=settings.db_app_host,
            port=settings.db_app_port,
            user=settings.db_app_user,
            password=settings.db_app_pass,
            db=settings.db_app_name,
            charset="utf8mb4",
            autocommit=True,
            minsize=2,
            maxsize=10,
        )
    return _pool_app


# ── Inicialización de tablas ──────────────────────────────────────────────────

async def init_db():
    """Crea todas las tablas de la aplicación en hudn_pys_dev si no existen."""
    pool = await get_pool_app()
    async with pool.acquire() as conn:
        async with conn.cursor() as cur:

            await cur.execute("""
                CREATE TABLE IF NOT EXISTS lista_blanca (
                    id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    usunombre   VARCHAR(100) NOT NULL UNIQUE,
                    usuemail    VARCHAR(150) NOT NULL,
                    nombre      VARCHAR(150) NOT NULL,
                    avatar      VARCHAR(4)   NOT NULL DEFAULT 'US',
                    rol         ENUM('paz_salvo','permisos','validador','firmador','admin') NOT NULL,
                    area_id     INT UNSIGNED NULL,
                    activo      BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            # Migración: agregar RECHAZADO al ENUM de paz_salvos
            try:
                await cur.execute("""
                    ALTER TABLE paz_salvos
                    MODIFY COLUMN estado ENUM('EN_TRAMITE','VALIDADO','RECHAZADO','CANCELADO') NOT NULL DEFAULT 'EN_TRAMITE'
                """)
            except Exception:
                pass

            # Migración: agregar RECHAZADO al ENUM de validaciones
            try:
                await cur.execute("""
                    ALTER TABLE validaciones
                    MODIFY COLUMN estado ENUM('PENDIENTE','VALIDADO','RECHAZADO') NOT NULL DEFAULT 'PENDIENTE'
                """)
            except Exception:
                pass



            await cur.execute("""
                CREATE TABLE IF NOT EXISTS areas (
                    id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    nombre      VARCHAR(120) NOT NULL,
                    responsable VARCHAR(120) NOT NULL,
                    orden       TINYINT      NOT NULL DEFAULT 1,
                    activa      BOOLEAN      NOT NULL DEFAULT TRUE
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            await cur.execute("""
                CREATE TABLE IF NOT EXISTS firmantes_pc (
                    id            INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    rol           VARCHAR(100) NOT NULL,
                    orden         TINYINT      NOT NULL DEFAULT 1,
                    requiere_foto BOOLEAN      NOT NULL DEFAULT FALSE
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            # ── NUEVA: firmantes_config — quién firma el PC y en qué orden ──
            # Cada fila apunta a un usuario de lista_blanca (lb_id).
            # El correo se toma de lista_blanca.usuemail.
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS firmantes_config (
                    id          INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    lb_id       INT UNSIGNED NOT NULL,
                    rol_label   VARCHAR(150) NOT NULL
                                COMMENT 'Etiqueta que aparece en el formulario: COORDINADOR(A) DE ÁREA, etc.',
                    orden       TINYINT      NOT NULL DEFAULT 1
                                COMMENT '1=funcionario, 2=coord.area+contratista+info, 3=TH',
                    activo      BOOLEAN      NOT NULL DEFAULT TRUE,
                    UNIQUE KEY uq_lb (lb_id),
                    FOREIGN KEY (lb_id) REFERENCES lista_blanca(id) ON DELETE CASCADE
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            await cur.execute("""
                CREATE TABLE IF NOT EXISTS usuarios_app (
                    id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    usunombre       VARCHAR(100) NOT NULL UNIQUE,
                    nombre_completo VARCHAR(150) NOT NULL,
                    cargo           VARCHAR(150) NULL,
                    dependencia     VARCHAR(150) NULL,
                    telefono        VARCHAR(20)  NULL,
                    foto_url        VARCHAR(500) NULL,
                    tema            ENUM('claro','oscuro') NOT NULL DEFAULT 'claro',
                    ultimo_login    DATETIME     NULL,
                    total_logins    INT UNSIGNED NOT NULL DEFAULT 0,
                    fecha_registro  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            await cur.execute("""
                CREATE TABLE IF NOT EXISTS paz_salvos (
                    id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    identificacion  VARCHAR(20)  NOT NULL,
                    nombre          VARCHAR(150) NOT NULL,
                    cargo           VARCHAR(150) NOT NULL,
                    dependencia     VARCHAR(150) NOT NULL,
                    coordinador     VARCHAR(150) NOT NULL,
                    fecha_retiro    DATE         NOT NULL,
                    estado          ENUM('EN_TRAMITE','VALIDADO','RECHAZADO','CANCELADO') NOT NULL DEFAULT 'EN_TRAMITE',
                    archivado       BOOLEAN      NOT NULL DEFAULT FALSE,
                    creado_por      VARCHAR(100) NOT NULL,
                    correo          VARCHAR(150) NULL,
                    fecha_creacion  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            # Migración: agregar columna correo a paz_salvos si no existe
            try:
                await cur.execute("""
                    ALTER TABLE paz_salvos
                    ADD COLUMN correo VARCHAR(150) NULL AFTER creado_por
                """)
            except Exception:
                pass

            await cur.execute("""
                CREATE TABLE IF NOT EXISTS validaciones (
                    id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    ps_id        INT UNSIGNED NOT NULL,
                    area_id      INT UNSIGNED NOT NULL,
                    estado       ENUM('PENDIENTE','VALIDADO','RECHAZADO') NOT NULL DEFAULT 'PENDIENTE',
                    observacion  TEXT NULL,
                    fecha        DATETIME NULL,
                    UNIQUE KEY uq_ps_area (ps_id, area_id),
                    FOREIGN KEY (ps_id)   REFERENCES paz_salvos(id) ON DELETE CASCADE,
                    FOREIGN KEY (area_id) REFERENCES areas(id)
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            await cur.execute("""
                CREATE TABLE IF NOT EXISTS permisos_claves (
                    id                       INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    identificacion           VARCHAR(20)  NOT NULL,
                    nombre                   VARCHAR(150) NOT NULL,
                    lugar_expedicion         VARCHAR(100) NULL,
                    direccion_residencia     VARCHAR(200) NULL,
                    tel_celular              VARCHAR(20)  NULL,
                    correo_personal          VARCHAR(150) NULL,
                    tel_fijo                 VARCHAR(20)  NULL,
                    cargo                    VARCHAR(150) NULL,
                    tipo_vinculacion         VARCHAR(80)  NULL,
                    area_servicios           VARCHAR(150) NULL,
                    fecha_inicio             DATE         NULL,
                    fecha_fin                DATE         NULL,
                    num_registro             VARCHAR(50)  NULL,
                    empresa_contratista      VARCHAR(150) NULL,
                    direccion_contratista    VARCHAR(200) NULL,
                    tel_contratista          VARCHAR(20)  NULL,
                    permisos                 JSON         NULL,
                    fecha_diligenciamiento   DATE         NULL,
                    fecha_entrenamiento      DATE         NULL,
                    hora_inicio              VARCHAR(10)  NULL,
                    hora_fin                 VARCHAR(10)  NULL,
                    responsable_entrenamiento VARCHAR(150) NULL,
                    entrenamiento_en         JSON         NULL,
                    fecha_recepcion_th       DATE         NULL,
                    estado                   ENUM('EN_TRAMITE','VALIDADO','BORRADOR','CANCELADO') NOT NULL DEFAULT 'EN_TRAMITE',
                    archivado                BOOLEAN      NOT NULL DEFAULT FALSE,
                    creado_por               VARCHAR(100) NOT NULL,
                    fecha_creacion           DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            # ── ACTUALIZADA: firmas_pc ahora usa firmantes_config en vez de firmantes_pc ──
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS firmas_pc (
                    id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    pc_id           INT UNSIGNED NOT NULL,
                    firmante_cfg_id INT UNSIGNED NOT NULL
                                    COMMENT 'FK a firmantes_config',
                    lb_id           INT UNSIGNED NOT NULL
                                    COMMENT 'FK a lista_blanca (desnormalizado para velocidad)',
                    orden           TINYINT      NOT NULL,
                    rol_label       VARCHAR(150) NOT NULL,
                    estado          ENUM('PENDIENTE','FIRMADO') NOT NULL DEFAULT 'PENDIENTE',
                    fecha           DATETIME NULL,
                    firma_imagen    TEXT         NULL
                                    COMMENT 'data-URI base64 de la firma escaneada al momento de firmar',
                    UNIQUE KEY uq_pc_cfg (pc_id, firmante_cfg_id),
                    FOREIGN KEY (pc_id) REFERENCES permisos_claves(id) ON DELETE CASCADE
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            await cur.execute("""
                CREATE TABLE IF NOT EXISTS log_accesos (
                    id         INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    usunombre  VARCHAR(100) NOT NULL,
                    nombre     VARCHAR(150) NOT NULL,
                    rol        VARCHAR(30)  NOT NULL,
                    accion     ENUM('LOGIN','LOGOUT') NOT NULL,
                    ip         VARCHAR(45)  NULL,
                    fecha_hora DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            await cur.execute("""
                CREATE TABLE IF NOT EXISTS email_log (
                    id           INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    ps_id        INT UNSIGNED NULL,
                    pc_id        INT UNSIGNED NULL,
                    area_id      INT UNSIGNED NULL,
                    destinatario VARCHAR(150) NOT NULL,
                    asunto       VARCHAR(250) NOT NULL,
                    estado       ENUM('ENVIADO','ERROR') NOT NULL,
                    error_msg    TEXT NULL,
                    fecha_hora   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            # ── Solicitudes públicas de Paz y Salvo ───────────────────────────
            await cur.execute("""
                CREATE TABLE IF NOT EXISTS solicitudes_ps (
                    id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    nombre          VARCHAR(150) NOT NULL,
                    identificacion  VARCHAR(20)  NOT NULL,
                    correo          VARCHAR(150) NULL,
                    estado          ENUM('PENDIENTE','PROCESADA') NOT NULL DEFAULT 'PENDIENTE',
                    procesado_por   VARCHAR(100) NULL,
                    fecha_creacion  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            # Migración: agregar columna correo si la tabla ya existe sin ella
            try:
                await cur.execute("""
                    ALTER TABLE solicitudes_ps
                    ADD COLUMN correo VARCHAR(150) NULL AFTER identificacion
                """)
            except Exception:
                pass

            await cur.execute("""
                CREATE TABLE IF NOT EXISTS solicitudes_ps_archivos (
                    id               INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                    solicitud_id     INT UNSIGNED NOT NULL,
                    nombre_original  VARCHAR(255) NOT NULL,
                    contenido        LONGBLOB     NOT NULL,
                    tipo_mime        VARCHAR(100) NOT NULL DEFAULT 'application/octet-stream',
                    FOREIGN KEY (solicitud_id) REFERENCES solicitudes_ps(id) ON DELETE CASCADE
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
            """)

            # Migración: si la tabla ya existe con nombre_guardado en vez de contenido
            try:
                await cur.execute("""
                    ALTER TABLE solicitudes_ps_archivos
                    DROP COLUMN nombre_guardado
                """)
            except Exception:
                pass
            try:
                await cur.execute("""
                    ALTER TABLE solicitudes_ps_archivos
                    ADD COLUMN contenido LONGBLOB NOT NULL AFTER nombre_original
                """)
            except Exception:
                pass

        await conn.commit()
