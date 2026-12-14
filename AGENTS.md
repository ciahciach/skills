Skills are organized into bucket folders under `skills/`:

- `engineering/`: daily code work
- `productivity/`: daily non-code workflow tools
- `misc/`: kept around but rarely used, not promoted
- `in-progress/`: beta: public on purpose, feedback wanted, not shipped in the plugin
- `deprecated/`: no longer used

Every skill in `engineering/` or `productivity/` (the **promoted** buckets) must have a reference in the top-level `README.md` and an entry in `.claude-plugin/plugin.json`'s `skills` array (the Claude Code plugin ships exactly the promoted set). Skills in `misc/`, `in-progress/`, and `deprecated/` must not appear in either.

Existing fork-local exceptions are listed in `scripts/check-frontmatter.mjs`. In particular, `co-dalej` is documented for this checkout but not shipped in the plugin; its explicit Kilo entry point is a project command.

Install commands are copied verbatim from [.agents/install-block.md](./.agents/install-block.md). `.claude-plugin/marketplace.json` is the repo's own marketplace. Every agent except Claude Code installs from it to get automatic updates, and Claude Code uses `claude-plugins-official`. Run `npm run check-skills` after changing skills or either manifest. In Kilo VS Code, `/validate-skills` also checks which `spawn` copy the extension loads. For Claude Code distribution, `claude plugin validate . --strict` is a separate compatibility check. [ADR 0002](./.agents/adr/0002-ship-as-a-claude-code-plugin.md) records the packaging decision.

Each skill entry in the top-level `README.md` must link the skill name to its `SKILL.md`.

Each bucket folder has a `README.md` that lists every skill in the bucket with a one-line description, with the skill name linked to its `SKILL.md`. The promoted buckets' `README.md`s and the top-level `README.md` group entries into **User-invoked** and **Model-invoked**; non-promoted bucket `README.md`s (`misc/`, `in-progress/`) use a flat list.

Skills in `engineering/` and `productivity/` also have a human-facing docs page at `docs/<bucket>/<skill-name>.md` (the docs tree mirrors those two bucket folders under `skills/`). The published URL is `https://aihero.dev/skills-<skill-name>` regardless of bucket: the docs path is repo organisation only. When you add, rename, or change the behaviour of a skill in `engineering/` or `productivity/`, create or re-sync its docs page following [.agents/writing-docs.md](./.agents/writing-docs.md). A finished page carries four sections: **What it does**, **When to reach for it**, **Common questions**, and **It's working if**. `writing-docs.md` holds the template, the section order, and where to hunt for the questions. Skills in the non-promoted buckets (`misc/`, `in-progress/`, `deprecated/`) get **no** docs page. The one exception is a promoted skill removed outright: its page stays, marked archived (see `writing-docs.md`).

Every `SKILL.md` is either user-invoked (`disable-model-invocation: true` plus `policy.allow_implicit_invocation: false` in `agents/openai.yaml`, reachable only by the human) or model-invoked (model- or user-reachable). See [.agents/invocation.md](./.agents/invocation.md).

[`ask-matt`](./skills/engineering/ask-matt/SKILL.md) is the router that maps every user-reachable skill and how they relate. The same trigger that re-syncs a docs page applies to it: whenever you add, rename, remove, or change how a user-reachable skill fits the flows, re-read `ask-matt`'s `SKILL.md` and update it so the map stays accurate: a new skill it never mentions, or a stale one it still routes to, is a router that lies.

To (re)link every skill outside `deprecated/` and `misc/` into the local harness skill directories (`~/.claude/skills`, `~/.agents/skills`), run `scripts/link-skills.sh`. Each entry is a symlink into this repo, so a `git pull` keeps installed skills current; re-run the script after adding, removing, or renaming a skill.

No em-dashes anywhere in this repo's prose (`SKILL.md` files, docs, `README.md`, `CHANGELOG.md`, ADRs, changesets, code comments). Where a sentence reaches for one, rewrite it instead with a comma, colon, period, parentheses, or a conjunction, whichever the sentence actually wants; never do a blind character substitution.

For passive Excel tooling changes, run `python scripts/check-excel.py` from the repo root with Python 3.14 and the `mypy` version pinned in [CI](./.github/workflows/check.yml). No Excel installation is needed. Put new passive checkers under `scripts/` (or under `skills/in-progress/excel-router/` for router code) to include them in typing. Name fast synthetic tests `scripts/test_excel_passive_*.py` to include them in the quick run. In Windows PowerShell, run `python scripts/check-excel.py --full` for the separate, bounded Windows suite, including ACL coverage. Report the quick and full results separately.

Every skill that dispatches a subagent says to start it with a fresh context window. Some harnesses (Codex, for one) fork the parent conversation by default, and a fork inherits the parent's context, which is what the subagent was meant to escape.

## Agent skills

### Execution mandate

When the owner commissions implementation, carry it through to a verified, useful result. Within scope, choose the files, methods, tests (including public seams), reviewers and fixes without asking for approval at each step. Use isolation or copies when they reduce risk. Report progress without pausing. Keep explicit acceptance gates, narrower instructions from the owner, and enforced host and GitHub rules in force.

If the original result is not feasible, deliver the closest useful in-scope result without a new approval round. Report the original criterion, what changed, why, the trade-off, what the replacement evidence actually verifies and what it leaves unverified. Reserve `FULL PASS` for the stated, verified scope. Name the unmet criteria, remaining work and any follow-up Issues needed; a partial result does not close the Issue.

A commission to implement an Issue covers commit, push and one PR. Follow [Issue delivery](./skills/engineering/pr/ISSUE-DELIVERY.md) for recovery, readiness and the risk-based squash merge decision. A draft is an intermediate state, not delivery. Merge does not authorize release or deployment.

Unless the commission narrows tracker writes, it also covers one linked `ready-for-human` follow-up for a concrete human action left after sensible recovery. Native permissions still apply.

### Issue tracker

Issues live in `ciahciach/skills`. See [GitHub issue tracker](./skills/engineering/setup-matt-pocock-skills/issue-tracker-github.md) for tracker and Wayfinding operations. Use `--repo ciahciach/skills` to target this fork explicitly.

Gdy tworzysz PR realizujący bieżące zgłoszenie, domyślnie dodaj do opisu `Closes #<numer>`, żeby merge do domyślnej gałęzi zamknął zgłoszenie. Jeśli PR jest tylko etapem lub zgłoszenie ma pozostać otwarte, użyj `Refs #<numer>` i wskaż, co pozostaje do zrobienia. Ustal właściwe zgłoszenie przed dodaniem powiązania; nie zgaduj numeru ani nie zamykaj zgłoszenia przy otwarciu PR-a.

### Triage labels

Canonical names, unchanged. See `docs/agents/triage-labels.md`. Issues are judged against [`SCOPE.md`](./SCOPE.md).
