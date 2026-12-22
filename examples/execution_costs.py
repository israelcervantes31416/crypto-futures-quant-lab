"""Separate execution shortfall from trading fees for synthetic fills."""

from decimal import Decimal

from g4sim.costs import ShortfallScenario, embed_shortfall, trading_fee
from g4sim.types import Fill, Side

REFERENCE_PRICE = Decimal("1000")
QUANTITY = Decimal("2")
FEE_RATE = Decimal("0.0004")
SHORTFALL_RATES = (
    ("base", Decimal("0.0002")),
    ("adverse", Decimal("0.0008")),
    ("stress", Decimal("0.0020")),
)


def cost_rows() -> list[tuple[str, Decimal, Decimal, Decimal]]:
    """Return scenario, fill price, total shortfall and fee for each synthetic BUY."""
    rows = []
    for name, rate in SHORTFALL_RATES:
        scenario = ShortfallScenario(name, rate, "synthetic_fixture_example")
        fill_price, per_unit_shortfall = embed_shortfall(REFERENCE_PRICE, Side.BUY, scenario)
        fill = Fill(
            fill_id=f"fill-{name}",
            order_id=f"order-{name}",
            trial_id="synthetic-costs",
            symbol="BTCUSDT",
            side=Side.BUY,
            qty=QUANTITY,
            reference_price=REFERENCE_PRICE,
            fill_price=fill_price,
            fill_time=0,
            fee_rate=FEE_RATE,
            liquidity="TAKER",
            shortfall=per_unit_shortfall,
        )
        rows.append((name, fill_price, QUANTITY * fill.shortfall, trading_fee(fill)))
    return rows


def main() -> None:
    print("scenario  fill price  shortfall  fee")
    for name, fill_price, shortfall, fee in cost_rows():
        print(f"{name:8}  {fill_price:10.2f}  {shortfall:9.2f}  {fee:.2f}")


if __name__ == "__main__":
    main()
