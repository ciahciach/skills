# Existing VBA Module Import: #178 Evidence

**Decision: `NOT_VERIFIED`.** Keep routine desktop import blocked. The controlled no-op save and independent reopen completed, but preservation failed. This record does not qualify another profile, backend, build, or native UserForm import.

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

## Evidence Still Needed

Resolve the observed `functionGroups` removal before another save. A separately authorized, newly prepared synthetic baseline may demonstrate no-op preservation without changing the comparator. Do not adopt the failed copy as the baseline or silently ignore the difference. Then obtain a reviewed no-write plan, an approved copy-only save, independent readback and private re-export. Verify the four edits and all preservation controls, including hidden attributes and actual type-library dependencies where present; document the evidence for absence if the fixture has no such dependencies. Verify that the source and approved sync remain unchanged. Do not substitute another backend automatically.

Bind explicit VBE compilation and a pre-agreed scenario with observable expected results to separate disposable copies of the exact verified result. Obtain separate approval and record separate results for each. Do not use successful compilation as evidence that the scenario ran.
