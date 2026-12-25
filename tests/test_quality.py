"""Pruebas de controles de calidad de datos."""

from __future__ import annotations

import pandas as pd
import pytest

from etl.generate_synthetic import generate_synthetic_tickets
from etl.quality import assert_quality, run_quality_checks
from etl.transform import transform


def test_synthetic_pipeline_passes_quality():
    raw = generate_synthetic_tickets(n_tickets=100, seed=11)
    result = transform(raw)
    checks = run_quality_checks(result["staging"], result["fact"])
    summary = assert_quality(checks, fail_on_warn=False)
    assert summary["errores"] == 0


def test_detects_duplicate_ticket_ids():
    raw = generate_synthetic_tickets(n_tickets=10, seed=2)
    result = transform(raw)
    staging = result["staging"].copy()
    staging = pd.concat([staging, staging.iloc[[0]]], ignore_index=True)
    checks = run_quality_checks(staging, result["fact"])
    dup = next(c for c in checks if c.check_id == "DQ02")
    assert dup.filas_afectadas >= 1
    assert not dup.ok


def test_detects_resolution_before_creation():
    raw = generate_synthetic_tickets(n_tickets=5, seed=4)
    result = transform(raw)
    staging = result["staging"].copy()
    staging.loc[0, "fecha_creacion"] = "2024-06-10"
    staging.loc[0, "fecha_resolucion"] = "2024-06-01"
    checks = run_quality_checks(staging, result["fact"])
    bad = next(c for c in checks if c.check_id == "DQ03")
    assert bad.filas_afectadas >= 1


def test_detects_sla_inconsistency():
    staging = pd.DataFrame(
        [
            {
                "ticket_id": "X1",
                "fecha_creacion": "2024-01-01",
                "fecha_resolucion": "2024-01-02",
                "categoria_codigo": "Hardware",
                "prioridad_codigo": "Alta",
                "estado": "Resuelto",
                "agente_id_negocio": "AGT-001",
                "canal_codigo": "Email",
                "tiempo_resolucion_horas": 20.0,  # SLA Alta = 8h
                "sla_cumplido": True,
                "satisfaccion_cliente": 4,
            }
        ]
    )
    fact = pd.DataFrame(
        {
            "agente_sk": [1],
            "categoria_sk": [1],
            "prioridad_sk": [1],
            "canal_sk": [1],
            "fecha_creacion_sk": [20240101],
        }
    )
    checks = run_quality_checks(staging, fact)
    sla = next(c for c in checks if c.check_id == "DQ06")
    assert sla.filas_afectadas == 1
    with pytest.raises(ValueError, match="Calidad de datos fallida"):
        assert_quality(checks)


def test_null_critical_fields():
    staging = pd.DataFrame(
        [
            {
                "ticket_id": None,
                "fecha_creacion": "2024-01-01",
                "fecha_resolucion": None,
                "categoria_codigo": "Software",
                "prioridad_codigo": "Media",
                "estado": "Abierto",
                "agente_id_negocio": "AGT-002",
                "canal_codigo": "Chat",
                "tiempo_resolucion_horas": None,
                "sla_cumplido": None,
                "satisfaccion_cliente": None,
            }
        ]
    )
    fact = pd.DataFrame(
        {
            "agente_sk": [1],
            "categoria_sk": [1],
            "prioridad_sk": [1],
            "canal_sk": [1],
            "fecha_creacion_sk": [20240101],
        }
    )
    checks = run_quality_checks(staging, fact)
    nulos = next(c for c in checks if c.check_id == "DQ01")
    assert nulos.filas_afectadas == 1
