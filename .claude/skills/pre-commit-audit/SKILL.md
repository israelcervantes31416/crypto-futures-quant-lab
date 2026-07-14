---
name: pre-commit-audit
description: Audit a repository diff before commit for gate integrity, decision protection, secrets, live endpoints, private binaries, canonical documentation, tests, and Git state. Use immediately before committing changes in this quantitative-research repository.
---

# Pre-commit Audit

Read `../../../docs/workflows/CODE_REVIEW_CHECKLIST.md` completely and execute it.

## Inputs

Require the intended scope, branch/HEAD, staged or unstaged diff, affected requirements, and expected test commands.

## Procedure

1. Inspect status, diff, staged names, and commit boundary.
2. Check G2/G3 state and D-20/D-21/D-22 against `g1-ratified`.
3. Scan secrets, endpoints, trading code, results, private binaries, backups, and premature frozen artifacts.
4. Check canonical manifest, metadata, links, archive banners, workflow references, and duplicate authority.
5. Compile, run tests, run both validator modes, and run `git diff --check`.
6. Report failures without downgrading them; do not force PASS.

## Output

Return exact commands/results, warnings, files, gates, security/binary findings, and final Git state. This skill does not commit, push, merge, ratify, freeze, or authorize gates.
