# Autorización humana limitada del gate G5

**Estado:** HUMAN_GATE_AUTHORIZATION_RECORD
**Canónico para:** registro del acto humano que abre G5 y de su alcance exacto
**Autoridad:** USER (mandato explícito recibido 2026-07-15 UTC)
**Sustituye:** ninguno
**Última revisión:** 2026-07-15
**No contiene:** resultados, señales, cierre de G5 ni autorización de G6

## Registro del acto

| Campo | Valor |
|---|---|
| **Autoridad:** | USER |
| Fecha de registro UTC | 2026-07-15T21:33:00.4126800Z |
| Baseline autorizada | `2c4fb9d580340d5de4e7fd8b8a95c1d59ef9e05c` (merge PR #5, `main`) |
| Rama de trabajo | `gate/g5-selection-trial` |
| Frozen G2 verificado | `4164934b91fa0bd42ba8b1d7698cdd34b6f746b4c1aaece6e52c4ad6e5c1db3b` |
| Estado G3 requerido | `G3_CLOSED_G4_BLOCKED` (cerrado y auditado) |
| Estado G4 requerido | `G4_CLOSED_G5_BLOCKED` (cerrado y auditado) |
| Presupuesto de ensayos | exactamente **1** `selection_trial` (D-29); benchmark y escenarios dentro del mismo trial |

## Alcance autorizado

- Crear la rama G5 e implementar exactamente la estrategia congelada en
  `docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md` (TSMOM 90/30, banda `b(i,t)`,
  `sigma30`, pesos inversos a volatilidad, benchmark sin banda, escenarios D-30).
- Integrar la estrategia con el motor cerrado de G4 sin alterar su semántica contable.
- Usar exclusivamente el dataset cerrado y auditado de G3
  (`g3run-2026-07-15-376ec39840`, cutoff `2026-07-15T16:00:00Z`, hash lógico
  `e128b8b9968d73b3d689fea4b026b761fcdadc3f608ca492731a6bd5dfa0f2fe`, venue `binance_usdm`).
- Materializar las particiones preinscritas 60/20/20 (D-28) desde timestamps,
  sin mirar retornos, y mantener bloqueadas las no autorizadas.
- **Partición autorizada para G5: development (60 %).** Particiones bloqueadas:
  validation (20 %) y test final (20 %); el test permanece `test_final_locked=true`
  hasta el acto humano único de G6.
- Reservar y ejecutar como máximo una evaluación económica válida (N=1), con
  benchmark preinscrito y escenarios base/adverso/stress dentro del mismo trial.
- Generar resultados y clasificación POSITIVE/NEGATIVE/INCONCLUSIVE conforme al
  protocolo congelado; verificaciones read-only posteriores; evidencia y
  documentación; publicar la rama y crear PR para auditoría independiente.

## Condición de parada vinculante (del propio mandato)

El constructor MUST detenerse **antes de consumir** el `selection_trial` ante:
contradicción científica no resuelta; ambigüedad material del protocolo congelado;
fallo de hashes/manifests; datos G3 incompletos o corruptos; G4 no cerrado;
imposibilidad de bloquear particiones; riesgo de leakage; irreproducibilidad del
motor; **falta de una fuente point-in-time requerida**; o cualquier violación de
gate. En ese caso el estado final MUST ser `G5_BLOCKED_BEFORE_SELECTION_TRIAL`
sin consumir N=1.

## No autorizado (MUST NOT)

Cambiar estrategia/parámetros/horizontes/universo/frecuencia/benchmark/criterios;
cambiar costos tras observar resultados; ejecutar más de un `selection_trial`;
abrir validation; abrir el test final; ejecutar G6; testnet; órdenes; endpoints
privados; credenciales; dinero real; live; cerrar formalmente G5 sin auditoría
independiente; fusionar el PR; autorizar G6 o crear rama G6.

## Estado final esperado

`G5_READY_FOR_FINAL_AUDIT_G6_BLOCKED` si el trial se ejecuta válidamente, o
`G5_BLOCKED_BEFORE_SELECTION_TRIAL` si una condición de parada real lo impide.
La fuente vinculante legible por máquina es [`../G5_STATUS.json`](../G5_STATUS.json).
Este registro no cierra G5, no autoriza G6 y no abre validation ni test final.
