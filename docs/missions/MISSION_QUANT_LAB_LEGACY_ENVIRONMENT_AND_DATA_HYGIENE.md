# MISSION — QUANT_LAB_LEGACY_ENVIRONMENT_AND_DATA_HYGIENE

## Context

Repository / current local workspace:

`C:\Users\israe\Desktop\Trading`

Expected GitHub repository:

`israelcervantes31416/crypto-futures-quant-lab`

This repository is the legacy quantitative research laboratory and must remain historically reproducible. Its scientific history, tags, commits, frozen evidence and negative results are not to be rewritten.

There are several sibling folders that may be Git worktrees or remnants of past missions:

- `C:\Users\israe\Desktop\Trading_Antigravity_Audit_20260729_175945`
- `C:\Users\israe\Desktop\Trading_B28`
- `C:\Users\israe\Desktop\Trading_B29`
- `C:\Users\israe\Desktop\Trading_B30`
- `C:\Users\israe\Desktop\Trading_B31`
- `C:\Users\israe\Desktop\Trading_B33`

The long-term convention will be:

- Local repository folder name must match the GitHub repository name.
- All large/raw/downloaded market datasets shared across trading projects must live outside the repos under one global root:
  `C:\Users\israe\Desktop\TradingData`
- A downloaded dataset should exist physically only once when it is identical and reusable across projects.
- Project-specific code, configs, small evidence and reproducibility metadata remain inside Git.
- Large datasets, caches and secrets remain outside Git.

This mission concerns **only `crypto-futures-quant-lab` and the local worktrees/data associated with it**. Do not modify `crypto-futures-autonomous-alpha` or `btc-predictability-research` yet.

---

# Mission objective

Safely clean the legacy `crypto-futures-quant-lab` local environment, determine why there are multiple branches/worktrees, remove only obsolete local worktrees/branches after proving they are safe to remove, rename the canonical local clone from `Trading` to `crypto-futures-quant-lab`, locate all downloaded datasets used by this repository, migrate any unique/reusable downloaded data into the global `TradingData` root, eliminate verified duplicate local copies, and leave the repository historically intact and operationally clean.

The mission is successful only if no scientific evidence, unique dataset, unmerged work, tag, commit or required artifact is lost.

---

# Non-negotiable safety rules

1. **Do not delete anything before inventory and verification.**
2. **Do not rewrite Git history.**
3. **Do not delete historical tags.**
4. **Do not force-push.**
5. **Do not amend or rebase frozen historical commits.**
6. **Do not alter sealed/frozen scientific evidence merely to simplify paths.**
7. **Do not touch 2026 holdouts or open any sealed dataset.**
8. **Do not touch any other trading repository during this mission.**
9. **Do not put large market datasets into Git.**
10. **Do not expose or commit secrets, API keys, credentials, tokens or `.env` contents.**
11. All Git commits, branches, PRs, merges, titles, bodies and authorship must appear as performed solely by the repository owner. No AI/coauthor attribution.
12. Before destructive actions, prove the target is redundant/merged/recoverable.
13. If any ambiguity remains about whether a folder or dataset is unique, preserve it and report it instead of deleting it.

---

# Phase 1 — Identify the canonical repository

From:

`C:\Users\israe\Desktop\Trading`

inspect:

- `git remote -v`
- `git status --short --branch`
- `git branch --show-current`
- `git branch -a -vv`
- `git tag --list`
- `git log --oneline --decorate -n 20`
- `git worktree list --porcelain`
- repository root with `git rev-parse --show-toplevel`
- whether GitHub remote corresponds to `crypto-futures-quant-lab`

Confirm whether `Trading` is the canonical clone of `crypto-futures-quant-lab`.

Do not assume from folder names.

Create an inventory table containing:
- local path
- branch
- HEAD SHA
- remote tracking branch
- clean/dirty state
- worktree/main clone status
- merged into main? yes/no
- safe to remove? yes/no/unknown
- reason

---

# Phase 2 — Audit all suspected worktrees

Inspect each of:

- `Trading_Antigravity_Audit_20260729_175945`
- `Trading_B28`
- `Trading_B29`
- `Trading_B30`
- `Trading_B31`
- `Trading_B33`

For each path:

1. Determine whether it is registered in `git worktree list`.
2. Determine associated branch and HEAD.
3. Check `git status`.
4. Check for untracked files.
5. Check for uncommitted modifications.
6. Check whether commits are reachable from `main` or from an immutable tag.
7. Check whether its branch is merged into `main`.
8. Check whether the folder contains any large/untracked data that would be lost by removing the worktree.
9. Check if the worktree has any unique commit not pushed to origin.

Only after all checks pass may obsolete worktrees be removed using Git-native worktree commands.

Never delete a registered worktree by blindly deleting the directory first.

After safe removals:
- run `git worktree prune`
- re-run `git worktree list`
- verify no valid worktree was lost

---

# Phase 3 — Audit branches

Determine why GitHub/local Git show many branches.

Produce:

- merged local branches
- unmerged local branches
- merged remote branches
- unmerged remote branches
- branches still attached to worktrees
- branches whose tip is preserved by a tag
- branches that contain unique commits

Delete **only** branches that satisfy all of the following:

- fully merged or otherwise provably preserved,
- no longer attached to a worktree,
- no unique unpushed work,
- no operational reason to keep them,
- deletion will not damage historical reconstruction.

Historical tags are to be preserved.

If there is uncertainty, keep the branch and report it.

---

# Phase 4 — Rename the canonical local clone

If and only if `C:\Users\israe\Desktop\Trading` is confirmed to be the canonical clone of `crypto-futures-quant-lab`, rename/move it safely to:

`C:\Users\israe\Desktop\crypto-futures-quant-lab`

Requirements:

- no registered worktree may be broken by the rename;
- update any Git worktree metadata that depends on absolute paths if required;
- verify `git status`;
- verify `git worktree list`;
- verify the remote;
- verify current branch and HEAD are unchanged;
- verify repository is still usable after rename.

Do not create a second clone unless unavoidable.

---

# Phase 5 — Locate downloaded market data used by quant-lab

Search the repository and associated local paths for downloaded datasets.

Inspect, at minimum:

- directories named `data`, `datasets`, `dataset`, `cache`, `downloads`, `raw`, `market_data`, or similar;
- `.parquet`, `.csv`, `.feather`, `.arrow`, `.jsonl`, `.h5`, `.hdf5`, `.pkl`, compressed archives and database files;
- code/config references to absolute or relative data paths;
- environment variables;
- downloader scripts;
- manifests;
- ignored files/directories from `.gitignore`;
- sibling/worktree folders for untracked data;
- known user-local locations referenced by the repository.

Do not interpret every artifact as a downloaded market dataset. Distinguish:

- downloaded/raw source data;
- curated/reusable source data;
- project-generated features;
- model outputs;
- experiment artifacts;
- caches;
- reproducibility evidence.

Generate an inventory with:

- absolute path
- size
- file count
- format
- source/exchange if identifiable
- symbol(s)
- time coverage if cheaply identifiable from metadata/manifests
- raw/downloaded vs derived
- hash or robust deduplication fingerprint
- referenced by which code/config
- duplicated? yes/no
- unique? yes/no/unknown

Avoid reading huge files fully when metadata or streaming hashes suffice.

---

# Phase 6 — Create the global downloaded-data root

Create if absent:

`C:\Users\israe\Desktop\TradingData`

This is the canonical cross-project location for **downloaded/shared market data**.

Do not over-engineer the hierarchy. Use source-oriented organization that can later be reused by all trading repositories.

A reasonable initial shape is:

```text
TradingData\
  Binance\
  Bybit\
  OKX\
  Coinbase\
  Deribit\
  External\
```

Only create subdirectories actually needed by currently identified datasets.

Do not fabricate data categories without data.

---

# Phase 7 — Deduplicate and migrate quant-lab downloaded data

For datasets associated with `crypto-futures-quant-lab`:

1. Identify exact duplicates via hashes/fingerprints.
2. Determine which copies are complete and canonical.
3. Preserve the best complete copy.
4. Move reusable downloaded/raw data into `TradingData`.
5. Preserve provenance sufficient to know:
   - source,
   - symbol,
   - market type,
   - interval/resolution,
   - coverage,
   - acquisition mechanism if known.
6. Verify file counts/sizes/hashes after migration.
7. Update references at current HEAD only where needed so the repository can resolve the new global data root.
8. Prefer a single configurable data-root mechanism rather than hard-coded absolute paths.

Canonical environment variable:

`TRADING_DATA_ROOT=C:\Users\israe\Desktop\TradingData`

Do not hard-code the owner's absolute path into tracked scientific logic if a configurable resolver can be used.

If historical frozen scripts/notebooks contain old paths, preserve the originals when modifying them would damage historical reproducibility. Add a compatibility resolver/wrapper/current documentation instead.

---

# Phase 8 — Delete only proven redundant data copies

Only after migration integrity is verified:

- remove duplicate downloaded datasets from obsolete worktrees/local repo paths;
- preserve project-generated evidence if it is historically relevant;
- preserve anything unique;
- do not delete a dataset merely because it is large;
- do not delete a dataset that cannot be reidentified or whose provenance is uncertain without explicitly reporting the uncertainty.

At the end there should be one canonical physical copy of each reusable downloaded dataset from this repository whenever safe.

---

# Phase 9 — Git hygiene

Ensure `.gitignore` prevents future accidental commits of:

- local environments,
- large downloaded data,
- caches,
- secrets,
- notebook checkpoints,
- temporary files.

Do not blanket-ignore scientifically important small evidence if the repository intentionally versions it.

If repository-tracked maintenance changes are necessary:

- use a narrowly scoped maintenance branch;
- keep changes minimal;
- validate them;
- commit and push;
- open/merge a PR only if appropriate for the current repo policy;
- leave `main` and the remote in a clean consistent state.

If the repository is intentionally frozen and no tracked change is necessary, do not manufacture a commit.

Do not alter tags or historical commits.

---

# Phase 10 — Verification

At minimum verify:

- canonical clone exists at:
  `C:\Users\israe\Desktop\crypto-futures-quant-lab`
- old `Trading` path no longer exists if rename succeeded
- obsolete worktrees removed only if safe
- remaining worktrees are intentional
- branch inventory is understood
- no unique/unmerged work lost
- all tags preserved
- remote unchanged
- repository clean
- downloaded data inventory completed
- global root exists:
  `C:\Users\israe\Desktop\TradingData`
- migrated data verified by hashes/fingerprints
- duplicate copies removed only after validation
- quant-lab current tooling can locate required data from the new root or has a documented compatibility path
- no large data accidentally staged/tracked
- no secrets staged/tracked

Run focused tests/checks relevant to any path-resolution code actually modified. Do not run expensive historical research campaigns merely for infrastructure cleanup unless required to prove the migration works.

---

# Required deliverables

Create/update minimal durable records under the repository, preferably concise:

1. `docs/data/DATA_LOCATION.md`
   - canonical global data root
   - resolution mechanism
   - what belongs in/out of Git
   - migration note

2. `docs/data/QUANT_LAB_DATA_INVENTORY.md`
   - dataset inventory
   - duplicates found
   - migrated datasets
   - deleted redundant copies
   - preserved uncertain/unique items

3. `docs/operations/WORKTREE_BRANCH_CLEANUP.md`
   - before/after worktree inventory
   - branches removed/kept and why
   - confirmation that tags/history were preserved

If equivalent canonical files already exist, update them instead of duplicating documentation.

Documentation must be concise and operational, not a long narrative.

---

# Final report

Return a compact but complete report with:

## Repository
- old path
- new path
- remote
- main HEAD before/after
- working tree status

## Worktrees
- what existed
- what was removed
- what remains
- why

## Branches
- what was removed
- what remains
- why
- confirmation all tags preserved

## Data
- where downloaded data was found
- total size before
- duplicates found
- unique datasets
- what moved to `TradingData`
- total size after
- what was deleted
- what was deliberately preserved

## Configuration
- how `TRADING_DATA_ROOT` is resolved
- any compatibility handling added

## Git
- branch/commit/PR/merge if any
- remote state
- final `git status`

## Safety
Explicitly confirm:
- no Git history rewritten
- no historical tag deleted
- no unique dataset deleted
- no unmerged/unpushed work lost
- no other trading repository modified
- no 2026 sealed data opened

---

# Stop conditions

Stop and report instead of deleting/migrating when:

- a worktree has uncommitted or untracked potentially valuable work;
- a branch contains unique commits whose purpose is unclear;
- a dataset appears unique and its provenance cannot be established;
- a path migration would require changing frozen scientific evidence;
- repository identity differs from expected;
- destructive action cannot be proven safe.

Safety and recoverability take precedence over cosmetic cleanup.
