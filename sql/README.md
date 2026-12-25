# Capa SQL Server — Data Warehouse (T-SQL)

Scripts para desplegar el modelo dimensional en estrella de tickets de soporte TI.

## Orden de ejecución

| # | Archivo | Propósito |
|---|---------|-----------|
| 1 | `01_ddl_star_schema.sql` | DDL dimensiones + hechos, FKs, índices NCI y columnstore |
| 2 | `02_sp_incremental_load.sql` | Staging + `MERGE` idempotente + seed `dim_fecha` |
| 3 | `03_sp_kpi_sla.sql` | KPIs SLA con CTEs y window functions |
| 4 | `04_data_quality_checks.sql` | Validación post-carga (ejecutar después del ETL) |

`00_deploy_all.sql` es un orquestador de referencia con `:r` (sqlcmd). En SSMS puedes abrir y ejecutar 01→03 en secuencia.

## Modelo

```
dim_fecha ──┐
dim_agente ─┼── fact_tickets
dim_categoria┤
dim_prioridad┤
dim_canal ───┘
```

## Carga

1. Cargar CSV del ETL Python en `dbo.stg_tickets` (o usar bcp / BULK INSERT).
2. Ejecutar `EXEC dw.usp_merge_fact_tickets;`
3. Ejecutar `04_data_quality_checks.sql`.
4. Consultar KPIs: `EXEC dw.usp_kpi_sla_resumen;`

## Notas de diseño

- Predicados **SARGables** sobre `fecha_creacion_sk` (INT YYYYMMDD).
- `MERGE` por `ticket_id_negocio` → carga incremental idempotente.
- Columnstore NCI en hechos para agregaciones de reporting.
