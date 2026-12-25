"""Pruebas de transformaciones y tipado dimensional."""

from __future__ import annotations

import pandas as pd
import pytest

from etl.generate_synthetic import generate_synthetic_tickets
from etl.transform import (
    REQUIRED_COLUMNS,
    build_dimensions,
    build_fact,
    compute_sla_flags,
    to_staging_schema,
    transform,
)


def test_generate_synthetic_has_required_columns():
    df = generate_synthetic_tickets(n_tickets=50, seed=1)
    for col in REQUIRED_COLUMNS:
        assert col in df.columns
    assert df["es_dato_sintetico"].all()
    assert len(df) == 50


def test_transform_builds_star_schema():
    raw = generate_synthetic_tickets(n_tickets=80, seed=7)
    result = transform(raw)
    assert set(result["dimensions"]) == {
        "dim_fecha",
        "dim_agente",
        "dim_categoria",
        "dim_prioridad",
        "dim_canal",
    }
    fact = result["fact"]
    assert len(fact) == raw["ticket_id"].nunique()
    assert fact["agente_sk"].notna().all()
    assert fact["categoria_sk"].notna().all()
    assert fact["prioridad_sk"].notna().all()
    assert fact["canal_sk"].notna().all()


def test_to_staging_schema_maps_codes():
    raw = generate_synthetic_tickets(n_tickets=20, seed=3)
    raw = compute_sla_flags(raw)
    staging = to_staging_schema(raw)
    assert "categoria_codigo" in staging.columns
    assert "prioridad_codigo" in staging.columns
    assert "canal_codigo" in staging.columns
    assert staging["ticket_id"].is_unique


def test_dim_fecha_sk_format():
    raw = generate_synthetic_tickets(n_tickets=30, seed=5)
    result = transform(raw)
    sk = result["dimensions"]["dim_fecha"]["fecha_sk"].astype(str)
    assert sk.str.len().eq(8).all()
    assert sk.str.match(r"^20\d{6}$").all()


def test_build_fact_row_count_matches_staging():
    raw = generate_synthetic_tickets(n_tickets=40, seed=9)
    cleaned = compute_sla_flags(raw)
    staging = to_staging_schema(cleaned)
    dims = build_dimensions(staging)
    fact = build_fact(staging, dims)
    assert len(fact) == len(staging)
