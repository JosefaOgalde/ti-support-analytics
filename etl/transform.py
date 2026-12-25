"""Transformaciones y reglas de negocio (SLA, tipado, dimensiones)."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import pandas as pd

from etl.config import (
    ESTADOS_ABIERTOS,
    ESTADOS_CERRADOS,
    SLA_HORAS,
)
from etl.logging_setup import log_event

logger = logging.getLogger("etl.transform")


REQUIRED_COLUMNS = [
    "ticket_id",
    "fecha_creacion",
    "categoria",
    "prioridad",
    "estado",
    "agente_id_negocio",
    "nombre_agente",
    "equipo",
    "canal",
]


def _normalize_prioridad(value: Any) -> str:
    raw = str(value).strip()
    mapping = {
        "crítica": "Critica",
        "critica": "Critica",
        "Crítica": "Critica",
        "Critica": "Critica",
        "Alta": "Alta",
        "Media": "Media",
        "Baja": "Baja",
    }
    return mapping.get(raw, mapping.get(raw.lower(), raw))


def compute_sla_flags(df: pd.DataFrame) -> pd.DataFrame:
    """Calcula sla_objetivo_horas y sla_cumplido de forma determinista."""
    out = df.copy()
    out["prioridad"] = out["prioridad"].map(_normalize_prioridad)
    out["sla_objetivo_horas"] = out["prioridad"].map(SLA_HORAS)

    def _sla(row: pd.Series) -> bool | None:
        if pd.isna(row.get("tiempo_resolucion_horas")):
            if row.get("estado") in ESTADOS_CERRADOS:
                return False
            return None
        objetivo = row.get("sla_objetivo_horas")
        if pd.isna(objetivo):
            return None
        return bool(float(row["tiempo_resolucion_horas"]) <= float(objetivo))

    out["sla_cumplido"] = out.apply(_sla, axis=1)
    return out


def enrich_open_hours(df: pd.DataFrame, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """Completa horas_abierto para tickets no cerrados."""
    out = df.copy()
    as_of = as_of or pd.Timestamp(datetime.now(UTC).replace(tzinfo=None))
    creacion = pd.to_datetime(out["fecha_creacion"], errors="coerce")
    mask_abiertos = out["estado"].isin(ESTADOS_ABIERTOS)
    horas = (as_of - creacion).dt.total_seconds() / 3600.0
    out.loc[mask_abiertos, "horas_abierto"] = horas[mask_abiertos].clip(lower=0).round(2)
    out.loc[~mask_abiertos, "horas_abierto"] = None
    return out


def to_staging_schema(df: pd.DataFrame) -> pd.DataFrame:
    """Mapea al esquema compatible con dbo.stg_tickets (SQL Server)."""
    out = df.copy()
    out["fecha_creacion_dt"] = pd.to_datetime(out["fecha_creacion"], errors="coerce")
    out["fecha_resolucion_dt"] = pd.to_datetime(out.get("fecha_resolucion"), errors="coerce")

    staging = pd.DataFrame(
        {
            "ticket_id": out["ticket_id"].astype(str),
            "fecha_creacion": out["fecha_creacion_dt"].dt.strftime("%Y-%m-%d"),
            "fecha_resolucion": out["fecha_resolucion_dt"].dt.strftime("%Y-%m-%d"),
            "categoria_codigo": out["categoria"].astype(str),
            "prioridad_codigo": out["prioridad"].map(_normalize_prioridad),
            "estado": out["estado"].astype(str),
            "agente_id_negocio": out["agente_id_negocio"].astype(str),
            "nombre_agente": out["nombre_agente"].astype(str),
            "equipo": out["equipo"].astype(str),
            "especialidad": out.get("especialidad", pd.Series([None] * len(out))),
            "canal_codigo": out["canal"].astype(str),
            "tiempo_resolucion_horas": pd.to_numeric(out.get("tiempo_resolucion_horas"), errors="coerce"),
            "sla_cumplido": out.get("sla_cumplido"),
            "es_reapertura": out.get("es_reapertura", False).fillna(False).astype(bool),
            "satisfaccion_cliente": pd.to_numeric(out.get("satisfaccion_cliente"), errors="coerce"),
            "horas_abierto": pd.to_numeric(out.get("horas_abierto"), errors="coerce"),
        }
    )
    # strftime deja "NaT" como nan → None
    staging["fecha_resolucion"] = staging["fecha_resolucion"].where(
        out["fecha_resolucion_dt"].notna(), None
    )
    return staging


def build_dimensions(staging: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Construye tablas de dimensión listas para export / SQLite."""
    dim_agente = (
        staging[["agente_id_negocio", "nombre_agente", "equipo", "especialidad"]]
        .drop_duplicates(subset=["agente_id_negocio"])
        .reset_index(drop=True)
    )
    dim_agente.insert(0, "agente_sk", range(1, len(dim_agente) + 1))

    dim_categoria = (
        staging[["categoria_codigo"]]
        .drop_duplicates()
        .rename(columns={"categoria_codigo": "categoria_codigo"})
        .reset_index(drop=True)
    )
    dim_categoria["nombre_categoria"] = dim_categoria["categoria_codigo"]
    dim_categoria["area_servicio"] = "Soporte TI"
    dim_categoria.insert(0, "categoria_sk", range(1, len(dim_categoria) + 1))

    prioridad_meta = pd.DataFrame(
        [
            {"prioridad_codigo": "Critica", "nombre_prioridad": "Crítica", "nivel_orden": 1, "sla_objetivo_horas": 4},
            {"prioridad_codigo": "Alta", "nombre_prioridad": "Alta", "nivel_orden": 2, "sla_objetivo_horas": 8},
            {"prioridad_codigo": "Media", "nombre_prioridad": "Media", "nivel_orden": 3, "sla_objetivo_horas": 24},
            {"prioridad_codigo": "Baja", "nombre_prioridad": "Baja", "nivel_orden": 4, "sla_objetivo_horas": 72},
        ]
    )
    presentes = staging["prioridad_codigo"].unique().tolist()
    dim_prioridad = prioridad_meta[prioridad_meta["prioridad_codigo"].isin(presentes)].reset_index(drop=True)
    dim_prioridad.insert(0, "prioridad_sk", range(1, len(dim_prioridad) + 1))

    dim_canal = staging[["canal_codigo"]].drop_duplicates().reset_index(drop=True)
    dim_canal["nombre_canal"] = dim_canal["canal_codigo"]
    dim_canal["tipo_canal"] = dim_canal["canal_codigo"].map(
        lambda c: "Sincrono" if c in {"Telefono", "Chat", "Slack"} else "Asincrono"
    )
    dim_canal.insert(0, "canal_sk", range(1, len(dim_canal) + 1))

    fechas = pd.concat(
        [
            pd.to_datetime(staging["fecha_creacion"], errors="coerce"),
            pd.to_datetime(staging["fecha_resolucion"], errors="coerce"),
        ]
    ).dropna().dt.normalize().drop_duplicates().sort_values()

    dim_fecha = pd.DataFrame({"fecha": fechas})
    dim_fecha["fecha_sk"] = dim_fecha["fecha"].dt.strftime("%Y%m%d").astype(int)
    dim_fecha["anio"] = dim_fecha["fecha"].dt.year
    dim_fecha["trimestre"] = dim_fecha["fecha"].dt.quarter
    dim_fecha["mes"] = dim_fecha["fecha"].dt.month
    dim_fecha["nombre_mes"] = dim_fecha["fecha"].dt.month_name()
    dim_fecha["semana_anio"] = dim_fecha["fecha"].dt.isocalendar().week.astype(int)
    dim_fecha["dia_mes"] = dim_fecha["fecha"].dt.day
    dim_fecha["dia_semana"] = dim_fecha["fecha"].dt.day_of_week + 1  # Lun=1
    dim_fecha["nombre_dia"] = dim_fecha["fecha"].dt.day_name()
    dim_fecha["es_fin_de_semana"] = dim_fecha["fecha"].dt.day_of_week >= 5
    dim_fecha["es_dia_habil"] = ~dim_fecha["es_fin_de_semana"]

    return {
        "dim_fecha": dim_fecha,
        "dim_agente": dim_agente,
        "dim_categoria": dim_categoria,
        "dim_prioridad": dim_prioridad,
        "dim_canal": dim_canal,
    }


def build_fact(staging: pd.DataFrame, dims: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Arma fact_tickets con surrogate keys (listo para SQLite / Power BI / SQL Server)."""
    s = staging.copy()
    s["fecha_creacion_sk"] = pd.to_datetime(s["fecha_creacion"]).dt.strftime("%Y%m%d").astype(int)
    s["fecha_resolucion_sk"] = pd.to_datetime(s["fecha_resolucion"], errors="coerce").dt.strftime("%Y%m%d")
    s["fecha_resolucion_sk"] = pd.to_numeric(s["fecha_resolucion_sk"], errors="coerce").astype("Int64")

    fact = (
        s.merge(dims["dim_agente"][["agente_sk", "agente_id_negocio"]], on="agente_id_negocio", how="left")
        .merge(
            dims["dim_categoria"][["categoria_sk", "categoria_codigo"]],
            on="categoria_codigo",
            how="left",
        )
        .merge(
            dims["dim_prioridad"][["prioridad_sk", "prioridad_codigo"]],
            on="prioridad_codigo",
            how="left",
        )
        .merge(dims["dim_canal"][["canal_sk", "canal_codigo"]], on="canal_codigo", how="left")
    )

    fact_out = pd.DataFrame(
        {
            "ticket_id_negocio": fact["ticket_id"],
            "fecha_creacion_sk": fact["fecha_creacion_sk"],
            "fecha_resolucion_sk": fact["fecha_resolucion_sk"],
            "agente_sk": fact["agente_sk"],
            "categoria_sk": fact["categoria_sk"],
            "prioridad_sk": fact["prioridad_sk"],
            "canal_sk": fact["canal_sk"],
            "estado": fact["estado"],
            "tiempo_resolucion_horas": fact["tiempo_resolucion_horas"],
            "sla_cumplido": fact["sla_cumplido"],
            "es_reapertura": fact["es_reapertura"].astype(bool),
            "satisfaccion_cliente": fact["satisfaccion_cliente"],
            "horas_abierto": fact["horas_abierto"],
        }
    )
    return fact_out


def transform(df: pd.DataFrame) -> dict[str, Any]:
    """Pipeline de transformación completo."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Columnas requeridas ausentes: {missing}")

    cleaned = df.drop_duplicates(subset=["ticket_id"]).copy()
    cleaned = compute_sla_flags(cleaned)
    cleaned = enrich_open_hours(cleaned)
    staging = to_staging_schema(cleaned)
    dims = build_dimensions(staging)
    fact = build_fact(staging, dims)

    log_event(
        logger,
        logging.INFO,
        "transform_ok",
        staging_rows=len(staging),
        fact_rows=len(fact),
        dims={k: len(v) for k, v in dims.items()},
    )
    return {"staging": staging, "dimensions": dims, "fact": fact, "cleaned": cleaned}


def calculate_kpis(fact: pd.DataFrame) -> dict[str, Any]:
    """KPIs alineados con las medidas DAX / SPs T-SQL (sobre datos sintéticos)."""
    total = len(fact)
    cerrados = fact[fact["estado"].isin(ESTADOS_CERRADOS)]
    abiertos = fact[fact["estado"].isin(ESTADOS_ABIERTOS)]
    con_sla = fact[fact["sla_cumplido"].notna()]

    mttr = cerrados["tiempo_resolucion_horas"].mean() if len(cerrados) else None
    pct_sla = (
        100.0 * con_sla["sla_cumplido"].astype(bool).sum() / len(con_sla) if len(con_sla) else None
    )
    reabiertos = int(fact["es_reapertura"].astype(bool).sum())
    backlog_48 = int(
        abiertos[pd.to_numeric(abiertos["horas_abierto"], errors="coerce").fillna(0) > 48].shape[0]
    )

    return {
        "total_tickets": total,
        "tickets_cerrados": int(len(cerrados)),
        "tickets_abiertos": int(len(abiertos)),
        "mttr_horas": round(float(mttr), 2) if mttr is not None and pd.notna(mttr) else None,
        "pct_cumplimiento_sla": round(float(pct_sla), 2) if pct_sla is not None else None,
        "tasa_reapertura_pct": round(
            100.0 * reabiertos / max(len(cerrados) + reabiertos, 1), 2
        ),
        "backlog_mayor_48h": backlog_48,
        "nota": "Métricas calculadas sobre dataset SINTÉTICO de demostración.",
    }
