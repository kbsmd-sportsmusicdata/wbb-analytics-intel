# Current public-repository controls

The owner elected public visibility and single-maintainer pull requests on November 28, 2026. Historical preinstallation evidence remains unchanged. Current settings are verified remotely; JSON files alone are not proof of enforcement.

- `state-integrity.ruleset.json`: deletion and force-push blocked, empty bypass list. Never add a writer bypass to this history rule.
- `main-review.ruleset.json`: pull requests and resolved conversations, deletion and force-push blocked, zero independent approvals and empty bypass list. Another trusted reviewer is needed before changing required approvals to one. The current manual main validation is not a required PR status check.
- `config/manual_protection_attestation.json`: owner-authenticated rule versions and full bypass snapshots. Read-only jobs compare visible fields and versions; changed rules need renewed owner verification.
- Dedicated updater rule 28294296 is currently active with no bypass actors, locking state updates. After installing the state writer App, allow only its actual App ID to bypass the separate `update` restriction on `analytics-state`. GitHub rejected built-in Actions App 15368 for this purpose; no unsupported bypass was installed.

All built-in job tokens request only Contents read and Actions read. The approved publication job uses the pinned official App-token action to mint a separate single-repository Contents-write token after inspection and environment approval. App Metadata read is implicit. The App receives no Actions, Pull requests, Workflows or Administration permission; no personal token is used.

Configure the main-only `analytics-promotion` environment with the owner as required reviewer and administrator bypass disabled. Self-review is permitted intentionally for this sole-maintainer deployment. Store the App key only as its environment secret. See [STATE_WRITER_SETUP.md](../STATE_WRITER_SETUP.md).

A token is repository-scoped, not intrinsically branch-scoped. The dedicated updater restriction, protected main, immutable plan verifier and fixed state destination provide the branch controls. A normal push alone does not enforce append-only file contents; the operational wrapper independently checks exact candidate bytes, regenerated feed, prior history prefix, complete file inventory and pointer chain.

Both automatic flags remain false, all workflow events are manual dispatch only, and receipt retention is 14 days. Preparation cannot initialize remote state or authorize publication. The owner must separately review the exact plan digest and approve the environment job.

Repository variables are captured per workflow execution. Live main and protection versions are rechecked before publishing; a changed pin variable is not assumed to cancel a queued run. Reject/cancel the run to revoke authorization, and revoke the App key/installation to revoke the credential.
