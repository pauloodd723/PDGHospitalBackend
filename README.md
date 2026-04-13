# HUDN — Backend Python (FastAPI)

Backend del sistema de **Paz y Salvos** y **Asignación de Permisos y Claves** del
Hospital Universitario Departamental de Nariño.

---

## Requisitos

- Python 3.11+
- MySQL 8+ (con la BD `hudn_pys` creada)

---

## Instalación

```bash
cd backend_python

# Crear entorno virtual
python -m venv venv
source venv/bin/activate        # Linux / Mac
venv\Scripts\activate           # Windows

# Instalar dependencias
pip install -r requirements.txt

# Copiar y editar variables de entorno
cp .env.example .env
# → Editar .env con tus credenciales de MySQL y SMTP
```

---

## Arrancar

```bash
python main.py
# o en modo desarrollo con recarga automática:
uvicorn main:app --reload --port 8000
```

El servidor queda en `http://localhost:8000`  
Documentación interactiva (Swagger): `http://localhost:8000/docs`

---

## Endpoints principales

### Auth
| Método | Ruta              | Descripción                       |
|--------|-------------------|-----------------------------------|
| POST   | /api/auth/login   | Login → retorna JWT               |
| POST   | /api/auth/logout  | Logout (registra en log_accesos)  |
| GET    | /api/auth/me      | Info del usuario actual           |

### Paz y Salvos
| Método | Ruta                              | Rol requerido    |
|--------|-----------------------------------|------------------|
| GET    | /api/paz-salvos                   | Cualquier usuario |
| GET    | /api/paz-salvos/{id}              | Cualquier usuario |
| POST   | /api/paz-salvos                   | paz_salvo / admin |
| PATCH  | /api/paz-salvos/{id}              | paz_salvo / admin |
| PATCH  | /api/paz-salvos/{id}/archivar     | paz_salvo / admin |
| GET    | /api/paz-salvos/estadisticas/resumen | Cualquier usuario |

### Validaciones (coordinadores de área)
| Método | Ruta                    | Rol requerido |
|--------|-------------------------|---------------|
| POST   | /api/validar/{ps_id}    | validador     |
| GET    | /api/validar/mis-pendientes | validador |

### Permisos y Claves
| Método | Ruta                           | Rol requerido    |
|--------|--------------------------------|------------------|
| GET    | /api/permisos                  | Cualquier usuario |
| GET    | /api/permisos/{id}             | Cualquier usuario |
| POST   | /api/permisos                  | permisos / admin  |
| PATCH  | /api/permisos/{id}/archivar    | permisos / admin  |

### Logs (admin)
| Método | Ruta               |
|--------|--------------------|
| GET    | /api/logs/accesos  |
| GET    | /api/logs/correos  |

---

## Flujo de validación (Paz y Salvo)

```
Crear PS → Correo a 14 áreas (orden 1)
         → Cada área valida → cuando todas terminan
         → Correo a Tesorería (orden 2)
         → Tesorería valida
         → Correo a Administrativo + Prestación (orden 3)
         → Ambas validan
         → Correo a Gerencia (orden 4)
         → Gerencia valida → PS marcado VALIDADO ✅
```

---

## Estructura de archivos

```
backend_python/
├── main.py              ← Entrada FastAPI
├── config.py            ← Variables de entorno
├── database.py          ← Pool MySQL + creación de tablas
├── security.py          ← JWT helpers
├── requirements.txt
├── .env.example
├── routes/
│   ├── auth.py          ← Login / logout
│   ├── paz_salvos.py    ← CRUD Paz y Salvos
│   ├── validaciones.py  ← Validar desde link de correo
│   ├── permisos.py      ← CRUD Permisos y Claves
│   └── logs.py          ← Logs de acceso y correos
└── services/
    └── email_service.py ← Envío SMTP + templates HTML
```

---

## Conectar el Frontend

En tu frontend React, reemplaza las llamadas a datos mock por llamadas a la API.
Ejemplo:

```js
// En vez de: import { MOCK_PS } from './data/mockData'
const res  = await fetch("http://localhost:8000/api/paz-salvos", {
  headers: { Authorization: `Bearer ${token}` }
});
const data = await res.json();
```

El token se obtiene del endpoint `/api/auth/login` y se guarda en `localStorage` o contexto.
