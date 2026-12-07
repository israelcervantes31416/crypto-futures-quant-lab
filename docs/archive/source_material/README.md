> HISTÓRICO / NO OPERATIVO.
> No usar como instrucción actual.
> Sustituido por: `bibliografia/README.md`.
> Edición pública saneada · los PDF se conservan en el archivo privado. El
> texto siguiente describe el traslado histórico en el repositorio de origen.

# source_material — moved to the global knowledge library

The two PDFs that lived here are now in the global library and no longer in this
working tree:

| Former path | SHA-256 | Canonical path now |
|---|---|---|
| `docs/archive/source_material/Marco de investigación a fondo.pdf` | `6e2045fbbd47f8e10fb72e3e545d947aada12a0e13caf6c6831beb42da2a5207` | `LocalArchive\GlobalKnowledge\00_RAW_SOURCES\Books\Other\Marco de investigación a fondo.pdf` |
| `docs/archive/source_material/MVP Trading Cuantitativo en Python.pdf` | `2c78635b606e780579456278a84ad35bdf81b72ced5d1a64f852458ae16ac929` | `LocalArchive\GlobalKnowledge\00_RAW_SOURCES\Books\Systematic_Trading\MVP Trading Cuantitativo en Python.pdf` |

Each was copied first, its destination re-read and re-hashed, and only then
removed from this tree.

Git history is untouched. Every commit that contained these files still
contains them; `git show <old-commit>:"docs/archive/source_material/..."`
recovers either one. Nothing was rewritten, filtered or purged.

The whole `bibliografia/` corpus — 52 further books and papers that were never
tracked by Git, per `bibliografia/REDISTRIBUTION_POLICY.md` — moved to the same
library. `bibliografia/sources_manifest.csv`, the reading notes and the
validation script stay here: they are this repository's own work, and they are
what makes the library reconstructible.

Library root: `~\Desktop\LocalArchive\GlobalKnowledge`
Move ledger: `40_MANIFEST\MOVE_LEDGER.jsonl`
Source manifest: `40_MANIFEST\SOURCE_MANIFEST.json`
