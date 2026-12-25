"""Extracción: lee fuente sintética (CSV) o genera en memoria."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from etl.config import DEFAULT_N_TICKETS, SYNTHETIC_DIR
from etl.generate_synthetic import generate_synthetic_tickets, write_synthetic_source
from etl.logging_setup import log_event

logger = logging.getLogger("etl.extract")


def extract_tickets(
    source_csv: Path | None = None,
    n_tickets: int = DEFAULT_N_TICKETS,
    regenerate: bool = True,
) -> pd.DataFrame:
    """
    Extrae tickets desde CSV sintético.

    Si regenerate=True (default), regenera el dataset demo para asegurar
    reproducibilidad. Si hay un CSV existente y regenerate=False, lo reutiliza.
    """
    default_path = SYNTHETIC_DIR / "tickets_demo.csv"
    path = source_csv or default_path

    try:
        if regenerate or not path.exists():
            path = write_synthetic_source(path=path, n_tickets=n_tickets)
            log_event(logger, logging.INFO, "dataset_sintetico_generado", path=str(path), n=n_tickets)
        else:
            log_event(logger, logging.INFO, "leyendo_csv_existente", path=str(path))

        df = pd.read_csv(path)
        if df.empty:
            raise ValueError(f"Fuente vacía: {path}")

        log_event(logger, logging.INFO, "extract_ok", filas=len(df), columnas=list(df.columns))
        return df
    except Exception:
        logger.exception("extract_failed")
        raise


def extract_from_dataframe_fallback(n_tickets: int = DEFAULT_N_TICKETS) -> pd.DataFrame:
    """Fallback sin I/O: genera en memoria (útil en tests)."""
    return generate_synthetic_tickets(n_tickets=n_tickets)
