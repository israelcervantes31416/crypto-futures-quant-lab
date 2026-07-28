"""Fixed external artifact roots for B25.

B25 owns its own research/shadow/demo roots.  The verified multiyear archive
and the sealed VALIDATION/TEST panels remain physically in the B24 root and are
consumed read-only with hash verification: re-downloading 14,046 official
archives would change nothing but would risk breaking a sealed split.
"""

from pathlib import Path

DATA_ROOT = Path.home().joinpath("TradingData", "crypto-futures-quant-lab-data", "track_b")

B25_RESEARCH_ROOT = DATA_ROOT / "b25"
B25_SHADOW_ROOT = DATA_ROOT / "b25_shadow"
B25_DEMO_ROOT = DATA_ROOT / "b25_demo"

#: Read-only upstream dataset (B24 acquisition, frozen as evidence).
UPSTREAM_DATASET_ROOT = DATA_ROOT / "b24"
UPSTREAM_MANIFEST_PATH = UPSTREAM_DATASET_ROOT / "dataset/manifest.json"
