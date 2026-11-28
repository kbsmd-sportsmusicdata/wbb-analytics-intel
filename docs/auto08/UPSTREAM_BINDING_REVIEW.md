# Upstream publication binding review

The live source workflow remains `.github/workflows/refresh_wcbb.yml`, named **ESPN Analytics WCBB — validated refresh**, in `kbsmd-sportsmusicdata/wcbb-espn-analytics-pipeline`. It validates data and pushes a publication commit, but has no publish-step ID/output or run-bound publication artifact. Its existing schedules are outside this task and were not changed.

Parity does not need this binding. Fresh validation and later promotion do.

## Binding payload required later

After a successful push, the upstream job should produce `publication.json` containing `repository`, `upstream_run_id`, `upstream_run_attempt`, `published=true`, exact `publication_sha`, `source_run_id`, and `manifest_sha256`. Upload it as `wbb-publication-binding-<run_attempt>`. Generate it after `git push` succeeds, so `git rev-parse HEAD` identifies the publication commit. A no-change run should not emit a positive publication receipt.

The original proposal is preserved in `review-only/original-workflow/upstream-publication-binding.patch-instructions.md`; it has not been applied. Before any future application, pin its upload action, reconcile the live workflow, and preserve the source transforms and schedule.

The resolver requires a completed successful `main` run of the expected workflow in the expected source repository. It rejects missing, expired or ambiguous bindings, wrong attempts, malformed hashes, unexpected commit messages and publication commits that are not direct children of the run's starting SHA. It also checks the source ID and manifest hash during staging. If upstream starts rebasing or publishing more than one commit, review the parent relation rather than weakening it silently.

`workflow_run.head_sha` is the starting revision; it is not sufficient proof of the later publication commit. The candidate's reviewed manual mapping is an explicit human attestation and remains distinct from a run-generated artifact.

## Private orchestration remains a separate design gate

The original combined YAML assumes the source and listener workflow share a repository. It also uploads analytical candidates in that host. It must not be installed unchanged in the public source repository under the current private-context requirement, or moved unchanged into the private repository.

Future orchestration could use an authorized GitHub App handoff to the private repository or a private manual validation workflow that reads upstream run metadata. Either approach needs review of event authentication, exact source/run association and credential scope. No handoff, automatic trigger or dispatch credential is installed here. GitHub's [workflow event documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_run) describes the native event behavior.

For a private-host resolver reading the public source, authenticated Actions API access may require a source-scoped `Actions: read` credential; the analytics repository's built-in token is not a general credential for another repository. Validate actual access before provisioning anything. A future event-dispatch credential is separate from read access and separate from a state writer.

## Future binding acceptance checks

- Inspect a real successful source run and its current-attempt artifact; bind it to one exact publication commit and manifest.
- Verify the direct-parent relationship and source hashes from that commit.
- Confirm no-change, missing-artifact, failed-push, stale-run and mismatched-attempt cases stop without touching state.
- Keep source/public diagnostics free of private context; retain analytical artifacts in private storage.
- Complete fresh validation, protected promotion, connector retrieval and live recovery only under their later authorizations.
