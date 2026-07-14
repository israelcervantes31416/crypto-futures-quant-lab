# Protocolo de cambio científico o de especificación

**Estado:** ACTIVE_CANONICAL
**Canónico para:** gobernar cambios a ciencia, decisiones y contratos técnicos
**Autoridad:** AGENTS, DECISIONS, OPEN_DECISIONS y gates
**Última revisión:** 2026-07-14
**Sustituye:** procedimientos dispersos de revisión/remediación
**No contiene:** autorización de gates ni decisiones científicas

## Entradas obligatorias

Objetivo, alcance/fuera de alcance, documentos canónicos afectados, IDs D/O/requisitos, evidencia, autoridad humana disponible y validaciones previstas. Si falta una decisión humana que cambia el resultado, detenerse.

## Flujo

1. Leer `../DOCS_INDEX.md`, `../core/CURRENT_STATE.md` y solo la ruta temática.
2. Verificar gate y prohibiciones; registrar invariantes que MUST permanecer.
3. Identificar fuente canónica única. Un cambio normativo MUST ocurrir allí; consumidores solo actualizan enlaces.
4. Clasificar cada afirmación y comprobar cobertura en `../theory/EVIDENCE_MAP.md`.
5. Si cambia una decisión ratificada, exigir ADR humano. D-20/D-21/D-22 se comparan con `g1-ratified`.
6. Asignar/actualizar IDs de requisito y pruebas en `../specs/TEST_STRATEGY.md`.
7. Actualizar metadata, `../CANONICAL_DOCS.json`, enlaces y linaje.
8. Ejecutar pruebas/validadores y revisar diff adversarialmente.

## Salidas

Diff acotado; tabla decisión/evidencia/requisito/prueba; validaciones exactas; riesgos/limitaciones; estado Git. MUST NOT ratificar O-xx, congelar G2, autorizar gates o generar resultados.

## Criterio de terminado

Una autoridad por tema, cero contradicciones activas, links válidos, requisito verificable, tests aceptables, gates intactos y árbol preparado para commit.
