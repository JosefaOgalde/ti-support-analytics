"""Controles de calidad de datos (Python) alineados con sql/04_data_quality_checks.sql."""

from __future__ import annotations

import logging
from dataclasses import dataclass, asdict
from typing import Any

import pandas as pd

from etl.config import ESTADOS_ABIERTOS, ESTADOS_CERRADOS, SLA_HORAS
from etl.logging_setup import log_event

logger = logging.getLogger("etl.quality")


@dataclass
class QualityCheck:
    check_id: str
    nombre: str
    severidad: str  # ERROR | WARN
    filas_afectadas: int
    detalle: str

    @property
    def ok(self) -> bool:
        return self.filas_afectadas == 0


def run_quality_checks(staging: pd.DataFrame, fact: pd.DataFrame) -> list[QualityCheck]:
    """Ejecuta reglas de DQ; no muta los datos."""
    checks: list[QualityCheck] = []

    # Nulos críticos
    crit_cols = [
        "ticket_id",
        "fecha_creacion",
        "categoria_codigo",
        "prioridad_codigo",
        "estado",
        "agente_id_negocio",
        "canal_codigo",
    ]
    null_mask = staging[crit_cols].isna().any(axis=1)
    checks.append(
        QualityCheck(
            "DQ01",
            "Nulos críticos en staging",
            "ERROR",
            int(null_mask.sum()),
            "Columnas de negocio obligatorias",
        )
    )

    # Duplicados
    dup = int(staging["ticket_id"].duplicated().sum())
    checks.append(
        QualityCheck("DQ02", "Duplicados ticket_id", "ERROR", dup, "Clave de negocio única")
    )

    # Fechas inconsistentes
    creacion = pd.to_datetime(staging["fecha_creacion"], errors="coerce")
    resolucion = pd.to_datetime(staging["fecha_resolucion"], errors="coerce")
    bad_dates = (resolucion.notna()) & (resolucion < creacion)
    checks.append(
        QualityCheck(
            "DQ03",
            "Fecha resolución < creación",
            "ERROR",
            int(bad_dates.sum()),
            "Inconsistencia temporal",
        )
    )

    # Cerrados sin MTTR
    cerrados_sin = staging["estado"].isin(ESTADOS_CERRADOS) & staging["tiempo_resolucion_horas"].isna()
    checks.append(
        QualityCheck(
            "DQ04",
            "Cerrado/Resuelto sin tiempo_resolucion",
            "WARN",
            int(cerrados_sin.sum()),
            "Debería existir MTTR",
        )
    )

    # Abiertos con resolución
    abiertos_con = staging["estado"].isin(ESTADOS_ABIERTOS) & staging["fecha_resolucion"].notna()
    checks.append(
        QualityCheck(
            "DQ05",
            "Abierto con fecha_resolucion",
            "WARN",
            int(abiertos_con.sum()),
            "Estados abiertos no deberían tener resolución",
        )
    )

    # SLA inconsistente
    if "sla_cumplido" in staging.columns:
        objetivo = staging["prioridad_codigo"].map(SLA_HORAS)
        inconsistente = (
            staging["sla_cumplido"].fillna(False).astype(bool)
            & staging["tiempo_resolucion_horas"].notna()
            & (staging["tiempo_resolucion_horas"] > objetivo)
        )
        checks.append(
            QualityCheck(
                "DQ06",
                "SLA marcado cumplido fuera de objetivo",
                "ERROR",
                int(inconsistente.sum()),
                "sla_cumplido=True con tiempo > SLA",
            )
        )

    # Integridad fact vs dims (FKs surrogate)
    for col in ["agente_sk", "categoria_sk", "prioridad_sk", "canal_sk", "fecha_creacion_sk"]:
        nulos_fk = int(fact[col].isna().sum()) if col in fact.columns else len(fact)
        checks.append(
            QualityCheck(
                f"DQ_FK_{col}",
                f"FK nula en fact.{col}",
                "ERROR",
                nulos_fk,
                "Integridad dimensional",
            )
        )

    # Satisfacción
    if "satisfaccion_cliente" in staging.columns:
        sat = pd.to_numeric(staging["satisfaccion_cliente"], errors="coerce")
        fuera = sat.notna() & ((sat < 1) | (sat > 5))
        checks.append(
            QualityCheck("DQ07", "Satisfacción fuera de 1-5", "ERROR", int(fuera.sum()), "")
        )

    for c in checks:
        log_event(
            logger,
            logging.WARNING if (not c.ok and c.severidad == "ERROR") else logging.INFO,
            "quality_check",
            **asdict(c),
            resultado="OK" if c.ok else "FALLA",
        )

    return checks


def assert_quality(checks: list[QualityCheck], fail_on_warn: bool = False) -> dict[str, Any]:
    """Resume DQ; lanza ValueError si hay ERROR con filas afectadas."""
    errores = [c for c in checks if c.severidad == "ERROR" and not c.ok]
    warns = [c for c in checks if c.severidad == "WARN" and not c.ok]
    summary = {
        "total_checks": len(checks),
        "errores": len(errores),
        "warnings": len(warns),
        "detalle_errores": [asdict(c) for c in errores],
        "detalle_warnings": [asdict(c) for c in warns],
    }
    if errores or (fail_on_warn and warns):
        raise ValueError(f"Calidad de datos fallida: {summary}")
    return summary
