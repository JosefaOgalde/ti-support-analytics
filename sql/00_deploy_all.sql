/*
================================================================================
  Orquestador de despliegue T-SQL (SQL Server)
  Ejecutar en orden desde SSMS / sqlcmd / Azure Data Studio.
================================================================================
  Ejemplo sqlcmd:
    sqlcmd -S localhost -d TI_Support_DW -i sql/00_deploy_all.sql
  O ejecutar manualmente:
    01_ddl_star_schema.sql
    02_sp_incremental_load.sql
    03_sp_kpi_sla.sql
    04_data_quality_checks.sql  (post-carga)
================================================================================
*/

PRINT N'=== 1/3 DDL esquema estrella ===';
:r $(ProjectRoot)\sql\01_ddl_star_schema.sql

PRINT N'=== 2/3 Carga incremental (MERGE) ===';
:r $(ProjectRoot)\sql\02_sp_incremental_load.sql

PRINT N'=== 3/3 KPIs SLA ===';
:r $(ProjectRoot)\sql\03_sp_kpi_sla.sql

PRINT N'Despliegue de objetos DW completado. Ejecutar 04_data_quality_checks.sql tras la carga.';
GO
