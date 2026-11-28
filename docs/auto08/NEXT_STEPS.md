# AUTO 08 next steps and parity runbook

The manual workflow in `kbsmd-sportsmusicdata/wbb-analytics-intel` has passed standard-runtime parity on GitHub. The repaired run is [46140628864](https://github.com/kbsmd-sportsmusicdata/wbb-analytics-intel/actions/runs/46140628864). Production promotion remains subject to enforced state protection and the remaining live acceptance controls.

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

## Manual parity or fresh validation

For a reviewed, authorized execution:

1. Open this repository's **Actions** tab and choose **WBB AUTO-08 manual validation**.
2. Select **Run workflow** on `main`. Leave `upstream_run_id` blank for parity only; provide the successful source refresh run ID for fresh read-only validation.
3. Wait for completion, then download `auto08-parity-<run-id>-<attempt>` from the private run.
4. Require all 61 controls to pass and inspect the runtime, accepted-reference audit, native parity, feed parity and acceptance receipts below.

Parity-only execution has no state checkout. Fresh validation reads the separate state branch. The workflow has no automatic event, write credential or promotion job. Changing `main` later requires review and a deliberate update to `WBB_ENGINE_SHA`; a mismatched pin blocks the run.

Fresh validation reads `analytics-state` with repository read access and writes candidate artifacts only in the temporary runner. It verifies the exact source run, attempt, publication SHA, manifest hash and native data contracts, then produces `fresh_validation.json` and candidate intelligence. No state pointer is updated. With no prior accepted release, the feed has no comparison leads. A duplicate accepted source is labeled `NO_CHANGE`.

## Acceptance evidence

- `runtime.txt`: Python 3.11 with NumPy 2.3.5, pandas 2.2.3, PyArrow 22.0.0 and pytest 8.4.2.
- `control-tests.xml`: all 61 original tests pass.
- `v02-audit.json`: original accepted package, source bytes, governed references and scope restrictions pass.
- `parity_receipt.json`: `PYARROW_PARITY_PASS`, `reader=pyarrow`, 12 passing native comparisons, all semantic matches true. Inspect byte identity separately; numeric serialization differences must stay within the existing declared tolerance without changing identifiers, categories, counts or missingness.
- `feed_audit_receipt.json`: `FROZEN_FEED_AUDIT_PASS`, `reader=pyarrow`, all 12 checks pass and no compact file exceeds 16,384 bytes.
- Both parity receipts identify the same engine fingerprint recomputed from the checked-out engine.
- `acceptance.json`: `AUTO08_PARITY_ONLY_PASS`, exact reviewed engine/source commits, `pointer_disposition=NOT_TOUCHED`, `promotion_performed=false`.

An attempt receipt or green upload step alone is insufficient. Preserve failure logs and diagnose discrepancies; do not replace the accepted fixture or relax its expected checksum.

## Remaining promotion controls

1. Resolve enforceable protection for `main` and `analytics-state`. The preinstallation UI reported that private rulesets would not be enforced under the current account setup. JSON proposals under `configuration/` are not proof of active controls. Required reviewers for private deployment environments have separate plan requirements.
2. Verify a successful source refresh's `wbb-publication-binding-<attempt>` artifact against its exact publication commit. The source refresh workflow now emits this artifact only after a successful push.
3. Use this private manual workflow for fresh validation. Automatic orchestration remains disabled; moving a source-host listener here would not subscribe to another repository's `workflow_run` event.
4. Review the fresh candidate, `fresh_validation.json` and binding evidence before considering state promotion.
5. After enforced controls and a supported approval mechanism exist, authorize a narrowly scoped state writer and first fresh promotion. Do not initialize a pointer from historical fixtures.
6. Complete connector retrieval, duplicate/failure/rollback/concurrency recovery, and two successful fresh cycles before considering automatic workflows or schedules.

The `analytics-state` branch is a README-only seed. No accepted release, compact pointer, consumer acknowledgement or fresh production referral has been initialized.

## Maintain the branch separation

Do not open a pull request to merge `analytics-state` into `main`, and do not update the state branch by merging `main` into it. The state branch is a separate storage tree, not an unfinished code change. Its engine files and workflows belong only on `main`.

After an approved code or documentation edit, review the complete diff, refresh the installation manifest for approved file changes, verify it, commit normally and set `WBB_ENGINE_SHA` to the final commit. The workflow deliberately rejects a dispatch using a different revision. `ENGINE_PIN_MISMATCH` identifies this case; rerunning the same historical run does not move it to a new commit, so dispatch a new run after updating the pin.
