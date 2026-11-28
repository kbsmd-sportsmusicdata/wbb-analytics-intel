# Accepted parity reference

The original accepted v0.2 archive is required at `fixtures/v02.zip`.

Original filename: `WBB_Analytics_Intelligence_v0.2_Accepted_Release.zip`

SHA-256: `490fd208b00d3b967411f6245db72f171c43550f62659418e8875a46e3de867e`

The exact original is included in this preparation package. Its checksum, all 36 manifest-listed files, and its governed source/output restrictions have been locally verified. Do not regenerate the expected outputs, substitute a test-only release, or recompress the archive.

The public source fixture is generated inside the manual workflow using `git archive` from `kbsmd-sportsmusicdata/wcbb-espn-analytics-pipeline` at commit `ced59886b3ee183503f1697db3acd42ba562af52`, including `data/reference`, `data/processed` and `data/benchmarks`. The frozen runs are `20261126T085846Z` and `20261128T003152Z`. The runner verifies the manifests, schemas, original Parquet hashes and governed input hashes.

Neither frozen run is a fresh production publication.
