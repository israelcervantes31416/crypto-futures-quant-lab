# Resultado TRAIN B5.1-C01

**Estado:** ACTIVE_CANONICAL
**Canónico para:** resultado completo de la corrida real única TRAIN del candidato B5.1-C01 (slot 1/3 de la campaña B5.1-RAPID-2026-01)
**Autoridad:** acto USER 2026-07-22, config congelado y manifests locales B34/aggTrades
**Última revisión:** 2026-07-22
**Sustituye:** evidencia PENDING del mismo incremento antes de la corrida
**No contiene:** VALIDATION, TEST, clasificación OOS ni autorización de ejecución

## Identidad y alcance

- candidato: `B51-C01-FLOW-EXHAUSTION`; campaña `B5.1-RAPID-2026-01`; fingerprint `732e5cd00fa057e11ea9d6dffc51d8195dcba24fea1e409755a19d910e26772d`;
- execution commit: `f88596e218238a14c71e2df8e808a1d39d45fc1e`;
- fuentes: B34 `b34_analytic_d2c50179e5ff5fcf61fa` (ejecución/costos) y aggTrades `b2_aggtrades_180d_edc849c445b1de26` (microestructura); split económico `TRAIN` 168 días;
- hipótesis de REVERSIÓN por agotamiento de flujo: sell exhaustion (flow_z<=-2.0, volume_z>=1.0, ret4<0) -> LONG; buy exhaustion (flow_z>=2.0, volume_z>=1.0, ret4>0) -> SHORT;
- features flow_z/volume_z/ret4 y política de cobertura 30m REUTILIZADAS sin cambios de B5-C06;
- holding máximo 2 barras; cooldown 16 barras tras el cierre; máximo una entrada por símbolo y día UTC;
- BTCUSDT discovery decide la pantalla; ETHUSDT `LOCKED_PARAMETERS_FROM_BTC` (parámetros idénticos);
- B5.1 se formuló DESPUÉS de observar B5: un PASS TRAIN no es evidencia independiente y exigiría OOS estricta;
- consumo campaña B5.1 `1/3`; familia MICROSTRUCTURE_FLOW_EXHAUSTION `1/1`; cero retuning; VALIDATION/TEST sellados.

## Resultados por escenario

| Símbolo/escenario | Señales | Entradas | Días | Bruto | Fees | Slippage | Funding | Neto | Equity | MaxDD | Turnover |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT/BASE | 91 | 66 | 66 | 0.029228480277123147291035222 | 0.066 | 0.0132 | 0.00004425 | -0.0491284366521496366969957825 | 0.9508715633478503633030042175 | 0.0654933792473412943574480671 | 132 |
| BTCUSDT/ADVERSE | 91 | 66 | 66 | 0.029228480277123147291035222 | 0.066 | 0.0396 | 0.00004425 | -0.0739185563881040711133134829 | 0.9260814436118959288866865171 | 0.0880356055567557396790361845 | 132 |
| BTCUSDT/STRESS | 91 | 66 | 66 | 0.029228480277123147291035222 | 0.066 | 0.1056 | 0.00004425 | -0.1331230821913735212257676335 | 0.8668769178086264787742323665 | 0.1436585286014894565709533085 | 132 |
| ETHUSDT/BASE | 98 | 74 | 74 | -0.0520090606049978244362488533 | 0.074 | 0.0296 | -0.00010963 | -0.145197637512110049751566896 | 0.854802362487889950248433104 | 0.1475731358060876985692107791 | 148 |
| ETHUSDT/ADVERSE | 98 | 74 | 74 | -0.0520090606049978244362488533 | 0.074 | 0.074 | -0.00010963 | -0.1823607208395217374422353285 | 0.8176392791604782625577646715 | 0.1841437074051878285270394906 | 148 |
| ETHUSDT/STRESS | 98 | 74 | 74 | -0.0520090606049978244362488533 | 0.074 | 0.1776 | -0.00010963 | -0.2629505989858239167644019325 | 0.7370494010141760832355980675 | 0.2635272686891625453056222575 | 148 |

## Pantalla, cobertura y controles

- pantalla predefinida BTC: **TRAIN_SCREEN_FAIL**; STRESS solo diagnóstico; ETH locked no decide;
- actividad BTC: 66 entradas (de 91 señales) en 66 días UTC; turnover 132; holding medio/máximo 2/2;
- BTC bloqueos de entrada: coverage 0, límite diario 23, cooldown 0;
- actividad ETH: 74 entradas (de 98 señales) en 74 días UTC; turnover 148; holding medio/máximo 2/2;
- BTC coverage: 16040 barras limpias / 88 bloqueadas; DATA_QUALITY_EXIT 0; peor base_gap 0.0984614464049306;
- ETH coverage: 16059 limpias / 69 bloqueadas; DATA_QUALITY_EXIT 0;
- overnight, infracciones técnicas y consumo OOS: 0/0/0;
- candidate manifest SHA-256: `2dcfb1981dad08da98b57c4351f83dea5521f99f7cdd291a12f4fa420a56d216`.

Un PASS solo permitiría proponer un acto humano posterior con VALIDATION OOS estricta; no abre VALIDATION ni constituye evidencia independiente (B5.1 se formuló tras observar B5).
FAIL o actividad insuficiente dejan la campaña B5.1 en 1/3 sin ejecutar automáticamente el candidato 2.
B6, testnet, shadow, live, trading y dinero real siguen bloqueados.
