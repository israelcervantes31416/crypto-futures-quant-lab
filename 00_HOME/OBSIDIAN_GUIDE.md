---
id: obsidian-guide
type: concept
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-07-28
sources: []
related: ["00_HOME/START_HERE.md", "01_KNOWLEDGE/INDEX.md"]
tags: ["obsidian", "manual"]
aliases: ["Obsidian Guide"]
---

# Guía manual de Obsidian

Mantener `Trading/` como única bóveda y OneDrive como único mecanismo de
sincronización. No activar Obsidian Sync, no instalar plugins comunitarios y
mantener modo restringido.

## Ajustes en la interfaz

1. Nueva nota: `01_KNOWLEDGE/00_inbox`.
2. Templates: `01_KNOWLEDGE/50_templates`.
3. Adjuntos: `01_KNOWLEDGE/10_sources/attachments`.
4. Activar actualización automática de enlaces internos al renombrar.
5. Eliminar mediante papelera del sistema o `.trash`.
6. Mantener los plugins core File explorer, Search, Backlinks, Outgoing links,
   Graph view, Templates, Properties view y File recovery.

No se modifican claves internas de `.obsidian`.

## Búsqueda y Graph View

Filtro principal:

```text
path:"01_KNOWLEDGE"
```

Excluir conceptualmente `.git`, caches, binarios, datasets grandes, Parquet,
ZIP, bases de datos, modelos y outputs masivos. Para campañas, arquitectura,
datasets o decisiones, limitar adicionalmente por su subruta en
`01_KNOWLEDGE/`.
