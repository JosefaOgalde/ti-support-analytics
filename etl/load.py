"""Carga a SQLite + CSV listos para SQL Server (BULK INSERT / bcp) y Power BI."""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from etl.config import (
    DIM_EXPORT_DIR,
    FACT_CSV,
    OUTPUT_DIR,
    POWERBI_JSON,
    SQLITE_PATH,
    STAGING_CSV,
    SYNTHETIC_BANNER,
)
from etl.logging_setup import log_event

logger = logging.getLogger("etl.load")


DDL_SQLITE = """
CREATE TABLE IF NOT EXISTS dim_fecha (
    fecha_sk INTEGER PRIMARY KEY,
    fecha TEXT NOT NULL,
    anio INTEGER, trimestre INTEGER, mes INTEGER,
    nombre_mes TEXT, semana_anio INTEGER, dia_mes INTEGER,
    dia_semana INTEGER, nombre_dia TEXT,
    es_fin_de_semana INTEGER, es_dia_habil INTEGER
);
CREATE TABLE IF NOT EXISTS dim_agente (
    agente_sk INTEGER PRIMARY KEY,
    agente_id_negocio TEXT UNIQUE NOT NULL,
    nombre_agente TEXT NOT NULL,
    equipo TEXT NOT NULL,
    especialidad TEXT
);
CREATE TABLE IF NOT EXISTS dim_categoria (
    categoria_sk INTEGER PRIMARY KEY,
    categoria_codigo TEXT UNIQUE NOT NULL,
    nombre_categoria TEXT NOT NULL,
    area_servicio TEXT
);
CREATE TABLE IF NOT EXISTS dim_prioridad (
    prioridad_sk INTEGER PRIMARY KEY,
    prioridad_codigo TEXT UNIQUE NOT NULL,
    nombre_prioridad TEXT NOT NULL,
    nivel_orden INTEGER NOT NULL,
    sla_objetivo_horas INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS dim_canal (
    canal_sk INTEGER PRIMARY KEY,
    canal_codigo TEXT UNIQUE NOT NULL,
    nombre_canal TEXT NOT NULL,
    tipo_canal TEXT
);
CREATE TABLE IF NOT EXISTS fact_tickets (
    ticket_sk INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id_negocio TEXT UNIQUE NOT NULL,
    fecha_creacion_sk INTEGER NOT NULL,
    fecha_resolucion_sk INTEGER,
    agente_sk INTEGER NOT NULL,
    categoria_sk INTEGER NOT NULL,
    prioridad_sk INTEGER NOT NULL,
    canal_sk INTEGER NOT NULL,
    estado TEXT NOT NULL,
    tiempo_resolucion_horas REAL,
    sla_cumplido INTEGER,
    es_reapertura INTEGER NOT NULL DEFAULT 0,
    satisfaccion_cliente INTEGER,
    horas_abierto REAL,
    FOREIGN KEY (fecha_creacion_sk) REFERENCES dim_fecha(fecha_sk),
    FOREIGN KEY (fecha_resolucion_sk) REFERENCES dim_fecha(fecha_sk),
    FOREIGN KEY (agente_sk) REFERENCES dim_agente(agente_sk),
    FOREIGN KEY (categoria_sk) REFERENCES dim_categoria(categoria_sk),
    FOREIGN KEY (prioridad_sk) REFERENCES dim_prioridad(prioridad_sk),
    FOREIGN KEY (canal_sk) REFERENCES dim_canal(canal_sk)
);
CREATE TABLE IF NOT EXISTS stg_tickets (
    ticket_id TEXT PRIMARY KEY,
    fecha_creacion TEXT NOT NULL,
    fecha_resolucion TEXT,
    categoria_codigo TEXT NOT NULL,
    prioridad_codigo TEXT NOT NULL,
    estado TEXT NOT NULL,
    agente_id_negocio TEXT NOT NULL,
    nombre_agente TEXT NOT NULL,
    equipo TEXT NOT NULL,
    especialidad TEXT,
    canal_codigo TEXT NOT NULL,
    tiempo_resolucion_horas REAL,
    sla_cumplido INTEGER,
    es_reapertura INTEGER NOT NULL DEFAULT 0,
    satisfaccion_cliente INTEGER,
    horas_abierto REAL
);
"""


def _prepare_dirs() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    DIM_EXPORT_DIR.mkdir(parents=True, exist_ok=True)


def load_csv_exports(
    staging: pd.DataFrame,
    dimensions: dict[str, pd.DataFrame],
    fact: pd.DataFrame,
) -> dict[str, Path]:
    """Exporta CSV para SQL Server / Power BI."""
    _prepare_dirs()
    paths: dict[str, Path] = {}

    staging.to_csv(STAGING_CSV, index=False, encoding="utf-8")
    paths["stg_tickets"] = STAGING_CSV

    fact.to_csv(FACT_CSV, index=False, encoding="utf-8")
    paths["fact_tickets"] = FACT_CSV

    for name, frame in dimensions.items():
        export = frame.copy()
        if name == "dim_fecha" and "fecha" in export.columns:
            export["fecha"] = pd.to_datetime(export["fecha"]).dt.strftime("%Y-%m-%d")
        target = DIM_EXPORT_DIR / f"{name}.csv"
        export.to_csv(target, index=False, encoding="utf-8")
        paths[name] = target

    log_event(logger, logging.INFO, "csv_exports_ok", archivos={k: str(v) for k, v in paths.items()})
    return paths


def load_sqlite(
    staging: pd.DataFrame,
    dimensions: dict[str, pd.DataFrame],
    fact: pd.DataFrame,
    db_path: Path | None = None,
) -> Path:
    """Carga idempotente a SQLite (reemplazo de tablas analíticas)."""
    _prepare_dirs()
    path = db_path or SQLITE_PATH
    if path.exists():
        path.unlink()

    conn = sqlite3.connect(path)
    try:
        conn.executescript(DDL_SQLITE)

        stg = staging.copy()
        if "sla_cumplido" in stg.columns:
            stg["sla_cumplido"] = stg["sla_cumplido"].map(
                lambda x: None if pd.isna(x) else int(bool(x))
            )
        stg["es_reapertura"] = stg["es_reapertura"].astype(int)
        stg.to_sql("stg_tickets", conn, if_exists="replace", index=False)

        for name, frame in dimensions.items():
            export = frame.copy()
            if name == "dim_fecha" and "fecha" in export.columns:
                export["fecha"] = pd.to_datetime(export["fecha"]).dt.strftime("%Y-%m-%d")
                for bit in ("es_fin_de_semana", "es_dia_habil"):
                    if bit in export.columns:
                        export[bit] = export[bit].astype(int)
            export.to_sql(name, conn, if_exists="replace", index=False)

        fact_db = fact.copy()
        if "sla_cumplido" in fact_db.columns:
            fact_db["sla_cumplido"] = fact_db["sla_cumplido"].map(
                lambda x: None if pd.isna(x) else int(bool(x))
            )
        fact_db["es_reapertura"] = fact_db["es_reapertura"].astype(int)
        # Convertir Int64 nullable a objeto compatible
        if "fecha_resolucion_sk" in fact_db.columns:
            fact_db["fecha_resolucion_sk"] = fact_db["fecha_resolucion_sk"].astype(object).where(
                fact_db["fecha_resolucion_sk"].notna(), None
            )
        fact_db.to_sql("fact_tickets", conn, if_exists="replace", index=False)
        conn.commit()
        log_event(logger, logging.INFO, "sqlite_load_ok", path=str(path), fact_rows=len(fact_db))
    except Exception:
        logger.exception("sqlite_load_failed")
        raise
    finally:
        conn.close()
    return path


def export_powerbi_json(
    fact: pd.DataFrame,
    dimensions: dict[str, pd.DataFrame],
    kpis: dict[str, Any],
    path: Path | None = None,
) -> Path:
    """Exporta paquete JSON para importación rápida en Power BI (Get Data → JSON)."""
    _prepare_dirs()
    target = path or POWERBI_JSON
    payload = {
        "aviso": SYNTHETIC_BANNER,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "kpis": kpis,
        "fact_tickets": json.loads(fact.to_json(orient="records", date_format="iso")),
        "dimensions": {
            name: json.loads(
                (
                    frame.assign(
                        fecha=pd.to_datetime(frame["fecha"]).dt.strftime("%Y-%m-%d")
                    )
                    if name == "dim_fecha" and "fecha" in frame.columns
                    else frame
                ).to_json(orient="records", date_format="iso")
            )
            for name, frame in dimensions.items()
        },
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    log_event(logger, logging.INFO, "powerbi_json_ok", path=str(target))
    return target
