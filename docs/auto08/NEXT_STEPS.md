# AUTO-08 manual validation and provisional promotion

## Current controls

The repository is **public by owner decision**. All branches, committed reference material and native fixtures are public. Actions logs and downloadable artifacts are also readable under GitHub's public-repository access rules. Receipt retention is 14 days; accepted state is retained in Git history. Monitor repository size before adding long-term volume.

Verified owner-configured rules:

- `main reviewed changes` (28292906): active on `main`, deletion and force-push blocked, pull requests required, conversation resolution required, no bypass actors. Zero required approvals reflects the current single-maintainer setup; it is a PR record, not independent review.
- `analytics-state history integrity` (28291605): active on the separate state branch, deletion and force-push blocked, no bypass actors.
- `analytics-promotion` environment: owner required reviewer, main branch only, administrator bypass disabled. Owner self-review is allowed because there is no second maintainer. This is a deliberate single-person approval gate.

Read-only jobs cannot see GitHub's hidden ruleset bypass lists. `config/manual_protection_attestation.json` records the owner-authenticated snapshot. Runtime compares public rule fields and `updated_at`; any rule-version drift requires renewed owner verification. Missing bypass fields are never interpreted as empty lists.

The third rule, **analytics-state approved workflow writer** (28294296), is active with an empty bypass list and locks ordinary state updates. Its sole App bypass must be configured after the dedicated App is installed. See [the setup guide](STATE_WRITER_SETUP.md). The existing history rule must keep its empty bypass list. No accepted release or pointer has been initialized by deployment preparation.

## Repository variables

| Variable | Required value |
|---|---|
| `WBB_ANALYTICS_REPOSITORY` | `kbsmd-sportsmusicdata/wbb-analytics-intel` |
| `WBB_ENGINE_SHA` | Exact reviewed final `main` commit, equal to the dispatch SHA |
| `WBB_AUTO_VALIDATE`, `WBB_AUTO_PROMOTE` | `false` |
| `WBB_STATE_WRITER_APP_ID` | Actual numeric App ID after registration and selected-repository installation |
| `WBB_STATE_WRITER_ATTESTATION` | Owner-authenticated JSON of the dedicated updater rule, recorded after verifying its sole App bypass |

The App private key belongs only in the `analytics-promotion` **environment secret** named `WBB_STATE_WRITER_APP_PRIVATE_KEY`, never in a repository variable, file, artifact, or chat.

## 1. Read-only validation

Run **WBB AUTO-08 manual validation** on `main`. Leave `reviewed_engine_sha` blank. Leave `upstream_run_id` blank for frozen parity only, or supply a successful source refresh run ID for fresh validation. Require all tests, 12 native comparisons, 12 feed checks and `fresh_validation.json` to pass. Inspect the full native and feed receipts, source binding and artifact SHA-256.

The one approved source refresh [46143620983](https://github.com/kbsmd-sportsmusicdata/wcbb-espn-analytics-pipeline/actions/runs/46143620983) published `cfc859bc9e1ed373f33e028d1af6207acd4e89b9`, source vintage `20261128T121445Z`. Its run, attempt, direct-child publication commit and manifest hash were verified. Reuse it only while the source remains within eight hours; a later source refresh requires its own authorization.

For pre-merge verification only, the owner may dispatch the fixed branch `auto08/manual-promotion` with `reviewed_engine_sha` set to its full exact head SHA. This uses read-only permissions and cannot supply a promotable main-bound validation artifact. After merge, update the installed pin and run validation on the merged main SHA.

## 2. Prepare a reviewable state transaction

Run **WBB AUTO-08 controlled manual promotion** on `main` with:

- `operation`: `prepare` (the default).
- `validation_run_id`: the successful fresh main validation run.
- `validation_artifact_sha256`: its exact archive digest, without the `sha256:` prefix.
- `initialize`: explicitly checked only for the first proposed acceptance.

The read-only job verifies the exact run/attempt/artifact, native receipts, source publication, freshness, protections and environment. It prepares one new state commit in an isolated checkout and verifies its contents. The artifact `auto08-promotion-plan-<run>-<attempt>` contains `plan.json`, `validation.zip`, and (when there is a change) `state.bundle`.

Review the expected prior state SHA, candidate commit, source vintage, engine commit, initialization choice and App identity. No prior release means a summary with zero comparison referrals. The summary also shows the exact artifact SHA-256. `writer_setup_required=true` means the plan is review-only; complete App setup and prepare a new plan before requesting publication.

## 3. Separately approve the first provisional publication

Do not dispatch this operation under preparation-only authorization. After the owner reviews the exact candidate and explicitly approves the first publication:

1. Run the same workflow on `main`, selecting `operation=promote`.
2. Supply the successful prepare `plan_run_id` and the exact reviewed `approved_plan_artifact_sha256`. Other preparation inputs are unused.
3. Read-only inspection must pass before the publication job waits at `analytics-promotion`.
4. The owner reviews and approves that waiting job in GitHub. The workflow cannot approve itself or bypass the environment.
5. After approval, inspect again using the read-only token; then mint the dedicated App token for this repository with Contents write only. The action revokes it at job completion.
6. The writer rechecks bindings, freshness, live protection versions and current state, then pushes only the exact prepared commit to `refs/heads/analytics-state`, normally, with no force or retry. A matching remote SHA confirms provisional acceptance. An uncertain push is reported as `REMOTE_PROMOTION_UNCONFIRMED` until independently verified.

A changed live main commit, live protection version, captured writer configuration, source attempt, stale source or competing state transaction blocks the prepared plan. Repository variables are captured run configuration, not a revocation API: changing a variable alone is not a reliable way to revoke an already queued run. To withdraw authorization, reject the environment request or cancel the run; revoke the App key/installation for credential revocation. New dispatches require the updated reviewed pin. A duplicate source is `NO_CHANGE` and produces no new commit or push. Changes to prior release/audit paths, rewritten prior history, extra files and executable/symlink modes are rejected.

## 4. Acceptance after the first publication

Verify the remote state commit, accepted pointer, native receipt, compact pointer and every referenced feed hash. Confirm actual connector retrieval and record consumer acknowledgement durably outside the immutable release. Exercise duplicate handling and failure/recovery cases in an isolated test store; rollback preserves the high-water mark and suppresses fresh referrals. Require two successful fresh cycles and the remaining live checks in [the acceptance plan](OPERATIONAL_ACCEPTANCE_PLAN.md) before considering automatic orchestration.

No automatic trigger or schedule is installed by this deployment. Both flags stay false. Keep code on `main` and state on `analytics-state` permanently separate.
