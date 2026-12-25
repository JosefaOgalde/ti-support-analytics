/*
================================================================================
  KPIs de SLA — CTEs + window functions (ROW_NUMBER, LAG, SUM() OVER)
  Cumplimiento SLA | MTTR | Backlog abierto | Reaperturas
================================================================================
*/

SET NOCOUNT ON;
GO

CREATE OR ALTER PROCEDURE dw.usp_kpi_sla_resumen
    @fecha_desde_sk INT = NULL,  -- YYYYMMDD; NULL = sin límite inferior
    @fecha_hasta_sk INT = NULL
AS
BEGIN
    SET NOCOUNT ON;

    /*
      Filtro SARGable: comparación directa sobre fecha_creacion_sk (indexada).
      Evitar: WHERE YEAR(fecha) = 2024  /  WHERE CONVERT(date, col) = ...
    */
    ;WITH base AS (
        SELECT
            f.ticket_sk,
            f.ticket_id_negocio,
            f.fecha_creacion_sk,
            f.fecha_resolucion_sk,
            f.agente_sk,
            f.categoria_sk,
            f.prioridad_sk,
            f.estado,
            f.tiempo_resolucion_horas,
            f.sla_cumplido,
            f.es_reapertura,
            f.horas_abierto,
            p.sla_objetivo_horas,
            p.nombre_prioridad
        FROM dw.fact_tickets f
        INNER JOIN dw.dim_prioridad p ON p.prioridad_sk = f.prioridad_sk
        WHERE (@fecha_desde_sk IS NULL OR f.fecha_creacion_sk >= @fecha_desde_sk)
          AND (@fecha_hasta_sk IS NULL OR f.fecha_creacion_sk <= @fecha_hasta_sk)
    ),
    resueltos AS (
        SELECT *
        FROM base
        WHERE estado IN (N'Resuelto', N'Cerrado')
          AND tiempo_resolucion_horas IS NOT NULL
    ),
    kpis AS (
        SELECT
            COUNT(*) AS tickets_totales,
            SUM(CASE WHEN estado IN (N'Abierto', N'En Progreso', N'Reabierto') THEN 1 ELSE 0 END) AS backlog_abierto,
            SUM(CASE WHEN estado IN (N'Resuelto', N'Cerrado') THEN 1 ELSE 0 END) AS tickets_cerrados,
            SUM(CASE WHEN es_reapertura = 1 THEN 1 ELSE 0 END) AS tickets_reabiertos,
            AVG(CASE WHEN estado IN (N'Resuelto', N'Cerrado') THEN tiempo_resolucion_horas END) AS mttr_horas,
            CAST(
                100.0 * SUM(CASE WHEN sla_cumplido = 1 THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN sla_cumplido IS NOT NULL THEN 1 ELSE 0 END), 0)
            AS DECIMAL(8,2)) AS pct_cumplimiento_sla,
            SUM(CASE
                    WHEN estado IN (N'Abierto', N'En Progreso', N'Reabierto')
                     AND ISNULL(horas_abierto, 0) > 48 THEN 1
                    ELSE 0
                END) AS backlog_mayor_48h
        FROM base
    )
    SELECT
        tickets_totales,
        tickets_cerrados,
        backlog_abierto,
        backlog_mayor_48h,
        tickets_reabiertos,
        CAST(
            100.0 * tickets_reabiertos / NULLIF(tickets_cerrados + tickets_reabiertos, 0)
        AS DECIMAL(8,2)) AS tasa_reapertura_pct,
        CAST(mttr_horas AS DECIMAL(10,2)) AS mttr_horas,
        pct_cumplimiento_sla
    FROM kpis;
END;
GO

CREATE OR ALTER PROCEDURE dw.usp_kpi_sla_por_agente
    @fecha_desde_sk INT = NULL,
    @fecha_hasta_sk INT = NULL
AS
BEGIN
    SET NOCOUNT ON;

    ;WITH base AS (
        SELECT
            a.agente_sk,
            a.nombre_agente,
            a.equipo,
            f.estado,
            f.tiempo_resolucion_horas,
            f.sla_cumplido,
            f.es_reapertura,
            f.fecha_creacion_sk
        FROM dw.fact_tickets f
        INNER JOIN dw.dim_agente a ON a.agente_sk = f.agente_sk
        WHERE (@fecha_desde_sk IS NULL OR f.fecha_creacion_sk >= @fecha_desde_sk)
          AND (@fecha_hasta_sk IS NULL OR f.fecha_creacion_sk <= @fecha_hasta_sk)
    ),
    agg AS (
        SELECT
            agente_sk,
            nombre_agente,
            equipo,
            COUNT(*) AS tickets,
            AVG(CASE WHEN estado IN (N'Resuelto', N'Cerrado') THEN tiempo_resolucion_horas END) AS mttr_horas,
            CAST(
                100.0 * SUM(CASE WHEN sla_cumplido = 1 THEN 1 ELSE 0 END)
                / NULLIF(SUM(CASE WHEN sla_cumplido IS NOT NULL THEN 1 ELSE 0 END), 0)
            AS DECIMAL(8,2)) AS pct_sla,
            SUM(CASE WHEN es_reapertura = 1 THEN 1 ELSE 0 END) AS reaperturas
        FROM base
        GROUP BY agente_sk, nombre_agente, equipo
    )
    SELECT
        nombre_agente,
        equipo,
        tickets,
        CAST(mttr_horas AS DECIMAL(10,2)) AS mttr_horas,
        pct_sla,
        reaperturas,
        /* Ranking por cumplimiento SLA (desc) y MTTR (asc) */
        ROW_NUMBER() OVER (ORDER BY pct_sla DESC, mttr_horas ASC) AS ranking_sla,
        SUM(tickets) OVER () AS tickets_totales_ventana,
        CAST(100.0 * tickets / NULLIF(SUM(tickets) OVER (), 0) AS DECIMAL(8,2)) AS pct_carga_equipo
    FROM agg
    ORDER BY ranking_sla;
END;
GO

CREATE OR ALTER PROCEDURE dw.usp_kpi_tendencia_diaria
    @fecha_desde_sk INT,
    @fecha_hasta_sk INT
AS
BEGIN
    SET NOCOUNT ON;

    ;WITH diarios AS (
        SELECT
            f.fecha_creacion_sk,
            d.fecha,
            COUNT(*) AS creados,
            SUM(CASE WHEN f.estado IN (N'Resuelto', N'Cerrado') THEN 1 ELSE 0 END) AS cerrados,
            AVG(CASE WHEN f.estado IN (N'Resuelto', N'Cerrado') THEN f.tiempo_resolucion_horas END) AS mttr
        FROM dw.fact_tickets f
        INNER JOIN dw.dim_fecha d ON d.fecha_sk = f.fecha_creacion_sk
        WHERE f.fecha_creacion_sk BETWEEN @fecha_desde_sk AND @fecha_hasta_sk  -- SARGable
        GROUP BY f.fecha_creacion_sk, d.fecha
    )
    SELECT
        fecha_creacion_sk,
        fecha,
        creados,
        cerrados,
        CAST(mttr AS DECIMAL(10,2)) AS mttr_horas,
        LAG(creados, 1) OVER (ORDER BY fecha_creacion_sk) AS creados_dia_anterior,
        creados - LAG(creados, 1) OVER (ORDER BY fecha_creacion_sk) AS delta_creados,
        SUM(creados) OVER (
            ORDER BY fecha_creacion_sk
            ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
        ) AS creados_rolling_7d,
        CAST(
            100.0 * (
                cerrados - LAG(cerrados, 1) OVER (ORDER BY fecha_creacion_sk)
            ) / NULLIF(LAG(cerrados, 1) OVER (ORDER BY fecha_creacion_sk), 0)
        AS DECIMAL(8,2)) AS cerrados_mom_pct_diario
    FROM diarios
    ORDER BY fecha_creacion_sk;
END;
GO

CREATE OR ALTER PROCEDURE dw.usp_kpi_reaperturas_secuencia
    @fecha_desde_sk INT = NULL,
    @fecha_hasta_sk INT = NULL
AS
BEGIN
    SET NOCOUNT ON;

    /*
      Detecta secuencias de reapertura por ticket usando LAG sobre el historial
      cargado en hechos (flag es_reapertura + orden temporal).
      En este modelo demo cada ticket_id es una fila; el patrón sirve cuando
      staging aporta eventos históricos.
    */
    ;WITH hist AS (
        SELECT
            f.ticket_id_negocio,
            f.fecha_creacion_sk,
            f.estado,
            f.es_reapertura,
            LAG(f.estado) OVER (
                PARTITION BY f.ticket_id_negocio
                ORDER BY f.fecha_creacion_sk, f.ticket_sk
            ) AS estado_previo,
            ROW_NUMBER() OVER (
                PARTITION BY f.ticket_id_negocio
                ORDER BY f.fecha_creacion_sk, f.ticket_sk
            ) AS n_evento
        FROM dw.fact_tickets f
        WHERE (@fecha_desde_sk IS NULL OR f.fecha_creacion_sk >= @fecha_desde_sk)
          AND (@fecha_hasta_sk IS NULL OR f.fecha_creacion_sk <= @fecha_hasta_sk)
    )
    SELECT
        ticket_id_negocio,
        fecha_creacion_sk,
        estado,
        estado_previo,
        es_reapertura,
        n_evento,
        CASE
            WHEN es_reapertura = 1 OR estado = N'Reabierto' THEN 1
            WHEN estado_previo IN (N'Resuelto', N'Cerrado')
             AND estado IN (N'Abierto', N'En Progreso', N'Reabierto') THEN 1
            ELSE 0
        END AS flag_reapertura_detectada
    FROM hist
    WHERE es_reapertura = 1
       OR estado = N'Reabierto'
       OR (
            estado_previo IN (N'Resuelto', N'Cerrado')
        AND estado IN (N'Abierto', N'En Progreso', N'Reabierto')
       )
    ORDER BY ticket_id_negocio, n_evento;
END;
GO

PRINT N'Procedimientos de KPI SLA creados.';
GO
