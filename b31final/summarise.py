"""Compact console view of the B31 result: blocks, candidate competition, confirmation."""
from __future__ import annotations

import json

from .paths import research_root


def _f(value, spec="+9.2f", missing="      n/a"):
    return missing if value is None else format(value, spec)


def render(payload: dict) -> str:
    lines = []
    data = payload["data"]
    lines.append(f"thesis: {payload['thesis']['name']}")
    lines.append(
        f"screening {data['screening']['dataset_id']} bars={data['screening']['bars']} "
        f"{data['screening']['first_bar'][:10]}..{data['screening']['last_bar'][:10]}"
    )
    lines.append(
        f"minutes   {data['minute_panel']['dataset_id']} "
        f"rows={data['minute_panel']['minutes']} "
        f"{data['minute_panel']['first_minute'][:10]}.."
        f"{data['minute_panel']['last_minute'][:10]}"
    )
    for name in ("development", "selection", "confirmation"):
        block = payload["chronology"][name]
        lines.append(f"  {name:13s} {block['first'][:10]} .. {block['last'][:10]}")
    cost = payload["cost_model"]
    lines.append(
        f"cost model: fee {cost['fee_round_trip_bps']:.1f} bps round trip + "
        f"{cost['variable_bps_at_median_volatility']:.1f} bps scaled by volatility "
        f"(median bar sd {cost['median_sigma_bar_bps']:.2f} bps, cap x{cost['multiplier_cap']:.0f}), "
        f"adverse x{cost['adverse_multiplier']:.0f}"
    )

    header = (f"{'':4s}{'cand':>6s}{'n':>7s}{'net':>10s}{'adverse':>10s}{'gross/bp':>10s}"
              f"{'cost/bp':>9s}{'t':>7s}{'PF':>7s}")
    for block in ("development", "selection"):
        lines.append("")
        lines.append(f"{block.upper()} — bounded candidate competition")
        lines.append(header)
        lines.append("-" * len(header))
        for identifier, row in payload[block].items():
            inference = row.get("net_expectancy_inference") or {}
            lines.append(
                f"{'':4s}{identifier:>6s}{row['closed_trades']:7d}"
                f"{_f(row['net_pnl'], '+10.2f')}{_f(row['adverse_net_pnl'], '+10.2f')}"
                f"{_f(row.get('gross_expectancy_bps'), '+10.2f')}"
                f"{_f(row.get('mean_cost_bps'), '9.2f')}"
                f"{_f(inference.get('t'), '7.2f')}"
                f"{_f(row.get('profit_factor'), '7.3f')}"
            )
    lines.append("")
    lines.append(f"selected: {payload['selected_candidate']}")
    lines.append(f"freeze:   {payload['freeze']['freeze_sha256'][:32]}")
    confirmation = payload["confirmation"]
    lines.append("")
    lines.append("CONFIRMATION — untouched, single use, no further design decision")
    lines.append(
        f"  trades={confirmation['closed_trades']} days={confirmation['trading_days']} "
        f"months={confirmation.get('calendar_months')} "
        f"L/S={confirmation.get('long_count')}/{confirmation.get('short_count')}"
    )
    lines.append(
        f"  gross={_f(confirmation['gross_pnl'], '+.3f')} "
        f"net={_f(confirmation['net_pnl'], '+.3f')} "
        f"adverse={_f(confirmation['adverse_net_pnl'], '+.3f')} USDT  "
        f"PF={_f(confirmation.get('profit_factor'), '.3f')}"
    )
    lines.append(
        f"  gross/trade={_f(confirmation.get('gross_expectancy_bps'), '+.2f')} bps  "
        f"cost/trade={_f(confirmation.get('mean_cost_bps'), '.2f')} bps  "
        f"net/trade={_f(confirmation.get('net_expectancy_bps'), '+.2f')} bps"
    )
    lines.append(
        f"  maxDD={_f(confirmation.get('maximum_drawdown'), '.2f')} USDT  "
        f"ES={_f(confirmation.get('expected_shortfall_usdt'), '.2f')} USDT  "
        f"ruin={(confirmation.get('risk_of_ruin') or {}).get('probability_below_floor')}"
    )
    lines.append(f"  exits={confirmation.get('exit_reasons')}")
    lines.append(f"  by symbol={ {k: round(v, 2) for k, v in (confirmation.get('net_by_symbol') or {}).items()} }")
    failing = [k for k, v in confirmation["acceptance_checks"].items() if not v]
    lines.append(f"  failing floors: {', '.join(failing) if failing else '(none)'}")
    stress = payload.get("confirmation_stress") or {}
    if stress.get("n"):
        lines.append(
            f"  stress: min leave-one-day={_f(stress['minimum_leave_one_day_out'], '+.2f')} "
            f"min leave-one-month={_f(stress['minimum_leave_one_month_out'], '+.2f')} "
            f"min single symbol={_f(stress['minimum_single_symbol_net'], '+.2f')} "
            f"worst-case fill={_f(stress.get('worst_case_fill_net_pnl'), '+.2f')}"
        )
    lines.append("")
    lines.append(f"accepted:    {payload['accepted']}")
    lines.append(f"final_state: {payload['final_state']}")
    return "\n".join(lines)


def main() -> int:
    payload = json.loads(
        (research_root() / "final_result.json").read_text(encoding="utf-8")
    )
    print(render(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
