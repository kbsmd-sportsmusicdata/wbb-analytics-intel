# WBB Analytics Intel

Governed NCAA Division I women's basketball analytics in `kbsmd-sportsmusicdata/wbb-analytics-intel`. The owner elected to keep this repository **public** on November 28, 2026. Engine code, reference workbooks, accepted fixture, Actions logs/artifacts and future accepted state are publicly readable.

The v0.3.1 native calculations and governed inputs remain unchanged. The staging runner has a release-ID compatibility repair. All manual validation runs check the original controls, release-ID regression, promotion controls, 12 native comparisons and 12 independent feed checks with Python 3.11/PyArrow 22.

Start with [the current runbook](docs/auto08/NEXT_STEPS.md) and [writer setup](docs/auto08/STATE_WRITER_SETUP.md). Earlier inspection reports and preinstallation receipts are historical evidence; their private-repository assumptions do not describe the current deployment.

| Location | Purpose |
|---|---|
| `main` | Reviewed engine and manual workflows; changes require a pull request |
| `analytics-state` | Separate accepted-state storage; never merge it into `main` or merge `main` into it |
| `engine/`, `config/`, `references/` | Native engine, governed inputs and owner-verified protection snapshot |
| `fixtures/v02.zip` | Exact accepted v0.2 reference archive, SHA-256 verified |
| `auto08/` | Installation integrity verifier and manifest |
| `wbb-parity-only.yml` | Read-only manual parity/fresh validation, with an explicit owner-only PR review path |
| `wbb-promote-manual.yml` | Manual prepare, inspect, then separately approved publication of an exact plan |

Both automatic flags remain `false`. Preparing a promotion plan commits only in a temporary checkout and uploads a review artifact; it does not update accepted state. Publication requires a reviewed plan digest, a configured dedicated GitHub App state writer, a main-only approval environment, and the owner's separate approval. A plan made before writer setup must be regenerated afterwards.

The built-in `GITHUB_TOKEN` is read-only in every job. Only the approved publication job can access the App key stored in its protected environment and mint a short-lived, single-repository Contents-write token. A separate update restriction must permit that actual App ID only; main and state history rules retain empty bypass lists. No personal token or writer Administration/Workflows permission is required.

Run `python3 auto08/verify_installation.py` to check the installed files, manual-only workflow inventory and original accepted archive. After a reviewed main merge, deliberately update `WBB_ENGINE_SHA` to the final merge commit before dispatching. Native provisional scope and all MART04 restrictions remain in force: production use, confirmed roles, combined denominators and prospect rankings are not authorized.
