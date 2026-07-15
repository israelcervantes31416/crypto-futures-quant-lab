# Paquete de preinscripción G2

**Estado:** ACTIVE_CANONICAL
**Canónico para:** proceso, artefactos y separación ratificación/freeze/autorización G3
**Autoridad:** máquina de estados G2 y actos humanos requeridos
**Última revisión:** 2026-07-14
**Sustituye:** `docs/preregistration/README.md`
**No contiene:** artefacto frozen, manifest final ni autorización G3

**Estado:** `G2_RATIFIED_PENDING_FREEZE` · **SIN FREEZE** · **G3 BLOQUEADO**.

Este directorio separa cuatro actos que no deben confundirse:

1. **Preparar:** completado sin observar resultados.
2. **Ratificar:** completado por el usuario para O-06/O-07/O-08/O-10/O-11/O-12/O-13/O-14; registrado en D-23…D-30.
3. **Congelar:** pendiente; requiere un acto separado que promueva una copia versionada inmutable y calcule SHA-256 sobre sus bytes exactos.
4. **Autorizar G3:** acto humano posterior, explícito y separado. Ratificar o congelar G2 nunca desbloquea G3 automáticamente.

## Artefactos

- `G2_PREREGISTRATION_TEMPLATE.md`: protocolo ratificado editable hasta el freeze; nunca es el artefacto final congelado.
- `G2_DECISION_PACKET.md`: auditoría de fuentes, alternativas, protocolo operacional, riesgos y texto emitido de ratificación.
- `ratifications/G2_RATIFICATION_2026-07-15.md`: registro externo del acto humano.
- `candidate/G2_PREREGISTRATION_v1.0.md`: copia versionada candidata; no está frozen y no tiene hash.
- `G2_PREREGISTRATION_STATUS.json`: estado legible por máquina, con `ratified=true`, `frozen=false` y campos de hash `null`.
- `frozen/G2_PREREGISTRATION_v1.0.md` y `frozen/G2_PREREGISTRATION_v1.0.sha256`: rutas futuras de ejemplo para una copia y manifest versionados. **No existen todavía**. Cada versión posterior usa un nombre nuevo; ningún manifest se sobrescribe.

## Mecanismo de hash

El CLI usa solo la biblioteca estándar, acepta únicamente rutas relativas al repositorio y hashea bytes exactos:

```powershell
python .\bibliografia\hash_preregistration.py generate docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md --output docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.sha256
python .\bibliografia\hash_preregistration.py verify docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.sha256
```

El primer comando solo debe ejecutarse **después** de un acto humano separado de freeze y de promover la copia candidata a una ruta `frozen/` nueva. El formato del manifest es una única línea: `sha256_en_minúsculas`, dos espacios y ruta POSIX relativa. El CLI falla si el output ya existe y no ofrece `--force`. Cualquier modificación de bytes, incluso encoding, saltos de línea o espacios, invalida la verificación.

El SHA-256 se almacena exclusivamente en el manifest y el JSON. Nunca se incrusta el digest ni un commit autorreferencial dentro del documento cuyos bytes se hashean.

## Regla de gate

La máquina de estados distingue draft, ratificación pendiente de freeze, freeze con G3 bloqueado y autorización separada de G3. Solo `G2_CLOSED_G3_AUTHORIZED`, respaldado por un registro humano externo posterior, permite `next_allowed_gate="G3"`. Estado real: `ratified=true`, `frozen=false`, `g3_transition_authorized=false`, `g3_blocked=true` y `next_allowed_gate=null`.
