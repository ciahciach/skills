# Power Query integration evidence

| Field | Value |
| --- | --- |
| Mode | synthetic |
| Evidence class | native-desktop |
| Repository | `ciahciach/pq-integration-sandbox` |
| Integration PR / execution Issue | #11 / #10 |
| Authorized merge | `e51a54cf09b429e117ac343767027fe05db0306e` |
| Job / attempt | `3ba9faf7b4c0d1ecfdfa2ff6150e9716870af71aee8886f7f77f15c3fdc3ea28` / `b49caafa30e24a89a5085b2b8fec6fa9` |
| Desktop and interface | Windows desktop / Excel 16.0 build 20527.0 / pywin32 312 |
| Baseline profile reference | https://github.com/ciahciach/skills/pull/58 |
| Procedure qualification (separate from this attempt's verification) | Exact synthetic stage B qualification attempt for #126; not a routine write qualification |
| Source commit | `e0f2f41a7910eaf6ed667359715ed66526b35664` |
| Proposal SHA-256 | `04905d01af922917509dfb05d8c371d22ba125b6cefd9cf5fd0670e411147351` |
| Executor revision | `1c26840afc9504a18b7b9927b4dfd3fcff2b7260` |
| Predecessor job | `a65ffd796cda0d461b750e4806161d09c0e88887eff8b807f5c7b4a472e9d0f2` |
| Input version / SHA-256 | `pq-eaa243144a8a49e7b0ce9d9989460790` / `dcc4934b1532f594d8261d15f290c3e8f155782a052154f2e8ccfaeebbb0c091` |
| Approved synchronization record SHA-256 | `43d05a7e6ea1ac3e7c1cfc85ad41fe9498e0e6089d45c874179387563f06dab8` |
| Output version / SHA-256 | `pq-b49caafa30e24a89a5085b2b8fec6fa9` / `1b7a36c2751ae663f02b9b7525d1748f6cbe03ca0efb1e11e2726df9b1955ad0` |
| Verification | verified |
| Owner acceptance | not-accepted |
| Pre-write eligibility | pinned inputs and qualified procedure checked |
| Save evidence | copy save attestation and output SHA-256 |
| Passive package evidence | passive M, load wiring and adjacent parts comparison; changed Excel save metadata fields: absPath.url, revisionPtr.documentId |
| Reopen evidence | independent read-only desktop attestation and byte comparison |
| Excel process after save | normal |
| Excel process after readback | normal |
| Read-back tables, ranges and connections | PilotTable; Odbior!B5:B6; Connection; PilotNeighborTable; Odbior!E5:E6; Connection1 |
| Package-confirmed connection to query mappings | Connection -> PilotLoaded; Connection1 -> PilotNeighbor |
| Data Model present | no |

| Check | Result |
| --- | --- |
| Saved only a separate copy | True |
| Independent read-only reopen at the exact output hash | True |
| All intended M and adjacent M matched | True |
| Worksheet load destinations and connection mappings preserved | True |
| A input, original workbook and approved sync preserved by SHA-256 | True |
| Refresh requested by adapter | False |
| Macros permitted by adapter | False |
| Link updates permitted by adapter | False |

Scope: Single synthetic #52 worksheet-load profile only. Opening controls are procedure attestations, not monitoring of all Excel activity. Preserved worksheet caches and package markers corroborate them for this synthetic profile. No network isolation is claimed.

Verification does not advance the synchronization point, accept an output as a base, or grant structural write access. This report identifies the private copy by version and SHA-256, not by its local path. Do not add binaries, cell data, M text, secrets, or private paths to published evidence.

Passive package evidence lists changed Excel save metadata fields, not their values. The [window geometry exception](pq-integration-job.md#run-the-job) applies only to copy verification for the synthetic #52 job.
