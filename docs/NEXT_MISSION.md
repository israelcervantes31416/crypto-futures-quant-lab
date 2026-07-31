# Siguiente misión

**Estado:** B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS
**Mandato ejecutado:** USER 2026-07-30, Claude Code como científico jefe
**Misión terminal:**
[`missions/B31_CHIEF_SCIENTIST_AUTONOMOUS_FINAL_BOT_SYNTHESIS.md`](missions/B31_CHIEF_SCIENTIST_AUTONOMOUS_FINAL_BOT_SYNTHESIS.md)
**Resultado:** [`missions/B31_RESULT.md`](missions/B31_RESULT.md)
**Operación prospectiva que continúa sin cambios:**
[`missions/B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR.md`](missions/B27_2R_PROSPECTIVE_SHADOW_INTEGRITY_REPAIR.md)

## Resultado y alcance permitido

B31 sintetizó B1–B30, formó una tesis propia y la ejecutó hasta confirmación
congelada. Terminó `B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS`. No existe
candidato final, freeze promovido, shadow B31 ni elegibilidad Demo.

Lo que queda establecido y no debe re-litigarse:

- La volatilidad se predice bien; la dirección no. Por paro opcional, barreras y
  stopping no pueden crear borde sobre un martingala.
- El momentum condicionado por volatilidad de B30 fue un artefacto del muestreo
  por extremos de retorno mensual; con 1,706 días independientes el signo se
  invierte (−13.70 bps, t=−4.03 a 4h en el decil superior).
- La reversión condicionada por volatilidad es real en bruto y aun así
  insuficiente: +20.81 bps contra 18.26 bps de costo, exigiendo −274 bps de
  excursión adversa media. El stop que protege 250 USDT destruye el borde.
- El cuello de botella no es señal, datos, duración de régimen ni potencia
  estadística: es **costo contra excursión**.

## Defecto de proceso a corregir en cualquier misión futura

El contrato B31 declaró un *criterio* de selección pero no un *piso*: los seis
candidatos tuvieron neto adverso negativo en selección y aun así uno pasó a
confirmación, elegido sobre 17 trades. Una misión futura MUST exigir un resultado
positivo en el bloque de selección antes de gastar confirmación.

## Sigue prohibido

- nuevas corridas TRAIN, tuning, familias o candidatos sin mandato USER;
- abrir VALIDATION, TEST u OOS;
- reabrir la confirmación B31 2024 o construir una segunda confirmación final
  sobre la misma historia;
- iniciar shadow o Demo de B29, B30 o B31;
- mainnet autenticado, órdenes, dinero real, margen o apalancamiento;
- usar resultados prospectivos B27.2R para selección retrospectiva;
- reintroducir el momentum condicionado por volatilidad o el muestreo por
  extremos de régimen como diseño de desarrollo.

## Próxima autoridad humana

No hay una nueva misión económica autorizada. La única dirección que B31 dejó
abierta y no pudo probar es **ejecución con órdenes límite** en lugar de mercado:
una estrategia de reversión quiere colocarse dentro del spread, lo que cambiaría
el término de costo dominante. Requiere datos de libro o de cola de órdenes para
estimar probabilidad de ejecución, y un mandato USER explícito. Fabricar esa
probabilidad sería exactamente el fill optimista que B31 eliminó.

## Operación B31

```powershell
python -m b31final status
```
