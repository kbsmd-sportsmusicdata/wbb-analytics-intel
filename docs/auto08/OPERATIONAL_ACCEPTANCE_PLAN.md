# AUTO-07 — Operational acceptance and recovery

Local predeployment gates passed; live controlled deployment gates remain pending. Do not activate schedules or repository changes until reviewed. Tests include synthetic control fixtures/mocked API and local Git push conflict; neither is evidence of remote production behavior.

| Scenario | Expected behavior | Verification now | Required controlled live acceptance |
|---|---|---|---|
| Prior state absent | Summary only, zero comparison/lead events; initialization explicit | Baseline fixture and state tests | Seed private state branch, confirm manual initialization |
| Successful fresh publication | Source binding and native/standard-runtime parity, then bounded feed; promote separately | Both frozen fixture runs; exact event-key parity; fallback only | Actual PyArrow parity, two consecutive fresh publications, inspect remote commit/readout |
| Same source/same hashes | NO_CHANGE; no new feed or push | Synthetic state/feed test | Repeat known accepted run; check no remote revision change |
| Same run conflicting hashes | BLOCKED; no new feed; pointer unchanged | Synthetic control | Inject test-state conflict on isolated store |
| Stale or future source | Reject by freshness policy | Tests | Validate aged/invalid binding in controlled test |
| Missing/failed upstream binding | Block promotion and no new referrals | Mock publication tests, operational receipt tests | Exercise failed upstream/artifact and manual mapping |
| Schema/config/member/context drift | Fail closed, review contract | Native runner and state tests; source parity | Inject reviewed test branch mismatch |
| Missing/corrupt native receipt or outputs | Reject release, no pointer advancement | State tests | Test isolated corrupted staged file |
| Feed page corrupted or oversized | Reject integrity/size; no accepted feed | Actual paired fixture corruption test; synthetic UTF-8 size test | Tamper candidate page or reader fetch |
| Historical retrieval unchanged | No fresh historical signal; selected values must agree | Real frozen fixture audit | Verify later re-publication of historical data |
| Promotion interrupted before push | Remote untouched; discard isolated checkout | Existing local orphan recovery/state tests and failure receipts | Cancel/fail before push on isolated store |
| Competing push / network uncertain | Never force or auto-retry; verify remote | Local bare Git competition, synthetic receipt | Protected test branch competing transaction; verify remote winner |
| Rollback | Older accepted release only; high-water mark preserved; compact pointer suppresses fresh referrals | Synthetic rollback + duplicate/readout tests | Authorized isolated rollback, verify both pointers and next new release |
| Stale/missing/damaged reader pointer | Block; no fresh referrals | Synthetic readout/receipt tests | Connector retrieval and digest checks at pinned state commit |
| Attempt receipt artifact unavailable | Unknown/blocked; no fabricated result | Design only | Interrupt job/upload to verify consumer stops |

## Review decisions
Private analytics repository, separate `analytics-state`, protected environment, action pinning and least privilege; no upstream patch or downstream workflow installation yet. Set both automatic flags false until manual parity/validate/promote and failure tests accepted. The upstream binding artifact is still required for automatic mode. Before promoting, verify standard-runtime native and feed gates, source publication and actual state branch. Confirm actual connector can access every compact file (including pointer and referrals) and private repo authorization; if not, use authorized read-only runner or alternate compact publication. Retention and access review required. Store consumer acknowledgement durably and atomically; the provided local readout does not write it. Scheduled intelligence activation remains separate from controlled deployment.
