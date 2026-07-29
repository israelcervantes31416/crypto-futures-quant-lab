# b13bot — bot de shadow forward (cero órdenes)

Candidato congelado: `B13-ENS-DAYMOM-VCB-V1`
(`configs/track_b/b13_forward_candidate_v1.0.json`). Datos públicos reales de
Binance USDⓈ-M (WS 15m + REST), ejecución simulada TAKER, cero órdenes, cero
credenciales, mainnet autenticado bloqueado.

## Comandos

```powershell
# smoke corto con drills (no marca inicio oficial)
python -m b13bot.cli smoke --seconds 2400

# shadow forward prolongado (sella el inicio oficial exact-once la 1a vez;
# con checkpoint presente REANUDA la misma corrida y hace catch-up causal)
python -m b13bot.cli start --official

# detener: Ctrl+C (o kill switch); reanudar: mismo comando start --official
python -m b13bot.cli status          # estado del checkpoint/summary
python -m b13bot.cli reconcile       # cadena de journal + checkpoint
python -m b13bot.cli report          # reporte diario (--day YYYY-MM-DD)
python -m b13bot.cli gate            # progreso del gate forward precongelado
python -m b13bot.cli replay          # paridad offline/realtime de decisiones
python -m b13bot.cli kill --reason X # kill switch manual (estado FLAT)
python -m b13bot.cli clear-kill --ack OPERATOR_ACK_CLEAR
python -m b13bot.cli demo-dryrun     # preparación Demo sin órdenes
```

Artefactos: `<data_root>/b13/shadow/forward/` (journal con cadena de hash,
checkpoint atómico, summary). Inicio oficial inmutable:
`docs/gates/b13/evidence/B13_FORWARD_SHADOW_START.jsonl`.

Reglas: el candidato no se modifica durante el shadow; el contador no se
reinicia; el gate (`shadow_gate` del config) no se debilita. Un
`FORWARD_SHADOW_PASS` sólo habilita solicitar autorización Demo por acto USER.
