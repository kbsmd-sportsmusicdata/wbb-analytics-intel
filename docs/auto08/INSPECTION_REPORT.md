# AUTO 08 preinstallation repository inspection

Retained baseline from before installation on November 28, 2026. The files and state branch have since been installed; see `NEXT_STEPS.md` for the installed workflow and remaining gates.

Observed November 28, 2026. Repository metadata and files were read through the GitHub connector; settings were read through the signed-in GitHub interface. Secret values were neither requested nor read.

## Exact repository topology

| Component | Observed result |
|---|---|
| Analytics repository | [kbsmd-sportsmusicdata/wbb-analytics-intel](https://github.com/kbsmd-sportsmusicdata/wbb-analytics-intel), private, owner is a personal account |
| Repository ID | `1475393514` |
| Default branch and current commit | `main`, `12a19222bb7b79e8979c57ca4be187338ca343a2`, initial commit |
| Root files | `.gitignore`, `README.md` only |
| Engine and fixture installation | Absent |
| State branch | No `analytics-state` branch returned by inspection |
| Classic branch protection | No configured rule listed |
| Rulesets | None; UI explicitly says rulesets will not be enforced on this private repository until the account setup changes |
| Environments | None |
| Repository/environment Actions secrets | None listed |
| Repository/environment Actions variables | None listed |
| Actions policy | All actions allowed; full-SHA requirement unchecked |
| Default Actions token | Read repository contents and packages; creating/approving PRs unchecked |
| Private reusable-workflow access | Not accessible from other repositories |
| Artifact/log retention | 90 days at repository level |
| Auto-merge | Disabled |
| Source repository | [kbsmd-sportsmusicdata/wcbb-espn-analytics-pipeline](https://github.com/kbsmd-sportsmusicdata/wcbb-espn-analytics-pipeline), public, separate repository |
| Source branch protections | No classic rules or rulesets listed |

The initial analytics commit is **not** an engine revision and must not be used as `WBB_ENGINE_SHA`. That variable must be the full commit created by a later authorized installation.

## Candidate integrity and fixtures

The recovered v0.3.1 candidate ZIP is 584,809 bytes with SHA-256 `d0d28a14eeb4067115229163294efb5fecb9ecfddb3eadb7e39df10ce2391a0e`. Its 160 manifest-listed file hashes match. The package status remains a review candidate.

The source fixture commit is [ced59886b3ee183503f1697db3acd42ba562af52](https://github.com/kbsmd-sportsmusicdata/wcbb-espn-analytics-pipeline/commit/ced59886b3ee183503f1697db3acd42ba562af52). Both frozen runs are present in the local downloaded source archive: `20261126T085846Z` and `20261128T003152Z`. All 12 required source Parquet hashes match the candidate receipts; source manifests and native output hashes also match. The workflow creates its own fixture archive from a checkout of this exact commit.

The original accepted v0.2 ZIP was recovered from [the existing ChatGPT file](https://chatgpt.com/library/file/libfile_e01467d4f9348191b78eb93685f97563). Its SHA-256 matches `490fd208b00d3b967411f6245db72f171c43550f62659418e8875a46e3de867e`. The archive's 36 manifest-listed files, five governed context files, source bytes, output bytes and native restrictions pass `engine/audit_v02.py`. It is included as `fixtures/v02.zip` in the installation overlay.

The local environment provides Python 3.9.6, pandas 2.2.3, NumPy 2.0.2, PyArrow 17.0.0 and pytest 8.3.4. `engine/parity.py` passes all 12 native CSV comparisons against the original accepted archive, byte-for-byte, and the independent feed audit passes all 12 checks. This verifies actual PyArrow behavior locally. It does not certify the proposed Python 3.11, NumPy 2.3.5, PyArrow 22.0.0 and pytest 8.4.2 GitHub runtime.

## Workflow topology decision for review

The original combined downstream workflow assumes it runs **inside the source repository**: `github.repository` means the source, and `workflow_run` listens there. Moving it unchanged into the analytics repository would misidentify the source, fail its separate-repository check, and not subscribe to another repository's runs.

The source repository is public. Publishing private analytical artifacts there would expose them to people with repository read access. GitHub documents [artifact download access](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts). Therefore this package proposes a dedicated manual parity-only workflow in the private analytics repository. It checks out the public fixture at a hardcoded commit and uses only the built-in token with `contents: read`. No private-repository read token, state writer, environment, state branch, publication binding, or automatic trigger is needed for this step.

The original full workflow is retained as review material. Future private validation/promotion needs a separately reviewed orchestration mechanism; a cross-repository `workflow_run` subscription is not supplied by simply moving the YAML. See `UPSTREAM_BINDING_REVIEW.md`.

## Protection and credential findings

No automation credentials are configured in the new repository, so there is no deployed token scope to validate. The installed interactive GitHub connector is broad (all owned repositories and write-capable permissions); it was used read-only for this inspection and is not a proposed workflow credential.

GitHub documents private branch protections for qualifying [plans](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches). The observed ruleset UI nevertheless reports no private enforcement here. Resolve that discrepancy and verify an enforced configuration before enabling a state writer. Creating a JSON rule or seeing a Save button is insufficient evidence of enforcement.

Private environment secrets and deployment approval rules have different plan requirements. In particular, required reviewers in private repositories are not provided by all plans supporting private environments. Confirm the actual entitlement using GitHub's [environment guidance](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments). No promotion credential should be configured while that release-control design is unresolved.

Fine-grained credentials can be restricted by owner, selected repository and permission, as described in [GitHub token guidance](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens). A contents-write credential is not itself a branch-specific authorization. Branch enforcement and the workflow's credential-release controls must constrain it.

## Outstanding gates

| Gate | Status |
|---|---|
| Local preparation and candidate integrity | Complete |
| Accepted v0.2 ZIP hash and contents | Complete; exact original included and locally audited |
| Remote engine installation and commit pin | Not authorized or performed |
| Python 3.11/PyArrow 22 native and feed parity on GitHub | Pending authorized manual run after fixture/installation |
| State branch and enforced access controls | Absent; independent promotion blocker |
| Run-bound upstream publication artifact | Absent in live source workflow |
| Live connector retrieval, remote concurrency/recovery, two fresh releases | Future acceptance work |
| Automatic workflows, promotion and schedules | Outside current authorization |

All MART04 native/provisional restrictions remain intact. No metric, confirmed role, eligibility rule, combined denominator or prospect ranking was added.
