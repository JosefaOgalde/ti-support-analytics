# Modelo semántico Power BI — Soporte TI

Modelo en **estrella** alimentado por el Data Warehouse (`dw.*` en SQL Server) o por los CSV/SQLite generados por el ETL Python.

> Los datos de este portafolio son **sintéticos de demostración**. Las medidas ilustran el diseño analítico; no representan KPIs reales de una empresa.

## Diagrama de relaciones

```mermaid
erDiagram
    dim_fecha ||--o{ fact_tickets : "fecha_creacion_sk"
    dim_fecha ||--o{ fact_tickets : "fecha_resolucion_sk"
    dim_agente ||--o{ fact_tickets : "agente_sk"
    dim_categoria ||--o{ fact_tickets : "categoria_sk"
    dim_prioridad ||--o{ fact_tickets : "prioridad_sk"
    dim_canal ||--o{ fact_tickets : "canal_sk"

    dim_fecha {
        int fecha_sk PK
        date fecha
        int anio
        int mes
        int semana_anio
    }
    dim_agente {
        int agente_sk PK
        string nombre_agente
        string equipo
    }
    dim_categoria {
        int categoria_sk PK
        string nombre_categoria
    }
    dim_prioridad {
        int prioridad_sk PK
        string nombre_prioridad
        int sla_objetivo_horas
    }
    dim_canal {
        int canal_sk PK
        string nombre_canal
    }
    fact_tickets {
        long ticket_sk PK
        string ticket_id_negocio
        int fecha_creacion_sk FK
        int fecha_resolucion_sk FK
        int agente_sk FK
        int categoria_sk FK
        int prioridad_sk FK
        int canal_sk FK
        string estado
        float tiempo_resolucion_horas
        bool sla_cumplido
        bool es_reapertura
        int satisfaccion_cliente
        float horas_abierto
    }
```

## Relaciones en Power BI Desktop

| Desde | Hacia | Cardinalidad | Dirección filtro | Nota |
|-------|-------|--------------|------------------|------|
| `fact_tickets[fecha_creacion_sk]` | `dim_fecha[fecha_sk]` | N:1 | Ambas (o simple desde fecha) | Relación **activa** principal |
| `fact_tickets[fecha_resolucion_sk]` | `dim_fecha[fecha_sk]` | N:1 | Simple | Relación **inactiva** (usar `USERELATIONSHIP`) |
| `fact_tickets[agente_sk]` | `dim_agente[agente_sk]` | N:1 | Simple | |
| `fact_tickets[categoria_sk]` | `dim_categoria[categoria_sk]` | N:1 | Simple | |
| `fact_tickets[prioridad_sk]` | `dim_prioridad[prioridad_sk]` | N:1 | Simple | |
| `fact_tickets[canal_sk]` | `dim_canal[canal_sk]` | N:1 | Simple | |

## Tablas y roles

- **Hechos:** `fact_tickets` — granularidad 1 fila = 1 ticket (negocio).
- **Dimensiones conformadas:** fecha, agente, categoría, prioridad, canal.
- **Tabla de medidas:** crear tabla vacía `Medidas` e importar expresiones de `measures.dax`.

## Conexión recomendada

1. Preferente: SQL Server → esquema `dw` (Import o DirectQuery según volumen).
2. Alternativa portafolio: CSV en `data/output/` o SQLite `support_dw.sqlite` vía conector ODBC/SQLite.
3. Transformaciones de referencia: `power_query_transform.m`.
