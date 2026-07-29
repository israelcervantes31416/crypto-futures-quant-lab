"""B13 — evaluaciones históricas de desarrollo (KNOWN_HISTORICAL_DEVELOPMENT).

TRAIN, VALIDATION y TEST están consumidos: todo el histórico es dato de
desarrollo conocido. Este módulo ejecuta el presupuesto pre-registrado de
máximo 12 simulaciones sobre el panel completo B10 (568 días) reutilizando el
motor B10/B12 sin cambios. Ningún resultado es OOS; la única evidencia fuera
de muestra futura es el forward shadow posterior al freeze.

Registro append-only: cada slot se registra (REGISTERED) antes de conocer su
resultado y se sella (COMPLETED) sin edición ni reejecución posterior.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from b2data import artifacts as b2art
from b10alpha import dataset as ds
from b10alpha import download as dl
from b10alpha import features as ft
from b12alpha import campaign as camp
from b12alpha import signals as sg
from b12alpha import strategies as st
from b12alpha.final_test import load_sealed_split

REPO = Path(__file__).resolve().parents[1]
RUNS_PATH = REPO / "docs/gates/b13/evidence/B13_DEVELOPMENT_RUNS.jsonl"

MAX_SLOTS = 12
N_BLOCKS = 16
LABEL = "KNOWN_HISTORICAL_DEVELOPMENT"

# Fronteras de los splits históricos (ya consumidos; solo diagnóstico).
# Fuente: config sellado b12_e14_final_test_v1.0.json (no la prosa del closeout).
# ERRATUM: DEV-01..05 corrieron con TEST_START/END desplazados -4 días
# (2026-03-28 / 2026-07-19); ver registro. Constantes corregidas:
TRAIN_START_MS = 1_735_689_600_000   # 2025-01-01T00:00:00Z
VAL_START_MS = 1_765_152_000_000     # 2025-12-08T00:00:00Z
TEST_START_MS = 1_775_001_600_000    # 2026-04-01T00:00:00Z
END_MS = 1_784_764_800_000           # 2026-07-23T00:00:00Z

# Specs congelados de los slots principales (ver B13_DEVELOPMENT_REGISTRY.md).
SLOT_SPECS: dict[str, dict] = {
    "DEV-01": {"kind": "single", "label": "E14 exacto (referencia del rechazado)",
               "spec": {"family": "DAY_TSMOM",
                        "params": {"hour": 16, "side_mode": "sym", "z_entry": 1.25}}},
    "DEV-02": {"kind": "single", "label": "H1 momentum diversificado w0.125",
               "spec": {"family": "DAY_TSMOM",
                        "params": {"hour": 16, "side_mode": "sym", "z_entry": 1.25,
                                   "weight": 0.125}}},
    "DEV-03": {"kind": "single", "label": "H2 VCB 0.6x sym w0.125 (E21)",
               "spec": {"family": "VOL_COMPRESSION_BREAKOUT",
                        "params": {"side_mode": "sym", "compression_factor": 0.6,
                                   "weight": 0.125}}},
    "DEV-04": {"kind": "ensemble", "label": "H3 ensemble 0.5*DEV-02 + 0.5*DEV-03",
               "legs": [{"scale": 0.5, "slot": "DEV-02"},
                        {"scale": 0.5, "slot": "DEV-03"}]},
    "DEV-05": {"kind": "ensemble", "label": "H3 variante: momentum z1.0 (E13) en ensemble",
               "legs": [{"scale": 0.5,
                         "spec": {"family": "DAY_TSMOM",
                                  "params": {"hour": 16, "side_mode": "sym",
                                             "z_entry": 1.0, "weight": 0.125}}},
                        {"scale": 0.5, "slot": "DEV-03"}]},
    # Corrida canónica del finalista con ventana corregida y batería de robustez.
    "DEV-06": {"kind": "ensemble",
               "label": "ensemble 50/50 (=DEV-04) con ventana canónica corregida",
               "legs": [{"scale": 0.5, "slot": "DEV-02"},
                        {"scale": 0.5, "slot": "DEV-03"}]},
    "DEV-08": {"kind": "ensemble",
               "label": "robustez: perturbación z_entry 1.25→1.10 del sleeve momentum",
               "legs": [{"scale": 0.5,
                         "spec": {"family": "DAY_TSMOM",
                                  "params": {"hour": 16, "side_mode": "sym",
                                             "z_entry": 1.10, "weight": 0.125}}},
                        {"scale": 0.5, "slot": "DEV-03"}]},
    "DEV-09": {"kind": "ensemble",
               "label": "robustez: perturbación compression 0.60→0.65 del sleeve VCB",
               "legs": [{"scale": 0.5, "slot": "DEV-02"},
                        {"scale": 0.5,
                         "spec": {"family": "VOL_COMPRESSION_BREAKOUT",
                                  "params": {"side_mode": "sym",
                                             "compression_factor": 0.65,
                                             "weight": 0.125}}}]},
    "DEV-10": {"kind": "ensemble",
               "label": "robustez: estrés de costos x1.5 sobre ambos escenarios",
               "legs": [{"scale": 0.5, "slot": "DEV-02"},
                        {"scale": 0.5, "slot": "DEV-03"}],
               "scenario_overrides": {
                   "TAKER_BASE": {"spread_mult": 1.5, "slippage_mult": 1.5},
                   "TAKER_ADVERSE": {"spread_mult": 1.5, "slippage_mult": 1.5}}},
}
# DEV-07 (exclusión del símbolo dominante) se registra tras conocer el
# dominante de DEV-06; ver register-y-run en main().


class B13DevelopmentError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def records() -> list[dict]:
    if not RUNS_PATH.is_file():
        return []
    return [json.loads(x) for x in RUNS_PATH.read_text(encoding="utf-8").splitlines()
            if x.strip()]


def _append(record: dict) -> None:
    RUNS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(RUNS_PATH, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps(record, sort_keys=True, default=str) + "\n")


def completed_ids() -> set[str]:
    return {r["slot"] for r in records() if r.get("phase") == "COMPLETED"}


def registered_ids() -> set[str]:
    return {r["slot"] for r in records() if r.get("phase") == "REGISTERED"}


def register_slot(slot: str, definition: dict) -> None:
    """Registra un slot ANTES de conocer su resultado. Falla el slot 13."""
    if slot in registered_ids():
        return
    if slot in completed_ids():
        raise B13DevelopmentError(f"{slot} ya está sellado; no se modifica")
    if len(registered_ids()) >= MAX_SLOTS:
        raise B13DevelopmentError("presupuesto de 12 evaluaciones agotado")
    digest = hashlib.sha256(b2art.canonical_json_bytes(definition)).hexdigest()
    _append({"phase": "REGISTERED", "slot": slot, "label": LABEL,
             "definition": definition, "definition_sha256": digest,
             "registered_utc": _now()})


def load_known_history() -> dict:
    """Panel completo TRAIN+VALIDATION+TEST como histórico de desarrollo."""
    train = ds.load_train_panel()
    b10 = dl.load_config()
    b10_root = dl.data_root(b10)
    manifest = train["manifest"]
    valp = load_sealed_split(b10_root, manifest, train["symbols"], "VALIDATION")
    test = load_sealed_split(b10_root, manifest, train["symbols"], "TEST")
    opens_val = valp[train["symbols"][0]]["opens"]
    opens_test = test[train["symbols"][0]]["opens"]
    if int(opens_val[0]) != int(train["opens"][-1]) + 900_000:
        raise B13DevelopmentError("grid TRAIN→VALIDATION no contiguo")
    if int(opens_test[0]) != int(opens_val[-1]) + 900_000:
        raise B13DevelopmentError("grid VALIDATION→TEST no contiguo")
    panel = {}
    for s in train["symbols"]:
        merged = {}
        for k, arr in train["panel"][s].items():
            merged[k] = np.concatenate([arr, valp[s][k], test[s][k]])
        panel[s] = merged
    opens = np.concatenate([train["opens"], opens_val, opens_test])
    universe = {int(k): v for k, v in manifest["lineage"]["universe_monthly"].items()
                if int(k) < END_MS}
    return {"config": train["config"], "manifest": manifest, "runtime": b10,
            "symbols": train["symbols"], "opens": opens, "panel": panel,
            "universe": universe, "dataset_id": train["dataset_id"]}


def build_context(bundle: dict) -> dict:
    mats = ft.build_panel_matrices(bundle)
    active = ft.active_mask(bundle, mats)
    F = ft.compute_features(bundle, mats, active)
    sig = sg.build_signals(mats, F, active)
    return {"mats": mats, "active": active, "F": F, "sig": sig}


def _decided_for(definition: dict, ctx: dict, *, drop_symbol_index: int | None = None,
                 defs: dict | None = None) -> np.ndarray:
    defs = defs or SLOT_SPECS
    if definition["kind"] == "single":
        decided = st.build_experiment_decided(definition["spec"], ctx["sig"],
                                              ctx["mats"], ctx["active"])
    elif definition["kind"] == "ensemble":
        n, S = ctx["mats"]["close"].shape
        decided = np.zeros((n, S))
        for leg in definition["legs"]:
            if "slot" in leg:
                leg_def = defs[leg["slot"]]
                part = _decided_for(leg_def, ctx, defs=defs)
            else:
                part = st.build_experiment_decided(leg["spec"], ctx["sig"],
                                                   ctx["mats"], ctx["active"])
            decided = decided + float(leg["scale"]) * part
    else:
        raise B13DevelopmentError(f"kind desconocido: {definition['kind']}")
    if drop_symbol_index is not None:
        decided = decided.copy()
        decided[:, drop_symbol_index] = 0.0
    return decided


def _blocks(seg: slice, n_blocks: int = N_BLOCKS) -> list[dict]:
    edges = np.linspace(seg.start, seg.stop, n_blocks + 1, dtype=int)
    return [{"test_start_row": int(edges[i]), "test_end_row": int(edges[i + 1])}
            for i in range(n_blocks)]


def _window_diagnostics(pnl: np.ndarray, gross: np.ndarray,
                        opens: np.ndarray) -> dict:
    out = {}
    for name, a, b in (("train", TRAIN_START_MS, VAL_START_MS),
                       ("validation", VAL_START_MS, TEST_START_MS),
                       ("test", TEST_START_MS, END_MS)):
        m = (opens >= a) & (opens < b)
        out[name] = {
            "net_base_compound": round(float(np.prod(1.0 + pnl[m]) - 1.0), 6),
            "gross_sum": round(float(np.sum(gross[m])), 6),
        }
    return out


def run_slot(slot: str, definition: dict, ctx: dict, bundle: dict, *,
             scenario_overrides: dict | None = None,
             drop_symbol: str | None = None, log=print) -> dict:
    """Ejecuta un slot registrado y lo sella. Rechaza reejecución."""
    if slot in completed_ids():
        raise B13DevelopmentError(f"{slot} ya está sellado; rerun prohibido")
    if slot not in registered_ids():
        raise B13DevelopmentError(f"{slot} no está registrado previamente")
    mats = ctx["mats"]
    runtime = json.loads(json.dumps(bundle["runtime"]))
    if scenario_overrides:
        for scen, mults in scenario_overrides.items():
            for key, mult in mults.items():
                runtime["costs"]["scenarios"][scen][key] = \
                    float(runtime["costs"]["scenarios"][scen][key]) * float(mult)
    drop_index = None
    if drop_symbol is not None:
        drop_index = bundle["symbols"].index(drop_symbol)
    decided = _decided_for(definition, ctx, drop_symbol_index=drop_index)
    rows = np.nonzero((mats["opens"] >= TRAIN_START_MS) & (mats["opens"] < END_MS))[0]
    seg = slice(int(rows[0]), int(rows[-1]) + 1)
    metrics, pnl = camp.evaluate_experiment(decided, mats, runtime, _blocks(seg), seg)
    gross_series = np.zeros_like(pnl)
    # reconstrucción de la serie bruta por ventana vía held (atribución)
    from b11alpha.attribution import engine_held, seg_returns
    held = engine_held(decided[seg], mats["quote"][seg], mats["opens"][seg],
                       runtime, day_flat=True)
    r_seg = seg_returns(mats["close"][seg])
    gross_series = np.sum(held * r_seg, axis=1)
    per_symbol = np.sum(held * r_seg, axis=0)
    top = int(np.argmax(np.abs(per_symbol)))
    metrics["dominant_symbol"] = bundle["symbols"][top]
    metrics["dominant_symbol_gross"] = round(float(per_symbol[top]), 6)
    metrics["symbols_positive_contribution"] = int(np.sum(per_symbol > 1e-9))
    long_net_proxy = float(np.sum(np.where(held > 0, held, 0.0) * r_seg))
    short_net_proxy = float(np.sum(np.where(held < 0, held, 0.0) * r_seg))
    metrics["window_diagnostics"] = _window_diagnostics(pnl, gross_series,
                                                        mats["opens"][seg])
    record = {
        "phase": "COMPLETED", "slot": slot, "label": LABEL,
        "definition_sha256": hashlib.sha256(
            b2art.canonical_json_bytes(definition)).hexdigest(),
        "scenario_overrides": scenario_overrides or None,
        "drop_symbol": drop_symbol,
        "metrics": {k: v for k, v in metrics.items()
                    if k not in ("months_net",)},
        "long_gross": round(long_net_proxy, 6),
        "short_gross": round(short_net_proxy, 6),
        "pnl_sha256": hashlib.sha256(pnl.tobytes()).hexdigest(),
        "completed_utc": _now(),
    }
    _append(record)
    wd = metrics["window_diagnostics"]
    log(f"{slot}: gross={metrics['gross_return']:+.4f} "
        f"netB={metrics['net_taker_base']:+.4f} netA={metrics['net_taker_adverse']:+.4f} "
        f"sharpe={metrics['sharpe_net_base']:+.2f} dd={metrics['maxdd_taker_base']:.3f} "
        f"turn={metrics['turnover_total']:.0f} trades={metrics['n_trades']} "
        f"conc={metrics['max_asset_pnl_fraction']:.3f} "
        f"symb+={metrics['symbols_positive_contribution']} "
        f"| tramos T/V/Te netB: {wd['train']['net_base_compound']:+.4f} / "
        f"{wd['validation']['net_base_compound']:+.4f} / "
        f"{wd['test']['net_base_compound']:+.4f}", flush=True)
    return record


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description="B13 evaluaciones de desarrollo")
    parser.add_argument("slots", nargs="+", help="slots a registrar y ejecutar (DEV-01..)")
    args = parser.parse_args(argv)
    bundle = load_known_history()
    ctx = build_context(bundle)
    print(f"panel: {ctx['mats']['opens'].size} barras x {len(bundle['symbols'])} símbolos",
          flush=True)
    for slot in args.slots:
        if slot == "DEV-07":
            done = {r["slot"]: r for r in records() if r.get("phase") == "COMPLETED"}
            if "DEV-06" not in done:
                raise B13DevelopmentError("DEV-07 requiere DEV-06 sellado")
            dom = done["DEV-06"]["metrics"]["dominant_symbol"]
            definition = dict(SLOT_SPECS["DEV-06"],
                              label=f"robustez: DEV-06 excluyendo dominante {dom}",
                              drop_symbol=dom)
        elif slot in SLOT_SPECS:
            definition = SLOT_SPECS[slot]
        else:
            raise B13DevelopmentError(f"slot sin spec congelado en código: {slot}")
        register_slot(slot, definition)
        run_slot(slot, definition, ctx, bundle,
                 scenario_overrides=definition.get("scenario_overrides"),
                 drop_symbol=definition.get("drop_symbol"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
