# Repository map

Every top-level folder, grouped by purpose. Names such as `b26engine` follow the numbering of the original campaigns. They stay where they are because tests, checksums and evidence refer to those paths.

Most historical documents are in Spanish. The pages linked from the README are in English unless marked otherwise.

## Start here

| Path | What it is for |
| --- | --- |
| `examples/` | Three synthetic programs that run offline |
| `tests/` | Focused public checks and the historical suite |
| `docs/` | Guides, contracts and records. Begin with the [quick start](PUBLIC_QUICKSTART.md). |
| `.github/` | CI workflow and templates for issues and pull requests |

## Modules tested on every change

| Path | What it does | Tests |
| --- | --- | --- |
| `g4sim/` | Decimal fills, fees, positions, margin and risk vetoes | `tests.test_g4_accounting`, `tests.test_g4_risk_execution`, `tests.test_public_examples` |
| `g3data/quality.py` | Bar, funding and contract checks | `tests.test_g3_quality` |
| `b21_3bot/accounting.py` | Attribution of equity changes | `tests.test_b21_3_3_campaign_integrity` |
| `b26engine/durable.py` | Checksummed artifacts and staged recovery | `tests.test_b26_durable_recovery` |

The rest of these packages is preserved research, like the folders below.

## Preserved research

This code records how each study worked. It is not maintained as a product, and much of it expects data that is not distributed. No public step runs it.

| Purpose | Folders |
| --- | --- |
| Market data collection and normalization | `b2data/`, `g3data/`, `g5evidence/`, `b26engine/collector.py` |
| Causal bars and first backtests | `b34/`, `b5/` |
| Paper trading and real-time observation | `b6paper/`, `b8realtime/`, `b13bot/`, `b20bot/` |
| Exchange demo-account runtimes | `b21_1bot/`, `b21_2bot/`, `b21_3bot/` |
| Early strategy research | `b9alpha/`, `b10alpha/`, `b11alpha/`, `b12alpha/`, `b22lab/`, `b23lab/`, `b24alpha/` |
| Statistical engine and later studies | `b25engine/`, `b26engine/`, `b27flow/`, `b28alpha/`, `b29alpha/`, `b30alpha/`, `b31final/`, `b32engine/`, `b33flow/` |
| Pre-registered evaluation | `g5eval/`, `g6eval/` |

[Preserved capabilities](engineering/PRESERVED_CAPABILITIES.md) (in Spanish) links the technical parts to their commits and tests.

## Contracts, evidence and notes

| Path | What it holds |
| --- | --- |
| `configs/`, `schemas/` | Settings and JSON schemas used by the studies |
| `artifacts/` | Final evidence export and frozen inputs |
| `docs/gates/`, `docs/missions/`, `docs/evidence/`, `docs/audits/` | Verdicts, protocols and audits by study |
| `docs/archive/` | Superseded documents, kept for history |
| `01_KNOWLEDGE/`, `00_HOME/` | Research notes that link back to the evidence. Not an authority. |
| `bibliografia/` | Reading notes, source list and the repository validator |

## Tooling and local settings

| Path | What it holds |
| --- | --- |
| `scripts/` | Validators, the figure generator and historical operation scripts |
| `tools/` | One-off tools from past audits |
| `runtime/` | Expected settings of the retired data collector |
| `secrets/` | An example settings file for a retired runtime. No public step reads it. |
| `.agents/`, `.claude/`, `.githooks/`, `.obsidian/` | The maintainer's assistant, Git and note-taking settings |

Two groups in `scripts/` are easy to mistake for setup steps. `collector_*.ps1` and `b27_shadow_*.ps1` start, inspect or stop retired processes that use the network. You do not need them, and the [scope rules](NEXT_MISSION.md) do not allow starting them.

## Terms used in the records

| Term | Meaning |
| --- | --- |
| `TRAIN`, `VALIDATION`, `TEST` | Time periods for development, selection and final checks |
| `NO_PASS` | The study did not meet criteria fixed in advance |
| `INCONCLUSIVE_REPLAY_DEFECTS` | Defects in the simulation prevent a reliable conclusion |
| Freeze | A protocol or file fixed by checksum before a study runs |
| Shadow | Decisions recorded against live public data, with no orders |
| Demo | An exchange test account without real money |
| Gate | A set of criteria that a study must meet to continue |
