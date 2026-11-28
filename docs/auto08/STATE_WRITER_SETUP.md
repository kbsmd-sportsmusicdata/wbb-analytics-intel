# Set up the dedicated provisional state writer

The approval environment is configured. GitHub rejected the built-in Actions application as a restricted state updater, so strict writer identity requires an App registered by the repository owner. No App key or write credential has been created by the preparation work.

## Owner steps in GitHub

1. Open [your GitHub App registration form](https://github.com/settings/apps/new).
2. Use a unique name such as `kbsmd-wbb-analytics-state-writer` and this homepage: `https://github.com/kbsmd-sportsmusicdata/wbb-analytics-intel`.
3. Disable **Webhook → Active**. Leave callback/OAuth settings empty and user authorization requests off.
4. Under **Repository permissions**, set **Contents → Read and write**. Metadata read is implicit. Leave all other repository, organization and account permissions at no access, including Actions, Workflows and Administration. Subscribe to no events.
5. Choose **Only on this account**, then create the App. Record its numeric **App ID**; it is different from its client ID and installation ID.
6. Install it on `kbsmd-sportsmusicdata`, choosing **Only select repositories → wbb-analytics-intel**.
7. Generate its private key and keep the downloaded PEM private. In repository **Settings → Environments → analytics-promotion → Environment secrets**, add **WBB_STATE_WRITER_APP_PRIVATE_KEY** with the complete PEM contents. Enter it directly in GitHub; do not send it in chat or commit it.
8. Provide only the App ID so the remaining nonsecret setup can be completed and verified.

## Remaining configuration after registration

The owner/assistant can then perform these repository-scoped operations using existing owner administration access:

- The **separate** active updater ruleset `analytics-state approved workflow writer` (28294296) already targets only `refs/heads/analytics-state` with **Restrict updates** and an empty bypass list. It currently blocks ordinary state updates. Edit this existing rule rather than creating another one.
- Add the installed App, using its actual numeric App ID, as the sole **Always allow** bypass actor of this updater rule. Do not alter the bypass lists on `main reviewed changes` or `analytics-state history integrity`.
- Read back that complete rule with owner credentials and verify the actual bypass list. Set repository variable **WBB_STATE_WRITER_APP_ID** to the App ID and **WBB_STATE_WRITER_ATTESTATION** to the verified full rule JSON, including its ID, public fields, updated_at and sole bypass actor.
- Confirm the protected environment secret exists by name without retrieving its value, inspect the App's selected repository/permissions, and reprepare the candidate plan. Earlier plans record the missing writer and cannot be promoted after changing writer configuration.

Read-only workflow tokens cannot retrieve hidden bypass lists. Runtime compares the owner-verified updater snapshot and its public rule version, and fails on drift. No Administration permission is added to the App to work around this visibility limit.

The pinned `actions/create-github-app-token` step runs only after environment approval and read-only reinspection. It explicitly selects `wbb-analytics-intel` and `permission-contents: write`, and retains default token revocation. The built-in token remains read-only and handles public artifact/source reads. The App token is supplied only to the fixed state push; checkout never persists it.

**Do not run the promote operation yet.** App setup is separate from approval of the first provisional publication. Once the writer, rule and fresh plan are verified, review the exact plan checksum and separately approve publication.
