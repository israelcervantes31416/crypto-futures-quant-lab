# Public release provenance

This repository is the public edition of a private research archive. It includes the implementation, configurations, tests, research records and scientific conclusions, with the Git genealogy of the original work. The author is Israel Cervantes (`israelcervantes31416`).

## What changed before publication

The history of the public branches and tags was rewritten to replace contact and environment details, generalize personal filesystem paths, and remove references to other private projects. The conclusions did not change.

- **Commit IDs.** Rewriting changes commit and tag IDs. Older IDs quoted in archival reports identify the original commits and may not resolve here.
- **Checksums.** Files that contained personal paths now have different bytes. Digests in historical evidence still describe the original files.
- **Source documents.** Two PDFs from the start of the project are not part of the public branches, tags or releases. They are my own material, and copies remain in the older pull request history described below. See the [redistribution policy](../bibliografia/REDISTRIBUTION_POLICY.md) (in Spanish).
- **Data.** Market datasets and local operational records are not distributed. Documents refer to them by path or digest.

The Apache 2.0 license covers the project's own code. Cited works and other third-party material keep their own rights.

### Older pull requests

GitHub keeps a read-only reference for every pull request. Most of those opened before publication still point to the history as it was before the rewrite, which includes the two PDFs. A normal clone does not download them, and a push cannot change them.

I reviewed this and decided on 22 December 2026 to leave that history available. A secret scan of it on the same day found no credentials. Use the public branches and tags as the current edition.

## Maintenance after publication

Fixes to reusable modules change the current code, not the historical record. When a frozen protocol lists the digest of a file that was later repaired, the digest identifies the historical version.

| File | Historical SHA-256 | Where to find that version | Later change |
| --- | --- | --- | --- |
| `b26engine/durable.py` | `e488a84a8a80024587327790c0c68296b8965d072110fdf0a1e45c7c0655fa05` | tag `archive/b26-data-collector-durability` | Consistent path identity on Windows and stricter containment ([issue 120](https://github.com/israelcervantes31416/crypto-futures-quant-lab/issues/120)) |

The B26 protocol check compares current files with those digests and refuses to run when they differ. It already refused before this repair, because three other listed files had changed since the freeze. That is intended: the campaign is closed, and its results came from the historical versions.

## Checks

The [quick start](PUBLIC_QUICKSTART.md) lists the reproducible checks. CI also scans the history reachable from the checked-out branches and tags for secrets. `.gitleaksignore` holds exact fingerprints for reviewed false positives, which are bibliography keys and integrity digests. The CI scan does not cover references that Git does not download in a normal clone. The older pull request history was scanned separately, as noted above.

## Reassigned archive-document digests

The archive index verifies the bytes distributed here. The original and sanitized digests below distinguish the two versions of each document.

| Archived document | Original SHA-256 | Sanitized SHA-256 |
| --- | --- | --- |
| docs/archive/audits/v1/00_AUDIT_REPORT.md | abc188106bedfc2b9d7913ca669aa4959ba0ac3498861a23976ac9b0ea25d739 | 2c9788d781ddbba779227735c6614301b8ae1699a5e56e8c2c3b5c34c93a9f63 |
| docs/archive/audits/v1_1/06_CLAUDE_REVIEW_REPORT.md | 979540a9c653f5e65d7c5cc3315e277f2e3ac61c2f92480336b2064bff690311 | 2e79d3a98665b74a8c37115fbf7306f38eb2b056dfdfdb393ad7c80f515fd400 |
| docs/archive/handoffs/TRADING_RESEARCH_V1_1_HANDOFF.md | 0cb785e89a4c79f49e459b516d0e8facc8fa7cf3bcbf64e65e410c721d5e0a02 | fa98f966f0bb73048148205db101888828ef265e891c80c98963d8c2253fe3e2 |
| docs/archive/handoffs/TRADING_RESEARCH_V1_2_HANDOFF.md | b54749d146d2e99a524bd491e13d0f57ef495bba6c3b40dccf598e618d84a33f | c9495a9a64ab247aaac4080dd4ba93c9b147f096ed0ed4fb3429f61da408616e |
| docs/archive/source_material/README.md | 60cdde2b2e03732c812a91c7b565db3e223d80332dc341ea6eee9626295fed52 | dcc4ad6118c94b74d8151537918871abe4d3fd6787dd8b5089856316981d1321 |
