"""Pruebas de reglas SLA y KPIs."""

from __future__ import annotations

import pandas as pd
import pytest

from etl.config import SLA_HORAS
from etl.generate_synthetic import generate_synthetic_tickets
from etl.transform import calculate_kpis, compute_sla_flags, transform


def test_sla_critica_within_4_hours():
    df = pd.DataFrame(
        [
            {
                "ticket_id": "T1",
                "prioridad": "Critica",
                "estado": "Resuelto",
                "tiempo_resolucion_horas": 3.5,
            },
            {
                "ticket_id": "T2",
                "prioridad": "Critica",
                "estado": "Resuelto",
                "tiempo_resolucion_horas": 5.0,
            },
            {
                "ticket_id": "T3",
                "prioridad": "Media",
                "estado": "Abierto",
                "tiempo_resolucion_horas": None,
            },
        ]
    )
    out = compute_sla_flags(df)
    assert bool(out.loc[out["ticket_id"] == "T1", "sla_cumplido"].iloc[0]) is True
    assert bool(out.loc[out["ticket_id"] == "T2", "sla_cumplido"].iloc[0]) is False
    assert pd.isna(out.loc[out["ticket_id"] == "T3", "sla_cumplido"].iloc[0])
    assert out.loc[out["ticket_id"] == "T1", "sla_objetivo_horas"].iloc[0] == SLA_HORAS["Critica"]


def test_normalize_critica_accent_variant():
    df = pd.DataFrame(
        [
            {
                "ticket_id": "T1",
                "prioridad": "Crítica",
                "estado": "Cerrado",
                "tiempo_resolucion_horas": 2.0,
            }
        ]
    )
    out = compute_sla_flags(df)
    assert out.iloc[0]["prioridad"] == "Critica"
    assert bool(out.iloc[0]["sla_cumplido"]) is True


def test_kpis_on_synthetic_are_bounded():
    raw = generate_synthetic_tickets(n_tickets=200, seed=42)
    result = transform(raw)
    kpis = calculate_kpis(result["fact"])
    assert kpis["total_tickets"] == 200
    assert kpis["tickets_abiertos"] + kpis["tickets_cerrados"] <= 200
    assert 0 <= kpis["tickets_abiertos"] <= 200
    if kpis["pct_cumplimiento_sla"] is not None:
        assert 0 <= kpis["pct_cumplimiento_sla"] <= 100
    if kpis["mttr_horas"] is not None:
        assert kpis["mttr_horas"] >= 0
    assert "sintético" in kpis["nota"].lower() or "SINTÉTICO" in kpis["nota"]


def test_reabertura_flag_impacts_kpi():
    fact = pd.DataFrame(
        {
            "estado": ["Cerrado", "Cerrado", "Reabierto"],
            "tiempo_resolucion_horas": [10.0, 12.0, None],
            "sla_cumplido": [True, False, None],
            "es_reapertura": [False, False, True],
            "horas_abierto": [None, None, 60.0],
        }
    )
    kpis = calculate_kpis(fact)
    assert kpis["tickets_cerrados"] == 2
    assert kpis["tickets_abiertos"] == 1
    assert kpis["backlog_mayor_48h"] == 1
    assert kpis["tasa_reapertura_pct"] > 0
