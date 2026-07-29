"""B21.3.3 — mutaciones contables: prueba de que las pruebas sostienen algo.

Cada mutación introduce a propósito uno de los defectos que la misión existe para
erradicar. Si la suite pasa con la mutación puesta, la suite no protegía nada y
el defecto podría volver sin que nadie se enterara.

Se ejecuta sobre copias del paquete en un directorio temporal; el árbol de
trabajo no se toca en ningún momento.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve()
ROOT = Path.home().joinpath("OneDrive", "Escritorio", "archived-worktree-b21-3-3")

#: (nombre, fichero, texto original, texto mutado, defecto que representa)
MUTATIONS = [
    (
        "probe_entra_al_ledger_de_estrategia",
        "b21_3bot/telemetry.py",
        "        self.assert_attribution(trade)\n",
        "        pass  # MUTANTE\n",
        "el ledger de estrategia acepta material tecnico sin negarse",
    ),
    (
        "resize_sin_pnl_parcial",
        "b21_3bot/runtime.py",
        "            self.partial_realizations.append(realization.payload())",
        "            pass  # MUTANTE",
        "la reduccion no registra su P&L realizado",
    ),
    (
        "comision_omitida",
        "b21_3bot/runtime.py",
        "        realization_fees = float(reduction_fees) + entry_fee_share",
        "        realization_fees = float(reduction_fees)  # MUTANTE",
        "la parte de la comision de entrada del tramo cerrado se pierde",
    ),
    (
        "comision_duplicada",
        "b21_3bot/runtime.py",
        '            0.0, all_fees - trade.fees - float(\n'
        '                getattr(trade, "fees_booked", 0.0)))',
        "            0.0, all_fees - trade.fees)  # MUTANTE",
        "la comision del resize se cobra otra vez en el cierre final",
    ),
    (
        "baseline_pre_probe",
        "b21_3bot/accounting.py",
        "            baseline_equity=float(exchange_equity),",
        "            baseline_equity=float(exchange_equity)\n"
        "            - float(probe_net_before or 0.0),  # MUTANTE",
        "la frontera se ancla ANTES del probe y su perdida entra en la campana",
    ),
    (
        "unattributed_oculto",
        "b21_3bot/accounting.py",
        '            "status": "PASS" if within_tolerance else "FAIL",',
        '            "status": "PASS",  # MUTANTE',
        "una variacion sin explicar se declara PASS",
    ),
    (
        "desbloqueo_con_un_solo_pass",
        "b21_3bot/accounting.py",
        "            and self.consecutive_pass >= self.streak_required)",
        "            and True)  # MUTANTE",
        "un unico PASS levanta el bloqueo, sin racha",
    ),
    (
        "desbloqueo_limpia_otro_kill_switch",
        "b21_3bot/accounting.py",
        "            and self.latched_reason in RECONCILIATION_LATCH_REASONS\n",
        "            and True  # MUTANTE\n",
        "el desbloqueo de reconciliacion levanta cualquier motivo, incluso letal",
    ),
    (
        "precio_de_salida_contaminado_por_el_resize",
        "b21_3bot/runtime.py",
        '            and str(row.get("orderId") or "") not in booked\n'
        '            and str(row.get("clientOrderId") or "") not in booked\n',
        "  # MUTANTE\n",
        "el cierre final promedia el fill de la reduccion en el precio de salida",
    ),
    (
        "doble_conteo_tras_reinicio",
        "b21_3bot/runtime.py",
        "            if identity in self.recorded_partials:\n                continue",
        "            if False:  # MUTANTE\n                continue",
        "el replay del journal vuelve a contar parciales ya contabilizados",
    ),
]


def run(work: Path) -> tuple[bool, str]:
    result = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests",
         "-p", "test_b21_3*.py"],
        cwd=work, capture_output=True, text=True, timeout=1800)
    tail = (result.stderr or "").strip().splitlines()
    return result.returncode == 0, " | ".join(tail[-3:])


def main() -> int:
    results = []
    for name, relative, original, mutated, defect in MUTATIONS:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "tree"
            shutil.copytree(
                ROOT, work,
                ignore=shutil.ignore_patterns(
                    ".git", "__pycache__", "*.pyc", "runtime", "docs"))
            target = work / relative
            text = target.read_text(encoding="utf-8")
            count = text.count(original)
            if count != 1:
                results.append({
                    "mutation": name, "status": "NOT_APPLIED",
                    "occurrences": count, "file": relative,
                    "defect": defect,
                })
                print(f"[ ?? ] {name}: patron aparece {count} veces")
                continue
            target.write_text(text.replace(original, mutated), encoding="utf-8")
            passed, tail = run(work)
            results.append({
                "mutation": name, "file": relative, "defect": defect,
                "suite_passed_with_mutation": passed,
                "status": "SURVIVED" if passed else "KILLED",
                "detail": tail,
            })
            mark = "SOBREVIVE" if passed else "muerto"
            print(f"[{'!!' if passed else ' ok '}] {name}: {mark} -- {tail}")
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("mutations.json")
    survivors = [r for r in results if r["status"] != "KILLED"]
    out.write_text(json.dumps({
        "schema": "b21-3-3-accounting-mutations-v1",
        "mutations": results,
        "killed": len([r for r in results if r["status"] == "KILLED"]),
        "survivors": len(survivors),
        "verdict": "PASS" if not survivors else "FAIL",
    }, indent=2), encoding="utf-8")
    print(f"\nmuertos {len(results) - len(survivors)}/{len(results)}")
    return 0 if not survivors else 1


if __name__ == "__main__":
    raise SystemExit(main())
