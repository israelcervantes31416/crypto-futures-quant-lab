"""B22 — laboratorio de alfa autónomo, investigación offline y shadow.

Este paquete no transmite órdenes. No importa ninguna superficie de ejecución
autenticada y no contiene credenciales. Su única salida son artefactos de
investigación: paneles causales, pronósticos, valores de acción, métricas y
evidencia.

La separación es deliberada y estructural: `b21_3bot` es el runtime que opera la
cuenta Demo, y `b22lab` es el laboratorio que investiga. Un laboratorio que
puede enviar una orden por accidente no es un laboratorio.
"""
from __future__ import annotations

#: Contrato de la misión, en el código y no sólo en la documentación.
B22_CONTRACT = {
    "id": "B22_AUTONOMOUS_ALPHA_LABORATORY",
    "version": "1.0",
    "offline_research_only": True,
    "shadow_only": True,
    "orders_prohibited": True,
    "authenticated_execution_prohibited": True,
    "mainnet_prohibited": True,
    "real_money_prohibited": True,
    "sealed_splits_prohibited_during_generation": ("VALIDATION", "TEST", "OOS"),
    "may_modify_incumbent": False,
    "may_promote_candidate": False,
    "may_set_profitable_strategy_demonstrated": False,
}
