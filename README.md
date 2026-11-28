# WBB Analytics Intel

Governed NCAA Division I women's basketball analytics engine in the private repository `kbsmd-sportsmusicdata/wbb-analytics-intel`.

This AUTO-08 installation includes the unchanged v0.3.1 analytical engine, governed references, 61 control tests, the exact accepted v0.2 archive, and a manual workflow for parity and read-only fresh validation. GitHub Python 3.11/PyArrow 22 parity has passed all 61 controls, 12 native comparisons and 12 independent feed checks. Fresh validation can consume a successful source refresh's run-bound publication artifact; it does not promote the candidate.

Start with [the next steps and parity runbook](docs/auto08/NEXT_STEPS.md). Preinstallation topology and control findings are recorded in [the inspection report](docs/auto08/INSPECTION_REPORT.md).

## Repository layout

| Location | Purpose |
|---|---|
| `main` | Reviewed engine, references, tests, original fixture and manual parity workflow |
| `analytics-state` | Separate storage branch for accepted releases; never merge it into `main` or merge `main` into it |
| `engine/`, `config/`, `references/` | Unchanged candidate analytical code and governed inputs |
| `tests/` | Original 61 control tests |
| `fixtures/v02.zip` | Exact accepted v0.2 reference archive |
| `auto08/` | Installation integrity manifest and read-only fixture verifier |
| `.github/workflows/wbb-parity-only.yml` | Manual dispatch only; mandatory parity, optional fresh validation, read-only token and private receipts |
| `docs/auto08/` | Runbook, contracts, proposed controls and preinstallation evidence |

Run `python3 auto08/verify_installation.py` to check the installed files and original archive. No custom credential is required for parity. The workflow requires repository variables identifying this exact repository, the reviewed installed commit, and `WBB_AUTO_VALIDATE=false` / `WBB_AUTO_PROMOTE=false`.

The state branch is not a pull request branch. Its separate contents are intentional. After any approved change to `main`, refresh hashes for reviewed files in `auto08/installation_manifest.json`, verify the installation, and update `WBB_ENGINE_SHA` to the final new commit before another parity run.

Native provisional scope and all MART04 restrictions remain in force. Production use, confirmed roles, combined denominators and prospect rankings are not authorized. No automatic trigger, state writer or promotion job is installed.
