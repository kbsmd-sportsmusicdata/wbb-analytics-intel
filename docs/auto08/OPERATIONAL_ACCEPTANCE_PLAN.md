# AUTO-07 — Operational acceptance and recovery

Local predeployment gates passed; live controlled deployment gates remain pending. Do not activate schedules or repository changes until reviewed. Tests include synthetic control fixtures/mocked API and local Git push conflict; neither is evidence of remote production behavior.

| Scenario | Expected behavior | Verification now | Required controlled live acceptance |
|---|---|---|---|
| Prior state absent | Summary only, zero comparison/lead events; initialization explicit | Baseline fixture and state tests | Seed separate protected state branch, confirm explicitly approved initialization |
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
The owner chose public analytics/state visibility on November 28, 2026. Main and state history protections are enforced; the main rule uses a single-maintainer PR record with zero independent approvals. The main-only owner approval environment is configured. A dedicated selected-repository GitHub App, protected private-key secret and separate sole-App updater rule are required before publication; registration/key entry remain owner steps. Built-in job tokens stay read-only. Prepare mode writes only an isolated local transaction and public review artifact. Neither preparation nor a green validation run authorizes a remote promotion.

Keep both automatic flags false. Before publication, verify native/feed parity, exact source binding, eight-hour freshness, owner-attested protection versions, App identity and approval gate. After publication verify actual connector retrieval of the compact pointer and referenced files, durable consumer acknowledgement, duplicate/failure/rollback/concurrency behavior and two fresh cycles. Local tests and plan inspection do not substitute for these controlled live acceptance checks.
