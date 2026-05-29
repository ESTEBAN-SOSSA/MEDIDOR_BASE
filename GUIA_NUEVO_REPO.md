# Guía: crear un repositorio nuevo para OTRA planta

> **Propósito.** Cómo, a partir de este template (`MEDIDOR_BASE`), montar un
> **repositorio nuevo** dedicado a otra planta — por ejemplo `MEDIDOR_GUATAPURI` —
> con su propio despliegue Docker (BD, API y scraper aislados).
>
> Para el flujo "agregar una planta dentro del MISMO repo / despliegue"
> usa [`GUIA_EXTRACCION_PLANTA.md`](./GUIA_EXTRACCION_PLANTA.md) §4.

---

## Cuándo usar esta guía

- Quieres **separar** el despliegue de una planta del de otras (otra BD, otra API,
  otra `API_KEY`, posiblemente otro servidor).
- Quieres un repo nuevo en GitHub para esa planta (auditoría/permisos por equipo).
- Vas a entregarle el stack a otra organización/proyecto que solo necesita esa planta.

> Si solo quieres añadir una planta al despliegue ya existente: cambia `TARGET_PLANTS`
> en tu `.env` actual y listo (ver [`GUIA_EXTRACCION_PLANTA.md`](./GUIA_EXTRACCION_PLANTA.md) §4).

---

## TL;DR — 5 pasos

```powershell
# 1) Crea el repo vacío en GitHub (ej. ESTEBAN-SOSSA/MEDIDOR_GUATAPURI) sin README ni .gitignore.

# 2) Clona MEDIDOR_BASE y reapunta el remote al repo nuevo.
git clone https://github.com/ESTEBAN-SOSSA/MEDIDOR_BASE.git MEDIDOR_GUATAPURI
cd MEDIDOR_GUATAPURI
git remote set-url origin https://github.com/ESTEBAN-SOSSA/MEDIDOR_GUATAPURI.git
git push -u origin main staging DEV

# 3) Configura .env (la ÚNICA cosa específica de la planta es TARGET_PLANTS).
Copy-Item .env.example .env
#   Edita .env con tus valores (ver §3 abajo).

# 4) Arranca el stack y trae el histórico.
docker compose up -d --build
docker compose exec scraper python -m src.scraper.main

# 5) Verifica.
docker compose exec db psql -U growatt -d growatt -c "SELECT granularity, count(*) FROM energy_readings GROUP BY granularity;"
```

API: `http://localhost:${API_PORT}/docs` (Swagger). Lectura con header `X-API-Key`.

---

## Opción A — clonar y reapuntar (siempre funciona)

### A.1 · Crea el repo vacío en GitHub
1. Ve a `https://github.com/new`.
2. Nombre: p.ej. `MEDIDOR_GUATAPURI`.
3. Visibilidad: la que prefieras.
4. **NO** marques "Initialize this repository with a README" (queda vacío).

### A.2 · Clona el template y reapunta el remote
```powershell
git clone https://github.com/ESTEBAN-SOSSA/MEDIDOR_BASE.git C:\Users\juan.sossa\MEDIDOR_GUATAPURI
cd C:\Users\juan.sossa\MEDIDOR_GUATAPURI

# Reapunta origin al repo nuevo (NO al template).
git remote set-url origin https://github.com/ESTEBAN-SOSSA/MEDIDOR_GUATAPURI.git
git remote -v   # verifica: origin → MEDIDOR_GUATAPURI

# Push de las 3 ramas al repo nuevo.
git push -u origin main staging DEV
```

> El nuevo repo hereda **todo el historial** de `MEDIDOR_BASE`. Si prefieres empezar
> con historial limpio, mira la **Opción B**.

---

## Opción B — botón "Use this template" de GitHub (recomendada si vas a clonar varias veces)

### B.1 · Marca `MEDIDOR_BASE` como template (una sola vez)
1. Abre `https://github.com/ESTEBAN-SOSSA/MEDIDOR_BASE` → **Settings**.
2. En **General**, marca ✅ **"Template repository"** y guarda.

A partir de ese momento, en `MEDIDOR_BASE` aparece el botón verde **"Use this template"**.

### B.2 · Crea el repo nuevo desde el template
1. Click en **"Use this template" → "Create a new repository"**.
2. Pónle nombre (ej. `MEDIDOR_GUATAPURI`), visibilidad y dueño.
3. Marca ✅ **"Include all branches"** si quieres que se copien `main`, `staging` y `DEV`.
4. **Create repository.**

GitHub crea el repo nuevo con **commit limpio** (sin historial del template). Luego:
```powershell
git clone https://github.com/ESTEBAN-SOSSA/MEDIDOR_GUATAPURI.git
cd MEDIDOR_GUATAPURI
```
Y sigues con los **pasos 3-5** del TL;DR.

---

## 3 · Configurar el `.env` del repo nuevo

`.env.example` es la plantilla. Cópiala y rellena solo los campos marcados ⭐:

```dotenv
# Credenciales del portal Growatt OSS.
GROWATT_USER=tu_usuario              # ⭐
GROWATT_PASSWORD=tu_password          # ⭐

# ⭐ ÚNICA cosa específica de la planta: nombre exacto (o id).
TARGET_PLANTS=GUATAPURÍ
# Otros ejemplos válidos:
# TARGET_PLANTS=guatapuri              (case- y tildes-insensible)
# TARGET_PLANTS=2771022                (id directo)
# TARGET_PLANTS=GUATAPURÍ, LICEO FRANCES   (varias plantas)

# API
API_KEY=PRUEBAS_GUATAPURI            # ⭐ elige una llave para ESTA deploy

# Puertos del host (cambian si comparten máquina con otros stacks).
DB_PORT=5432                          # ⭐ usa otro si 5432 está ocupado
API_PORT=8000                         # ⭐ usa otro si 8000 está ocupado

# El resto del .env (HOURLY_DAYS_BACK, HOUR_RETENTION_DAYS, DATABASE_URL, TZ…)
# normalmente NO se toca.
```

> Si **no sabes el nombre exacto** de la planta: tras `docker compose up -d`, lista
> todas las plantas de la cuenta:
>
> ```powershell
> docker compose exec scraper python -m src.scraper.list_plants
> ```

### Convivencia de puertos (importante si despliegas varios stacks en la MISMA máquina)

Postgres y la API se publican en puertos del host. Si ya tienes otros despliegues
corriendo, asígnale puertos libres al repo nuevo. Ejemplo de convención que ya usamos:

| Despliegue | `DB_PORT` | `API_PORT` |
|---|---|---|
| Stack Growatt original (11 plantas) | 5432 | 8000 |
| `MEDIDOR_POLLO_COA` | 5433 | 8001 |
| `MEDIDOR_GUATAPURI` (ejemplo nuevo) | 5434 | 8002 |

En máquinas independientes (otra VM/servidor) puedes dejar los defaults `5432`/`8000`.

---

## 4 · Arrancar y traer los datos

```powershell
# Construye e inicia db + api + scraper (el primer build tarda — Playwright image ~2 GB).
docker compose up -d --build

# Tablas + extracción de la(s) planta(s) de TARGET_PLANTS.
docker compose exec scraper python -m src.scraper.main
```

El log debe verse así:
```
INFO [scraper.client] Login OK → https://oss.growatt.com/index
INFO [scraper.plant_energy] Plantas únicas encontradas: 11
INFO [scraper.main] Plantas a procesar: [('2771022', 'GUATAPURÍ')]
INFO [scraper.plant_energy] Planta 2771022 → N año(s): […]
INFO [scraper.main] Planta 2771022 OK: X días, Y meses
INFO [scraper.main] Sync terminado: {'status': 'success', …}
```

> A partir de aquí, el contenedor `scraper` corre el sync **automáticamente** a las
> **03:00 (`TZ`)** todos los días. Para un sync puntual: `docker compose exec scraper python -m src.scraper.main`.

---

## 5 · Verificar

### Por BD
```powershell
docker compose exec db psql -U growatt -d growatt -c "SELECT granularity, count(*), min(reading_date), max(reading_date) FROM energy_readings GROUP BY granularity ORDER BY granularity;"
```

### Por la API
```powershell
$h = @{ "X-API-Key" = "PRUEBAS_GUATAPURI" }   # la que pusiste en .env
$port = 8002                                    # tu API_PORT
$id   = 2771022                                 # el id de la planta

Invoke-RestMethod "http://localhost:$port/api/v1/plants/$id/generation?granularity=month" -Headers $h
Invoke-RestMethod "http://localhost:$port/api/v1/plants/$id/monthly/2024/8" -Headers $h
Invoke-RestMethod "http://localhost:$port/api/v1/plants/$id/day/2024-08-05" -Headers $h
```

Swagger UI: `http://localhost:8002/docs` (el título de la API se autogenera con `TARGET_PLANTS`).

---

## Errores comunes

| Síntoma | Causa típica | Solución |
|---|---|---|
| `TARGET_PLANTS no definido` | `.env` sin la variable o vacía | Pon `TARGET_PLANTS=NOMBRE` y `docker compose up -d scraper`. |
| `No se encontraron en Growatt: [...]` | Nombre mal escrito | Ejecuta `list_plants` para ver los nombres exactos. Acepta tildes/case. |
| `port is already allocated` al `up` | Otro stack usa `DB_PORT`/`API_PORT` | Cambia `DB_PORT`/`API_PORT` en `.env` y vuelve a `up -d`. |
| `Login no navegó` (`snapshots/login_failed.*`) | Credenciales o selectores cambiados | Revisa `GROWATT_USER`/`GROWATT_PASSWORD`; mira el snapshot. |
| API responde `401` | Falta o no coincide `X-API-Key` | Usa la `API_KEY` que pusiste en `.env`. |
| `showPlant() no abrió popup` | Bloqueador de popups del navegador o cambió el portal | Ver `src/scraper/selectors.py` y la sección §8 de `GUIA_EXTRACCION_PLANTA.md`. |

---

## Checklist final

- [ ] Repo nuevo creado en GitHub.
- [ ] `git remote -v` apunta al repo nuevo (no a `MEDIDOR_BASE`).
- [ ] `.env` con `GROWATT_USER`, `GROWATT_PASSWORD`, `TARGET_PLANTS`, `API_KEY`,
      y `DB_PORT`/`API_PORT` libres (si comparte máquina).
- [ ] `docker compose ps` → `db` (healthy), `api`, `scraper` arriba.
- [ ] `python -m src.scraper.main` termina con `status: success`.
- [ ] La API responde en `http://localhost:${API_PORT}/health`.
- [ ] La planta aparece en `GET /api/v1/plants`.
- [ ] Las 3 ramas pusheadas al repo nuevo (`git push origin main staging DEV`).
