"""Compact console view of the B30 historical result: ablation, calibration, benchmarks."""
from __future__ import annotations

import json

from .paths import research_root


def _fmt(value, spec="+8.3f", missing="     n/a"):
    if value is None:
        return missing
    return format(value, spec)


def render(payload: dict) -> str:
    lines = []
    dataset = payload["dataset"]
    lines.append(
        f"dataset {dataset['dataset_id']}  symbols={','.join(dataset['symbols'])} "
        f"days={len(dataset['days'])}  decisions={dataset['decision_points']} "
        f"features={dataset['features']}  horizon={dataset['primary_horizon']}"
    )
    lines.append(
        f"folds {','.join(payload['chronology']['folds'])}  "
        f"purge={payload['chronology']['purge_hours']}h"
    )
    lines.append("")
    lines.append("ECONOMIC ABLATION")
    header = (
        f"{'stage':32s}{'n':>5s}{'gross':>9s}{'net':>9s}{'adverse':>9s}{'PF':>7s}"
        f"{'DD':>7s}{'mo+':>5s}{'-sym':>8s}{'-mo':>8s}{'gbps':>8s}{'t':>6s}{'ok':>4s}"
        f"{'keep':>6s}"
    )
    lines.append(header)
    lines.append("-" * len(header))
    for row in payload["economic_ablation"]:
        lines.append(
            f"{row['stage']:32s}{row['closed_trades']:5d}"
            f"{_fmt(row['gross_pnl'], '+9.3f')}{_fmt(row['net_pnl'], '+9.3f')}"
            f"{_fmt(row['adverse_cost_net_pnl'], '+9.3f')}"
            f"{_fmt(row.get('profit_factor'), '7.2f', '    n/a')}"
            f"{_fmt(row.get('maximum_drawdown'), '7.2f', '    n/a')}"
            f"{row.get('positive_test_months', 0):5d}"
            f"{_fmt(row.get('net_without_best_symbol'), '+8.2f')}"
            f"{_fmt(row.get('net_without_best_month'), '+8.2f')}"
            f"{_fmt(row.get('gross_expectancy_bps'), '+8.1f')}"
            f"{_fmt((row.get('gross_expectancy_inference') or {}).get('t'), '6.2f', '   n/a')}"
            f"{'Y' if row.get('eligible_for_shadow') else 'n':>4s}"
            f"{('KEEP' if row.get('kept') else 'kill'):>6s}"
        )
        if row.get("kill_reason"):
            lines.append(f"{'':4s}killed: {row['kill_reason']}")
        failing = [k for k, v in (row.get("acceptance_checks") or {}).items() if not v]
        if failing:
            lines.append(f"{'':4s}fails: {', '.join(failing)}")
        detail = (
            f"{'':4s}L/S={row.get('long_count')}/{row.get('short_count')} "
            f"days={row.get('trading_days')} "
            f"hold={_fmt(row.get('mean_holding_minutes'), '.0f', 'n/a')}min "
            f"notional={_fmt(row.get('mean_notional'), '.0f', 'n/a')} "
            f"bysym={ {k: round(v, 2) for k, v in (row.get('net_by_symbol') or {}).items()} } "
            f"exits={row.get('exit_reasons')} "
            f"ruin={(row.get('risk_of_ruin') or {}).get('probability_below_floor')}"
        )
        lines.append(detail)
        by_month = row.get("net_by_month") or {}
        if by_month:
            lines.append(
                f"{'':4s}bymonth=" + " ".join(
                    f"{k[-2:]}:{v:+.2f}" for k, v in sorted(by_month.items())
                )
            )
        by_barrier = row.get("net_by_barrier") or {}
        if by_barrier:
            lines.append(
                f"{'':4s}bybarrier=" + " ".join(
                    f"{k}:{v:+.2f}" for k, v in sorted(by_barrier.items())
                )
            )
    lines.append("")
    lines.append("GATE POPULATION (statistical power: every eligible decision)")
    header = (
        f"{'stage':32s}{'n':>7s}{'days':>6s}{'gbps':>8s}{'t':>6s}{'p05':>8s}"
        f"{'nbps':>8s}{'>cost':>7s}{'mo+':>5s}{'BTC':>8s}{'ETH':>8s}"
    )
    lines.append(header)
    lines.append("-" * len(header))
    for stage, row in (payload.get("gate_population") or {}).items():
        if not row.get("n"):
            continue
        btc = (row["by_symbol"].get("BTCUSDT") or {}).get("gross_bps")
        eth = (row["by_symbol"].get("ETHUSDT") or {}).get("gross_bps")
        lines.append(
            f"{stage:32s}{row['n']:7d}{row['independent_days']:6d}"
            f"{_fmt(row['gross_expectancy_bps'], '+8.2f')}"
            f"{_fmt(row['gross_t_day_clustered'], '6.2f', '   n/a')}"
            f"{_fmt(row['gross_p05_bps'], '+8.2f')}"
            f"{_fmt(row['net_expectancy_bps'], '+8.2f')}"
            f"{row['share_covering_cost']:7.3f}{row['positive_months']:5d}"
            f"{_fmt(btc, '+8.2f')}{_fmt(eth, '+8.2f')}"
        )
    lines.append("")
    lines.append("NAIVE BENCHMARKS (the sample's alternating monthly drift must be visible)")
    for name, row in payload["naive_benchmarks"].items():
        lines.append(
            f"  {name:24s}n={row['closed_trades']:5d} gbps={_fmt(row['gross_expectancy_bps'], '+7.2f')}"
            f" net={_fmt(row['net_pnl'], '+9.3f')} adverse={_fmt(row['adverse_cost_net_pnl'], '+9.3f')}"
            f" pf={_fmt(row.get('profit_factor'), '5.2f', '  n/a')}"
        )
    lines.append("")
    lines.append("CALIBRATION")
    for stage, report in payload["calibration"].items():
        if not report.get("n"):
            continue
        lines.append(
            f"  {stage:32s}n={report['n']:6d} crps={report['crps_bps']:7.2f}bps "
            f"skill={report['crps_skill_vs_gaussian']:+.3f} "
            f"cov50={report['coverage_50']['empirical']:.3f} "
            f"cov90={report['coverage_90']['empirical']:.3f} "
            f"pitdev={report['pit']['max_absolute_bin_deviation']:.3f} "
            f"z_sd={report['standardised_residual']['sd']:.3f} "
            f"z_kurt={report['standardised_residual']['kurtosis']:5.1f}"
        )
        barrier = report.get("barrier_reliability") or {}
        if barrier.get("n"):
            lines.append(
                f"{'':4s}barrier: n={barrier['n']} brier={barrier['brier']:.4f} "
                f"maxerr={barrier['max_absolute_error']:.3f} "
                f"wavg={barrier['weighted_absolute_error']:.3f}"
            )
        for regime in report.get("scale_by_regime", []):
            lines.append(
                f"{'':6s}regime {regime['regime']}: n={regime['n']:5d} "
                f"sigma={regime['mean_forecast_sigma_bps']:7.1f}bps "
                f"realised={regime['realised_sd_bps']:7.1f}bps "
                f"z_sd={regime['standardised_sd']:.3f} z_kurt={regime['standardised_kurtosis']:5.1f}"
            )
    lines.append("")
    lines.append("HORIZON STABILITY (primary fixed in advance from cost geometry)")
    for label, row in (payload.get("horizon_stability") or {}).items():
        if not row.get("n"):
            continue
        lines.append(
            f"  {label:>4s}: n={row['n']:6d} gross={row['gross_expectancy_bps']:+7.2f}bps "
            f"t={row['gross_t_day_clustered']:5.2f} p05={row['gross_p05_bps']:+7.2f} "
            f"net={row['net_expectancy_bps']:+7.2f} >cost={row['share_covering_cost']:.3f} "
            f"bysym={ {k: round(v, 1) for k, v in row['by_symbol_gross_bps'].items()} }"
        )
    stress_report = payload.get("concentration_and_stress") or {}
    if stress_report.get("n"):
        lines.append("")
        lines.append("CONCENTRATION AND STRESS (selected candidate)")
        lines.append(
            f"  net={stress_report['net_pnl']:+.3f}  "
            f"min leave-one-day-out={stress_report['minimum_leave_one_day_out']:+.3f}  "
            f"min leave-one-month-out={stress_report['minimum_leave_one_month_out']:+.3f}  "
            f"min single symbol={stress_report['minimum_single_symbol_net']:+.3f}"
        )
        for name, row in stress_report["directions"].items():
            lines.append(
                f"  {name:12s}n={row['n']:4d} net={row['net_pnl']:+8.3f} "
                f"adverse={row['adverse_cost_net_pnl']:+8.3f} "
                f"gross={row['gross_expectancy_bps']:+7.2f}bps"
            )
        for name, key in (
            ("long", "long_gross_expectancy_inference"),
            ("short", "short_gross_expectancy_inference"),
        ):
            row = stress_report[key]
            lines.append(
                f"  {name:6s}gross={row['mean']:+7.2f}bps t={row['t']:5.2f} "
                f"p05={row.get('p05', float('nan')):+7.2f} n={row['n']} blocks={row['blocks']}"
            )
        lines.append(
            f"  both_directions_positive_gross="
            f"{stress_report['both_directions_positive_gross']}  "
            f"survives_every_leave_one_out={stress_report['survives_every_leave_one_out']}"
        )
    selection = payload.get("component_selection") or {}
    if selection:
        lines.append("")
        lines.append("COMPONENT SELECTION (scored only on the design-selection months)")
        lines.append(f"  designs trialled: {selection['designs_trialled_on_selection_months']}"
                     f"  rounds used: {selection['elimination_rounds_used']}"
                     f"  converged: {selection['elimination_converged']}")
        lines.append(f"  kept:      {', '.join(selection['kept_components']) or '(none)'}")
        lines.append(f"  killed:    {', '.join(selection['killed_components']) or '(none)'}")
        lines.append(f"  mandatory: {', '.join(selection['mandatory_components'])}")
    references = payload.get("evaluation_reference_designs") or {}
    if references:
        lines.append("")
        lines.append("EVALUATION-MONTH REFERENCE DESIGNS (reported, never chosen)")
        header = (
            f"{'design':44s}{'n':>5s}{'gross':>9s}{'net':>9s}{'adverse':>9s}{'PF':>7s}"
            f"{'gbps':>8s}{'t':>6s}"
        )
        lines.append(header)
        lines.append("-" * len(header))
        for name, row in references.items():
            lines.append(
                f"{name:44s}{row['closed_trades']:5d}"
                f"{_fmt(row['gross_pnl'], '+9.3f')}{_fmt(row['net_pnl'], '+9.3f')}"
                f"{_fmt(row['adverse_cost_net_pnl'], '+9.3f')}"
                f"{_fmt(row.get('profit_factor'), '7.2f', '    n/a')}"
                f"{_fmt(row.get('gross_expectancy_bps'), '+8.1f')}"
                f"{_fmt((row.get('gross_expectancy_inference') or {}).get('t'), '6.2f', '   n/a')}"
            )
    final = payload.get("final_evaluation") or {}
    if final:
        lines.append("")
        lines.append("FINAL EVALUATION (the only unselected economic decision)")
        lines.append(
            f"  trades={final['closed_trades']} days={final.get('trading_days')} "
            f"gross={_fmt(final['gross_pnl'], '+.3f')} net={_fmt(final['net_pnl'], '+.3f')} "
            f"adverse={_fmt(final['adverse_cost_net_pnl'], '+.3f')} "
            f"PF={_fmt(final.get('profit_factor'), '.2f', 'n/a')}"
        )
        failing = [k for k, v in (final.get("acceptance_checks") or {}).items() if not v]
        lines.append(f"  failing floors: {', '.join(failing) if failing else '(none)'}")
    lines.append("")
    lines.append(f"selected_stage: {payload.get('selected_stage')}")
    lines.append(f"final_state:    {payload.get('final_state')}")
    return "\n".join(lines)


def main() -> int:
    payload = json.loads(
        (research_root() / "historical_result.json").read_text(encoding="utf-8")
    )
    print(render(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
