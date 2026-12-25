"""
Analizador de tickets de soporte TI.

Conserva la API histórica (SupportAnalyzer) y delega la generación
dimensional / export en el pipeline ETL modular (`etl/`).

Los datos son sintéticos de demostración — no hay datos reales de empresas.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd

from etl.config import OUTPUT_DIR, SQLITE_PATH, SYNTHETIC_BANNER
from etl.pipeline import run_pipeline
from etl.transform import calculate_kpis

logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)


class SupportAnalyzer:
    """Analizador de tickets de soporte y métricas de servicio."""

    def __init__(self, db_path: str | None = None):
        self.db_path = str(db_path or SQLITE_PATH)
        self.conn: sqlite3.Connection | None = None
        self.metrics: dict = {}
        self._pipeline_result: dict | None = None

    def connect_db(self):
        """Conecta a la base SQLite del DW local."""
        try:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            self.conn = sqlite3.connect(self.db_path)
            logger.info("Conectado a base de datos: %s", self.db_path)
            return self.conn
        except Exception as e:
            logger.error("Error al conectar a BD: %s", e)
            raise

    def create_tables(self):
        """Compatibilidad: el esquema estrella lo crea el ETL en load_sqlite."""
        logger.info("Esquema DW gestionado por etl.load — omitiendo DDL legacy.")

    def insert_sample_tickets(self, n_tickets: int = 200):
        """
        Genera dataset sintético y carga el DW local vía pipeline ETL.

        Reemplaza la inserción monolítica anterior; mantiene el nombre del método
        para no romper scripts existentes.
        """
        logger.info("%s", SYNTHETIC_BANNER)
        self._pipeline_result = run_pipeline(n_tickets=n_tickets, regenerate=True)
        # Reabrir conexión al SQLite recién generado
        if self.conn:
            self.conn.close()
        self.conn = sqlite3.connect(self.db_path)
        logger.info("%s tickets sintéticos cargados en DW local", n_tickets)

    def calculate_metrics(self):
        """Calcula métricas de soporte desde fact_tickets."""
        logger.info("Calculando métricas de soporte...")
        if self.conn is None:
            self.connect_db()

        df = pd.read_sql_query(
            """
            SELECT
                estado,
                tiempo_resolucion_horas,
                satisfaccion_cliente,
                sla_cumplido,
                es_reapertura,
                horas_abierto,
                categoria_sk,
                canal_sk
            FROM fact_tickets
            """,
            self.conn,
        )

        # Enriquecer nombres si existen dimensiones
        try:
            cats = pd.read_sql_query(
                "SELECT categoria_sk, nombre_categoria AS categoria FROM dim_categoria",
                self.conn,
            )
            canals = pd.read_sql_query(
                "SELECT canal_sk, nombre_canal AS canal FROM dim_canal",
                self.conn,
            )
            df = df.merge(cats, on="categoria_sk", how="left").merge(canals, on="canal_sk", how="left")
        except Exception:
            df["categoria"] = df.get("categoria_sk")
            df["canal"] = df.get("canal_sk")

        kpis = calculate_kpis(
            df.assign(
                es_reapertura=df["es_reapertura"].astype(bool),
            )
        )

        total = len(df)
        resueltos = int(df["estado"].isin(["Resuelto", "Cerrado"]).sum())
        abiertos = total - resueltos
        tasa = (resueltos / total * 100) if total else 0
        tiempos = df[df["tiempo_resolucion_horas"].notna()]["tiempo_resolucion_horas"]
        sats = df[df["satisfaccion_cliente"].notna()]["satisfaccion_cliente"]

        self.metrics = {
            "total_tickets": total,
            "tickets_resueltos": resueltos,
            "tickets_abiertos": abiertos,
            "tasa_resolucion": round(tasa, 2),
            "tiempo_promedio_resolucion_horas": round(float(tiempos.mean()), 2) if len(tiempos) else 0,
            "satisfaccion_promedio": round(float(sats.mean()), 2) if len(sats) else 0,
            "sla_24h": kpis.get("pct_cumplimiento_sla") or 0,
            "pct_cumplimiento_sla": kpis.get("pct_cumplimiento_sla"),
            "mttr_horas": kpis.get("mttr_horas"),
            "backlog_mayor_48h": kpis.get("backlog_mayor_48h"),
            "tasa_reapertura_pct": kpis.get("tasa_reapertura_pct"),
            "tickets_por_categoria": df["categoria"].value_counts().to_dict() if "categoria" in df else {},
            "tickets_por_canal": df["canal"].value_counts().to_dict() if "canal" in df else {},
            "aviso": SYNTHETIC_BANNER,
        }
        logger.info("Métricas calculadas exitosamente")
        return self.metrics

    def generate_sql_report(self):
        """Genera reporte usando consultas SQL sobre el esquema estrella."""
        logger.info("Generando reporte SQL...")
        cursor = self.conn.cursor()

        cursor.execute(
            """
            SELECT c.nombre_categoria, f.estado, COUNT(*) AS cantidad,
                   AVG(f.tiempo_resolucion_horas) AS tiempo_promedio
            FROM fact_tickets f
            JOIN dim_categoria c ON c.categoria_sk = f.categoria_sk
            GROUP BY c.nombre_categoria, f.estado
            ORDER BY c.nombre_categoria, cantidad DESC
            """
        )
        reporte_categoria = cursor.fetchall()

        cursor.execute(
            """
            SELECT a.nombre_agente, COUNT(*) AS total_tickets,
                   AVG(f.tiempo_resolucion_horas) AS tiempo_promedio,
                   AVG(f.satisfaccion_cliente) AS satisfaccion_promedio
            FROM fact_tickets f
            JOIN dim_agente a ON a.agente_sk = f.agente_sk
            WHERE f.estado IN ('Resuelto', 'Cerrado')
            GROUP BY a.nombre_agente
            ORDER BY total_tickets DESC
            """
        )
        reporte_agentes = cursor.fetchall()

        cursor.execute(
            """
            SELECT printf('%04d-%02d', d.anio, d.semana_anio) AS semana,
                   COUNT(*) AS tickets_creados,
                   SUM(CASE WHEN f.estado IN ('Resuelto', 'Cerrado') THEN 1 ELSE 0 END) AS tickets_resueltos
            FROM fact_tickets f
            JOIN dim_fecha d ON d.fecha_sk = f.fecha_creacion_sk
            GROUP BY d.anio, d.semana_anio
            ORDER BY d.anio DESC, d.semana_anio DESC
            LIMIT 8
            """
        )
        reporte_semanal = cursor.fetchall()

        return {
            "por_categoria": reporte_categoria,
            "por_agente": reporte_agentes,
            "tendencia_semanal": reporte_semanal,
        }

    def export_for_powerbi(self, output_path: str | None = None):
        """Exporta JSON para Power BI (reutiliza artefacto del ETL si existe)."""
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        target = Path(output_path or (OUTPUT_DIR / "powerbi_support_data.json"))
        etl_json = OUTPUT_DIR / "powerbi_support_data.json"
        if etl_json.exists() and target.resolve() != etl_json.resolve():
            target.write_text(etl_json.read_text(encoding="utf-8"), encoding="utf-8")
        elif not etl_json.exists():
            df = pd.read_sql_query("SELECT * FROM fact_tickets", self.conn)
            payload = {
                "aviso": SYNTHETIC_BANNER,
                "timestamp": datetime.utcnow().isoformat(),
                "metrics": self.metrics,
                "tickets": df.to_dict("records"),
            }
            target.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False, default=str),
                encoding="utf-8",
            )
        logger.info("Datos exportados a: %s", target)
        return str(target)

    def get_summary_report(self) -> str:
        report = "\n" + "=" * 60
        report += "\nREPORTE DE MÉTRICAS DE SOPORTE TI"
        report += "\n" + "=" * 60
        if not self.metrics:
            return report + "\nNo hay métricas calculadas. Ejecuta calculate_metrics() primero."

        report += f"\n\n{self.metrics.get('aviso', SYNTHETIC_BANNER)}"
        report += "\n\nMETRICAS GENERALES"
        report += f"\n  Total de tickets: {self.metrics['total_tickets']}"
        report += f"\n  Tickets resueltos: {self.metrics['tickets_resueltos']}"
        report += f"\n  Tickets abiertos: {self.metrics['tickets_abiertos']}"
        report += f"\n  Tasa de resolucion: {self.metrics['tasa_resolucion']}%"
        report += "\n\nSLA / MTTR"
        report += f"\n  % Cumplimiento SLA: {self.metrics.get('pct_cumplimiento_sla')}"
        report += f"\n  MTTR (horas): {self.metrics.get('mttr_horas')}"
        report += f"\n  Backlog > 48h: {self.metrics.get('backlog_mayor_48h')}"
        report += f"\n  Tasa reapertura %: {self.metrics.get('tasa_reapertura_pct')}"
        report += "\n\nSATISFACCION"
        report += f"\n  Satisfaccion promedio: {self.metrics['satisfaccion_promedio']:.2f}/5"
        report += "\n\nTICKETS POR CATEGORIA"
        for categoria, cantidad in self.metrics.get("tickets_por_categoria", {}).items():
            report += f"\n  {categoria}: {cantidad}"
        report += "\n" + "=" * 60
        return report

    def close(self):
        if self.conn:
            self.conn.close()
            logger.info("Conexión cerrada")


def main():
    analyzer = SupportAnalyzer()
    try:
        analyzer.connect_db()
        analyzer.create_tables()
        analyzer.insert_sample_tickets(n_tickets=200)
        analyzer.calculate_metrics()
        sql_reports = analyzer.generate_sql_report()
        print(analyzer.get_summary_report())
        analyzer.export_for_powerbi()
        print("\n" + "=" * 60)
        print("REPORTE SQL - PERFORMANCE POR AGENTE")
        print("=" * 60)
        for agente, total, tiempo, satisfaccion in sql_reports["por_agente"]:
            tiempo_s = f"{tiempo:.2f}" if tiempo is not None else "n/a"
            sat_s = f"{satisfaccion:.2f}" if satisfaccion is not None else "n/a"
            print(f"  {agente}: {total} tickets, {tiempo_s}h promedio, {sat_s} satisfacción")
    finally:
        analyzer.close()


if __name__ == "__main__":
    main()
