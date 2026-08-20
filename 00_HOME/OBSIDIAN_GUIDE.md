---
id: obsidian-guide
type: concept
status: ACTIVE
authority: derived
created: 2026-07-28
updated: 2026-08-20
sources: []
related: ["00_HOME/START_HERE.md", "01_KNOWLEDGE/INDEX.md", "01_KNOWLEDGE/MOC.md"]
tags: ["obsidian", "manual"]
aliases: ["Obsidian Guide"]
---

# Guía manual de Obsidian

La bóveda es la raíz del repositorio, hoy
`C:\Users\israe\Desktop\crypto-futures-quant-lab`. Es la única bóveda: no abrir
subcarpetas como bóvedas independientes. La carpeta ya no vive en OneDrive y no
depende de ninguna capa de sincronización en la nube; el respaldo es Git más el
remoto privado.

No activar Obsidian Sync, no instalar plugins comunitarios y mantener el modo
restringido.

## Entrada recomendada

Abrir [`01_KNOWLEDGE/MOC.md`](../01_KNOWLEDGE/MOC.md) — el mapa de contenido —
y desde ahí el [pipeline de investigación](../01_KNOWLEDGE/20_wiki/RESEARCH_PIPELINE.md)
o la [travesía de investigación](../01_KNOWLEDGE/40_research/RESEARCH_JOURNEY.md).
La autoridad canónica sigue siendo [`docs/START_HERE.md`](../docs/START_HERE.md).

## Configuración versionada y estado local

`.obsidian/` está dividido a propósito:

| Archivo | Trato | Motivo |
|---|---|---|
| `app.json` | versionado | carpetas de notas, adjuntos y papelera: configuración portable |
| `appearance.json` | versionado | apariencia declarada, portable |
| `core-plugins.json` | versionado | qué plugins core deben estar activos |
| `templates.json` | versionado | carpeta de plantillas |
| `workspace.json` | ignorado | disposición de paneles y sesión: estado personal |
| `graph.json` | ignorado | encuadre y zoom del grafo: cambia al navegar |

Los dos últimos se ignoran para que navegar la bóveda no ensucie el working
tree. Si Obsidian está abierto cuando se edita un archivo versionado de
`.obsidian/`, recargar la bóveda para que no lo sobrescriba.

## Ajustes ya declarados en la configuración

1. Nueva nota: `01_KNOWLEDGE/00_inbox`.
2. Plantillas: `01_KNOWLEDGE/50_templates`.
3. Adjuntos: `01_KNOWLEDGE/10_sources/attachments`.
4. Enlaces internos se actualizan automáticamente al renombrar.
5. Borrado a la papelera del sistema.
6. Plugins core activos: File explorer, Search, Backlinks, Outgoing links,
   Graph view, Templates, Properties view y File recovery.

## Búsqueda y Graph View

Filtro principal:

```text
path:"01_KNOWLEDGE"
```

Excluir conceptualmente `.git`, caches, binarios, datasets grandes, Parquet,
ZIP, bases de datos, modelos y outputs masivos. Para campañas, arquitectura,
datasets o decisiones, limitar adicionalmente por su subruta en
`01_KNOWLEDGE/`.

## Verificación

```powershell
python scripts/validate_knowledge.py
```

Comprueba frontmatter, enlaces, Wikilinks, ids duplicados y páginas huérfanas
de la capa derivada versionada. El material local ignorado no se inspecciona.
