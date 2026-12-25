"""Configuración del pipeline ETL (datos sintéticos de demostración)."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Rutas de datos — todo el contenido bajo data/ es DEMO / sintético
DATA_DIR = PROJECT_ROOT / "data"
SYNTHETIC_DIR = DATA_DIR / "synthetic"
OUTPUT_DIR = DATA_DIR / "output"
SQLITE_PATH = OUTPUT_DIR / "support_dw.sqlite"
STAGING_CSV = OUTPUT_DIR / "stg_tickets.csv"
DIM_EXPORT_DIR = OUTPUT_DIR / "dims"
FACT_CSV = OUTPUT_DIR / "fact_tickets.csv"
POWERBI_JSON = OUTPUT_DIR / "powerbi_support_data.json"
LOG_DIR = PROJECT_ROOT / "logs"

# SLA por prioridad (horas) — convención de portafolio, no métrica empresarial real
SLA_HORAS = {
    "Critica": 4,
    "Alta": 8,
    "Media": 24,
    "Baja": 72,
}

ESTADOS_ABIERTOS = frozenset({"Abierto", "En Progreso", "Reabierto"})
ESTADOS_CERRADOS = frozenset({"Resuelto", "Cerrado"})

CATEGORIAS = ["Hardware", "Software", "Red", "Acceso", "Email", "Impresora"]
PRIORIDADES = ["Baja", "Media", "Alta", "Critica"]
PRIORIDAD_PESOS = [0.30, 0.40, 0.20, 0.10]
CANALES = ["Email", "Telefono", "Chat", "Portal", "Slack"]
ESTADOS = ["Abierto", "En Progreso", "Resuelto", "Cerrado", "Reabierto"]

AGENTES = [
    {"agente_id_negocio": "AGT-001", "nombre_agente": "Camila Rojas", "equipo": "Infraestructura", "especialidad": "Hardware/Red"},
    {"agente_id_negocio": "AGT-002", "nombre_agente": "Diego Muñoz", "equipo": "Aplicaciones", "especialidad": "Software/Email"},
    {"agente_id_negocio": "AGT-003", "nombre_agente": "Valentina Soto", "equipo": "Urgencias", "especialidad": "Criticos"},
    {"agente_id_negocio": "AGT-004", "nombre_agente": "Matías Pérez", "equipo": "Mesa General", "especialidad": "General"},
]

# Semilla fija para reproducibilidad del dataset de demo
RANDOM_SEED = 42
DEFAULT_N_TICKETS = 500
SYNTHETIC_BANNER = (
    "DATASET SINTÉTICO DE DEMOSTRACIÓN — portafolio académico/profesional. "
    "No contiene datos reales ni privados de empresas."
)
