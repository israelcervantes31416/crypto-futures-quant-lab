# Changelog G6 v1.0 → v1.1

**Estado:** ACTIVE_LINEAGE_RECORD_G6
**Canónico para:** diff exacto entre contratos congelados v1.0 y v1.1
**Autoridad:** enmienda `G6_V1_1_AMENDMENT_2026-07-16.md`
**Última revisión:** 2026-07-16
**Sustituye:** ninguno

Cambios únicos (todo lo demás es idéntico; config final byte a byte):

1. **Cabecera:** título/versión v1.1 y referencia a la enmienda; v1.0 queda
   como linaje inmutable.
2. **§12 (presupuestos):** antes «`validation_budget_total=1` y
   `test_budget_total=1` … Pendiente de ratificación USER; este draft no
   reserva ni ejecuta nada.» → ahora
   `validation_budget: total=1, remaining=1, reserved=false`;
   `test_opening_budget: total=1, remaining=1, reserved=false`; ratificados
   por D-37; `executed=false`. Sin cambio de valores.
3. **§16 (G7):** antes admitía considerar G7 tras «cierre
   NON_EVALUABLE/negativo documentado» → ahora regla D-40 única y
   excluyente: G7 solo tras G6 final PASS + auditoría post-resultado válida
   + mandato humano nuevo; FAIL/NON_EVALUABLE/negativo/INCONCLUSIVE
   mantienen G7 bloqueado. (Resuelve G6A-M01.)
4. **§18 (actos humanos):** registra O-22…O-26 resueltas como D-36…D-40;
   pendientes solo los actos futuros por fase, apertura de test y G7.

Hashes: v1.0 `6541037b20db…` (inmutable) → v1.1 `e27f92bb9233…`; config
final `f8bdea0b92fe…` sin cambio.
