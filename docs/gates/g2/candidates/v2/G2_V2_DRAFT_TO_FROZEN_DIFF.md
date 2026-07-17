# Diferencias draft → frozen de G2 v2.0

**Estado:** ACTIVE_LINEAGE_RECORD
**Canónico para:** demostrar que el freeze implementa exactamente la ratificación USER
**Autoridad:** draft, D-34, registro de ratificación, config final y frozen v2
**Última revisión:** 2026-07-16
**Sustituye:** ninguno
**No contiene:** resultados, auditoría independiente aprobatoria ni autorización de trial

| Área | Draft/config candidata | Frozen/config final | Cambio |
|---|---|---|---|
| Autoridad | transición USER; O-21 pendiente | D-34 + ratificación USER | autoridad completada |
| Estado | `candidate=true`, `human_ratified=false`, `frozen=false` | `candidate=false`, `human_ratified=true`, `frozen=true` | transición autorizada |
| Shortfall | 3/6/12 bps candidatos | 3/6/12 bps ratificados | valores idénticos |
| Fee/funding | 5 bps; funding G3 separado | idénticos | sin cambio |
| Perfil | Decimal continuo; specs G7 | idéntico | sin cambio |
| Estrategia/N=1 | invariantes v1; budget 1 | idénticos; reserva/ejecución false | sin cambio |
| Trial/G6/testnet/live | bloqueados | bloqueados | sin cambio |
| Guardia | faltaban ratificación/freeze/audit | falta audit independiente + autoridad separada del trial | bloqueo reducido solo por actos completados |

## Cadena de hashes

- Config draft: `a22a0f6ab88ace54f87b3b2df2378f6831322553402b094717c3179f88915229`.
- Config final: `5f30576faf8515f9277947f30be7a5ae9bfd431968eecc5d2c47a61a41dcd7b1`.
- Frozen v2.0: `2ce3b43a942cd9b467daf4c3351579068ec3a487f061dfe510de0a880de8b73c`.

No cambian instrumento, venue condicionado/fallback separado, BTCUSDT/ETHUSDT,
4h/daily, TSMOM, r90, sigma30, banda, inverse-vol, benchmark, split,
bootstrap, clasificación, seeds, riesgo, causalidad, funding ni N=1. No se
creó pretrial freeze G5, TrialRegistry ni salida económica.
