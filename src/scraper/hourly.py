"""CLI on-demand para extraer la curva Hour (5-min) de una planta y un rango.

Idempotente: borra el Hour previo de cada día antes de insertar.

Uso:
    python -m src.scraper.hourly --plant "POLLO COA" --from 2024-08-01 --to 2024-08-07
    python -m src.scraper.hourly --plant 1878757    --from 2024-08-01 --to 2024-08-07
    python -m src.scraper.hourly --from 2024-08-01 --to 2024-08-07   # usa TARGET_PLANTS
"""
from __future__ import annotations

import argparse
import asyncio
import logging
from datetime import date, datetime, timedelta

from src.config import settings
from src.db.models import Base
from src.db.session import SessionLocal, engine
from src.scraper.client import growatt_session
from src.scraper.plant_energy import (
    fetch_plant_hourly_for_date,
    get_plant_listing,
    open_server_session,
    persist_plant_hourly,
    resolve_targets,
    upsert_plant,
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s"
)
log = logging.getLogger("scraper.hourly")


def _parse_date(s: str) -> date:
    return datetime.strptime(s, "%Y-%m-%d").date()


def _daterange(start: date, end: date):
    cur = start
    while cur <= end:
        yield cur
        cur += timedelta(days=1)


async def run_hourly(plant: str | None, date_from: date, date_to: date) -> int:
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    total = 0
    try:
        async with growatt_session() as page:
            listing = await get_plant_listing(page)

            wanted = [plant] if plant else settings.target_plants
            if not wanted:
                raise RuntimeError(
                    "Sin planta objetivo: pasa --plant <NOMBRE_O_ID> o define "
                    "TARGET_PLANTS en .env."
                )
            targets, missing = resolve_targets(listing, wanted)
            if missing:
                available = sorted({p["name_hint"] for p in listing})
                raise RuntimeError(
                    f"No se encontró: {missing}. Disponibles: {', '.join(available)}"
                )

            by_account: dict[str, list[dict]] = {}
            for p in targets:
                by_account.setdefault(p["account"], []).append(p)

            for account, plants in by_account.items():
                head = plants[0]
                sp = await open_server_session(
                    page, head["server_id"], account, head["plant_id"]
                )
                try:
                    for plant_obj in plants:
                        pid = plant_obj["plant_id"]
                        upsert_plant(session, pid, plant_obj["name_hint"])
                        for day in _daterange(date_from, date_to):
                            hourly = await fetch_plant_hourly_for_date(sp, pid, day)
                            n = persist_plant_hourly(session, pid, day, hourly)
                            total += n
                            log.info("Hour %s %s → %d filas", pid, day, n)
                        session.commit()
                finally:
                    try:
                        await sp.close()
                    except Exception:
                        pass
    finally:
        session.close()
    log.info("Hour terminado: %d filas", total)
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description="Extracción Hour on-demand (Growatt)")
    parser.add_argument(
        "--plant",
        default=None,
        help="Nombre o ID de la planta (omitir = usa TARGET_PLANTS).",
    )
    parser.add_argument("--from", dest="date_from", required=True, help="YYYY-MM-DD")
    parser.add_argument("--to", dest="date_to", required=True, help="YYYY-MM-DD")
    args = parser.parse_args()
    asyncio.run(
        run_hourly(args.plant, _parse_date(args.date_from), _parse_date(args.date_to))
    )


if __name__ == "__main__":
    main()
