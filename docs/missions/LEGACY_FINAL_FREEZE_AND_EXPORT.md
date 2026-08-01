# LEGACY-FINAL-01 — Freeze, Export and Archive

## Propósito

Cerrar `crypto-futures-quant-lab` como laboratorio histórico y extraer únicamente el conocimiento, evidencia, datos referenciados y contratos operativos necesarios para iniciar `crypto-futures-autonomous-alpha`.

Esta misión **no** busca:

- encontrar una estrategia rentable;
- reparar completamente B33;
- iniciar otra campaña;
- reorganizar todo el repositorio;
- producir documentación extensa;
- convertir el cierre en una auditoría académica.

El objetivo es preservar lo valioso sin heredar complejidad, defectos económicos ni burocracia.

---

## Resultado esperado

Al terminar, el repositorio legado debe quedar:

- científicamente clasificado;
- técnicamente congelado;
- sin procesos de campañas activos;
- sin secretos añadidos;
- marcado como archivo histórico;
- con un paquete mínimo de exportación;
- con B33 inventariado para reproducción futura;
- con una nota compacta en Obsidian;
- cerrado mediante flujo Git seguro.

No debe abrirse automáticamente ninguna misión nueva.

---

## Estado económico que debe quedar explícito

Registrar sin reinterpretación:

```text
profitable_strategy_demonstrated = false
```

Clasificación mínima:

### B27
- Estado: `NO_PASS`
- Muestra incompleta.
- Reconciliación fallida.
- Collector y shadow detenidos.
- No continuar recolección.

### B31
- Estado: `NO_PASS`
- Gross aproximado: `+3.383 USDT`
- Net aproximado: `-7.197 USDT`
- Adverse aproximado: `-28.477 USDT`
- Profit factor aproximado: `0.899`

### B32
- Estado: `NO_PASS`
- `1,600` trials.
- `636` supervivientes.
- `10` finalistas.
- Cero candidatos elegibles.
- CONFIRMATION no abierta.

### B33
- Estado: `INCONCLUSIVE_REPLAY_DEFECTS`
- No tratar como PASS.
- No tratar como prueba definitiva de NO_PASS.
- Debe reproducirse sin retuning en un motor nuevo.

Defectos conocidos de B33:

- latencia declarada pero no aplicada correctamente;
- posible doble contabilización de spread, slippage e impacto;
- dudas sobre orden temporal del funding;
- forced close;
- controles nulos;
- manifests;
- causalidad;
- accounting.

No cambiar resultados para hacerlos parecer mejores o peores.

---

## Autoridad y autonomía

Codex puede:

- inspeccionar el repositorio;
- clasificar artefactos;
- crear la exportación mínima;
- hacer correcciones documentales pequeñas;
- crear rama;
- hacer commits;
- push;
- abrir PR;
- revisar;
- mergear;
- crear tag final;
- actualizar `main`;
- limpiar únicamente su rama temporal cuando sea seguro.

Codex no puede:

- ejecutar nuevos trials;
- investigar alpha;
- reparar B33 dentro del repositorio legado;
- retunear candidatos;
- borrar datasets;
- borrar ramas históricas;
- usar `git clean`;
- ejecutar resets destructivos;
- reescribir historial;
- copiar el replay antiguo al proyecto nuevo;
- usar credenciales;
- activar Demo;
- conectar mainnet;
- enviar órdenes;
- añadir datasets grandes a Git;
- eliminar evidencia.

Ante riesgo irreversible, detener solo la acción destructiva y reportar el bloqueo exacto.

---

## Disciplina de contexto y Obsidian

Obsidian es el segundo cerebro y memoria externa persistente del proyecto.

Usarlo para:

- índices compactos;
- decisiones durables;
- procedencia;
- enlaces a artefactos;
- resumen final del laboratorio;
- reanudación futura con pocos tokens.

No usarlo para:

- copiar logs completos;
- duplicar código;
- duplicar datasets;
- crear documentación narrativa extensa;
- repetir información ya almacenada como JSON, Parquet o manifests.

Ruta actual de la bóveda/repositorio:

```text
C:\Users\israe\Desktop\Trading
```

Orden de lectura recomendado:

1. `AGENTS.md` o `CLAUDE.md`, según exista.
2. `docs/START_HERE.md`.
3. `docs/NEXT_MISSION.md`, si existe.
4. Esta misión.
5. `01_KNOWLEDGE/INDEX.md`.
6. Búsquedas focales con `rg`.
7. Manifests e índices relevantes.

No releer todo el repositorio.

No usar subagentes por defecto.

---

## Fase 0 — Preflight seguro

Determinar y registrar:

- ruta real del repositorio;
- rama actual;
- `HEAD`;
- `origin/main`;
- divergencia local/remota;
- working tree;
- archivos modificados;
- archivos no rastreados;
- worktrees;
- ramas relevantes;
- PR relevantes;
- tags relevantes;
- procesos de campañas activos;
- rutas externas de datos;
- archivos grandes;
- presencia de archivos sensibles por nombre;
- posibles secretos rastreados.

No mostrar valores de secretos.

No ejecutar `pull`, `reset`, `clean`, checkout destructivo ni merge hasta clasificar el estado.

Si existen archivos no rastreados B32/B33 o cambios locales, preservarlos antes de tocar la base.

---

## Fase 1 — Rama de cierre

Crear:

```text
archive/legacy-final-freeze-export
```

Partir de la base técnicamente correcta sin perder cambios locales ni artefactos no rastreados.

No introducir correcciones económicas nuevas.

---

## Fase 2 — Exportación mínima

Crear:

```text
artifacts/legacy_final_export/
├── LEGACY_MANIFEST.json
├── DATA_POINTERS.json
├── KNOWN_ECONOMIC_FAILURES.md
├── RUNTIME_CONTRACTS.json
└── B33_FROZEN_BUNDLE/
    ├── manifest.json
    ├── candidates/
    ├── configs/
    └── checksums.json
```

No agregar datasets grandes a Git.

### `LEGACY_MANIFEST.json`

Incluir:

- repositorio;
- rama;
- commit;
- fecha de freeze;
- campañas relevantes;
- estado científico;
- commits relevantes;
- dataset IDs;
- hashes disponibles;
- rutas de datos;
- artefactos fundamentales;
- errores conocidos;
- `profitable_strategy_demonstrated`;
- estado del runtime;
- advertencias de reproducibilidad.

### `DATA_POINTERS.json`

Incluir cuando sea verificable:

- dataset ID;
- ruta externa;
- formato;
- esquema;
- frecuencia;
- timezone;
- universo;
- cobertura;
- checksum;
- campaña que lo utiliza;
- gaps conocidos;
- defectos conocidos;
- estado de disponibilidad.

No copiar datos.

### `KNOWN_ECONOMIC_FAILURES.md`

Debe ser corto y factual.

Registrar solo defectos que el nuevo proyecto debe evitar:

- causalidad;
- latencia;
- doble conteo;
- funding;
- fills;
- forced close;
- stops;
- splits;
- controles;
- accounting;
- selección del menos negativo;
- discrepancias confirmadas.

No escribir una historia completa del proyecto.

### `RUNTIME_CONTRACTS.json`

Preservar conocimiento contractual reusable:

- intents;
- `IntentResolver`;
- `PositionBook`;
- señal ausente = HOLD;
- `entry_targets`;
- `reduceOnly`;
- stops;
- reconciliación;
- ledger;
- exactly-once;
- recuperación tras reinicio;
- partial realizations;
- protección de órdenes;
- cierre exacto;
- aislamiento;
- autoridad de lifecycle.

No copiar el runtime completo.

---

## Fase 3 — B33 Frozen Bundle

Determinar si los mismos 12 finalistas B33 pueden reproducirse sin inventar información.

Clasificar cada componente como:

- `AVAILABLE`
- `RECONSTRUCTIBLE_WITHOUT_RETUNING`
- `MISSING`
- `AMBIGUOUS`

Inventariar:

- los 12 candidatos exactos;
- candidate hashes;
- configuraciones;
- features;
- thresholds;
- señales;
- entradas;
- salidas;
- horizonte;
- universo;
- seeds;
- splits;
- dataset;
- data hashes;
- costos declarados;
- reglas necesarias;
- resultados históricos como referencia no autoritativa.

Prohibido:

- retuning;
- sustituir candidatos;
- cambiar thresholds;
- cambiar features;
- cambiar universo;
- cambiar horizonte;
- cambiar splits;
- retirar periodos adversos;
- reconstruir ambigüedades mediante suposición;
- usar resultados históricos como verdad económica.

Si falta algo esencial, registrarlo con precisión.

No reparar B33 dentro del repositorio legado.

---

## Fase 4 — Nota compacta en Obsidian

Crear únicamente:

```text
01_KNOWLEDGE/PROJECTS/crypto-futures-quant-lab/LEGACY_FINAL_STATE.md
```

Debe contener:

- estado final;
- `profitable_strategy_demonstrated = false`;
- clasificación de B27, B31, B32 y B33;
- ubicación del export;
- ubicación de datos;
- defectos económicos principales;
- qué puede reutilizarse;
- qué no debe copiarse;
- enlace hacia `crypto-futures-autonomous-alpha`;
- commit final;
- tag final.

Actualizar solo el índice mínimo necesario para encontrar la nota.

La nota debe permitir retomar el contexto sin releer el laboratorio completo.

---

## Fase 5 — Marcar el laboratorio como archivo histórico

Agregar al inicio del README una advertencia breve:

```text
ARCHIVED LABORATORY

This repository preserves historical evidence, NO_PASS results,
datasets and reusable runtime knowledge.

It is not the active alpha-research repository.

New research continues in crypto-futures-autonomous-alpha.
```

No reescribir el README completo.

---

## Fase 6 — Validaciones

Validar:

- JSON parseable;
- checksums consistentes;
- rutas existentes o marcadas como ausentes;
- exactamente 12 candidatos B33 o bloqueo documentado;
- ningún dataset grande añadido a Git;
- ningún secreto añadido;
- ninguna nueva estrategia;
- ningún cambio de resultado económico;
- ningún proceso de campaña activo;
- working tree limpio al finalizar;
- exportación localizable desde Obsidian.

Usar pruebas focales durante el trabajo.

Ejecutar suite amplia solo al final y únicamente si es relevante y viable.

Separar fallos ambientales preexistentes de regresiones introducidas.

---

## Fase 7 — Flujo Git completo

Codex debe gestionar:

- rama;
- commits;
- push;
- PR;
- revisión propia;
- checks;
- merge;
- actualización de `main`;
- tag final;
- push del tag;
- limpieza segura de su rama temporal.

Tag esperado:

```text
legacy-final-freeze-2026-07-31
```

Completar merge y tag automáticamente solo cuando:

- no exista riesgo de pérdida;
- los artefactos sean consistentes;
- no haya secretos;
- no se hayan añadido datos grandes;
- las validaciones focales pasen;
- el estado científico sea fiel.

Si no puede completarse, dejar rama y PR intactos y reportar el bloqueo exacto.

No borrar ramas históricas.

---

## Criterios de aceptación

La misión es `PASS` cuando:

- el estado Git quedó conocido;
- B27, B31, B32 y B33 quedaron clasificados;
- `profitable_strategy_demonstrated = false`;
- existe `LEGACY_MANIFEST.json`;
- existe `DATA_POINTERS.json`;
- existe `KNOWN_ECONOMIC_FAILURES.md`;
- existe `RUNTIME_CONTRACTS.json`;
- existe `B33_FROZEN_BUNDLE`;
- los 12 finalistas están disponibles o sus ausencias están registradas;
- no se copiaron datasets;
- no se investigó alpha;
- no se alteraron resultados;
- Obsidian contiene una nota compacta;
- el repositorio está marcado como archivo;
- Git quedó cerrado mediante PR y tag, o existe un bloqueo concreto.

Estados permitidos:

- `PASS`
- `BLOCKED_BY_MISSING_LEGACY_ARTIFACTS`
- `BLOCKED_BY_GIT_STATE`
- `BLOCKED_BY_SECRET_RISK`
- `FAIL`

No usar `NO_PASS` para el cierre técnico del repositorio.

---

## Reporte final

Entregar un reporte corto con:

- resultado;
- rama;
- commit;
- PR;
- merge commit;
- tag;
- estado de `main`;
- archivos creados;
- tamaño agregado a Git;
- estado de campañas;
- estado de B33;
- artefactos faltantes;
- datos preservados;
- validaciones;
- riesgos pendientes;
- confirmación de que no se inició investigación nueva.

No crear automáticamente la misión del proyecto nuevo.
