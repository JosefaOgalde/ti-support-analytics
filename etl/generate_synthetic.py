"""
Generador de tickets sintéticos de demostración.

*** DATASET SINTÉTICO — CERO DATOS REALES / PRIVADOS ***
Solo para portafolio de Ingeniería de Datos / BI.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from etl.config import (
    AGENTES,
    CANALES,
    CATEGORIAS,
    DEFAULT_N_TICKETS,
    PRIORIDAD_PESOS,
    PRIORIDADES,
    RANDOM_SEED,
    SLA_HORAS,
    SYNTHETIC_BANNER,
    SYNTHETIC_DIR,
)


def generate_synthetic_tickets(
    n_tickets: int = DEFAULT_N_TICKETS,
    seed: int = RANDOM_SEED,
    as_of: datetime | None = None,
) -> pd.DataFrame:
    """Genera un DataFrame de tickets ficticios reproducibles."""
    rng = np.random.default_rng(seed)
    as_of = as_of or datetime.now(UTC).replace(tzinfo=None)
    base_date = as_of - timedelta(days=90)

    rows: list[dict[str, Any]] = []
    for i in range(n_tickets):
        agente = AGENTES[int(rng.integers(0, len(AGENTES)))]
        prioridad = str(rng.choice(PRIORIDADES, p=PRIORIDAD_PESOS))
        categoria = str(rng.choice(CATEGORIAS))
        canal = str(rng.choice(CANALES))

        dias_offset = int(rng.integers(0, 90))
        horas_offset = int(rng.integers(0, 24))
        fecha_creacion = base_date + timedelta(days=dias_offset, hours=horas_offset)

        # ~78% cerrados, ~7% reabiertos (sobre el universo), resto abiertos
        roll = float(rng.random())
        tiempo_resolucion = float(rng.exponential(18))
        es_reapertura = False

        if roll < 0.07:
            estado = "Reabierto"
            fecha_resolucion = None
            tiempo_resolucion_out: float | None = None
            es_reapertura = True
            satisfaccion = None
        elif roll < 0.78:
            estado = str(rng.choice(["Resuelto", "Cerrado"], p=[0.65, 0.35]))
            fecha_resolucion = fecha_creacion + timedelta(hours=tiempo_resolucion)
            if fecha_resolucion > as_of:
                fecha_resolucion = as_of
                tiempo_resolucion = max(
                    (fecha_resolucion - fecha_creacion).total_seconds() / 3600.0, 0.1
                )
            tiempo_resolucion_out = round(tiempo_resolucion, 2)
            satisfaccion = int(rng.integers(1, 6))
        else:
            estado = str(rng.choice(["Abierto", "En Progreso"], p=[0.35, 0.65]))
            fecha_resolucion = None
            tiempo_resolucion_out = None
            satisfaccion = None

        horas_abierto = None
        if estado in {"Abierto", "En Progreso", "Reabierto"}:
            horas_abierto = round(
                max((as_of - fecha_creacion).total_seconds() / 3600.0, 0.0), 2
            )

        sla_obj = SLA_HORAS[prioridad]
        sla_cumplido = None
        if tiempo_resolucion_out is not None:
            sla_cumplido = bool(tiempo_resolucion_out <= sla_obj)

        rows.append(
            {
                "ticket_id": f"TICK-{i + 1:05d}",
                "fecha_creacion": fecha_creacion.strftime("%Y-%m-%d %H:%M:%S"),
                "fecha_resolucion": (
                    fecha_resolucion.strftime("%Y-%m-%d %H:%M:%S")
                    if fecha_resolucion
                    else None
                ),
                "categoria": categoria,
                "prioridad": prioridad,
                "estado": estado,
                "agente_id_negocio": agente["agente_id_negocio"],
                "nombre_agente": agente["nombre_agente"],
                "equipo": agente["equipo"],
                "especialidad": agente["especialidad"],
                "canal": canal,
                "tiempo_resolucion_horas": tiempo_resolucion_out,
                "sla_objetivo_horas": sla_obj,
                "sla_cumplido": sla_cumplido,
                "es_reapertura": es_reapertura,
                "satisfaccion_cliente": satisfaccion,
                "horas_abierto": horas_abierto,
                "descripcion": f"[DEMO SINTÉTICO] Ticket de ejemplo {i + 1}",
                "es_dato_sintetico": True,
                "aviso_demo": SYNTHETIC_BANNER,
            }
        )

    return pd.DataFrame(rows)


def write_synthetic_source(path: Path | None = None, n_tickets: int = DEFAULT_N_TICKETS) -> Path:
    """Persiste el dataset sintético marcado como demo."""
    SYNTHETIC_DIR.mkdir(parents=True, exist_ok=True)
    out = path or (SYNTHETIC_DIR / "tickets_demo.csv")
    df = generate_synthetic_tickets(n_tickets=n_tickets)
    df.to_csv(out, index=False, encoding="utf-8")
    meta = SYNTHETIC_DIR / "README_DATOS.txt"
    meta.write_text(
        SYNTHETIC_BANNER + "\n\nGenerado por etl.generate_synthetic.write_synthetic_source\n",
        encoding="utf-8",
    )
    return out
