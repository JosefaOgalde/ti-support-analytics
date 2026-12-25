# Arquitectura de páginas del tablero Power BI

Guía de diseño para un informe de 3 páginas. Enfocado en decisiones operativas de mesa de ayuda TI.

> Dataset de portafolio: **sintético**. No usar estas cifras como benchmark de mercado.

## Visión general

```mermaid
flowchart LR
    subgraph fuentes [Fuentes]
        SQL[(SQL Server dw)]
        CSV[CSV / SQLite ETL]
    end
    subgraph modelo [Modelo semántico]
        Star[Estrella + medidas DAX]
    end
    subgraph paginas [Informe]
        P1[1. Resumen Ejecutivo]
        P2[2. Desempeño SLA]
        P3[3. Carga por Equipo]
    end
    SQL --> Star
    CSV --> Star
    Star --> P1
    Star --> P2
    Star --> P3
```

---

## Página 1 — Resumen Ejecutivo

**Audiencia:** jefatura de soporte / ITSM.  
**Pregunta:** ¿cómo vamos este período en volumen, cierre y SLA?

| Elemento | Visual | Medida / campo |
|----------|--------|----------------|
| KPI fila superior | Card | `% Cumplimiento SLA`, `MTTR (Horas)`, `Tickets Abiertos`, `Tickets Cerrados` |
| Tendencia | Line chart | `Tickets Creados` / `Tickets Cerrados` por `dim_fecha[fecha]` |
| Mix prioridad | Stacked bar | Conteos por `dim_prioridad` |
| Canal | Donut | Conteos por `dim_canal` |
| Filtros | Slicers | Año, Mes, Equipo, Categoría |

**Notas UX:** una sola fila de KPIs; evitar tarjetas redundantes. Título de página + subtítulo “Datos de demostración sintéticos”.

---

## Página 2 — Desempeño SLA

**Audiencia:** responsables de servicio / quality.  
**Pregunta:** ¿dónde se rompe el SLA y qué backlog envejece?

| Elemento | Visual | Medida / campo |
|----------|--------|----------------|
| Cumplimiento vs objetivo | Clustered bar | `% Cumplimiento SLA` por prioridad / categoría |
| MTTR | Bar | `MTTR (Horas)` por categoría |
| Backlog envejecido | Card + table | `Backlog > 48h` + detalle de tickets abiertos |
| Reaperturas | Card + trend | `Tasa de Reapertura` |
| MoM | Card | `Tickets Cerrados MoM %` |

**Interacciones:** drill-through desde barra de categoría hacia tabla de tickets (estado, agente, horas).

---

## Página 3 — Carga por Equipo

**Audiencia:** team leads.  
**Pregunta:** ¿quién lleva la carga y cómo rinde cada agente?

| Elemento | Visual | Medida / campo |
|----------|--------|----------------|
| Ranking | Table | `dim_agente[nombre_agente]`, `Ranking Agentes`, `% Cumplimiento SLA`, `MTTR (Horas)`, `Tickets Totales` |
| Carga | Stacked column | Tickets por `equipo` y `estado` |
| Satisfacción | Bar | `Satisfacción Promedio` por agente |
| Filtro equipo | Slicer | `dim_agente[equipo]` |

**Regla visual:** ordenar la tabla por `Ranking Agentes` ascendente (1 = mejor cumplimiento SLA).

---

## Convenciones transversales

1. Tema claro, tipografía legible; contraste AA en KPIs.
2. Tooltips con definición de la métrica (SLA por prioridad: Crítica 4h, Alta 8h, Media 24h, Baja 72h — convención demo).
3. Banner o pie de página: “Dataset sintético de portafolio — no son datos productivos”.
4. Marcar relación inactiva de fecha de resolución solo en visuals de “cerrados por día de resolución”.
