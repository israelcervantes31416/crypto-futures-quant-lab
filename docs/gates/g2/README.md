# Paquete de preinscripción G2

**Estado:** ACTIVE_CANONICAL
**Canónico para:** proceso, artefactos y separación ratificación/freeze/autorización G3
**Autoridad:** máquina de estados G2 y actos humanos requeridos
**Última revisión:** 2026-07-14
**Sustituye:** `docs/preregistration/README.md`
**No contiene:** decisiones O-xx resueltas, artefacto frozen, manifest final ni autorización G3

**Estado:** `G2_READY_FOR_HUMAN_RATIFICATION` · **G2 NO ABIERTO** · **G3 BLOQUEADO**.

Este directorio separa cuatro actos que no deben confundirse:

1. **Preparar:** completar propuestas y campos sin observar resultados.
2. **Ratificar:** el usuario decide O-06/O-07/O-08/O-10/O-11/O-12/O-13/O-14 y deja constancia explícita.
3. **Congelar:** después de ratificar, se crea una copia versionada inmutable y se calcula SHA-256 sobre sus bytes exactos.
4. **Autorizar G3:** acto humano posterior, explícito y separado. Ratificar o congelar G2 nunca desbloquea G3 automáticamente.

## Artefactos

- `G2_PREREGISTRATION_TEMPLATE.md`: plantilla editable prellenada con una propuesta integral; conserva los campos del acto humano en `PENDING_HUMAN_RATIFICATION` y nunca es el artefacto final congelado.
- `G2_DECISION_PACKET.md`: auditoría de fuentes, alternativas, propuesta operacional, riesgos y texto único de ratificación; no resuelve ninguna O-xx.
- `G2_PREREGISTRATION_STATUS.json`: estado legible por máquina. Mientras no exista ratificación humana, `ratified=false`, `frozen=false` y los campos de hash son `null`.
- `frozen/G2_PREREGISTRATION_v1.0.md` y `frozen/G2_PREREGISTRATION_v1.0.sha256`: rutas futuras de ejemplo para una copia y manifest versionados. **No existen todavía**. Cada versión posterior usa un nombre nuevo; ningún manifest se sobrescribe.

## Mecanismo de hash

El CLI usa solo la biblioteca estándar, acepta únicamente rutas relativas al repositorio y hashea bytes exactos:

```powershell
python .\bibliografia\hash_preregistration.py generate docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md --output docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.sha256
python .\bibliografia\hash_preregistration.py verify docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.sha256
```

El primer comando solo debe ejecutarse **después** de ratificación humana documentada, creación de la copia versionada y actualización coherente del JSON. El formato del manifest es una única línea: `sha256_en_minúsculas`, dos espacios y ruta POSIX relativa. El CLI falla si el output ya existe y no ofrece `--force`. Cualquier modificación de bytes, incluso encoding, saltos de línea o espacios, invalida la verificación.

El SHA-256 se almacena exclusivamente en el manifest y el JSON. Nunca se incrusta el digest ni un commit autorreferencial dentro del documento cuyos bytes se hashean.

## Regla de gate

La presencia del paquete no abre G2. La máquina de estados distingue draft, ratificación pendiente de freeze, freeze con G3 bloqueado y autorización separada de G3. Solo `G2_CLOSED_G3_AUTHORIZED`, respaldado por un registro humano externo, permite `next_allowed_gate="G3"`. El estado real continúa en draft: `ratified=false`, `frozen=false`, `g3_transition_authorized=false`, `g3_blocked=true` y `next_allowed_gate=null`.
