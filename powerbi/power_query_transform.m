// =============================================================================
// Power Query (M) de referencia — consumo del Data Warehouse / CSV ETL
// Ajustar Source a SQL Server o a la carpeta data/output del repo.
// =============================================================================

let
    // --- Opción A: SQL Server (recomendado en entorno real) -----------------
    // ServerName = "localhost",
    // DatabaseName = "TI_Support_DW",
    // FuenteSQL = Sql.Database(ServerName, DatabaseName),

    // --- Opción B: carpeta CSV del ETL (portafolio local) -------------------
    // Reemplazar con la ruta absoluta en tu máquina:
    CarpetaSalida = "C:\\repos\\ti-support-analytics\\data\\output",

    // Staging / hechos
    FactCSV = Csv.Document(
        File.Contents(CarpetaSalida & "\\fact_tickets.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    FactPromovido = Table.PromoteHeaders(FactCSV, [PromoteAllScalars = true]),
    FactTipado = Table.TransformColumnTypes(
        FactPromovido,
        {
            {"ticket_id_negocio", type text},
            {"fecha_creacion_sk", Int64.Type},
            {"fecha_resolucion_sk", Int64.Type},
            {"agente_sk", Int64.Type},
            {"categoria_sk", Int64.Type},
            {"prioridad_sk", Int64.Type},
            {"canal_sk", Int64.Type},
            {"estado", type text},
            {"tiempo_resolucion_horas", type number},
            {"sla_cumplido", type logical},
            {"es_reapertura", type logical},
            {"satisfaccion_cliente", Int64.Type},
            {"horas_abierto", type number}
        }
    ),

    // Dimensiones (ejemplo dim_fecha)
    FechaCSV = Csv.Document(
        File.Contents(CarpetaSalida & "\\dims\\dim_fecha.csv"),
        [Delimiter = ",", Encoding = 65001, QuoteStyle = QuoteStyle.Csv]
    ),
    FechaPromovido = Table.PromoteHeaders(FechaCSV, [PromoteAllScalars = true]),
    FechaTipado = Table.TransformColumnTypes(
        FechaPromovido,
        {
            {"fecha_sk", Int64.Type},
            {"fecha", type date},
            {"anio", Int64.Type},
            {"trimestre", Int64.Type},
            {"mes", Int64.Type},
            {"semana_anio", Int64.Type},
            {"dia_semana", Int64.Type},
            {"es_fin_de_semana", type logical},
            {"es_dia_habil", type logical}
        }
    ),

    // Limpieza defensiva: eliminar filas sin clave de hecho
    FactLimpio = Table.SelectRows(FactTipado, each [ticket_id_negocio] <> null and [ticket_id_negocio] <> ""),

    // Marcador de datos de demostración (columna constante)
    FactConAviso = Table.AddColumn(FactLimpio, "aviso_demo", each "DATASET SINTÉTICO DE DEMOSTRACIÓN", type text)
in
    FactConAviso

// -----------------------------------------------------------------------------
// Plantilla SQL Server (descomentar y usar como consulta independiente):
/*
let
    Fuente = Sql.Database("localhost", "TI_Support_DW"),
    dw_fact_tickets = Fuente{[Schema="dw", Item="fact_tickets"]}[Data],
    Tipado = Table.TransformColumnTypes(
        dw_fact_tickets,
        {
            {"ticket_id_negocio", type text},
            {"fecha_creacion_sk", Int64.Type},
            {"estado", type text},
            {"tiempo_resolucion_horas", type number},
            {"sla_cumplido", type logical}
        }
    )
in
    Tipado
*/
