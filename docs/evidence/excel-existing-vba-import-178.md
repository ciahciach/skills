# Existing VBA Module Import: #178 Evidence

**Decision: `NOT_VERIFIED`.** Keep routine desktop import blocked. No workbook was opened, saved, compiled or run for this review. This record does not qualify another profile, backend, build, or native UserForm import.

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

## Evidence Still Needed

Recover the exact retained artifacts and compatible receipts if available. Otherwise pin a restricted XLSM fixture, revision, backend/version and Excel build, and separately authorize the missing no-op/import saves on distinct copies. Record the opening controls, no-op save and independent reopen, reviewed no-write plan, approved copy-only save, independent readback and private re-export. Verify the four edits and all preservation controls, including hidden attributes and actual type-library dependencies where present; document the evidence for absence if the fixture has no such dependencies. Verify that the source and approved sync remain unchanged. Do not substitute another backend automatically.

Bind explicit VBE compilation and a pre-agreed scenario with observable expected results to separate disposable copies of the exact verified result. Obtain separate approval and record separate results for each. Do not use successful compilation as evidence that the scenario ran.
