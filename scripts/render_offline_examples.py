"""Render docs/assets/offline-examples.svg from the synthetic examples.

Every number in the figure comes from ``examples.execution_costs`` and
``examples.temporal_validation``. Run without arguments to regenerate the file,
or with ``--check`` to compare it with the examples and leave it untouched.
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from examples.execution_costs import (  # noqa: E402
    QUANTITY,
    REFERENCE_PRICE,
    SHORTFALL_RATES,
    cost_rows,
)
from examples.temporal_validation import (  # noqa: E402
    availability_rows,
    synthetic_contract,
)

FIGURE = ROOT / "docs" / "assets" / "offline-examples.svg"
CENT = Decimal("0.01")

INK, MUTED, GRID = "#F4F8FC", "#B8CAD6", "#466174"
BACKGROUND, PANEL = "#0D1E2D", "#152B3B"
SHORTFALL, FEE, ACCENT = "#64D1B5", "#84A9E7", "#AEF1DF"


def _text(x, y, value, *, size=20, fill=INK, weight=None, anchor=None) -> str:
    extra = f' font-weight="{weight}"' if weight else ""
    extra += f' text-anchor="{anchor}"' if anchor else ""
    value = str(value).replace("&", "&amp;").replace("<", "&lt;")
    return f'<text x="{x}" y="{y}" fill="{fill}" font-size="{size}"{extra}>{value}</text>'


def _cost_panel() -> tuple[list[str], str]:
    left, unit, axis_top, axis_bottom = 176, Decimal(72), 172, 372
    rates = dict(SHORTFALL_RATES)
    out = [
        '<rect x="24" y="24" width="752" height="396" rx="16" fill="%s"/>' % PANEL,
        _text(48, 68, "Cost of one synthetic fill", size=30, weight=700),
        _text(48, 100, f"BUY {QUANTITY} at reference {REFERENCE_PRICE:,}, in quote units", fill=MUTED),
        f'<circle cx="56" cy="131" r="8" fill="{SHORTFALL}"/>',
        _text(74, 138, "Shortfall"),
        f'<circle cx="196" cy="131" r="8" fill="{FEE}"/>',
        _text(214, 138, "Fee"),
        _text(752, 138, "shortfall + fee = total", fill=MUTED, anchor="end"),
    ]
    for tick in range(6):
        x = left + unit * tick
        out.append(f'<path d="M{x} {axis_top}V{axis_bottom}" stroke="{GRID}" stroke-opacity=".6"/>')
        out.append(_text(x, axis_bottom + 27, tick, fill=MUTED, anchor="middle"))
    summary = []
    for index, (name, _, shortfall, fee) in enumerate(cost_rows()):
        parts = [value.quantize(CENT) for value in (shortfall, fee, shortfall + fee)]
        if parts[0] + parts[1] != parts[2]:
            raise ValueError(f"rounded components do not add up for {name}")
        y = axis_top + 12 + index * 64
        split = left + unit * shortfall
        out += [
            _text(48, y + 18, name.capitalize(), size=22, weight=600),
            _text(48, y + 42, f"{(rates[name] * 10000).normalize():f} bp", fill=MUTED),
            f'<rect x="{left}" y="{y}" width="{unit * shortfall:.2f}" height="36" fill="{SHORTFALL}"/>',
            f'<rect x="{split:.2f}" y="{y}" width="{unit * fee:.2f}" height="36" fill="{FEE}"/>',
            _text(752, y + 25, f"{parts[0]} + {parts[1]} = {parts[2]}", weight=600, anchor="end"),
        ]
        summary.append(f"{name} {parts[0]} shortfall plus {parts[1]} fee, total {parts[2]}")
    return out, "; ".join(summary)


def _time_panel() -> tuple[list[str], str]:
    contract = synthetic_contract()
    start, known, end = contract.valid_from, contract.available_time, contract.valid_to
    left, width, y = 104, 592, 588

    def at(time: int) -> str:
        return f"{left + width * (time - start) / (end - start):.1f}"

    checks = [(time, "yes" if usable else "no") for time, usable in availability_rows()]
    out = [
        '<rect x="24" y="440" width="752" height="268" rx="16" fill="%s"/>' % PANEL,
        _text(48, 484, "When is the contract usable?", size=30, weight=700),
        _text(48, 516, "Synthetic decision time t, in milliseconds", fill=MUTED),
        f'<path d="M{at(start)} {y}H{at(known)}" stroke="#7A95A3" stroke-width="5"/>',
        f'<path d="M{at(known)} {y}H{at(end)}" stroke="{SHORTFALL}" stroke-width="8"/>',
        _text((float(at(known)) + float(at(end))) / 2, y - 22, f"usable: {known} ≤ t < {end}",
              size=22, fill=ACCENT, weight=600, anchor="middle"),
    ]
    for time, label, usable in (
        (start, "effective", contract.known_and_effective(start)),
        (known, "available", contract.known_and_effective(known)),
        (end, "expired", contract.known_and_effective(end)),
    ):
        fill = SHORTFALL if usable else PANEL
        out += [
            f'<circle cx="{at(time)}" cy="{y}" r="10" fill="{fill}" stroke="{ACCENT}" stroke-width="3"/>',
            _text(at(time), y + 38, time, size=22, weight=600, anchor="middle"),
            _text(at(time), y + 62, label, fill=MUTED, anchor="middle"),
        ]
    line = " · ".join(f"{time} {answer}" for time, answer in checks)
    out.append(_text(400, 690, f"Checked: {line}", anchor="middle"))
    summary = (
        f"The contract is effective at {start} ms, available at {known} ms and expired at {end} ms; "
        + ", ".join(f"{time} ms {answer}" for time, answer in checks)
    )
    return out, summary


def render() -> str:
    costs, cost_summary = _cost_panel()
    times, time_summary = _time_panel()
    return "\n".join([
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 732" role="img" aria-labelledby="t d">',
        '<title id="t">Synthetic execution costs and contract availability</title>',
        f'<desc id="d">Costs in quote units: {cost_summary}. {time_summary}.</desc>',
        f'<rect width="800" height="732" rx="24" fill="{BACKGROUND}"/>',
        '<g font-family="system-ui, -apple-system, \'Segoe UI\', Arial, sans-serif">',
        *costs,
        *times,
        "</g>",
        "</svg>",
        "",
    ])


def is_current(path: Path) -> bool:
    return path.is_file() and path.read_bytes() == render().encode("utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--check", action="store_true", help="compare without writing")
    parser.add_argument("path", nargs="?", type=Path, default=FIGURE)
    args = parser.parse_args(argv)
    if args.check:
        current = is_current(args.path)
        print(f"{args.path.name}: {'matches the examples' if current else 'differs from the examples'}")
        return 0 if current else 1
    args.path.write_bytes(render().encode("utf-8"))
    print(f"{args.path.name}: written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
