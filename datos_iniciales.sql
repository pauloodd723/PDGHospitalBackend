-- ============================================================
-- SCRIPT DE DATOS INICIALES — hudn_pys
-- Ejecutar UNA SOLA VEZ después de que init_db() cree las tablas.
--
-- ANTES DE EJECUTAR:
--   1. Reemplaza los usunombre por los valores reales de genusuario.USUNOMBRE
--   2. Reemplaza los usuemail por los valores reales de genusuario.USUEMAIL
--   3. Ajusta nombres completos si es necesario
-- ============================================================

USE hudn_pys;

-- ============================================================
-- TABLA 1: ÁREAS DE VALIDACIÓN
-- ============================================================

INSERT INTO areas (id, nombre, responsable, orden, activa) VALUES
(1,  'SALUD OCUPACIONAL',                      'Leidy Johana Londoño Camacho',      1, TRUE),
(2,  'ALMACENISTA',                            'Salome Chavez Jaramillo',            1, TRUE),
(3,  'ARCHIVO DOCUMENTAL',                     'Henry Luis Rodriguez Cardenas',      1, TRUE),
(4,  'ACTIVOS FIJOS',                          'Hector Arturo Eraso Martinez',       1, TRUE),
(5,  'QUIRÓFANOS Y SALA DE PARTOS',            'Yaneth Valencia Lopez',              1, TRUE),
(6,  'HOSPITALIZACIÓN',                        'Nancy Liliana Carlosama Montenegro', 1, TRUE),
(7,  'URGENCIAS Y CONSULTA EXTERNA',           'Monica Yolanda Pantoja Aguirre',     1, TRUE),
(8,  'AYUDAS DIAGNÓSTICAS Y BANCO DE SANGRE',  'Alis Silvana Trejo Arciniegas',      1, TRUE),
(9,  'SOPORTE TERAPÉUTICO',                    'Lizeth Del Pilar Cando Imbacuan',    1, TRUE),
(10, 'PROF. ESP. RECURSOS FINANCIEROS',        'Alfonso Ernesto Hidalgo Lopez',      1, TRUE),
(11, 'FACTURACIÓN Y CONVENIOS',                'Victor Hugo Betancourt Arciniegas',  1, TRUE),
(12, 'PROF. ESP. SERVICIO FARMACÉUTICO',       'Tomas Edinson Valencia',             1, TRUE),
(13, 'RECURSOS FÍSICOS',                       'Maria Elizabeth Llanos Eraso',       1, TRUE),
(14, 'TALENTO HUMANO',                         'Clara Luz Caicedo Maya',             1, TRUE),
(15, 'TESORERÍA',                              'Raul Garcia Ospina',                 2, TRUE),
(16, 'ADMINISTRATIVO Y FINANCIERO',            'German Cifuentes Villota',           3, TRUE),
(17, 'PRESTACIÓN DE SERVICIOS',                'Carlos Arellano',                    3, TRUE),
(18, 'GERENCIA',                               'Antonio Jose Veira Del Castillo',    4, TRUE)
ON DUPLICATE KEY UPDATE nombre=VALUES(nombre), responsable=VALUES(responsable);


-- ============================================================
-- TABLA 2: FIRMANTES DE PERMISOS Y CLAVES
-- ============================================================

INSERT INTO firmantes_pc (id, rol, orden, requiere_foto) VALUES
(1, 'FIRMA FUNCIONARIO(A)',               1, TRUE),
(2, 'COORDINADOR(A) DE ÁREA',             2, FALSE),
(3, 'RESPONSABLE CONTRATISTA',            2, FALSE),
(4, 'COORDINADOR GESTIÓN DE INFORMACIÓN', 2, FALSE),
(5, 'VBO. COORDINADOR TALENTO HUMANO',    3, FALSE)
ON DUPLICATE KEY UPDATE rol=VALUES(rol);


-- ============================================================
-- TABLA 3: LISTA BLANCA
-- Todos los usuarios autorizados para ingresar a la aplicación.
-- usunombre → EXACTAMENTE igual a genusuario.USUNOMBRE
-- usuemail  → EXACTAMENTE igual a genusuario.USUEMAIL
-- rol       → 'admin' | 'paz_salvo' | 'permisos' | 'validador'
-- area_id   → NULL para todos excepto validadores
-- ============================================================

INSERT INTO lista_blanca (usunombre, usuemail, nombre, avatar, rol, area_id, activo) VALUES

-- ── PROGRAMADORES (rol admin — ven y hacen todo) ──────────────────────────────
-- *** CAMBIAR: reemplazar usunombre y usuemail con los reales de genusuario ***
('dev.uno',        'desarrollador1@hudn.gov.co',     'Desarrollador Uno',                  'D1', 'admin',     NULL, TRUE),
('dev.dos',        'desarrollador2@hudn.gov.co',     'Desarrollador Dos',                  'D2', 'admin',     NULL, TRUE),

-- ── CREADORA DE PAZ Y SALVOS ──────────────────────────────────────────────────
-- *** CAMBIAR: reemplazar 'monica' por el USUNOMBRE real de Monica en genusuario ***
('monica',         'mpantoja@hudn.gov.co',            'Monica Yolanda Pantoja Aguirre',     'MO', 'paz_salvo', NULL, TRUE),

-- ── CREADORA DE PERMISOS Y CLAVES ────────────────────────────────────────────
-- *** CAMBIAR: reemplazar 'clara' por el USUNOMBRE real de Clara en genusuario ***
('clara',          'ccaicedo@hudn.gov.co',            'Clara Luz Caicedo Maya',             'CL', 'permisos',  NULL, TRUE),

-- ── VALIDADORES ETAPA 1 — 14 áreas simultáneas ───────────────────────────────
-- *** CAMBIAR: cada usunombre debe ser el real de genusuario ***
('salud.ocup',     'llondono@hudn.gov.co',            'Leidy Johana Londoño Camacho',       'SO', 'validador',  1, TRUE),
('almacen',        'schavez@hudn.gov.co',              'Salome Chavez Jaramillo',             'AL', 'validador',  2, TRUE),
('archivo',        'hrodriguez@hudn.gov.co',           'Henry Luis Rodriguez Cardenas',       'AR', 'validador',  3, TRUE),
('activos',        'heraso@hudn.gov.co',               'Hector Arturo Eraso Martinez',        'AF', 'validador',  4, TRUE),
('quirofanos',     'yvalencia@hudn.gov.co',            'Yaneth Valencia Lopez',               'QP', 'validador',  5, TRUE),
('hospitaliz',     'ncarlosama@hudn.gov.co',           'Nancy Liliana Carlosama Montenegro',  'HO', 'validador',  6, TRUE),
('urgencias',      'mpantoja@hudn.gov.co',             'Monica Yolanda Pantoja Aguirre',      'UC', 'validador',  7, TRUE),
('ayudas.diag',    'atrejo@hudn.gov.co',               'Alis Silvana Trejo Arciniegas',       'AY', 'validador',  8, TRUE),
('sop.terapeu',    'lcando@hudn.gov.co',               'Lizeth Del Pilar Cando Imbacuan',     'ST', 'validador',  9, TRUE),
('rec.financ',     'ahidalgo@hudn.gov.co',             'Alfonso Ernesto Hidalgo Lopez',       'RF', 'validador', 10, TRUE),
('facturacion',    'vbetancourt@hudn.gov.co',          'Victor Hugo Betancourt Arciniegas',   'FC', 'validador', 11, TRUE),
('farmacia',       'tvalencia@hudn.gov.co',            'Tomas Edinson Valencia',              'SF', 'validador', 12, TRUE),
('rec.fisicos',    'mllanos@hudn.gov.co',              'Maria Elizabeth Llanos Eraso',        'RR', 'validador', 13, TRUE),
('tal.humano',     'ccaicedo@hudn.gov.co',             'Clara Luz Caicedo Maya',              'TH', 'validador', 14, TRUE),

-- ── VALIDADORES ETAPA 2 ───────────────────────────────────────────────────────
('tesoreria',      'rgarcia@hudn.gov.co',              'Raul Garcia Ospina',                  'TE', 'validador', 15, TRUE),

-- ── VALIDADORES ETAPA 3 ───────────────────────────────────────────────────────
('adm.financ',     'gcifuentes@hudn.gov.co',           'German Cifuentes Villota',            'GC', 'validador', 16, TRUE),
('prestacion',     'carellano@hudn.gov.co',             'Carlos Arellano',                     'CA', 'validador', 17, TRUE),

-- ── VALIDADORES ETAPA 4 — GERENCIA ───────────────────────────────────────────
('gerencia',       'aveira@hudn.gov.co',                'Antonio Jose Veira Del Castillo',     'GE', 'validador', 18, TRUE)

ON DUPLICATE KEY UPDATE
    usuemail = VALUES(usuemail),
    nombre   = VALUES(nombre),
    rol      = VALUES(rol),
    area_id  = VALUES(area_id),
    activo   = VALUES(activo);


-- ============================================================
-- TABLA 4: USUARIOS_APP
-- Información adicional de cada usuario dentro de la aplicación.
-- Sin contraseñas — la autenticación es exclusiva de genusuario.
-- Sirve para: reportes, perfil, preferencias, auditoría.
-- ============================================================

CREATE TABLE IF NOT EXISTS usuarios_app (
    id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    usunombre       VARCHAR(100) NOT NULL UNIQUE
                    COMMENT 'Coincide con lista_blanca.usunombre',
    nombre_completo VARCHAR(150) NOT NULL,
    cargo           VARCHAR(150) NULL,
    dependencia     VARCHAR(150) NULL,
    telefono        VARCHAR(20)  NULL,
    foto_url        VARCHAR(500) NULL     COMMENT 'URL foto de perfil (opcional)',
    tema            ENUM('claro','oscuro') NOT NULL DEFAULT 'claro',
    ultimo_login    DATETIME NULL,
    total_logins    INT UNSIGNED NOT NULL DEFAULT 0,
    fecha_registro  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP
) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;

INSERT INTO usuarios_app (usunombre, nombre_completo, cargo, dependencia, telefono) VALUES

-- Programadores
('dev.uno',        'Desarrollador Uno',                   'Desarrollador de Software',      'Sistemas',                       '3000000001'),
('dev.dos',        'Desarrollador Dos',                   'Desarrollador de Software',      'Sistemas',                       '3000000002'),

-- Creadores de documentos
('monica',         'Monica Yolanda Pantoja Aguirre',      'Coordinadora Talento Humano',    'Talento Humano',                  '3100000001'),
('clara',          'Clara Luz Caicedo Maya',              'Coordinadora de Permisos',       'Gestión de Información',          '3100000002'),

-- Validadores etapa 1
('salud.ocup',     'Leidy Johana Londoño Camacho',        'Coordinadora',                   'Salud Ocupacional',               '3110000001'),
('almacen',        'Salome Chavez Jaramillo',             'Almacenista',                    'Almacén',                         '3110000002'),
('archivo',        'Henry Luis Rodriguez Cardenas',       'Coordinador',                    'Archivo Documental',              '3110000003'),
('activos',        'Hector Arturo Eraso Martinez',        'Coordinador',                    'Activos Fijos',                   '3110000004'),
('quirofanos',     'Yaneth Valencia Lopez',               'Coordinadora',                   'Quirófanos y Sala de Partos',     '3110000005'),
('hospitaliz',     'Nancy Liliana Carlosama Montenegro',  'Coordinadora',                   'Hospitalización',                 '3110000006'),
('urgencias',      'Monica Yolanda Pantoja Aguirre',      'Coordinadora',                   'Urgencias y Consulta Externa',    '3110000007'),
('ayudas.diag',    'Alis Silvana Trejo Arciniegas',       'Coordinadora',                   'Ayudas Diagnósticas',             '3110000008'),
('sop.terapeu',    'Lizeth Del Pilar Cando Imbacuan',     'Coordinadora',                   'Soporte Terapéutico',             '3110000009'),
('rec.financ',     'Alfonso Ernesto Hidalgo Lopez',       'Prof. Esp. Recursos Financieros','Recursos Financieros',            '3110000010'),
('facturacion',    'Victor Hugo Betancourt Arciniegas',   'Coordinador',                    'Facturación y Convenios',         '3110000011'),
('farmacia',       'Tomas Edinson Valencia',              'Prof. Esp. Servicio Farmacéutico','Farmacia',                       '3110000012'),
('rec.fisicos',    'Maria Elizabeth Llanos Eraso',        'Coordinadora',                   'Recursos Físicos',                '3110000013'),
('tal.humano',     'Clara Luz Caicedo Maya',              'Coordinadora',                   'Talento Humano',                  '3110000014'),

-- Validadores etapa 2
('tesoreria',      'Raul Garcia Ospina',                  'Tesorero',                       'Tesorería',                       '3120000001'),

-- Validadores etapa 3
('adm.financ',     'German Cifuentes Villota',            'Director Administrativo',        'Administrativo y Financiero',     '3130000001'),
('prestacion',     'Carlos Arellano',                     'Director',                       'Prestación de Servicios',         '3130000002'),

-- Etapa 4
('gerencia',       'Antonio Jose Veira Del Castillo',     'Gerente General',                'Gerencia',                        '3140000001')

ON DUPLICATE KEY UPDATE
    nombre_completo = VALUES(nombre_completo),
    cargo           = VALUES(cargo),
    dependencia     = VALUES(dependencia),
    telefono        = VALUES(telefono);


-- ============================================================
-- CONSULTA DE VERIFICACIÓN
-- Ejecutar después para confirmar que todo quedó bien.
-- ============================================================

SELECT
    lb.usunombre,
    lb.nombre,
    lb.usuemail,
    lb.rol,
    COALESCE(a.nombre, '—')      AS area,
    COALESCE(a.orden,  0)        AS etapa,
    lb.activo,
    ua.cargo,
    ua.dependencia
FROM lista_blanca lb
LEFT JOIN areas       a  ON a.id         = lb.area_id
LEFT JOIN usuarios_app ua ON ua.usunombre = lb.usunombre
ORDER BY
    FIELD(lb.rol, 'admin', 'paz_salvo', 'permisos', 'validador'),
    COALESCE(a.orden, 0),
    lb.nombre;
