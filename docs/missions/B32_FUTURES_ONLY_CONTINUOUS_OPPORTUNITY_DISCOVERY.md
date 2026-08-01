---
title: "B32 — FUTURES-ONLY CONTINUOUS OPPORTUNITY DISCOVERY"
status: AUTHORIZED
project: crypto-futures-quant-lab
date: 2026-07-30
execution_mode: autonomous_end_to_end
---

# B32 — FUTURES-ONLY CONTINUOUS OPPORTUNITY DISCOVERY

## 1. Mandato

Construir y evaluar de extremo a extremo un único sistema cuantitativo de **futuros cripto** que opere 24/7, sin imponer de antemano que las operaciones duren minutos, horas o días.

El sistema debe decidir causalmente y de forma continua:

- cuándo abrir;
- qué símbolo operar;
- LONG, SHORT o FLAT;
- cuánto notional asumir;
- cuánto tiempo mantener;
- cuándo reducir;
- cuándo cerrar;
- cuándo revertir;
- cuándo abstenerse.

La misión es económica, no académica. Debe terminar con un candidato confirmado y shadow, o con un NO_PASS honesto y definitivo para las familias probadas.

No se permite detenerse en una opinión, plan, auditoría, revisión bibliográfica, framework genérico, dashboard o documento. La investigación, implementación, validación, integración, evidencia y Git forman una sola misión.

## 2. Objetivo económico

Encontrar un motor de alpha de futuros que demuestre, antes de apalancamiento comercial:

1. expectativa neta positiva;
2. PnL neto positivo bajo costos adversos;
3. profit factor mayor que 1;
4. estabilidad cronológica, por símbolo y por régimen;
5. drawdown y Expected Shortfall compatibles con supervivencia;
6. ausencia de dependencia material del mejor trade, día, semana, mes o símbolo;
7. fills causales y ejecutables;
8. viabilidad operativa 24/7;
9. capacidad de convertirse después en un producto rentable para señales, copy trading, licencias o plataformas de bots.

El objetivo no es maximizar el backtest bruto ni fabricar una curva espectacular mediante leverage.

## 3. Alcance comercial

El producto futuro será un solo motor de alpha con cuatro envolturas de riesgo:

- `MAX_LEVERAGE_2X`
- `MAX_LEVERAGE_3X`
- `MAX_LEVERAGE_5X`
- `MAX_LEVERAGE_10X`

Estas etiquetas son límites máximos, no leverage obligatorio. El sistema puede usar menos o permanecer FLAT. Ningún perfil se autoriza hasta que el mismo alpha sea rentable bajo exposición base y costos realistas.

La misión no construirá todavía marketplace, pagos, panel multiusuario, licencias, marketing ni SaaS. Primero debe existir edge verificable.

## 4. Restricciones no negociables

- Ejecución exclusivamente en futuros cripto.
- No abrir ni mantener posiciones spot.
- Datos spot pueden utilizarse únicamente como feature causal si demuestran valor incremental; nunca como pata operativa.
- LONG, SHORT y FLAT permitidos.
- Overnight permitido.
- No hay cierre diario obligatorio.
- No hay horizonte fijo obligatorio.
- No mainnet ni capital real.
- Demo requiere autorización humana explícita.
- No leverage para rescatar un edge negativo.
- No fills en el precio de la misma barra que produjo la señal.
- No selección de días extremos que distorsione la frecuencia natural.
- No promover al “menos malo” si todos los candidatos son negativos.
- No reabrir CONFIRMATION después de verla.
- No retuning silencioso del champion.
- No ocultar trials fallidos.
- No convertir la misión en un model zoo o campaña documental.

## 5. Estado heredado que debe respetarse

B31 terminó en `B31_ECONOMIC_NO_PASS_AFTER_AUTONOMOUS_SYNTHESIS`.

Lecciones obligatorias:

- B30 confundió una muestra extrema con momentum generalizable.
- La reversión extrema mostró gross edge, pero no economía neta robusta.
- Los fills de 15m que coincidían con el cierre de la barra de señal eran optimistas.
- Una familia negativa en SELECTION no puede avanzar a CONFIRMATION.
- Costos, MAE, stops y adverse selection deben evaluarse junto con alpha.
- El runtime técnico y la seguridad no sustituyen la rentabilidad.

B27.2R puede seguir en el checkout principal. Verificarlo solo en modo lectura. No actualizar, cambiar de rama, hacer pull ni modificar ese checkout mientras continúe activo. B32 no debe quedar bloqueado por B27.2R.

## 6. Inicio operativo

1. Leer, en orden:
   - `AGENTS.md`
   - `docs/START_HERE.md`
   - `docs/NEXT_MISSION.md`
   - esta misión completa
   - `01_KNOWLEDGE/INDEX.md`
2. Verificar en modo lectura:
   - estado de B27.2R;
   - `origin/main`;
   - ausencia de cambios no controlados.
3. Crear un worktree aislado:
   - rama: `b32/futures-only-continuous-opportunity`
   - ruta: `C:\Users\israe\OneDrive\Escritorio\Trading_B32`
4. Trabajar exclusivamente en ese worktree.
5. Completar el flujo Git, PR, merge y limpieza dentro de esta misma misión.

## 7. Opinión independiente primero, ejecución inmediata después

Antes de construir, formar una opinión científica y económica independiente sobre:

- qué mecanismos de alpha aún tienen sentido después de B1–B31;
- qué horizontes y universos reducen el peso relativo de costos;
- qué hipótesis anteriores deben descartarse definitivamente;
- qué familias ofrecen mejor posibilidad comercial en futuros.

Registrar esta opinión de forma breve y falsificable. Después ejecutar inmediatamente la recomendación. No pedir autorización intermedia y no detenerse en el plan.

## 8. Datos históricos

Usar agresivamente históricos para reducir tiempo prospectivo.

### 8.1 Reutilización

Priorizar datasets ya verificados, índices, manifiestos y loaders canónicos. No redescargar lo que ya existe y es válido.

### 8.2 Adquisición adicional

Adquirir datos públicos faltantes solo cuando cambien materialmente la respuesta:

- futuros perpetuos y/o fechados;
- barras 1m, 5m, 15m, 1h y/o diarias según la familia;
- funding histórico exacto;
- volumen, open interest, basis u otras variables disponibles causalmente;
- libro de órdenes solo si es necesario para modelar maker fills;
- variables externas únicamente si tienen timestamps de disponibilidad reproducibles.

Toda adquisición debe incluir:

- fuente;
- periodo;
- símbolo;
- resolución;
- checksum o hash;
- cobertura;
- gaps;
- duplicados;
- timezone;
- reglas de alineación;
- manifiesto reproducible.

### 8.3 Frecuencia natural

La muestra debe representar la frecuencia natural del mercado. No seleccionar días porque fueron extremos, rentables, volátiles o interesantes.

### 8.4 División cronológica

Antes de explorar resultados de CONFIRMATION, declarar y congelar:

- `DEVELOPMENT`
- `SELECTION`
- `CONFIRMATION`

CONFIRMATION debe ser cronológica, totalmente intacta y de una sola apertura. Si los splits sellados existentes no pueden utilizarse, crear un nuevo bloque prospectivamente congelado antes de entrenar, con hashes y reglas explícitas.

## 9. Auditoría focal de costos

Antes de seleccionar candidatos, verificar solamente la superficie económica crítica:

- fee tier base realista;
- maker y taker;
- fees por entrada, salida y resize;
- notional correcto;
- spread sin doble conteo;
- slippage causal;
- funding histórico con timestamp, signo y dirección correctos;
- partial fills;
- cancelaciones;
- stops;
- liquidación y margen;
- costo de oportunidad de órdenes no llenadas;
- latencia y primer precio ejecutable posterior.

Entregar escenarios:

- `BASE_COST`
- `ADVERSE_COST`
- `SEVERE_COST`

No usar un costo plano universal si el mercado, símbolo o volatilidad justifican variación.

## 10. Espacio de búsqueda permitido

Explorar como máximo cuatro familias económicas, no una colección ilimitada de indicadores.

### Familia A — Trend / breakout multihorizonte

- tendencias de horas a semanas;
- LONG y SHORT;
- persistencia;
- fuerza relativa;
- breakouts;
- volatilidad y cambio estructural;
- salida dinámica, no hold fijo obligatorio.

### Familia B — Cross-sectional long-short en futuros

- ranking causal de contratos líquidos;
- long de fortaleza y short de debilidad;
- control de beta y concentración;
- rebalanceo de baja rotación;
- pocas posiciones compatibles con capital pequeño;
- evaluación de neutralidad real, no nominal.

### Familia C — Relative value entre futuros

- pares o spreads entre contratos;
- BTC/ETH y relaciones cross-asset;
- perpetual frente a futuros fechados cuando existan;
- funding relativo;
- mean reversion o tendencia del spread;
- riesgo de ruptura de cointegración o relación.

### Familia D — Volatilidad y trayectoria condicional

- predicción de expansión/contracción;
- confirmación direccional posterior;
- path distribution;
- MFE/MAE;
- hitting times;
- duración del régimen;
- entrada solo cuando el movimiento capturable exceda costos y riesgo.

El agente puede descartar una familia rápidamente si su mecanismo no supera baselines o costos. No debe gastar cómputo en rescatar familias estructuralmente negativas.

## 11. Predicción requerida

No limitarse a una clasificación UP/DOWN.

Para cada símbolo, dirección y horizonte plausible, estimar causalmente cuando sea útil:

- retorno esperado;
- probabilidad de retorno positivo/negativo;
- cuantiles de retorno;
- volatilidad futura;
- MFE;
- MAE;
- probabilidad de TP antes de SL;
- tiempo hasta TP, SL o invalidación;
- duración esperada del régimen;
- funding esperado;
- costo esperado;
- Expected Shortfall;
- riesgo de liquidación;
- incertidumbre aleatoria, epistemológica y estructural.

La política puede usar modelos simples o complejos. La complejidad debe demostrar valor económico incremental.

## 12. Política 24/7 sin horizonte fijo

El sistema debe reevaluar continuamente el valor de cada acción:

- `OPEN_LONG`
- `OPEN_SHORT`
- `HOLD`
- `ADD`
- `REDUCE`
- `CLOSE`
- `REVERSE`
- `FLAT`

Una operación puede durar minutos, horas, días o semanas. La duración emerge de la persistencia del edge y del riesgo, no de una etiqueta preasignada.

Toda entrada requiere:

1. edge bruto suficiente;
2. neto base positivo;
3. neto adverso esperado positivo;
4. incertidumbre tolerable;
5. riesgo de cola aceptable;
6. ejecución viable;
7. posición agregada dentro de límites;
8. superioridad frente a permanecer FLAT.

Toda posición abierta debe reevaluarse con datos nuevos. La salida puede producirse por:

- agotamiento del edge;
- cambio de régimen;
- aumento de incertidumbre;
- deterioro de liquidez;
- funding antieconómico;
- objetivo alcanzado;
- stop protector;
- kill switch;
- oportunidad alternativa superior;
- invalidación estructural.

Siempre debe existir un stop catastrófico independiente del modelo.

## 13. Experimentación masiva sin autoengaño

Miles de pruebas están permitidas únicamente en DEVELOPMENT.

Mantener un `trial_registry` con:

- familia;
- hipótesis;
- features;
- parámetros;
- horizonte;
- símbolos;
- datos;
- seeds;
- número de trials;
- resultado bruto;
- costos;
- resultado neto;
- concentración;
- decisión.

Incluir controles nulos:

- entradas aleatorias con la misma frecuencia;
- dirección aleatoria;
- señales desplazadas;
- labels permutadas;
- features permutadas;
- señal invertida;
- mismo risk manager sin alpha.

Aplicar cuando proceda:

- Deflated Sharpe Ratio;
- Probability of Backtest Overfitting;
- White Reality Check o SPA;
- bootstrap agrupado por día/semana;
- corrección por múltiples comparaciones;
- leave-best-period-out;
- perturbaciones de costos y latencia.

El objetivo es estimar cuánto de la aparente superioridad proviene de haber competido contra muchos candidatos.

## 14. Baselines obligatorios

Comparar cada familia contra baselines causales y simples:

- FLAT;
- buy/short-and-hold cuando sea pertinente solo como benchmark, no como spot execution;
- trend simple de baja rotación;
- breakout simple;
- random entry con misma frecuencia y riesgo;
- fixed hold;
- salida simple con stop catastrófico;
- política sin capas avanzadas.

Una capa avanzada se conserva solo si mejora economía neta, estabilidad o riesgo fuera de muestra.

## 15. SELECTION floor obligatoria

Ningún candidato puede abrir CONFIRMATION salvo que cumpla todos los mínimos predeclarados en SELECTION:

- `adverse_cost_net_pnl > 0`
- `profit_factor > 1`
- `net_expectancy > 0`
- muestra mínima adecuada para su frecuencia;
- estabilidad cronológica;
- resultado no dependiente del mejor periodo;
- resultado defendible en más de un símbolo o con justificación explícita de especialización;
- drawdown y ES compatibles con supervivencia;
- riesgo de ruina aceptable;
- fills causales;
- sin violaciones de integridad.

Si ningún candidato cumple, terminar en NO_PASS. Nunca promover al mejor candidato negativo.

## 16. CONFIRMATION

Antes de abrir CONFIRMATION:

- congelar código;
- congelar parámetros;
- congelar features;
- congelar universo;
- congelar política de ejecución;
- congelar costos;
- congelar criterios de aceptación;
- registrar hashes.

Abrir CONFIRMATION una sola vez.

Después de abrirla:

- no retuning;
- no sustitución de parámetros;
- no cambio de universo;
- no reapertura;
- no redefinición de éxito;
- no selección retrospectiva de subperiodos.

Preservar resultados y trades antes del análisis causal.

## 17. Apalancamiento

El alpha se evalúa primero sin leverage de rescate, con notional base y riesgo controlado.

Solo si el candidato pasa CONFIRMATION:

1. derivar perfiles 2x, 3x, 5x y 10x;
2. simular margen, funding, fees, stops y liquidación;
3. recalcular drawdown, ES y riesgo de ruina;
4. permitir leverage dinámico inferior al máximo;
5. rechazar perfiles que no preserven supervivencia.

El perfil 10x no está garantizado. Si 10x convierte un candidato rentable en un producto con riesgo de ruina inaceptable, debe marcarse NO_ELIGIBLE.

Nunca usar leverage para transformar una expectativa negativa en una curva positiva.

## 18. Shadow y Demo

Si CONFIRMATION pasa:

- integrar el candidato con el runtime existente;
- ejecutar shadow 24/7;
- registrar decisiones, abstenciones, entradas, salidas, costos, stops, funding, PnL y salud del edge;
- mantener champion congelado;
- challengers separados;
- no autoeditar el champion.

Demo solo puede quedar en estado elegible y esperando autorización explícita. No activar mainnet ni capital real.

## 19. Monitor de salud del edge

Implementar o especificar estados:

- `HEALTHY`
- `WATCH`
- `DEGRADING`
- `STRUCTURAL_BREAK_SUSPECTED`
- `DISABLED`

El monitor puede:

- reducir riesgo;
- impedir nuevas entradas;
- cerrar de forma segura;
- dejar el bot FLAT.

No puede:

- retunear el champion;
- aumentar leverage para recuperar pérdidas;
- reactivar automáticamente después de una ruptura estructural;
- pasar a live.

## 20. Métricas económicas y comerciales

Reportar como mínimo:

- gross PnL;
- net PnL base, adverse y severe;
- profit factor;
- expectancy;
- Sharpe y Deflated Sharpe cuando sean interpretables;
- Sortino;
- max drawdown;
- Calmar;
- Expected Shortfall;
- risk of ruin;
- peor día, semana y mes;
- tiempo de recuperación;
- trades por mes;
- holding-time distribution;
- turnover;
- fees, spread, slippage y funding por separado;
- PnL por símbolo, dirección, régimen y horizonte realizado;
- leave-best-trade/day/week/month/symbol-out;
- capacidad estimada;
- capital mínimo operativo;
- compatibilidad con perfiles 2x, 3x, 5x y 10x.

No presentar métricas anualizadas engañosas cuando la muestra sea corta.

## 21. Entregables

Crear como mínimo:

- implementación del motor B32;
- adquisición/manifiesto de datos si aplica;
- trial registry;
- costos y ejecución;
- protocolo DEVELOPMENT/SELECTION/CONFIRMATION;
- resultados reproducibles;
- trade ledger;
- pruebas focales;
- `B32_RESULT.md`;
- `B32_FINAL_RESULT.json`;
- actualización mínima de conocimiento acumulado;
- actualización de `docs/NEXT_MISSION.md`;
- integración shadow si pasa;
- ficha comercial preliminar si pasa.

La documentación debe ser concisa, atribuible y útil. No duplicar canon innecesariamente.

## 22. Pruebas mínimas

Incluir pruebas que demuestren:

- no look-ahead;
- fill posterior a señal;
- timestamps correctos;
- funding correcto;
- fees sobre notional;
- spread no duplicado;
- daily/weekly boundaries correctos cuando apliquen;
- posiciones LONG/SHORT/FLAT;
- partial close y reverse seguros;
- stop catastrófico;
- veto de riesgo;
- selection floor;
- confirmación single-use;
- champion congelado;
- perfiles de leverage sin cambiar el alpha;
- no mainnet;
- reinicio y reconciliación compatibles con runtime.

## 23. Git y cierre

Completar:

- worktree aislado;
- rama autorizada;
- commits claros;
- pruebas focales;
- validadores canónicos;
- auditoría de secretos;
- diff controlado;
- PR;
- revisión;
- merge;
- eliminación de rama y worktree;
- checkout principal intacto si B27.2R sigue activo.

No dejar cambios sin versionar ni PR abierto sin decisión.

## 24. Estados terminales autorizados

Terminar exactamente en uno:

- `B32_CONFIRMED_AND_SHADOW_RUNNING`
- `B32_CONFIRMED_SHADOW_BLOCKED`
- `B32_DEMO_ELIGIBLE_AWAITING_AUTHORIZATION`
- `B32_ECONOMIC_NO_PASS_AFTER_HORIZON_AGNOSTIC_SEARCH`
- `B32_BLOCKED_BY_REQUIRED_DATA_OR_COMPUTE`

No inventar estados intermedios como resultado final.

## 25. Criterio final de honestidad

La misión es exitosa si descubre un candidato económicamente defendible o si elimina honestamente familias que parecían prometedoras pero no sobreviven costos, selección y confirmación.

No se permite fabricar éxito mediante:

- leverage;
- fills imposibles;
- selección retrospectiva;
- reapertura de confirmación;
- cambio de objetivo;
- concentración oculta;
- exclusión del peor periodo;
- costo subestimado;
- promoción del menos malo.

El resultado debe poder sostenerse ante un cliente, una plataforma, un operador y capital real futuro.
