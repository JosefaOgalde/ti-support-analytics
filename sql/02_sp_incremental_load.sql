/*
================================================================================
  Carga incremental / idempotente (MERGE) — staging → dw.fact_tickets
  + población de dimensiones por negocio (MERGE)
================================================================================
  Convención staging: dbo.stg_tickets (cargada por el ETL Python vía CSV/bcp
  o Linked Server). El MERGE es idempotente por ticket_id_negocio.
================================================================================
*/

SET NOCOUNT ON;
GO

/* Tabla staging de referencia (crear si no existe) */
IF OBJECT_ID(N'dbo.stg_tickets', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.stg_tickets (
        ticket_id               NVARCHAR(40)    NOT NULL,
        fecha_creacion          DATE            NOT NULL,
        fecha_resolucion        DATE            NULL,
        categoria_codigo        NVARCHAR(40)    NOT NULL,
        prioridad_codigo        NVARCHAR(20)    NOT NULL,
        estado                  NVARCHAR(30)    NOT NULL,
        agente_id_negocio       NVARCHAR(50)    NOT NULL,
        nombre_agente           NVARCHAR(100)   NOT NULL,
        equipo                  NVARCHAR(80)    NOT NULL,
        especialidad            NVARCHAR(80)    NULL,
        canal_codigo            NVARCHAR(40)    NOT NULL,
        tiempo_resolucion_horas DECIMAL(10,2)   NULL,
        sla_cumplido            BIT             NULL,
        es_reapertura           BIT             NOT NULL CONSTRAINT DF_stg_reap DEFAULT (0),
        satisfaccion_cliente    TINYINT         NULL,
        horas_abierto           DECIMAL(10,2)   NULL,
        CONSTRAINT PK_stg_tickets PRIMARY KEY CLUSTERED (ticket_id)
    );
END;
GO

CREATE OR ALTER PROCEDURE dw.usp_seed_dim_fecha
    @fecha_inicio DATE = '2020-01-01',
    @fecha_fin    DATE = '2030-12-31'
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    ;WITH n AS (
        SELECT TOP (DATEDIFF(DAY, @fecha_inicio, @fecha_fin) + 1)
               ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) - 1 AS n
        FROM sys.all_objects a CROSS JOIN sys.all_objects b
    ),
    fechas AS (
        SELECT DATEADD(DAY, n, @fecha_inicio) AS fecha
        FROM n
    )
    INSERT INTO dw.dim_fecha (
        fecha_sk, fecha, anio, trimestre, mes, nombre_mes,
        semana_anio, dia_mes, dia_semana, nombre_dia, es_fin_de_semana, es_dia_habil
    )
    SELECT
        CONVERT(INT, CONVERT(CHAR(8), f.fecha, 112)) AS fecha_sk,
        f.fecha,
        YEAR(f.fecha),
        DATEPART(QUARTER, f.fecha),
        MONTH(f.fecha),
        DATENAME(MONTH, f.fecha),
        DATEPART(ISO_WEEK, f.fecha),
        DAY(f.fecha),
        CASE WHEN DATEPART(WEEKDAY, f.fecha) = 1 THEN 7 ELSE DATEPART(WEEKDAY, f.fecha) - 1 END, -- ISO-ish Lun=1
        DATENAME(WEEKDAY, f.fecha),
        CASE WHEN DATEPART(WEEKDAY, f.fecha) IN (1, 7) THEN 1 ELSE 0 END,
        CASE WHEN DATEPART(WEEKDAY, f.fecha) IN (1, 7) THEN 0 ELSE 1 END
    FROM fechas f
    WHERE NOT EXISTS (
        SELECT 1 FROM dw.dim_fecha d WHERE d.fecha = f.fecha
    );
END;
GO

CREATE OR ALTER PROCEDURE dw.usp_merge_dimensiones
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    /* Agentes */
    MERGE dw.dim_agente AS tgt
    USING (
        SELECT DISTINCT
            agente_id_negocio,
            nombre_agente,
            equipo,
            especialidad
        FROM dbo.stg_tickets
    ) AS src
    ON tgt.agente_id_negocio = src.agente_id_negocio
    WHEN MATCHED AND (
           tgt.nombre_agente <> src.nombre_agente
        OR tgt.equipo <> src.equipo
        OR ISNULL(tgt.especialidad, N'') <> ISNULL(src.especialidad, N'')
    )
    THEN UPDATE SET
        nombre_agente = src.nombre_agente,
        equipo        = src.equipo,
        especialidad  = src.especialidad
    WHEN NOT MATCHED BY TARGET THEN
        INSERT (agente_id_negocio, nombre_agente, equipo, especialidad)
        VALUES (src.agente_id_negocio, src.nombre_agente, src.equipo, src.especialidad);

    /* Categorías */
    MERGE dw.dim_categoria AS tgt
    USING (
        SELECT DISTINCT categoria_codigo,
               categoria_codigo AS nombre_categoria
        FROM dbo.stg_tickets
    ) AS src
    ON tgt.categoria_codigo = src.categoria_codigo
    WHEN NOT MATCHED BY TARGET THEN
        INSERT (categoria_codigo, nombre_categoria, area_servicio)
        VALUES (src.categoria_codigo, src.nombre_categoria, N'Soporte TI');

    /* Prioridades (SLA por nivel — valores de portafolio/demo) */
    MERGE dw.dim_prioridad AS tgt
    USING (VALUES
        (N'Critica',  N'Crítica', 1, 4),
        (N'Alta',     N'Alta',    2, 8),
        (N'Media',    N'Media',   3, 24),
        (N'Baja',     N'Baja',    4, 72)
    ) AS src (prioridad_codigo, nombre_prioridad, nivel_orden, sla_objetivo_horas)
    ON tgt.prioridad_codigo = src.prioridad_codigo
    WHEN MATCHED THEN
        UPDATE SET
            nombre_prioridad   = src.nombre_prioridad,
            nivel_orden        = src.nivel_orden,
            sla_objetivo_horas = src.sla_objetivo_horas
    WHEN NOT MATCHED BY TARGET THEN
        INSERT (prioridad_codigo, nombre_prioridad, nivel_orden, sla_objetivo_horas)
        VALUES (src.prioridad_codigo, src.nombre_prioridad, src.nivel_orden, src.sla_objetivo_horas);

    /* Canales */
    MERGE dw.dim_canal AS tgt
    USING (
        SELECT DISTINCT canal_codigo,
               canal_codigo AS nombre_canal,
               CASE
                   WHEN canal_codigo IN (N'Telefono', N'Chat', N'Slack') THEN N'Sincrono'
                   ELSE N'Asincrono'
               END AS tipo_canal
        FROM dbo.stg_tickets
    ) AS src
    ON tgt.canal_codigo = src.canal_codigo
    WHEN NOT MATCHED BY TARGET THEN
        INSERT (canal_codigo, nombre_canal, tipo_canal)
        VALUES (src.canal_codigo, src.nombre_canal, src.tipo_canal);
END;
GO

CREATE OR ALTER PROCEDURE dw.usp_merge_fact_tickets
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    /* Asegurar calendario para fechas presentes en staging */
    DECLARE @min_f DATE, @max_f DATE;
    SELECT
        @min_f = MIN(fecha_creacion),
        @max_f = MAX(ISNULL(fecha_resolucion, fecha_creacion))
    FROM dbo.stg_tickets;

    IF @min_f IS NOT NULL
        EXEC dw.usp_seed_dim_fecha @fecha_inicio = @min_f, @fecha_fin = @max_f;

    EXEC dw.usp_merge_dimensiones;

    /*
      MERGE idempotente: clave de negocio ticket_id.
      Predicados SARGables: igualdad / BETWEEN sobre columnas indexadas;
      se evita YEAR(col) / CONVERT no sargable sobre columnas de filtro.
    */
    ;WITH src AS (
        SELECT
            s.ticket_id,
            fc.fecha_sk AS fecha_creacion_sk,
            fr.fecha_sk AS fecha_resolucion_sk,
            a.agente_sk,
            c.categoria_sk,
            p.prioridad_sk,
            ch.canal_sk,
            s.estado,
            s.tiempo_resolucion_horas,
            s.sla_cumplido,
            s.es_reapertura,
            s.satisfaccion_cliente,
            s.horas_abierto
        FROM dbo.stg_tickets s
        INNER JOIN dw.dim_fecha fc
            ON fc.fecha = s.fecha_creacion
        LEFT JOIN dw.dim_fecha fr
            ON fr.fecha = s.fecha_resolucion
        INNER JOIN dw.dim_agente a
            ON a.agente_id_negocio = s.agente_id_negocio
        INNER JOIN dw.dim_categoria c
            ON c.categoria_codigo = s.categoria_codigo
        INNER JOIN dw.dim_prioridad p
            ON p.prioridad_codigo = s.prioridad_codigo
        INNER JOIN dw.dim_canal ch
            ON ch.canal_codigo = s.canal_codigo
    )
    MERGE dw.fact_tickets AS tgt
    USING src
    ON tgt.ticket_id_negocio = src.ticket_id
    WHEN MATCHED THEN
        UPDATE SET
            fecha_creacion_sk       = src.fecha_creacion_sk,
            fecha_resolucion_sk     = src.fecha_resolucion_sk,
            agente_sk               = src.agente_sk,
            categoria_sk            = src.categoria_sk,
            prioridad_sk            = src.prioridad_sk,
            canal_sk                = src.canal_sk,
            estado                  = src.estado,
            tiempo_resolucion_horas = src.tiempo_resolucion_horas,
            sla_cumplido            = src.sla_cumplido,
            es_reapertura           = src.es_reapertura,
            satisfaccion_cliente    = src.satisfaccion_cliente,
            horas_abierto           = src.horas_abierto,
            fecha_carga_utc         = SYSUTCDATETIME()
    WHEN NOT MATCHED BY TARGET THEN
        INSERT (
            ticket_id_negocio, fecha_creacion_sk, fecha_resolucion_sk,
            agente_sk, categoria_sk, prioridad_sk, canal_sk,
            estado, tiempo_resolucion_horas, sla_cumplido, es_reapertura,
            satisfaccion_cliente, horas_abierto
        )
        VALUES (
            src.ticket_id, src.fecha_creacion_sk, src.fecha_resolucion_sk,
            src.agente_sk, src.categoria_sk, src.prioridad_sk, src.canal_sk,
            src.estado, src.tiempo_resolucion_horas, src.sla_cumplido, src.es_reapertura,
            src.satisfaccion_cliente, src.horas_abierto
        );

    SELECT
        @@ROWCOUNT AS filas_afectadas_merge,
        SYSUTCDATETIME() AS ejecutado_utc;
END;
GO

PRINT N'Procedimientos de carga incremental creados.';
GO
