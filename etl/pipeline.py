"""Orquestación ETL: extract → transform → quality → load."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from typing import Any

from etl.config import DEFAULT_N_TICKETS, SYNTHETIC_BANNER
from etl.extract import extract_tickets
from etl.load import export_powerbi_json, load_csv_exports, load_sqlite
from etl.logging_setup import log_event, setup_logging
from etl.quality import assert_quality, run_quality_checks
from etl.transform import calculate_kpis, transform

logger = logging.getLogger("etl.pipeline")


def run_pipeline(
    n_tickets: int = DEFAULT_N_TICKETS,
    regenerate: bool = True,
    source_csv: Path | None = None,
    fail_on_warn: bool = False,
) -> dict[str, Any]:
    """
    Ejecuta el pipeline completo.

    Retorna rutas de artefactos y KPIs (sobre datos sintéticos de demo).
    """
    setup_logging()
    log_event(logger, logging.INFO, "pipeline_start", aviso=SYNTHETIC_BANNER, n_tickets=n_tickets)

    try:
        raw = extract_tickets(source_csv=source_csv, n_tickets=n_tickets, regenerate=regenerate)
        result = transform(raw)
        checks = run_quality_checks(result["staging"], result["fact"])
        dq_summary = assert_quality(checks, fail_on_warn=fail_on_warn)
        kpis = calculate_kpis(result["fact"])

        csv_paths = load_csv_exports(result["staging"], result["dimensions"], result["fact"])
        sqlite_path = load_sqlite(result["staging"], result["dimensions"], result["fact"])
        pbi_path = export_powerbi_json(result["fact"], result["dimensions"], kpis)

        output = {
            "aviso": SYNTHETIC_BANNER,
            "kpis": kpis,
            "data_quality": dq_summary,
            "artifacts": {
                "sqlite": str(sqlite_path),
                "powerbi_json": str(pbi_path),
                "csv": {k: str(v) for k, v in csv_paths.items()},
            },
        }
        log_event(logger, logging.INFO, "pipeline_ok", kpis=kpis)
        return output
    except Exception:
        logger.exception("pipeline_failed")
        raise


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    n = DEFAULT_N_TICKETS
    if argv:
        try:
            n = int(argv[0])
        except ValueError:
            print(f"Uso: python -m etl.pipeline [n_tickets]", file=sys.stderr)
            return 2

    result = run_pipeline(n_tickets=n)
    print("\n" + "=" * 60)
    print("ETL SOPORTE TI — COMPLETADO")
    print("=" * 60)
    print(f"Aviso: {result['aviso']}")
    print("\nKPIs (dataset sintético):")
    for k, v in result["kpis"].items():
        print(f"  {k}: {v}")
    print("\nArtefactos:")
    for k, v in result["artifacts"].items():
        print(f"  {k}: {v}")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
