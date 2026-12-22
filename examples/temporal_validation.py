"""Check synthetic contract information against decision timestamps."""

from decimal import Decimal

from g4sim.types import InstrumentSpec

DECISION_TIMES = (100, 119, 120, 179, 180)


def synthetic_contract() -> InstrumentSpec:
    return InstrumentSpec(
        symbol="BTCUSDT",
        venue="synthetic",
        tick_size=Decimal("0.01"),
        step_size=Decimal("0.001"),
        min_qty=Decimal("0.001"),
        max_qty=Decimal("100"),
        min_notional=Decimal("1"),
        contract_multiplier=Decimal("1"),
        valid_from=100,
        available_time=120,
        valid_to=180,
        source_hash="synthetic-contract-boundary",
    )


def availability_rows() -> list[tuple[int, bool]]:
    spec = synthetic_contract()
    return [(decision, spec.known_and_effective(decision)) for decision in DECISION_TIMES]


def main() -> None:
    print("decision (ms)  contract usable")
    for decision, usable in availability_rows():
        print(f"{decision:13}  {'yes' if usable else 'no'}")


if __name__ == "__main__":
    main()
