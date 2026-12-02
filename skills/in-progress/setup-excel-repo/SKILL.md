---
name: setup-excel-repo
description: Configure a new or existing repository for versioning Excel workbook logic and structure.
disable-model-invocation: true
---

# Setup Excel Repo

Run only when the user explicitly invokes `/setup-excel-repo`. Configure the current Git repository without running Excel. Setup is independent of Matt's setup and does not require a workbook. After setup, agents start from the repo instructions, not this command.

Before discovery or planning, run `node "<Base directory>/check-references.mjs"` using this skill's reported **Base directory**, not the target repository. A successful check means the [shared Excel procedure](references/excel-setup.md), its contract and standard, and the glossary procedure used by [engineering conventions](engineering-conventions.md) are readable inside this installation. Use only those bundled references; do not invoke another skill or fetch a replacement.

If the checker or a reference is missing or unreadable, report the install path and failure, then stop before planning. Tell the user to reinstall with `npx skills@latest add ciahciach/skills --skill setup-excel-repo` in the same scope (add `-g` for a global installation), reload Kilo VS Code and retry. If Node.js itself is unavailable, report that prerequisite instead. Do not run the installation as part of setup.

1. **Plan:** Follow Discover, then identify the tracker and draft only the missing minimum using [engineering conventions](engineering-conventions.md), not Matt's setup interview or template. Then follow the shared Excel Plan using that tracker. Combine edits to a shared instruction file before showing the diff.
2. **Confirm:** Show one proposal with the exact Excel and minimum engineering diff, marking the glossary diff for separate explicit approval. Report the shared procedure's findings and unresolved dependencies. If there is no change, write nothing. A revised diff needs fresh approval. Standalone invocation is not consent to write, publish Issues or operate on a workbook.
3. **Apply and check:** Follow the shared procedure's Apply and Check step for the approved diff, and the glossary procedure for separately approved glossary edits. Read back the engineering links and next ADR location, and show the actual diff including new files. Do not install anything, mutate the tracker or publish Git changes.
