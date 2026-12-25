# TI Support Analytics — Ingeniería de Datos & Business Intelligence

Proyecto de portafolio para análisis de tickets de soporte TI: pipeline ETL en Python, Data Warehouse dimensional en SQL Server (T-SQL), modelo semántico Power BI (DAX + Power Query) y automatizaciones de referencia.

**Autor:** Josefa Ogalde — Ingeniera en Informática

> **Datos sintéticos de demostración.** El generador produce tickets ficticios marcados explícitamente como demo. No hay datos reales ni privados de empresas. Las métricas que verás al ejecutar el proyecto corresponden solo a ese dataset reproducible (semilla fija), no a KPIs empresariales inventados.

---

## Arquitectura end-to-end

```mermaid
flowchart TB
    subgraph fuente [Fuente demo]
        GEN[Generador sintético Python]
    end
    subgraph etl [ETL Python]
        E[extract]
        T[transform + SLA]
        Q[quality checks]
        L[load CSV / SQLite / JSON]
        E --> T --> Q --> L
    end
    subgraph dw [Data Warehouse SQL Server]
        STG[(dbo.stg_tickets)]
        DIM[dim_fecha / agente / categoria / prioridad / canal]
        FACT[(fact_tickets)]
        SP[MERGE + KPIs SLA]
        STG --> SP --> DIM
        SP --> FACT
    end
    subgraph bi [Power BI]
        PQ[Power Query M]
        SM[Modelo estrella + DAX]
        RPT[Resumen / SLA / Equipo]
        PQ --> SM --> RPT
    end
    GEN --> E
    L -->|CSV BULK INSERT| STG
    L -->|Import CSV/SQLite| PQ
    FACT --> PQ
```

| Capa | Qué entrega |
|------|-------------|
| **ETL Python** (`etl/`) | Extract → transform → DQ → load a SQLite/CSV/JSON listos para SQL Server y Power BI |
| **SQL Server** (`sql/`) | DDL estrella, `MERGE` incremental, KPIs con window functions, scripts de calidad |
| **Power BI** (`powerbi/`) | Modelo semántico, medidas DAX, M de referencia, guía de 3 páginas |
| **Legacy útil** | `support_analyzer.py`, `automation_scripts.py`, `sql_queries.sql` (consultas SQLite/ANSI de apoyo) |

---

## Estructura del repositorio

```
ti-support-analytics/
├── etl/                      # Pipeline modular
│   ├── extract.py
│   ├── transform.py
│   ├── quality.py
│   ├── load.py
│   ├── generate_synthetic.py # Dataset DEMO
│   └── pipeline.py
├── sql/                      # T-SQL Data Warehouse
│   ├── 01_ddl_star_schema.sql
│   ├── 02_sp_incremental_load.sql
│   ├── 03_sp_kpi_sla.sql
│   └── 04_data_quality_checks.sql
├── powerbi/
│   ├── semantic_model.md
│   ├── measures.dax
│   ├── power_query_transform.m
│   └── dashboard_architecture.md
├── tests/                    # pytest
├── data/synthetic/           # Origen demo (generado)
├── scripts/run_etl.py
├── support_analyzer.py       # CLI histórico → usa el ETL
├── automation_scripts.py     # Simulaciones Zendesk/Slack/PA
└── sql_queries.sql           # Consultas ANSI/SQLite de referencia
```

---

## Modelo dimensional (estrella)

```mermaid
erDiagram
    dim_fecha ||--o{ fact_tickets : crea
    dim_agente ||--o{ fact_tickets : asigna
    dim_categoria ||--o{ fact_tickets : clasifica
    dim_prioridad ||--o{ fact_tickets : prioriza
    dim_canal ||--o{ fact_tickets : origin_canal
```

- **Hechos:** `fact_tickets` (1 fila = 1 ticket de negocio).
- **SLA demo (horas):** Crítica 4 · Alta 8 · Media 24 · Baja 72.
- Índices NCI + columnstore no agrupado en hechos para consultas analíticas (detalle en `sql/01_ddl_star_schema.sql`).

---

## Cómo ejecutar

### 1. Entorno

```bash
git clone https://github.com/JosefaOgalde/ti-support-analytics.git
cd ti-support-analytics
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Pipeline ETL

```bash
python -m etl.pipeline          # 500 tickets sintéticos por defecto
python scripts/run_etl.py 200   # cantidad configurable
python support_analyzer.py      # misma carga + reporte en consola
```

Artefactos en `data/output/`:

- `support_dw.sqlite` — DW local para exploración / Power BI
- `stg_tickets.csv`, `fact_tickets.csv`, `dims/*.csv` — listos para SQL Server
- `powerbi_support_data.json` — importación rápida

### 3. Tests

```bash
pytest
```

Cubre transformaciones, reglas de SLA y controles de calidad. Deben pasar en local sin dependencias externas.

### 4. Despliegue T-SQL en SQL Server

En SSMS / Azure Data Studio / `sqlcmd`, sobre una base vacía (ej. `TI_Support_DW`):

1. Ejecutar `sql/01_ddl_star_schema.sql`
2. Ejecutar `sql/02_sp_incremental_load.sql`
3. Ejecutar `sql/03_sp_kpi_sla.sql`
4. Cargar `data/output/stg_tickets.csv` en `dbo.stg_tickets` (BULK INSERT / bcp / Import wizard)
5. `EXEC dw.usp_merge_fact_tickets;`
6. Ejecutar `sql/04_data_quality_checks.sql`
7. KPIs: `EXEC dw.usp_kpi_sla_resumen;`

Detalle adicional en [`sql/README.md`](sql/README.md).

### 5. Conectar Power BI

1. Get Data → SQL Server (`dw.*`) **o** CSV/SQLite desde `data/output/`
2. Aplicar tipados de [`powerbi/power_query_transform.m`](powerbi/power_query_transform.m)
3. Crear relaciones según [`powerbi/semantic_model.md`](powerbi/semantic_model.md)
4. Pegar medidas de [`powerbi/measures.dax`](powerbi/measures.dax)
5. Armar páginas con [`powerbi/dashboard_architecture.md`](powerbi/dashboard_architecture.md)

Medidas incluidas: `% Cumplimiento SLA`, `MTTR (Horas)`, `Tickets Abiertos`, `Tickets Cerrados MoM %`, `Tasa de Reapertura`, `Backlog > 48h`, `Ranking Agentes`.

---

## Automatizaciones (referencia)

```bash
python automation_scripts.py
```

Simula flujos tipo Zendesk, Slack y Power Automate (sin credenciales reales). Útil para documentar el proceso operativo alrededor del DW.

---

## Stack

| Tecnología | Uso |
|------------|-----|
| Python 3.10+ / pandas / pytest | ETL, DQ, tests |
| SQL Server T-SQL | DW estrella, MERGE, KPIs |
| SQLite | DW local reproducible |
| Power BI (DAX + M) | Modelo semántico y tablero |

---

## Honestidad del portafolio

Este repositorio demuestra **diseño y ejecución técnica** (modelado dimensional, ETL testeable, DAX, calidad de datos). No afirma haber medido un contact center real ni publica “resultados de negocio” ajenos. Cualquier número en pantallas o logs proviene del generador sintético.

---

*Proyecto de portafolio — Ingeniería de Datos y Business Intelligence aplicada a soporte TI.*
