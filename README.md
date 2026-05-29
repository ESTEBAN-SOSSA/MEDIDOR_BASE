# MEDIDOR_BASE — Plantilla Growatt parametrizable por nombre de planta

Stack genérico que extrae los datos de generación de **cualquier planta** de tu cuenta
**Growatt OSS** (vía reverse-engineering con Playwright) y los expone por una **API FastAPI**
sobre **PostgreSQL**. Diseñado como **plantilla**: clónalo, pon el **nombre** de la planta en
`TARGET_PLANTS` y listo.

> **Documentación**
> - [`GUIA_NUEVO_REPO.md`](./GUIA_NUEVO_REPO.md) — cómo crear un **repositorio nuevo** desde este template para otra planta (clonar + reapuntar + `.env`).
> - [`GUIA_EXTRACCION_PLANTA.md`](./GUIA_EXTRACCION_PLANTA.md) — guía completa: arquitectura, código, paso a paso y procedimiento §4 para extraer una planta dentro del MISMO despliegue.
> - [`EXTRACCION_GROWATT.md`](./EXTRACCION_GROWATT.md) — playbook conceptual del portal (XHRs, mapeo, retención).

---

## ⭐ Onboarding de una planta nueva en 3 pasos

```powershell
# 1) Configura el entorno: copia el ejemplo y pon credenciales + nombre de la planta.
Copy-Item .env.example .env
#    edita .env:
#      GROWATT_USER, GROWATT_PASSWORD
#      TARGET_PLANTS=NOMBRE_EXACTO_DE_TU_PLANTA      (o un id; o varios separados por coma)
#      API_KEY=elige_una_llave_para_tu_api

# 2) Levanta el stack (Postgres + API + scraper).
docker compose up -d --build

# 3) Trae el histórico de la planta (Day + Month + Hour últimos 7 días).
docker compose exec scraper python -m src.scraper.main
```

¿No sabes el nombre exacto? Lista todas las plantas de la cuenta:
```powershell
docker compose exec scraper python -m src.scraper.list_plants
```
(`TARGET_PLANTS` ignora tildes y mayúsculas: `guatapuri` ≡ `GUATAPURÍ`.)

---

## Arquitectura

```
                 ┌──────────────┐   Playwright (headless)      ┌─────────────────────┐
                 │   scraper    │ ─ login + showPlant + XHR ─► │ oss/server.growatt  │
                 │ (scheduler)  │                              └─────────────────────┘
                 └──────┬───────┘
                        │  DELETE + INSERT (full refresh) + poda Hour
                        ▼
                 ┌──────────────┐        SQLAlchemy        ┌──────────────┐
                 │  PostgreSQL  │ ◄──────────────────────  │     api      │  GET /api/v1/...
                 │ energy_readings                         │  (FastAPI)   │  (X-API-Key)
                 └──────────────┘                          └──────────────┘
```

Servicios `docker compose`: **`db`** (Postgres 16, `:${DB_PORT}`), **`api`** (FastAPI/uvicorn, `:${API_PORT}`),
**`scraper`** (Playwright + scheduler diario 03:00 `TZ`).

Granularidades persistidas en `energy_readings`: **`hour`**, **`day`**, **`month`**.

---

## Comandos que más se usan

```powershell
# Sync completo (Day + Month histórico + Hour últimos 7 días) para TARGET_PLANTS.
docker compose exec scraper python -m src.scraper.main

# Hour (curva 5-min) de un rango de fechas (on-demand, idempotente).
docker compose exec scraper python -m src.scraper.hourly --plant "POLLO COA" --from 2024-08-01 --to 2024-08-07

# Listar todas las plantas de la cuenta (descubrir nombres/ids).
docker compose exec scraper python -m src.scraper.list_plants

# Inspeccionar la BD.
docker compose exec db psql -U growatt -d growatt -c "SELECT granularity, count(*) FROM energy_readings GROUP BY granularity;"
```

## Leer los datos por la API

Header obligatorio en `/api/v1/**`: `X-API-Key: <tu API_KEY>`. Swagger: <http://localhost:8000/docs>.

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/health` | Liveness (sin auth) |
| GET | `/api/v1/plants` | Plantas registradas |
| GET | `/api/v1/plants/{id}/generation?granularity=day\|month&date_from&date_to` | Serie Day/Month |
| GET | `/api/v1/plants/{id}/monthly/{year}/{month}` | Total del mes + desglose diario |
| GET | `/api/v1/plants/{id}/day/{YYYY-MM-DD}?full=true` | Curva Hour (5-min) reconstruida |

```powershell
$h = @{ "X-API-Key" = "TU_API_KEY" }
Invoke-RestMethod "http://localhost:8000/api/v1/plants/<ID>/generation?granularity=month" -Headers $h
Invoke-RestMethod "http://localhost:8000/api/v1/plants/<ID>/monthly/2024/8" -Headers $h
Invoke-RestMethod "http://localhost:8000/api/v1/plants/<ID>/day/2024-08-05" -Headers $h
```

---

## Estructura

```
src/
├── config.py              # settings desde .env (incl. TARGET_PLANTS)
├── db/
│   ├── models.py          # EnergyReading, Plant, SyncRun
│   ├── session.py         # engine / SessionLocal
│   └── init_db.py         # create_all
├── scraper/
│   ├── selectors.py       # selectores + endpoints
│   ├── client.py          # login Playwright (growatt_session)
│   ├── plant_energy.py    # núcleo: listing, popup, XHRs, persistencia, resolve_targets
│   ├── list_plants.py     # CLI: lista plantas de la cuenta
│   ├── main.py            # sync completo (lee TARGET_PLANTS)
│   ├── hourly.py          # CLI Hour on-demand (--plant nombre|id)
│   └── scheduler.py       # sync diario 03:00
└── api/
    ├── main.py            # endpoints FastAPI (título dinámico con TARGET_PLANTS)
    └── deps.py            # auth X-API-Key
```

---

## Ramas / entornos

| Rama | Propósito | `API_KEY` típica |
|---|---|---|
| `main` | Producción | (define la tuya por entorno) |
| `staging` | Pre-producción | (define la tuya por entorno) |
| `DEV` | Desarrollo | (define la tuya por entorno) |

> El `.env` real **no** se versiona (`.gitignore`). Cada entorno tiene su propia copia.

## Notas operativas

- **Full refresh, no upsert**: Day/Month se borran e insertan completos por planta;
  Hour borra/inserta por día (24 filas, incluso nocturnas en 0).
- **Retención de Hour**: cada sync poda el Hour más viejo que `HOUR_RETENTION_DAYS`
  (default **180** días). **Day/Month nunca se podan**. `HOUR_RETENTION_DAYS=0` desactiva.
- **Snapshots**: ante un fallo de login/selector se guardan `snapshots/*.{html,png}`.
- **Resolución por nombre**: case-insensitive y sin tildes. Acepta ids directamente.
- **Multi-planta**: separa con coma — `TARGET_PLANTS=POLLO COA, GUATAPURÍ, 1615068`.
