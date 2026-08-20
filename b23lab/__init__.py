"""B23 offline TRAIN-only research and audit surface.

This package has no credential provider, authenticated transport or order
adapter.  It can create simulated ledgers and evidence files only.
"""

B23_CONTRACT = {
    "offline_research_only": True,
    "orders_prohibited": True,
    "mainnet_prohibited": True,
    "real_money_prohibited": True,
    "generation_data": "TRAIN_ONLY",
    "validation_test_oos_sealed_until_gate": True,
}

