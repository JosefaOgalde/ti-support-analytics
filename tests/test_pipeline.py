"""Prueba de integración ligera del pipeline ETL."""

from __future__ import annotations

from pathlib import Path

from etl.pipeline import run_pipeline


def test_run_pipeline_end_to_end(tmp_path: Path, monkeypatch):
    # Redirigir salidas del ETL a tmp para no ensuciar el repo en CI local
    import etl.config as cfg
    import etl.load as load_mod

    monkeypatch.setattr(cfg, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(cfg, "SYNTHETIC_DIR", tmp_path / "synthetic")
    monkeypatch.setattr(cfg, "SQLITE_PATH", tmp_path / "output" / "support_dw.sqlite")
    monkeypatch.setattr(cfg, "STAGING_CSV", tmp_path / "output" / "stg_tickets.csv")
    monkeypatch.setattr(cfg, "FACT_CSV", tmp_path / "output" / "fact_tickets.csv")
    monkeypatch.setattr(cfg, "DIM_EXPORT_DIR", tmp_path / "output" / "dims")
    monkeypatch.setattr(cfg, "POWERBI_JSON", tmp_path / "output" / "powerbi_support_data.json")
    monkeypatch.setattr(cfg, "LOG_DIR", tmp_path / "logs")

    monkeypatch.setattr(load_mod, "OUTPUT_DIR", cfg.OUTPUT_DIR)
    monkeypatch.setattr(load_mod, "DIM_EXPORT_DIR", cfg.DIM_EXPORT_DIR)
    monkeypatch.setattr(load_mod, "FACT_CSV", cfg.FACT_CSV)
    monkeypatch.setattr(load_mod, "STAGING_CSV", cfg.STAGING_CSV)
    monkeypatch.setattr(load_mod, "SQLITE_PATH", cfg.SQLITE_PATH)
    monkeypatch.setattr(load_mod, "POWERBI_JSON", cfg.POWERBI_JSON)

    import etl.generate_synthetic as gen
    import etl.extract as extract_mod

    monkeypatch.setattr(gen, "SYNTHETIC_DIR", cfg.SYNTHETIC_DIR)
    monkeypatch.setattr(extract_mod, "SYNTHETIC_DIR", cfg.SYNTHETIC_DIR)

    result = run_pipeline(n_tickets=60, regenerate=True)
    assert result["kpis"]["total_tickets"] == 60
    assert Path(result["artifacts"]["sqlite"]).exists()
    assert Path(result["artifacts"]["powerbi_json"]).exists()
    assert Path(result["artifacts"]["csv"]["stg_tickets"]).exists()
    assert result["data_quality"]["errores"] == 0
