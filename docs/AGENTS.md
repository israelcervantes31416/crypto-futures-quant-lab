# Reglas para `docs/`

- Empieza únicamente por `START_HERE.md`; sigue sólo los enlaces necesarios
  para la tarea.
- Mantén una sola fuente normativa por tema y declárala en `CANONICAL_DOCS.json`.
- Enlaza al canon; no copies reglas, decisiones ni estado en otro documento.
- Conserva etiquetas HECHO, DECISIÓN, INFERENCIA, SUPUESTO, LIMITACIÓN y PENDIENTE.
- Todo cambio MUST actualizar enlaces, metadata, manifest, requisitos y pruebas afectados.
- `archive/` no es autoridad. Solo consultarlo por solicitud explícita/linaje; todo Markdown allí conserva banner histórico.
- No resuelvas contradicciones científicas por intuición: registra limitación o decisión abierta.
- No cambies D-20/D-21/D-22 ni estados de gate sin autoridad humana.
- No ejecutes TRAIN/VALIDATION/TEST/shadow/Demo desde una tarea documental.
- Ejecuta validación focal y `git diff --check`.
