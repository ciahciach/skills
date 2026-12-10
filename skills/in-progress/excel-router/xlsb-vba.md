# XLSB standard VBA modules

Check VBA format support, not just whether an interface opens `.xlsb`. For an explicitly authorized COM route, use `excel-com-safe` and an owned Excel instance. Resolve the existing named `VBComponent`, verify `Type = 1`, and update its `CodeModule` using `DeleteLines` and `AddFromString`. Decode exported `.bas` with the established encoding and remove export-only `Attribute` lines after checking preserved metadata. Do not replace the component or modify `vbaProject.bin` directly.

## Isolated qualification

Use two fresh, byte-verified copies of an isolated `FileFormat = 50` fixture, with two standard modules, a UserForm, references and a sheet sentinel. Save one without edits and change only the target module in the other. Independently reopen both read-only, with macros and events disabled and links not updated. Compare module kinds and source, references, the inspected form properties and controls, and sheet invariants. Compilation and execution are separate checks.

Export compared `.frm` files with the same basename in separate directories: `OleObjectBlob` stores the `.frx` filename. After Save, differences in workbook or `.frx` hashes are not proof of corruption. Compare what Excel loads. A simple fixture does not certify uninspected form resources. COM `pywin32` 312 with Excel `16.0.20527` passed both saves and independent readback on an isolated fixture; `.frx` hashes differed even though inspected form state matched.

## Guarded deployment to PERSONAL.XLSB

End the isolated trial first. Start a separate production decision only when repository policy permits an in-place deployment and the user explicitly authorizes the exact module and target. The result is a deployment decision, not qualification or a production `PASS`.

Use `operation=update-existing-vba-module`, `profile=application`, `class=save`, `target_kind=target`, `boundary=local-personal-production`, `effects=[save-personal]`, and `controls=[independent-readback, opening-effects, preserve-vba-project, verified-backup]`. Supply the observed Excel environment and `pywin32-com` version with method `update-standard-module-in-place`. Replay verified evidence for the same method, version and environment under the synthetic boundary `isolated-xlsb-vba-semantic-form-check`, effects `[save-separate-copy]` and controls `[independent-readback, no-op-preservation, opening-effects, preserve-vba-project, targeted-module-edit]`.

In `personal_deployment`, set `authorization` to `execute` only with explicit consent, set `synthetic_reference` to the replayed evidence reference, and list only completed `preflight` checks:

- `startup-path-confirmed`: identify the actual local startup file.
- `excel-closed-and-target-unlocked`: user closes their Excel sessions; verify no lock. Do not attach to or terminate the user's processes.
- `verified-backup`: hash the full backup and current original and confirm they match; plan recovery before writing.
- `module-diff-reviewed`: compare the saved target module with the expected source and review the planned diff; confirm it targets an existing standard module only.
- `safe-open-ready`: establish effects and apply [runtime controls](runtime.md), including no implicit macros, updates or refresh. Stop if an unexpected workbook opens or safety controls cannot be established.
- `independent-readback-ready`: have a separate read-only reopen and comparison plan for the module and out-of-scope components. Readback is still pending, not passed.

The selected route has `basis=guarded-personal-deployment` and `target_verification=PENDING_READBACK`. Recheck the preflight before writing, perform one save, close, and independently verify. Never put a production attempt into `trial`, relabel synthetic evidence as a production result or repeat a save of uncertain outcome.

## VBA readback and standing approval for XLSB and XLSM

Apply the same independent readback controls to `.xlsb` and `.xlsm`, without treating evidence for one format as evidence for the other. Check signatures, protection and opening effects for the actual target. Use the normal save route for other files; the guarded `personal_deployment` route is specific to `PERSONAL.XLSB`.

An explicit standing owner policy may authorize saving a defined set of workbooks for requested VBA updates. Use it without a second confirmation only when the exact target and requested change are covered and the repository permits the intended write. Standing approval does not qualify the method, waive backup or readback, or authorize a write during diagnosis or review alone.

Excel regenerated the two GUID values in a UserForm's `Attribute VB_Base` in an observed `.xlsb` save. This behavior was not verified in `.xlsm`, but the same comparison rule applies if the difference is observed there. `VB_Base` is not `ProjectID`. The owner may explicitly grant standing acceptance for this difference across a defined set of workbooks and forms. In the before/after comparison, normalize only the two GUID values in the existing attribute, not the entire attribute, its syntax, or other metadata. Still compare the form's name and type, source, inspected design and controls, remaining attributes and project references. Report the accepted difference; treat any other mismatch or an unverified invariant as outside the exception. Approval of metadata is not approval to write.
