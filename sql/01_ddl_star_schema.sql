/*
================================================================================
  DDL — Esquema estrella (Data Warehouse) | Soporte TI
  Motor: Microsoft SQL Server (T-SQL)
================================================================================
  Dimensiones: dim_fecha, dim_agente, dim_categoria, dim_prioridad, dim_canal
  Hechos:      fact_tickets

  Justificación de índices:
  - PK clustered en surrogate keys (dimensiones) y en ticket_sk (hechos).
  - NCI en columnas de filtro/join frecuentes (fechas, FKs, estado, SLA).
  - Columnstore no agrupado en fact_tickets para agregaciones analíticas
    (SUM/AVG/COUNT por dimensiones) típicas de Power BI / reporting.
================================================================================
*/

SET NOCOUNT ON;
GO

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'dw')
    EXEC (N'CREATE SCHEMA dw');
GO

/* -------------------------------------------------------------------------- */
/*  dim_fecha                                                                 */
/* -------------------------------------------------------------------------- */
IF OBJECT_ID(N'dw.dim_fecha', N'U') IS NULL
BEGIN
    CREATE TABLE dw.dim_fecha (
        fecha_sk            INT             NOT NULL,  -- YYYYMMDD
        fecha               DATE            NOT NULL,
        anio                SMALLINT        NOT NULL,
        trimestre           TINYINT         NOT NULL,
        mes                 TINYINT         NOT NULL,
        nombre_mes          NVARCHAR(20)    NOT NULL,
        semana_anio         TINYINT         NOT NULL,
        dia_mes             TINYINT         NOT NULL,
        dia_semana          TINYINT         NOT NULL,  -- 1=Lunes .. 7=Domingo
        nombre_dia          NVARCHAR(20)    NOT NULL,
        es_fin_de_semana    BIT             NOT NULL,
        es_dia_habil        BIT             NOT NULL,
        CONSTRAINT PK_dim_fecha PRIMARY KEY CLUSTERED (fecha_sk),
        CONSTRAINT UQ_dim_fecha_fecha UNIQUE (fecha),
        CONSTRAINT CK_dim_fecha_trimestre CHECK (trimestre BETWEEN 1 AND 4),
        CONSTRAINT CK_dim_fecha_mes CHECK (mes BETWEEN 1 AND 12),
        CONSTRAINT CK_dim_fecha_dia_semana CHECK (dia_semana BETWEEN 1 AND 7)
    );
END;
GO

/* -------------------------------------------------------------------------- */
/*  dim_agente                                                                */
/* -------------------------------------------------------------------------- */
IF OBJECT_ID(N'dw.dim_agente', N'U') IS NULL
BEGIN
    CREATE TABLE dw.dim_agente (
        agente_sk           INT             IDENTITY(1,1) NOT NULL,
        agente_id_negocio   NVARCHAR(50)    NOT NULL,
        nombre_agente       NVARCHAR(100)   NOT NULL,
        equipo              NVARCHAR(80)    NOT NULL,
        especialidad        NVARCHAR(80)    NULL,
        activo              BIT             NOT NULL CONSTRAINT DF_dim_agente_activo DEFAULT (1),
        fecha_alta          DATE            NOT NULL CONSTRAINT DF_dim_agente_alta DEFAULT (CAST(GETDATE() AS DATE)),
        CONSTRAINT PK_dim_agente PRIMARY KEY CLUSTERED (agente_sk),
        CONSTRAINT UQ_dim_agente_negocio UNIQUE (agente_id_negocio)
    );

    CREATE NONCLUSTERED INDEX IX_dim_agente_equipo
        ON dw.dim_agente (equipo)
        INCLUDE (nombre_agente, activo);
END;
GO

/* -------------------------------------------------------------------------- */
/*  dim_categoria                                                             */
/* -------------------------------------------------------------------------- */
IF OBJECT_ID(N'dw.dim_categoria', N'U') IS NULL
BEGIN
    CREATE TABLE dw.dim_categoria (
        categoria_sk        INT             IDENTITY(1,1) NOT NULL,
        categoria_codigo    NVARCHAR(40)    NOT NULL,
        nombre_categoria    NVARCHAR(80)    NOT NULL,
        area_servicio       NVARCHAR(80)    NULL,
        CONSTRAINT PK_dim_categoria PRIMARY KEY CLUSTERED (categoria_sk),
        CONSTRAINT UQ_dim_categoria_codigo UNIQUE (categoria_codigo)
    );
END;
GO

/* -------------------------------------------------------------------------- */
/*  dim_prioridad                                                             */
/* -------------------------------------------------------------------------- */
IF OBJECT_ID(N'dw.dim_prioridad', N'U') IS NULL
BEGIN
    CREATE TABLE dw.dim_prioridad (
        prioridad_sk        INT             IDENTITY(1,1) NOT NULL,
        prioridad_codigo    NVARCHAR(20)    NOT NULL,
        nombre_prioridad    NVARCHAR(40)    NOT NULL,
        nivel_orden         TINYINT         NOT NULL,  -- 1=Crítica .. 4=Baja
        sla_objetivo_horas  INT             NOT NULL,
        CONSTRAINT PK_dim_prioridad PRIMARY KEY CLUSTERED (prioridad_sk),
        CONSTRAINT UQ_dim_prioridad_codigo UNIQUE (prioridad_codigo),
        CONSTRAINT CK_dim_prioridad_orden CHECK (nivel_orden BETWEEN 1 AND 4),
        CONSTRAINT CK_dim_prioridad_sla CHECK (sla_objetivo_horas > 0)
    );
END;
GO

/* -------------------------------------------------------------------------- */
/*  dim_canal                                                                 */
/* -------------------------------------------------------------------------- */
IF OBJECT_ID(N'dw.dim_canal', N'U') IS NULL
BEGIN
    CREATE TABLE dw.dim_canal (
        canal_sk            INT             IDENTITY(1,1) NOT NULL,
        canal_codigo        NVARCHAR(40)    NOT NULL,
        nombre_canal        NVARCHAR(80)    NOT NULL,
        tipo_canal          NVARCHAR(40)    NULL,  -- síncrono / asíncrono
        CONSTRAINT PK_dim_canal PRIMARY KEY CLUSTERED (canal_sk),
        CONSTRAINT UQ_dim_canal_codigo UNIQUE (canal_codigo)
    );
END;
GO

/* -------------------------------------------------------------------------- */
/*  fact_tickets                                                              */
/* -------------------------------------------------------------------------- */
IF OBJECT_ID(N'dw.fact_tickets', N'U') IS NULL
BEGIN
    CREATE TABLE dw.fact_tickets (
        ticket_sk               BIGINT          IDENTITY(1,1) NOT NULL,
        ticket_id_negocio       NVARCHAR(40)    NOT NULL,
        fecha_creacion_sk       INT             NOT NULL,
        fecha_resolucion_sk     INT             NULL,
        agente_sk               INT             NOT NULL,
        categoria_sk            INT             NOT NULL,
        prioridad_sk            INT             NOT NULL,
        canal_sk                INT             NOT NULL,
        estado                  NVARCHAR(30)    NOT NULL,
        tiempo_resolucion_horas DECIMAL(10,2)   NULL,
        sla_cumplido            BIT             NULL,   -- 1=sí, 0=no, NULL=aún abierto
        es_reapertura           BIT             NOT NULL CONSTRAINT DF_fact_reapertura DEFAULT (0),
        satisfaccion_cliente    TINYINT         NULL,
        horas_abierto           DECIMAL(10,2)   NULL,   -- snapshot para backlog
        fecha_carga_utc         DATETIME2(0)    NOT NULL CONSTRAINT DF_fact_carga DEFAULT (SYSUTCDATETIME()),
        CONSTRAINT PK_fact_tickets PRIMARY KEY CLUSTERED (ticket_sk),
        CONSTRAINT UQ_fact_tickets_negocio UNIQUE (ticket_id_negocio),
        CONSTRAINT FK_fact_fecha_creacion
            FOREIGN KEY (fecha_creacion_sk) REFERENCES dw.dim_fecha (fecha_sk),
        CONSTRAINT FK_fact_fecha_resolucion
            FOREIGN KEY (fecha_resolucion_sk) REFERENCES dw.dim_fecha (fecha_sk),
        CONSTRAINT FK_fact_agente
            FOREIGN KEY (agente_sk) REFERENCES dw.dim_agente (agente_sk),
        CONSTRAINT FK_fact_categoria
            FOREIGN KEY (categoria_sk) REFERENCES dw.dim_categoria (categoria_sk),
        CONSTRAINT FK_fact_prioridad
            FOREIGN KEY (prioridad_sk) REFERENCES dw.dim_prioridad (prioridad_sk),
        CONSTRAINT FK_fact_canal
            FOREIGN KEY (canal_sk) REFERENCES dw.dim_canal (canal_sk),
        CONSTRAINT CK_fact_estado
            CHECK (estado IN (N'Abierto', N'En Progreso', N'Resuelto', N'Cerrado', N'Reabierto')),
        CONSTRAINT CK_fact_satisfaccion
            CHECK (satisfaccion_cliente IS NULL OR satisfaccion_cliente BETWEEN 1 AND 5),
        CONSTRAINT CK_fact_tiempo_pos
            CHECK (tiempo_resolucion_horas IS NULL OR tiempo_resolucion_horas >= 0)
    );

    /* Filtros analíticos frecuentes — predicados SARGables sobre columnas indexadas */
    CREATE NONCLUSTERED INDEX IX_fact_tickets_fecha_creacion
        ON dw.fact_tickets (fecha_creacion_sk)
        INCLUDE (estado, sla_cumplido, tiempo_resolucion_horas, es_reapertura);

    CREATE NONCLUSTERED INDEX IX_fact_tickets_estado_prioridad
        ON dw.fact_tickets (estado, prioridad_sk)
        INCLUDE (agente_sk, categoria_sk, horas_abierto, fecha_creacion_sk);

    CREATE NONCLUSTERED INDEX IX_fact_tickets_agente
        ON dw.fact_tickets (agente_sk, fecha_creacion_sk)
        INCLUDE (estado, sla_cumplido, tiempo_resolucion_horas, satisfaccion_cliente);

    /* Columnstore NCI: acelera agregaciones (GROUP BY dimensiones) en reporting */
    CREATE NONCLUSTERED COLUMNSTORE INDEX CCI_fact_tickets_analytics
        ON dw.fact_tickets (
            fecha_creacion_sk,
            fecha_resolucion_sk,
            agente_sk,
            categoria_sk,
            prioridad_sk,
            canal_sk,
            estado,
            tiempo_resolucion_horas,
            sla_cumplido,
            es_reapertura,
            satisfaccion_cliente,
            horas_abierto
        );
END;
GO

PRINT N'DDL esquema estrella dw.* creado/verificado.';
GO
