# AUTO 08 next steps and parity runbook

The installed files are prepared for the first manual parity run in the private repository `kbsmd-sportsmusicdata/wbb-analytics-intel`. Installation does not establish standard-runtime acceptance or authorize a production release.

## Installation configuration

The exact accepted fixture is committed at `fixtures/v02.zip`. Its SHA-256 is `490fd208b00d3b967411f6245db72f171c43550f62659418e8875a46e3de867e`. It has been audited locally without recompression.

Repository variables must be:

| Variable | Value |
|---|---|
| `WBB_ANALYTICS_REPOSITORY` | `kbsmd-sportsmusicdata/wbb-analytics-intel` |
| `WBB_ENGINE_SHA` | Full reviewed installed commit; must equal the dispatch commit on `main` |
| `WBB_AUTO_VALIDATE` | `false` |
| `WBB_AUTO_PROMOTE` | `false` |

The installation receipt identifies the final engine commit and whether these values were verified remotely. No personal token or state-write secret is needed for parity. The workflow uses the built-in token with `contents: read` and checks out the public source fixture at `ced59886b3ee183503f1697db3acd42ba562af52`.

## First manual run

Workflow execution requires separate authorization. Once authorized:

1. Open this repository's **Actions** tab and choose **WBB AUTO-08 parity-only**.
2. Select **Run workflow** on `main`.
3. Wait for completion, then download `auto08-parity-<run-id>-<attempt>` from the private run.
4. Require all 61 controls to pass and inspect the runtime, accepted-reference audit, native parity, feed parity and acceptance receipts below.

The workflow has no automatic event, state checkout, write credential or promotion job. It does not need the state branch. Changing `main` later requires review and a deliberate update to `WBB_ENGINE_SHA`; a mismatched pin blocks the run.

## Acceptance evidence

- `runtime.txt`: Python 3.11 with NumPy 2.3.5, pandas 2.2.3, PyArrow 22.0.0 and pytest 8.4.2.
- `control-tests.xml`: all 61 original tests pass.
- `v02-audit.json`: original accepted package, source bytes, governed references and scope restrictions pass.
- `parity_receipt.json`: `PYARROW_PARITY_PASS`, `reader=pyarrow`, 12 passing native comparisons, all semantic matches true. Inspect byte identity separately; numeric serialization differences must stay within the existing declared tolerance without changing identifiers, categories, counts or missingness.
- `feed_audit_receipt.json`: `FROZEN_FEED_AUDIT_PASS`, `reader=pyarrow`, all 12 checks pass and no compact file exceeds 16,384 bytes.
- Both parity receipts identify the same engine fingerprint recomputed from the checked-out engine.
- `acceptance.json`: `AUTO08_PARITY_ONLY_PASS`, exact reviewed engine/source commits, `pointer_disposition=NOT_TOUCHED`, `promotion_performed=false`.

An attempt receipt or green upload step alone is insufficient. Preserve failure logs and diagnose discrepancies; do not replace the accepted fixture or relax its expected checksum.

## After parity is accepted

1. Resolve enforceable protection for `main` and `analytics-state`. The preinstallation UI reported that private rulesets would not be enforced under the current account setup. JSON proposals under `configuration/` are not proof of active controls. Required reviewers for private deployment environments have separate plan requirements.
2. Review and authorize upstream publication binding in the separate source repository. Its refresh workflow currently lacks a current-attempt artifact tying a successful run to the exact publication commit and manifest.
3. Review a private orchestration design for fresh validation. The original combined source-host workflow is not installed; moving it unchanged here would not subscribe to another repository's `workflow_run` event.
4. Authorize a fresh **validate** run, with no state-write credential, then review its candidate and binding evidence.
5. After enforced controls and a supported approval mechanism exist, authorize a narrowly scoped state writer and first fresh promotion. Do not initialize a pointer from historical fixtures.
6. Complete connector retrieval, duplicate/failure/rollback/concurrency recovery, and two successful fresh cycles before considering automatic workflows or schedules.

The `analytics-state` branch is a README-only seed. No accepted release, compact pointer, consumer acknowledgement or fresh production referral has been initialized.

## Maintain the branch separation

Do not open a pull request to merge `analytics-state` into `main`, and do not update the state branch by merging `main` into it. The state branch is a separate storage tree, not an unfinished code change. Its engine files and workflows belong only on `main`.

After an approved code or documentation edit, review the complete diff, refresh the installation manifest for approved file changes, verify it, commit normally and set `WBB_ENGINE_SHA` to the final commit. The workflow deliberately rejects a dispatch using a different revision. `ENGINE_PIN_MISMATCH` identifies this case; rerunning the same historical run does not move it to a new commit, so dispatch a new run after updating the pin.
