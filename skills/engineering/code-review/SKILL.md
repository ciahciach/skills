---
name: code-review
description: "Review the changes since a fixed point (commit, branch, tag, or merge-base) along two axes: Standards (does the code follow this repo's documented coding standards?) and Spec (does the code match what the originating issue/spec asked for?). Runs both reviews in parallel sub-agents and reports them side by side. Use when the user wants to review a branch, a PR, work-in-progress changes, or asks to \"review since X\"."
---

Two-axis review of the diff from a fixed point to `HEAD` or a supplied prospective candidate:

- **Standards**: does the code conform to this repo's documented coding standards?
- **Spec**: does the code faithfully implement the originating issue / spec?

Both axes run as **parallel sub-agents** so they don't pollute each other's context, then this skill aggregates their findings. Start every sub-agent with a fresh context window.

The issue tracker should have been provided to you. If not, tell the user to run `/setup-matt-pocock-skills`.

## Process

### 1. Pin the fixed point

Whatever the user said is the fixed point (a commit SHA, branch name, tag, `main`, `HEAD~5`, etc.). If they didn't specify one, ask for it.

If the caller supplies a prospective candidate, use its pinned base, ID and `--expect` replay command (including cwd) instead of a committed-only diff. Verify replay and a non-empty change from the base; checkout line-ending conversion alone does not count. For commit context use `git log <base>..<head> --oneline` with the package values. See **Prospective candidate gate** below.

Otherwise, if the caller supplies an exact diff against a pinned candidate tree, use that diff and tree on both axes and record the supplied commit context. For a normal committed review, resolve `HEAD` to the candidate commit SHA and capture `git diff <fixed-point>...<candidate-commit>` (three-dot, against the merge-base) and `git log <fixed-point>..<candidate-commit> --oneline`. Confirm the fixed point resolves (`git rev-parse <fixed-point>`) and the diff is non-empty before dispatch.

### 2. Identify the spec source

For Issue delivery, use the caller's canonical Issue/spec in both prospective and exact pinned diff mode. Both axes must review the same complete pinned scope; block delivery review if the source, scope or either axis cannot be verified. For other prospective reviews, use the supplied source. For ordinary ad hoc review without a supplied source, look for the originating spec in this order:

1. Issue references in the commit messages (`#123`, `Closes #45`, GitLab `!67`, etc.), fetched via the workflow in the tracker doc.
2. A path the user passed as an argument.
3. A spec file under `docs/`, `specs/`, or `.scratch/` matching the branch name or feature.
4. If nothing is found, ask the user where the spec is. If they say there isn't one, the **Spec** sub-agent will skip and report "no spec available".

### 3. Identify the standards sources

Search the repo for every file that documents how code should be written. When `CODING_STANDARDS.md` or `CONTRIBUTING.md` exists, it must be on the list. For the root `CODING_STANDARDS.md`, read the candidate snapshot via `git show <candidate-commit>:CODING_STANDARDS.md`. If the caller explicitly overrides the diff with a candidate tree, use that tree for the lookup. If absent in the snapshot, do not substitute a worktree copy or external version.

For an exact pinned diff, discover and read repository standards and any in-repo spec from the pinned candidate tree. For a prospective candidate, discover them in the pinned `head` tree plus the package paths. Read scoped files from the package's `after` content and others from the pinned `head`. A scoped deletion is absent. Do not read these sources from the live worktree in either mode.

On top of whatever the repo documents, the Standards axis always carries the **smell baseline** below: a fixed set of Fowler code smells (_Refactoring_, ch.3) that applies even when a repo documents nothing. Two rules bind it:

- **The repo overrides.** A documented repo standard always wins; where it endorses something the baseline would flag, suppress the smell.
- **Always a judgement call.** Each smell is a labelled heuristic ("possible Feature Envy"), never a hard violation. Like any standard here, skip anything tooling already enforces.

Each smell reads *what it is* → *how to fix*; match it against the diff:

- **Mysterious Name**: a function, variable, or type whose name doesn't reveal what it does or holds. → rename it; if no honest name comes, the design's murky.
- **Duplicated Code**: the same logic shape appears in more than one hunk or file in the change. → extract the shared shape, call it from both.
- **Feature Envy**: a method that reaches into another object's data more than its own. → move the method onto the data it envies.
- **Data Clumps**: the same few fields or params keep travelling together (a type wanting to be born). → bundle them into one type, pass that.
- **Primitive Obsession**: a primitive or string standing in for a domain concept that deserves its own type. → give the concept its own small type.
- **Repeated Switches**: the same `switch`/`if`-cascade on the same type recurs across the change. → replace with polymorphism, or one map both sites share.
- **Shotgun Surgery**: one logical change forces scattered edits across many files in the diff. → gather what changes together into one module.
- **Divergent Change**: one file or module is edited for several unrelated reasons. → split so each module changes for one reason.
- **Speculative Generality**: abstraction, parameters, or hooks added for needs the spec doesn't have. → delete it; inline back until a real need shows.
- **Message Chains**: long `a.b().c().d()` navigation the caller shouldn't depend on. → hide the walk behind one method on the first object.
- **Middle Man**: a class or function that mostly just delegates onward. → cut it, call the real target direct.
- **Refused Bequest**: a subclass or implementer that ignores or overrides most of what it inherits. → drop the inheritance, use composition.

### 4. Spawn both sub-agents in parallel

Issue both sub-agent calls together, in the foreground, and aggregate the reports they return.

**Standards sub-agent prompt** should include:

- The full diff command and commit list.
- The list of standards-source files you found in step 3, with the candidate-bound reference (or recorded absence) for root `CODING_STANDARDS.md`, **plus the smell baseline from step 3** pasted in full (the sub-agent has no other access to it). Instruct the sub-agent to use the candidate copy of that file only.
- The brief: "Report, per file/hunk where relevant, (a) every place the diff violates a documented standard: cite the standard (file + the rule); and (b) any baseline smell you spot: name it and quote the hunk. Distinguish hard violations from judgement calls: documented-standard breaches can be hard, but baseline smells are always judgement calls, and a documented repo standard overrides the baseline. Skip anything tooling enforces. Under 400 words."

**Spec sub-agent prompt** should include:

- The diff command and commit list.
- The path or fetched contents of the spec.
- The brief: "Report: (a) requirements the spec asked for that are missing or partial; (b) behaviour in the diff that wasn't asked for (scope creep); (c) requirements that look implemented but where the implementation looks wrong. Quote the spec line for each finding. Under 400 words."

If the spec is missing in an ad hoc review that is neither prospective nor for Issue delivery, skip the Spec sub-agent and note this in the final report. Otherwise missing spec evidence blocks review.

#### Prospective candidate gate

In both briefs, supply the same expected ID and replay command in place of the diff command. Each fresh sub-agent runs it independently and reviews the complete JSON before/after content for every scoped path, including untracked files. If using captured stdout outside the worktree to avoid tool truncation, read the complete replay output, not a manifest alone. Require each reviewer to report the verified `candidateId` and confirm all scoped content was accessible, or report `BLOCKED` with the missing evidence. Neither axis sees the other's findings before reporting.

After both return, replay once more with `--expect`. A failed replay, ID mismatch, missing confirmation, or incomplete candidate access on either axis blocks the prospective review as a whole. Do not report a partial PASS or fall back to a committed-only or live-worktree diff. Return the verified ID and replay command with the findings so the executor can verify the candidate before staging and compare its complete paths, modes and content to the staged and published diff, accounting for checkout line endings.

### 5. Aggregate

Present the two reports under `## Standards` and `## Spec` headings, verbatim or lightly cleaned. Do **not** merge or rerank findings, because the two axes are deliberately separate (see _Why two axes_).

End with a one-line summary: total findings per axis, and the worst issue _within each axis_ (if any). Don't pick a single winner across axes: that's the reranking the separation exists to prevent.

## Why two axes

A change can pass one axis and fail the other:

- Code that follows every standard but implements the wrong thing → **Standards pass, Spec fail.**
- Code that does exactly what the issue asked but breaks the project's conventions → **Spec pass, Standards fail.**

Reporting them separately stops one axis from masking the other.

## Wiki mode

When the repo keeps an LLM wiki, two sources move: the originating spec may live in the tracker with
only a link in `wiki/index.md`, and **decisions recorded as ADRs live in `wiki/decisions/`**, not
`docs/adr/`. Read the wiki decision pages that touch the changed files before judging the diff: a
review that contradicts a recorded decision is either a bug in the code or a decision that needs
superseding, and the report should say which.
