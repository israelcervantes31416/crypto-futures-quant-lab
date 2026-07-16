# Paquete de preinscripción G2

**Estado:** ACTIVE_CANONICAL
**Canónico para:** proceso, artefactos y separación ratificación/freeze/autorización G3
**Autoridad:** máquina de estados G2 y actos humanos requeridos
**Última revisión:** 2026-07-16
**Sustituye:** `docs/preregistration/README.md`
**No contiene:** resultados, autorización G4 ni permisos de trading

**Estado:** `G2_CLOSED_G3_AUTHORIZED` · **FREEZE v1.0 VERIFICADO** · **G3 READ-ONLY AUTORIZADO/NO INICIADO**.

Este directorio separa cuatro actos que no deben confundirse:

1. **Preparar:** completado sin observar resultados.
2. **Ratificar:** completado por el usuario para O-06/O-07/O-08/O-10/O-11/O-12/O-13/O-14; registrado en D-23…D-30.
3. **Congelar:** completado por acto humano A; v1.0 y su SHA-256 quedaron verificados.
4. **Autorizar G3:** completado mediante acto humano B posterior y separado; habilita solo fundación/adquisición read-only de datos.

## Artefactos

- `G2_PREREGISTRATION_TEMPLATE.md`: fuente editable pre-freeze sustituida como autoridad por la versión frozen.
- `G2_DECISION_PACKET.md`: auditoría de fuentes, alternativas, protocolo operacional, riesgos y texto emitido de ratificación.
- `ratifications/G2_RATIFICATION_2026-07-15.md`: registro externo del acto humano.
- `candidate/G2_PREREGISTRATION_v1.0.md`: fuente exacta autorizada para el freeze; se conserva para comprobar igualdad de bytes.
- `freezes/G2_FREEZE_2026-07-15.md`: registro del acto humano A y de la verificación.
- `authorizations/G3_AUTHORIZATION_2026-07-15.md`: registro posterior y separado del alcance read-only de G3.
- `G2_PREREGISTRATION_STATUS.json`: estado legible por máquina, schema 1.2, con G2 cerrado/frozen y G3 autorizado de forma controlada.
- `frozen/G2_PREREGISTRATION_v1.0.md` y `frozen/G2_PREREGISTRATION_v1.0.sha256`: protocolo inmutable y manifest externo. No se editan, normalizan ni sobrescriben.

## Mecanismo de hash

El CLI usa solo la biblioteca estándar, acepta únicamente rutas relativas al repositorio y hashea bytes exactos:

```powershell
python .\bibliografia\hash_preregistration.py generate docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.md --output docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.sha256
python .\bibliografia\hash_preregistration.py verify docs/gates/g2/frozen/G2_PREREGISTRATION_v1.0.sha256
```

El comando `generate` ya se ejecutó una vez bajo autoridad humana y no debe repetirse sobre v1.0. El formato del manifest es una única línea: `sha256_en_minúsculas`, dos espacios y ruta POSIX relativa. El CLI falla si el output ya existe y no ofrece `--force`. Cualquier modificación de bytes, incluso encoding, saltos de línea o espacios, invalida la verificación.

El SHA-256 se almacena exclusivamente en el manifest y el JSON. Nunca se incrusta el digest ni un commit autorreferencial dentro del documento cuyos bytes se hashean.

## V2 separada, ratificada y frozen

`candidates/v2/` conserva el draft y la deliberación que no modifican v1.
O-21 fue resuelta por D-34 y el acto USER está en
`ratifications/G2_V2_RATIFICATION_2026-07-16.md`/`.json`. La autoridad v2 es
`frozen/G2_PREREGISTRATION_v2.0.md`, verificada por
`frozen/G2_PREREGISTRATION_v2.0.sha256`; su estado machine-readable es
`G2_V2_RATIFIED_AND_FROZEN_PENDING_INDEPENDENT_AUDIT`. Ratificación, freeze,
auditoría independiente y eventual autorización del trial son actos separados
y secuenciales; solo los dos primeros están completos.

```powershell
python .\bibliografia\hash_preregistration.py verify docs/gates/g2/frozen/G2_PREREGISTRATION_v2.0.sha256
```

## Regla de gate

La máquina de estados distingue draft, ratificación pendiente de freeze, freeze con G3 bloqueado y autorización separada de G3. El registro humano posterior respalda ahora `G2_CLOSED_G3_AUTHORIZED`: `ratified=true`, `frozen=true`, `g3_transition_authorized=true`, `g3_blocked=false` y `next_allowed_gate="G3"`. Esto no autoriza G4, señales, backtests, test final, testnet, live ni dinero real.
