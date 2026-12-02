# In Progress

Beta. These skills are public on purpose: try them and tell me what breaks. They're excluded from the plugin and the top-level README until they graduate to a stable bucket, they get no docs pages, and they can change or disappear without warning.

The plugin won't give you these. For betas other than `setup-excel-repo`, install one directly:

```bash
npx skills@latest add mattpocock/skills --skill=<name>
```

- **[loop-me](./loop-me/SKILL.md)**: Grill yourself into implementable workflow specs over multiple sessions, using the current directory as a stateful workspace. User-invoked.
- **[writing-beats](./writing-beats/SKILL.md)**: Shape an article as a journey of beats, choose-your-own-adventure style. Pick a starting beat, write only that beat, then pivot to the next, until the article reaches a natural end.
- **[writing-fragments](./writing-fragments/SKILL.md)**: Grilling session that mines you for fragments (heterogeneous nuggets of writing) and appends them to a single document as raw material for a future article.
- **[writing-shape](./writing-shape/SKILL.md)**: Take a markdown file of raw material and shape it into an article paragraph by paragraph, arguing format choices at each step.
- **[claude-handoff](./claude-handoff/SKILL.md)**: Hand the current conversation off to a fresh background agent that picks up the work immediately, seeded with a handoff summary via `claude --bg`. User-invoked.
- **[setup-ts-deep-modules](./setup-ts-deep-modules/SKILL.md)**: Wire dependency-cruiser into a TypeScript repo so each package is a deep module: implementation hidden in subfolders, reachable only through its entry-point files, tests exercising it through those. User-invoked.
- **[setup-excel-repo](./setup-excel-repo/SKILL.md)**: Configure or adopt a repository scaffold for Excel workbook versioning, even before the first workbook. User-invoked; it needs no prior Matt setup run. See the standalone install below.
- **[excel-router](./excel-router/SKILL.md)**: Select a scoped interface for Windows Excel work in Kilo VS Code by evidence or bounded synthetic qualification. Model-invoked.
- **[excel-com-safe](./excel-com-safe/SKILL.md)**: Use explicitly selected Windows Excel COM safely, including bounded synthetic formula and native UserForm probes. Model-invoked.
- **[software-factory](./software-factory/SKILL.md)**: Shared language for designing a software factory: the tasks it runs and the services it plugs into. Call it alongside a grilling session. User-invoked.

## Standalone Excel Setup

```bash
npx skills@latest add ciahciach/skills --skill setup-excel-repo
```

Select Kilo and the intended scope (project by default; use `-g` for global). Reload the Kilo VS Code window and invoke `/setup-excel-repo`. No source checkout, manual link or second skill is needed. To repair an incomplete installation, rerun the install in the same scope and reload the window.

For a reproducible Windows package check, run the following in an empty directory outside the source checkout, replacing `<full-commit-sha>` with the revision to test:

```powershell
npx skills@latest add "ciahciach/skills@<full-commit-sha>" --skill setup-excel-repo --agent kilo --yes
node .agents/skills/setup-excel-repo/check-references.mjs
```

The second command reads only the installed copy and needs no network or Excel. In this disposable installation, rename `references/shared-glossary.md` and rerun the check to verify that a missing dependency produces a nonzero exit code. Restore the name to pass again.

Maintainers: edit the canonical references in `skills/engineering/setup-matt-pocock-skills/`, run `npm run sync-excel-setup-references`, and commit the generated `setup-excel-repo/references/` with the source changes. `npm run check-skills` verifies the standalone directory layout and checks that the generated copies match the source.
