# Paquete de preinscripción G2

**Estado:** `G2_READY_FOR_HUMAN_RATIFICATION` · **G2 NO ABIERTO** · **G3 BLOQUEADO**.

Este directorio separa tres actos que no deben confundirse:

1. **Preparar:** completar propuestas y campos sin observar resultados.
2. **Ratificar:** el usuario decide O-06/O-07/O-08/O-10/O-11/O-12/O-13/O-14 y deja constancia explícita.
3. **Congelar:** después de ratificar, se calcula SHA-256 sobre los bytes exactos de la plantilla y se registra el manifest final.

## Artefactos

- `G2_PREREGISTRATION_TEMPLATE.md`: plantilla formal todavía vacía en los campos decisorios.
- `G2_DECISION_PACKET.md`: alternativas, recomendación razonada y consecuencias; no resuelve ninguna O-xx.
- `G2_PREREGISTRATION_STATUS.json`: estado legible por máquina. Mientras no exista ratificación humana, `ratified=false`, `frozen=false` y los campos de hash son `null`.
- `G2_PREREGISTRATION_FROZEN.sha256`: nombre reservado para el manifest final. **No existe todavía** porque generar un hash final ahora simularía una congelación no ratificada.

## Mecanismo de hash

El CLI usa solo la biblioteca estándar, acepta únicamente rutas relativas al repositorio y hashea bytes exactos:

```powershell
python .\bibliografia\hash_preregistration.py generate docs/preregistration/G2_PREREGISTRATION_TEMPLATE.md --output docs/preregistration/G2_PREREGISTRATION_FROZEN.sha256
python .\bibliografia\hash_preregistration.py verify docs/preregistration/G2_PREREGISTRATION_FROZEN.sha256
```

El primer comando solo debe ejecutarse **después** de ratificación humana documentada y de actualizar el JSON. El formato del manifest es una única línea: `sha256_en_minúsculas`, dos espacios y ruta POSIX relativa. Cualquier modificación de bytes, incluso saltos de línea, invalida la verificación.

## Regla de gate

La presencia del paquete no abre G2. El usuario debe decidir todas las O-xx listadas, firmar/fechar la ratificación, cambiar el estado a ratificado, congelar y verificar el hash. Hasta entonces `next_allowed_gate=null` y no se permite iniciar G3.
