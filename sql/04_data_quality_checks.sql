/*
================================================================================
  Validación de calidad de datos — Data Warehouse soporte TI
  Nulos críticos | Duplicados | Integridad referencial | Fechas inconsistentes
================================================================================
  Ejecutar tras cada carga. Código de salida lógico vía #dq_resultados.
================================================================================
*/

SET NOCOUNT ON;
GO

IF OBJECT_ID(N'tempdb..#dq_resultados') IS NOT NULL DROP TABLE #dq_resultados;
CREATE TABLE #dq_resultados (
    check_id        INT             NOT NULL,
    check_nombre    NVARCHAR(120)   NOT NULL,
    severidad       NVARCHAR(20)    NOT NULL,  -- ERROR / WARN
    filas_afectadas INT             NOT NULL,
    detalle         NVARCHAR(400)   NULL
);

/* 1. Nulos críticos en hechos */
INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 1, N'Nulos críticos en fact_tickets', N'ERROR', COUNT(*),
       N'ticket_id / FKs / estado / fecha_creacion no pueden ser NULL'
FROM dw.fact_tickets
WHERE ticket_id_negocio IS NULL
   OR fecha_creacion_sk IS NULL
   OR agente_sk IS NULL
   OR categoria_sk IS NULL
   OR prioridad_sk IS NULL
   OR canal_sk IS NULL
   OR estado IS NULL;

/* 2. Duplicados de clave de negocio */
INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 2, N'Duplicados ticket_id_negocio', N'ERROR', COUNT(*),
       N'Debe existir UNIQUE; si >0 hay fallo de MERGE/constraint'
FROM (
    SELECT ticket_id_negocio
    FROM dw.fact_tickets
    GROUP BY ticket_id_negocio
    HAVING COUNT(*) > 1
) d;

/* 3. Integridad referencial — huérfanos (defensa en profundidad vs FK) */
INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 3, N'FK huérfana fecha_creacion', N'ERROR', COUNT(*), N'fecha_creacion_sk sin dim_fecha'
FROM dw.fact_tickets f
WHERE NOT EXISTS (SELECT 1 FROM dw.dim_fecha d WHERE d.fecha_sk = f.fecha_creacion_sk);

INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 4, N'FK huérfana agente', N'ERROR', COUNT(*), N'agente_sk sin dim_agente'
FROM dw.fact_tickets f
WHERE NOT EXISTS (SELECT 1 FROM dw.dim_agente a WHERE a.agente_sk = f.agente_sk);

INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 5, N'FK huérfana categoria', N'ERROR', COUNT(*), N'categoria_sk sin dim_categoria'
FROM dw.fact_tickets f
WHERE NOT EXISTS (SELECT 1 FROM dw.dim_categoria c WHERE c.categoria_sk = f.categoria_sk);

INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 6, N'FK huérfana prioridad', N'ERROR', COUNT(*), N'prioridad_sk sin dim_prioridad'
FROM dw.fact_tickets f
WHERE NOT EXISTS (SELECT 1 FROM dw.dim_prioridad p WHERE p.prioridad_sk = f.prioridad_sk);

INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 7, N'FK huérfana canal', N'ERROR', COUNT(*), N'canal_sk sin dim_canal'
FROM dw.fact_tickets f
WHERE NOT EXISTS (SELECT 1 FROM dw.dim_canal ch WHERE ch.canal_sk = f.canal_sk);

INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 8, N'FK huérfana fecha_resolucion', N'ERROR', COUNT(*), N'fecha_resolucion_sk sin dim_fecha'
FROM dw.fact_tickets f
WHERE f.fecha_resolucion_sk IS NOT NULL
  AND NOT EXISTS (SELECT 1 FROM dw.dim_fecha d WHERE d.fecha_sk = f.fecha_resolucion_sk);

/* 4. Fechas inconsistentes: resolución anterior a creación */
INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 9, N'Fecha resolución < creación', N'ERROR', COUNT(*),
       N'Inconsistencia temporal en hechos'
FROM dw.fact_tickets f
WHERE f.fecha_resolucion_sk IS NOT NULL
  AND f.fecha_resolucion_sk < f.fecha_creacion_sk;

/* 5. Cerrados sin tiempo de resolución / abiertos con resolución */
INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 10, N'Cerrado/Resuelto sin MTTR', N'WARN', COUNT(*),
       N'Estado cerrado debería tener tiempo_resolucion_horas'
FROM dw.fact_tickets
WHERE estado IN (N'Resuelto', N'Cerrado')
  AND tiempo_resolucion_horas IS NULL;

INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 11, N'Abierto con fecha_resolucion', N'WARN', COUNT(*),
       N'Estados abiertos no deberían tener resolución'
FROM dw.fact_tickets
WHERE estado IN (N'Abierto', N'En Progreso', N'Reabierto')
  AND fecha_resolucion_sk IS NOT NULL;

/* 6. SLA inconsistente: cerrado con tiempo > objetivo y sla_cumplido=1 */
INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 12, N'SLA marcado cumplido fuera de objetivo', N'ERROR', COUNT(*),
       N'sla_cumplido=1 pero tiempo > sla_objetivo_horas'
FROM dw.fact_tickets f
INNER JOIN dw.dim_prioridad p ON p.prioridad_sk = f.prioridad_sk
WHERE f.sla_cumplido = 1
  AND f.tiempo_resolucion_horas IS NOT NULL
  AND f.tiempo_resolucion_horas > p.sla_objetivo_horas;

/* 7. Satisfacción fuera de rango (defensa vs CHECK) */
INSERT INTO #dq_resultados (check_id, check_nombre, severidad, filas_afectadas, detalle)
SELECT 13, N'Satisfacción fuera de 1-5', N'ERROR', COUNT(*), NULL
FROM dw.fact_tickets
WHERE satisfaccion_cliente IS NOT NULL
  AND (satisfaccion_cliente < 1 OR satisfaccion_cliente > 5);

/* Resumen */
SELECT
    check_id,
    check_nombre,
    severidad,
    filas_afectadas,
    detalle,
    CASE WHEN filas_afectadas = 0 THEN N'OK' ELSE N'FALLA' END AS resultado
FROM #dq_resultados
ORDER BY
    CASE severidad WHEN N'ERROR' THEN 1 ELSE 2 END,
    check_id;

DECLARE @errores INT =
    (SELECT COUNT(*) FROM #dq_resultados WHERE severidad = N'ERROR' AND filas_afectadas > 0);

SELECT
    @errores AS checks_error_fallidos,
    CASE WHEN @errores = 0 THEN N'CALIDAD OK' ELSE N'CALIDAD CON ERRORES' END AS estado_calidad;
GO
