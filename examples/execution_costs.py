"""Separate execution shortfall from trading fees for synthetic fills."""

from decimal import Decimal

from g4sim.costs import ShortfallScenario, embed_shortfall, trading_fee
from g4sim.types import Fill, Side


def cost_rows() -> list[tuple[str, Decimal, Decimal, Decimal]]:
    reference = Decimal("1000")
    quantity = Decimal("2")
    rows = []
    for name, rate in (("base", "0.0002"), ("adverse", "0.0008"), ("stress", "0.0020")):
        scenario = ShortfallScenario(name, Decimal(rate), "synthetic_fixture_example")
        fill_price, per_unit_shortfall = embed_shortfall(reference, Side.BUY, scenario)
        fill = Fill(
            fill_id=f"fill-{name}",
            order_id=f"order-{name}",
            trial_id="synthetic-costs",
            symbol="BTCUSDT",
            side=Side.BUY,
            qty=quantity,
            reference_price=reference,
            fill_price=fill_price,
            fill_time=0,
            fee_rate=Decimal("0.0004"),
            liquidity="TAKER",
            shortfall=per_unit_shortfall,
        )
        rows.append((name, fill_price, quantity * fill.shortfall, trading_fee(fill)))
    return rows


def main() -> None:
    print("scenario  fill price  shortfall  fee")
    for name, fill_price, shortfall, fee in cost_rows():
        print(f"{name:8}  {fill_price:10.2f}  {shortfall:9.2f}  {fee:.2f}")


if __name__ == "__main__":
    main()
