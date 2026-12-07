# Existing VBA Module Import: #178 Evidence

**Decision: limited synthetic qualification `VERIFIED`.** No-op, dry-run, copy-only import, independent readback, private re-export and explicit VBE compile passed for one pinned synthetic XLSM. The separately authorized operator scenario returned `42` after confirming read-only access and left the file hashes unchanged. Automated COM scenario execution was not verified. Keep routine desktop import blocked; this result does not qualify another input, profile, backend, build, or native UserForm import.

## Historical Scope

[The #32 synthetic trial](https://github.com/ciahciach/skills/issues/32#issuecomment-7172541831) used direct Excel COM (`DispatchEx`, pywin32 `312`), Excel `16.0` build `20527`, and repository revision [`128a3ed`](https://github.com/ciahciach/skills/commit/128a3ed). It edited four existing components in place in an isolated synthetic XLSM: a standard module, a class, a worksheet document module and `ThisWorkbook`. A neighboring module was left unchanged. The trial did not add or replace components, change references, or test a UserForm.

The operation under review is `existing-vba-module-import` for the `restricted-xlsm` profile. The historical fixture passed the pilot's package check, but full profile and receipt conformance were not re-established. The published SHA-256 pins identify the historical input and saved copy; the pinned files were not recovered for this review:

- Base: `017ca9d40d053e5a191a94decc5a6593840da1f6294d986c8419e3c72d289469`
- Saved copy: `06b83fb48a0fa4b24fb4f6598d447c7d69f0f896a011fc97a8a14c43016fd2d9`

## Reusable Observations

| Check | Historical observation and limit |
| --- | --- |
| No-op save and reopen | The trial saved a separate copy without editing it and reopened it independently. The trial compared observed source and preservation on that fixture; this is not a current, pinned no-op receipt. |
| Dry-run | Inspection of the surviving local trial script shows that its dry-run compared expected lines and workbook hashes without writing. It did not execute the reviewed `vba-plan`/`vba-prepare` workflow or bind its plan to an approved sync. |
| Copy-only save and independent readback | A separate Excel instance reopened the saved copy and observed all four changes. The trial reported matching host identities, neighbors, observed attributes, references, topology and adjacent package parts, and an unchanged base. It did not exercise the approved sync workflow or verify a dependency on the project's type library. A matching reference list does not establish that no external consumer exists. |
| Re-export | The local script shows temporary component export for attribute comparison. No private `vba-verify` re-export bound to the reviewed plan and exact saved copy was reported. |
| Explicit VBE compile | `NOT_RUN`. |
| Agreed fixture scenario | `NOT_RUN`. |

Apply the current [preservation decision in #109](https://github.com/ciahciach/skills/issues/109#issuecomment-7318178487), not the historical acceptance label. [PR #110](https://github.com/ciahciach/skills/pull/110) adds the passive workflow; neither it nor the [separately scoped UserForm evidence](https://github.com/ciahciach/skills/pull/155) qualifies desktop import of existing modules.

## Authorized #178 No-op Trial

An isolated COM writer (`DispatchEx`, pywin32 `312`) created a new unsigned XLSM on Excel `16.0.20527.20194` x64 at revision [`6c400c2`](https://github.com/ciahciach/skills/commit/6c400c2). Passive inspection of the closed file passed the restricted package check and matched the five expected sources. Four modules contribute to a synthetic result; the fifth, unchanged driver calls them. The agreed scenario expects `42` after the four proposed edits, without workbook writes. The fixture has no external type-library consumer by construction; its own reference check covered only standard Office/VBA libraries and is not evidence about outside consumers.

- Base SHA-256: `28be5db2b46b164f309b907f8fd5c3e66b82b9ff9cc6727e2fdf1882c0dd0de9`.
- No-op copy SHA-256: `71ca88cfe03c295cc80bb18dc3dfc623d6e4cfe3dd1d2db7c915a94d0a454875`.
- Three distinct owned Excel processes performed the read-only baseline capture, a single `Save()` with no VBA editing or inspection by the writer, and the independent read-only reopen of the saved copy. All exited. Events were disabled, `UpdateLinks=0` was passed, and `AutomationSecurity` was forced to disable macros around `Open` and restored after both successful opens and a deliberate missing-file error. The restricted package and runtime checks found no XLM, links, queries or connections; AutoSave was off.
- Comparison matched all module source and checked attributes, reference identities and state, project topology, host identities and other checked package parts. The base hash stayed unchanged. No synchronization point was created or advanced.
- **Preservation: `FAIL`.** In `xl/workbook.xml`, Excel updated the local path to the exact copy directory and removed an empty `functionGroups` element with `builtInGroupCount="19"`. Accounting for those two changes leaves matching workbook XML. The existing comparator does not permit removal of `functionGroups`; the absence of custom child groups is not approval to ignore the change. The failed copy was not promoted or reused.
- **`NOT_RUN`:** end-to-end `vba-plan`, import, `vba-verify` re-export, explicit VBE compile, and the separately approved scenario. Compile and scenario approvals applied only after verified import.

## Stabilized Fixture Trial

At revision `8d9cb45`, Excel `16.0.20527.20194` x64 and pywin32 `312` created a new fixture. A separate preparation save removed the empty `functionGroups` before the fixture was pinned. The subsequent no-op on a fresh copy and independent reopen passed the unchanged comparator; only the allowed `absPath.url` change was observed. The original failed no-op copy was not reused.

- Prepared base SHA-256: `2537da0670781c4e412006525518f83954da34a220e33cb0f82634799c3e1b5c`.
- Successful no-op SHA-256: `f5643d7af8756bd454ffb7d9e3a468a6a3caa27f4891f20cd3d489171c55bdb5`.
- Preparation/no-op probe SHA-256: `50fbf90434b9363aaf917d61ca98a6d15cdaa54acd653e4ce76a14095574fcd0`.
- `vba-plan`: `PASS`, no file writes during planning. The approved plan SHA-256 was `8c57a2520d1904b7f70f2f5f7bf0fa60d1da6d9c80cda5483f2279d7cef26e78`. Initial synchronization existed only in the isolated synthetic harness and did not advance.
- `vba-prepare`, single Excel save and independent read-only reopen completed. Saved SHA-256: `410a11682fc7f7352ce81dab3db610f727143b8856fbd53ae1f16f3c0e3542d6`; reopen snapshot SHA-256: `626d2f7b42c8710cb21c378924fc48e60602901b222feaeb7874ac99fd00a459`; import probe SHA-256: `3a2e5d43133e98730dbf72239f002a64fb32347d469b69a288c2b60145789716`.
- `vba-verify`: `FAIL`. All four expected code changes, the neighboring module, module metadata, host names, ordered references, project topology, saved `dir` metadata (excluding source offsets) and project name-map matched. The edit save reintroduced `functionGroups` in `xl/workbook.xml` alongside the expected local path update. No other compared non-VBA part differed. Both owned processes exited, the saved hash was accounted for, and the base, retained bytes and sync stayed unchanged. No verified re-export was produced; compile and scenario were `NOT_RUN`. Do not use the failed candidate.

## Custom Category Preparation

A fresh preparation with an explicitly assigned custom UDF category stopped at `Application.MacroOptions` with a COM error, before a file save. The owned Excel process exited. No Office policy change, alternative backend, or no-op on that input followed. Probe SHA-256: `a2505f3731eb6ee300ffc8dd4996df240cc46a103dfef3b7e146b5e015df055f`.

## Verified Copy Import

The successful save path used a fresh fixture with the default `functionGroups` present, not either failed copy. Before its physical no-op save, the owned writer read the VBA project inventory without making any edit. Excel reported `Saved=True` after the read. The independently reopened no-op preserved `functionGroups`; only `absPath.url` changed under the existing comparator. This differs from a save without reading the project first. The import writer performed the same inventory check before making the four approved single-line `CodeModule.ReplaceLine` edits and saving once. No component was removed, added or reimported.

| Artifact or observation | Value |
| --- | --- |
| Operation and profile | `existing-vba-module-import`, `restricted-xlsm`, specific synthetic fixture only |
| Backend and revision | direct `DispatchEx`, pywin32 `312`, Excel `16.0.20527.20194` x64, Git `8d9cb45` |
| Base SHA-256 | `0ad88bdaa1115635a378695ead756de1d680ec8259d7993dc4affa7dde62d994` |
| No-op SHA-256 | `9546faac27786d8c054f3a3c1afd7ca2b002f8444e38d5f38f30f7318bcbc260` |
| `vba-plan` SHA-256 | `c99fee412896cd130146d62ae1ded94861159bf65133cad49c6311a8d3698843` (exact plan separately approved; no writes during dry-run) |
| Verified saved SHA-256 | `86c9f95a5c92eabc764ab731973bb311b7f8b968b721f38f6e095a456d1d8e28` |
| Independent reopen snapshot SHA-256 | `a69500a019ba93c3dc8d51a20536ea5215dc9f8fc713f29a425da2b95c544b25` |
| Private re-export SHA-256 | `01e5e19fabff822ab94f5c6753a583a8ee4cad945d7038e873c1d7cf17cc405d` (matches proposed source) |
| `vba-verify` manifest SHA-256 | `2a8a1306bef127e6d7c3354db6f5d409f1ab8012a352285eb18dd7bdeb9ac3f7` |
| No-op and import probe SHA-256 | `25f11570505c3191014d28a7355e27cb72ed55b14e3e9e906ef5de7d60154d18`, `4bd7aeac5d5050ff24f3ec9cab636ac23026bd82fb7c1c1abc59ccd070eec428` |

`vba-export`, no-write `vba-plan`, approved `vba-prepare`, one physical save, independent read-only reopen and `vba-verify` all passed. All four sources matched the reviewed edit and the neighboring driver source was unchanged. Workbook and worksheet hosts, ordered and unbroken references, project topology, hidden attributes (including those serialized in saved module streams), saved `dir` metadata other than source offsets, project name-map and adjacent workbook parts matched under the existing checks. No `ProjectId` comparison was used. Only standard Office/VBA reference libraries were present. The fixture was authored from scratch with no other project, component consumers or external calls; the driver depends internally on the four test modules. This construction plus the reference inspection supports absence of any external type-library dependency in this fixture; it says nothing about consumers of another workbook.

The guarded opens used `UpdateLinks=0`, `ForceDisable` around `Open` (restored after both success and a deliberate open error), disabled events, and verified that the fixture had no XLM, queries, connections or links and that AutoSave was off. The writer and reader were separate owned processes and exited. The pinned source, retained bytes and isolated initial sync stayed unchanged. No existing synchronization point moved.

## Separate Runtime Checks

The two automated tests used separate byte-exact disposable copies of the verified result, in distinct owned Excel processes, without saving. The byte hashes of both copies, the verified result, the source and sync remained unchanged after shutdown. Runtime probe SHA-256: `4d87fd7693afcab369e6a734426c497e80eb1ec68eab3a5308462ab5ddeeb791`.

| Check | Outcome |
| --- | --- |
| Explicit VBE compile | **PASS.** The exact workbook project was active in design mode. Explicit command `578` returned without an error, transitioned from enabled to disabled, and left the same project in design mode with no visible owned modal dialog. No macro was run in this phase. Receipt SHA-256: `e543be5a2278aaf2ca7ba69af5bcef76a999f5f4f8b89c0cc3efa4bbc2377dd4`. |
| Guarded COM scenario | **NOT_VERIFIED.** `Application.Run` for the agreed driver on the separately authorized, guarded-open copy did not return numeric `42`. Excel reported the macro was unavailable or disabled. No policy or setting was weakened and no automatic fallback ran. Receipt SHA-256: `79f015f0bd814c7b337098e6f7466a9a0eb67133a6fa3086d66a6266808ccb81`. |
| Separately authorized operator scenario | **Expected result observed; read-only opening `NOT_VERIFIED`.** On a third byte-exact copy, the operator reported numeric `42` and closing without saving, but reported no Boolean output from the `ReadOnly` check. Independent post-run checks matched all seven pins: operator copy, verified result, pinned source, live synthetic source, retained version, sync and verification manifest. No Excel lock marker remained for the operator copy. Unchanged bytes do not prove it was opened read-only. Receipt SHA-256: `01bbe48ece1673351d6182590a0642c99a1993987bafb9a330e04dc590a63403`. This is operator evidence, not an automated COM scenario qualification. |
| Controlled operator reopen | **PASS.** The operator reopened the same dedicated scenario copy, whose bytes had been verified after the first run. The operator confirmed `ReadOnly=True` before calling the agreed function, observed numeric `42`, and confirmed closing without saving. The scenario copy remained separate from the compile copy and the verified result. A new independent check matched all seven pins again and found no lock marker. Receipt SHA-256: `dbf2cd295ffb20b7f6da1305869827133fb124f5004c3b62b72a5231b127ab25`. This closes the opening-control gap in the operator scenario only. |

## Qualification Boundary

The router ledger retains the separate synthetic COM results for no-op, copy import, compile, and the unverified automated scenario. The operator result is not a router method and does not change the automated scenario result. The successful input had the default empty `functionGroups` present and the no-op writer read the VBA inventory before saving. Neither of those scope conditions can be dropped based on this trial. No evidence here authorizes a production target write or advances an existing synchronization point.
