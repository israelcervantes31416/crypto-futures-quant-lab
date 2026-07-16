"""Constantes del protocolo congelado G2 v1.0 — extraídas, no reinterpretadas.

Cada constante cita la sección del frozen de la que proviene. Cambiarlas es un
cambio material que exige nueva preinscripción/ADR (D-24/D-27/D-29). Las
decisiones puramente técnicas (no científicas) están marcadas `TECH_DECISION`
y se tomaron antes de cargar datos reales, son deterministas y están probadas
con fixtures sintéticos.
"""
from __future__ import annotations

import hashlib
from decimal import Decimal

from g4sim.types import logical_hash

PROTOCOL_ID = "G2-CRYPTO-PERP-MVP"          # frozen §preámbulo
PROTOCOL_VERSION = "1.0"                      # frozen versión candidata 1.0
FROZEN_G2_SHA = "4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b"

# Universo y venue (frozen §5, D-21/D-25)
UNIVERSE = ("BTCUSDT", "ETHUSDT")
VENUE = "binance_usdm"

# Frecuencias (frozen §1/D-22): 4h primaria, daily control no seleccionable.
PRIMARY_INTERVAL = "4h"
CONTROL_INTERVAL = "1d"
HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
BAR_4H_MS = 4 * HOUR_MS
BARS_4H_PER_DAY = 6

# Dirección (frozen §4/§7): r90 = ln(close(t)/close(t-90d)); 4h usa t y t-540
# barras; daily usa t y t-90 barras. Endpoints exactos, sin sustitución.
DIRECTION_LOOKBACK_BARS = {"4h": 540, "1d": 90}

# Volatilidad (frozen §6): desviación estándar de 30 días de log-retornos.
# 30 días = 180 retornos 4h (181 cierres) o 30 retornos daily (31 cierres).
SIGMA_WINDOW_RETURNS = {"4h": 180, "1d": 30}
# TECH_DECISION TD-01: el frozen no fija grados de libertad; se declara ddof=1
# (muestral) ex ante. Los pesos inverse-vol son invariantes a reescalado de
# sigma, por lo que ddof no altera pesos ni estados salvo casos degenerados.
SIGMA_DDOF = 1

# Warm-up (frozen §6/§10): 90 días; aporta estado, nunca score.
WARMUP_DAYS = 90

# Evaluación (frozen §4/§9): bloques no solapados de 30 días.
BLOCK_DAYS = 30
BLOCK_BARS_4H = 180

# Particiones (frozen §10/D-28): 60/20/20 tras warm-up común; frontera al
# primer 00:00 UTC no anterior al percentil. Test bloqueado hasta G6.
SPLIT_FRACTIONS = (Decimal("0.60"), Decimal("0.20"), Decimal("0.20"))
PARTITION_NAMES = ("development", "validation", "test")
G5_ALLOWED_PARTITIONS = ("warmup", "development")   # ROADMAP G5 + D-28: validation/test posteriores
G5_LOCKED_PARTITIONS = ("validation", "test")

# Elegibilidad (frozen §5): >=99 % de 180 barras válidas en los 30 días
# previos, cierres exactos de 90 días, precio/quote-volume positivos no stale,
# mediana de quote-volume diario 30d estrictamente rezagada positiva.
ELIGIBILITY_WINDOW_BARS_4H = 180
ELIGIBILITY_MIN_VALID = Decimal("0.99")
LIQUIDITY_MEDIAN_WINDOW_DAYS = 30

# Banda (frozen §4/§12): b(i,t) = fee_taker_round_trip + shortfall_adverse_round_trip,
# sin funding, con calibración/provenance disponible y congelada antes de decision_time.
ROUND_TRIP_MULTIPLIER = Decimal(2)

# Escenarios (frozen §12/D-30)
SCENARIOS = ("base", "adverse", "stress")
SHORTFALL_PERCENTILE_BY_SCENARIO = {"base": "p50", "adverse": "p90", "stress": "worst"}
FUNDING_PAYER_FLOOR_BY_SCENARIO = {"base": None, "adverse": "p90", "stress": "p99"}
FEE_FALLBACK_LABEL = "CONSERVATIVE_FEE_BACKFILL"
FEE_BACKFILL_MAX_TURNOVER_FRACTION = Decimal("0.20")   # frozen §12: >20 % => INCONCLUSO

# Bootstrap (frozen §9, contrato estructural obligatorio)
BOOTSTRAP_INPUT = "CHRONOLOGICAL_NET_SIMPLE_RETURNS_4H"
BOOTSTRAP_BLOCK_LENGTH = 180
BOOTSTRAP_REPLICATIONS = 10_000
BOOTSTRAP_PERCENTILES = (Decimal("2.5"), Decimal("97.5"))
BOOTSTRAP_MIN_COMPLETE_30D_BLOCKS = 12
BOOTSTRAP_SEED_MATERIAL = "G2-CRYPTO-PERP-MVP|O-11|v0.2"
BOOTSTRAP_FORBID_DIRECT_4H_MEAN = True
# TECH_DECISION TD-02: el frozen fija la seed pero no el generador; se declara
# un PRNG determinista cross-platform basado en SHA-256 en modo contador.
BOOTSTRAP_GENERATOR = "sha256-counter-v1"

# Control negativo (frozen §8): permutación circular de bloques de 30 días,
# seed por símbolo = primeros 64 bits de SHA-256("...|O-10|<symbol>|v0.2").
CONTROL_SEED_TEMPLATE = "G2-CRYPTO-PERP-MVP|O-10|{symbol}|v0.2"

# Clasificación (frozen §9/D-27)
POSITIVE = "POSITIVE"
NEGATIVE = "NEGATIVE"
INCONCLUSIVE = "INCONCLUSIVE"

# Presupuesto (frozen §11/D-29)
SELECTION_TRIAL_BUDGET = 1
TRIAL_CATEGORIES = ("selection_trial", "mandatory_robustness",
                    "control_replica", "technical_retry")

# Clasificación de artefactos G5 (nunca MECHANICAL_FIXTURE_ONLY: la evaluación
# de mercado se etiqueta como tal para no ocultar su naturaleza).
G5_RESULT_CLASSIFICATION = "G5_MARKET_EVALUATION"

# Ejecución (frozen §7): la señal del close t nunca llena al mismo close; el
# target se ejecuta como pronto al primer instante ejecutable de la barra
# siguiente. decision_time = available_time de la barra (event_time + latencia
# de publicación versionada en G3: 120 s).
# TECH_DECISION TD-03: lag de orden determinista de 1000 ms tras la decisión y
# serialización determinista de símbolos (orden alfabético) con separación de
# 2000 ms entre decisiones del mismo cierre: el log de eventos G4 exige orden
# causal estricto. No altera señales (todas usan el mismo cierre).
ORDER_LATENCY_MS = 1_000
SYMBOL_STAGGER_MS = 2_000
PUBLICATION_LATENCY_MS = 120_000   # configs/g3/g3_acquisition_config.json


def seed_from_material(material: str) -> int:
    """Primeros 64 bits del SHA-256 del material, como entero sin signo."""
    digest = hashlib.sha256(material.encode("ascii")).digest()
    return int.from_bytes(digest[:8], "big")


def bootstrap_seed() -> int:
    return seed_from_material(BOOTSTRAP_SEED_MATERIAL)


def control_seed(symbol: str) -> int:
    return seed_from_material(CONTROL_SEED_TEMPLATE.format(symbol=symbol))


def protocol_manifest() -> dict:
    """Manifiesto canónico del protocolo implementado (para hash y registry)."""
    return {
        "protocol_id": PROTOCOL_ID,
        "protocol_version": PROTOCOL_VERSION,
        "frozen_g2_sha256": FROZEN_G2_SHA,
        "universe": list(UNIVERSE),
        "venue": VENUE,
        "primary_interval": PRIMARY_INTERVAL,
        "control_interval": CONTROL_INTERVAL,
        "direction_lookback_bars": DIRECTION_LOOKBACK_BARS,
        "sigma_window_returns": SIGMA_WINDOW_RETURNS,
        "sigma_ddof": SIGMA_DDOF,
        "warmup_days": WARMUP_DAYS,
        "block_days": BLOCK_DAYS,
        "split_fractions": [str(f) for f in SPLIT_FRACTIONS],
        "partition_names": list(PARTITION_NAMES),
        "g5_allowed_partitions": list(G5_ALLOWED_PARTITIONS),
        "g5_locked_partitions": list(G5_LOCKED_PARTITIONS),
        "eligibility_min_valid": str(ELIGIBILITY_MIN_VALID),
        "eligibility_window_bars_4h": ELIGIBILITY_WINDOW_BARS_4H,
        "liquidity_median_window_days": LIQUIDITY_MEDIAN_WINDOW_DAYS,
        "band": "fee_taker_round_trip+shortfall_adverse_round_trip",
        "scenarios": list(SCENARIOS),
        "shortfall_percentile_by_scenario": SHORTFALL_PERCENTILE_BY_SCENARIO,
        "funding_payer_floor_by_scenario": FUNDING_PAYER_FLOOR_BY_SCENARIO,
        "fee_fallback_label": FEE_FALLBACK_LABEL,
        "fee_backfill_max_turnover_fraction": str(FEE_BACKFILL_MAX_TURNOVER_FRACTION),
        "bootstrap": {
            "input": BOOTSTRAP_INPUT,
            "block_length": BOOTSTRAP_BLOCK_LENGTH,
            "resample": "CONTIGUOUS_BLOCKS_WITH_REPLACEMENT",
            "output_length": "ORIGINAL_EVALUATED_LENGTH",
            "truncate_to_original_length": True,
            "thirty_day_return": "GEOMETRIC_COMPOSITION_OF_180_CONSECUTIVE_4H_RETURNS",
            "estimand": "ARITHMETIC_MEAN_OF_NONOVERLAPPING_30D_SIMPLE_RETURNS",
            "forbid_direct_4h_mean": BOOTSTRAP_FORBID_DIRECT_4H_MEAN,
            "replications": BOOTSTRAP_REPLICATIONS,
            "percentiles": [str(p) for p in BOOTSTRAP_PERCENTILES],
            "seed_material": BOOTSTRAP_SEED_MATERIAL,
            "generator": BOOTSTRAP_GENERATOR,
            "min_complete_30d_blocks": BOOTSTRAP_MIN_COMPLETE_30D_BLOCKS,
        },
        "control_seed_template": CONTROL_SEED_TEMPLATE,
        "classification": [POSITIVE, NEGATIVE, INCONCLUSIVE],
        "selection_trial_budget": SELECTION_TRIAL_BUDGET,
        "trial_categories": list(TRIAL_CATEGORIES),
        "result_classification": G5_RESULT_CLASSIFICATION,
        "order_latency_ms": ORDER_LATENCY_MS,
        "symbol_stagger_ms": SYMBOL_STAGGER_MS,
        "publication_latency_ms": PUBLICATION_LATENCY_MS,
        "tech_decisions": {
            "TD-01": "sigma ddof=1 muestral; pesos invariantes a reescalado",
            "TD-02": "PRNG sha256-counter-v1 determinista cross-platform",
            "TD-03": "lag 1000 ms y stagger alfabetico 2000 ms por orden causal G4",
        },
    }


def protocol_hash() -> str:
    return logical_hash(protocol_manifest())
