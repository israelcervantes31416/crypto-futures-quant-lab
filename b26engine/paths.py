"""Frozen external paths for B26.

Research, realtime collection and any future Demo runtime have separate roots.
Nothing in this module creates credentials or exposes an order endpoint.
"""
from pathlib import Path

TRACK_B_ROOT = Path(
    r"C:\Users\israe\TradingData\crypto-futures-quant-lab-data\track_b"
)
B26_DATA_ROOT = TRACK_B_ROOT / "b26"
B26_RESEARCH_ROOT = TRACK_B_ROOT / "b26_research"
B26_SHADOW_ROOT = TRACK_B_ROOT / "b26_shadow"
B26_DEMO_ROOT = TRACK_B_ROOT / "b26_demo"

