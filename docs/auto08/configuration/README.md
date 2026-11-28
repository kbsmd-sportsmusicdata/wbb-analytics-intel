# Proposed repository settings

These are review files, not applied settings. No settings mutation script is included.

## Parity variables

Install the three values from `repository-variables.json` in **wbb-analytics-intel**, then set `WBB_ENGINE_SHA` separately to the reviewed installed commit. `engine-binding.json` intentionally has no value because no installation commit exists. The workflow requires both automation flags to equal the string `false`.

The original full candidate expects variables in the ingestion repository. That placement is not used by the new private-host parity workflow. Do not bulk-copy the original instructions into the public repository.

## Actions settings

Keep default workflow permissions read-only and PR creation/approval disabled. The prepared workflow explicitly grants only `contents: read`. No custom secret or private reusable-workflow access is needed. Its actions are pinned to verified full commits. A later approved settings change can restrict allowed actions to `actions/checkout`, `actions/setup-python` and `actions/upload-artifact` and require full commit pins; no such change was made here. The workflow's own receipt retention is 14 days.

## State and engine controls for later approval

`state-integrity.ruleset.json` proposes no force pushes or branch deletion and has no bypass actors. Verify that GitHub actually enforces it for this private repository; the current UI says it will not. Keep this integrity rule separate from any writer bypass rule, so a future approved writer cannot bypass history protection.

This file alone does **not** restrict ordinary state updates to an authorized writer. Before promotion, configure a separate update restriction allowing only the dedicated approved identity, after its actual App identity is known. No fictitious App ID or broad administrator bypass has been supplied. A contents-write token can otherwise write more than `analytics-state`.

`main-review.ruleset.json` proposes review before engine changes, no branch deletion or force pushes, stale-review dismissal and approval by someone other than the latest pusher. An independent authorized reviewer is required; the repository owner's own review cannot satisfy the intended separation. This is a future control proposal, not a prerequisite for the present local read-only parity checks. Do not name a required status check that no workflow actually produces; the parity workflow is deliberately manual-only.

After approval and supported enforcement, seed `analytics-state` using only `state-branch-seed/README.md`, preserving its separation from the engine tree. No state pointer exists before an explicitly authorized first fresh release.

Non-force pushes and branch rules protect history, but do not enforce append-only file paths by themselves: an ordinary commit could still edit a prior release. The engine's immutable-release checks, restricted writer identity and reviewed workflow remain required. Recovery/rollback updates pointers with an audit trail and never deletes historical releases.

## Protected promotion is unresolved

Do not assume that an environment name creates required-reviewer enforcement. Private environment support and private deployment-review support have different plan entitlements. Resolve the current private-rule enforcement warning and the approval mechanism before provisioning a write credential. The parity overlay has no promotion job or environment reference and needs neither control.

`credentials.json` describes minimal future permissions by repository and purpose. It contains no credential values. Event dispatch, if chosen for future cross-repository orchestration, needs its own separately reviewed permissions and is not part of this package.

References: [protected branches](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches), [environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments), [fine-grained tokens](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens).
