# Matriz de requisitos congelados por blocker

**Estado:** ACTIVE_CANONICAL
**Canónico para:** requisito literal del frozen que gobierna cada blocker de evidencia
**Autoridad:** mandato USER de remediación de evidencia G5 (2026-07-16); frozen G2 y cierres G3/G4
**Sustituye:** ninguno
**Última revisión:** 2026-07-16
**No contiene:** señales, métricas económicas, P&L, clasificación de hipótesis ni reservas de trial

| Blocker | Requisito literal (frozen §12/§4) | Dato exacto requerido |
|---|---|---|
| G5-BLK-001 | «prioridad absoluta a taker oficial vigente al fill. Si no puede verificarse una tarifa histórica, usar solo la mayor taker no-VIP oficialmente documentada entre todos los snapshots verificables del mismo venue y producto; nunca mezclar Binance/OKX, usar maker/rebates ni inferir una tasa inferior» y «Ausencia total de documentación oficial verificable invalida el resultado neto» | taker no-VIP USDⓈ-M por instante de fill, o conjunto no vacío de snapshots oficiales verificables para el fallback |
| G5-BLK-002 | «implementation shortfall one-way agregado contra mid del primer instante ejecutable, calibrado en development con muestra pública L1/trades por símbolo, bucket UTC 4h y participación»; escenarios «percentil 50/90/peor … development»; «Fuera de bucket/sin muestra: capacidad y P&L neto inválidos»; «se congelan por bloque de 30 días usando solo información previa ya liberada por el embargo» | muestra pública L1/trades del periodo development + metodología completa de calibración |
| G5-BLK-003 | «Filtros de contrato (tick, step, mínimo nocional): snapshot oficial vigente; ausencia/conflicto invalida fill»; §5 inclusión exige «spec activo conocido»; §4: «El bloque no es evaluable si E(t_k) está vacío o falta provenance válida» | intervalos point-in-time oficiales de tick_size, step_size, min_qty y min_notional por símbolo |

El frozen SÍ prescribe el tratamiento automático de faltantes: fill inválido ⇒
intervalo inválido ⇒ bloque no evaluable; <12 bloques ⇒ INCONCLUSO; backfill de
tarifa >20 % del turnover ⇒ INCONCLUSO (nunca NEGATIVO).
