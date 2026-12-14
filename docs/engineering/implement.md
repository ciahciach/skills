## What it does

`implement` builds and verifies work you have already decided. Point it at an Issue, a [spec](https://www.aihero.dev/ai-coding-dictionary/spec), or the plan you agreed in the conversation. It chooses the files and verification methods, drives [tdd](https://aihero.dev/skills-tdd) at public seams, and runs independent [code-review](https://aihero.dev/skills-code-review) before committing.

On a PR-based tracker, one commission carries an Issue through one PR and a risk-based squash decision without routine approval pauses. Explicit acceptance gates and publication limits still apply.

## When to reach for it

You invoke this by typing `/implement` yourself, and the [agent](https://www.aihero.dev/ai-coding-dictionary/agent) won't reach for it on its own. It ships with `disable-model-invocation: true`, so no other skill can call it either. Wherever [ask-matt](https://aihero.dev/skills-ask-matt) or [to-tickets](https://aihero.dev/skills-to-tickets) says "then `/implement` per ticket", that is an instruction to you, not something the agent will do unprompted.

Where the work currently lives decides whether this is the right skill:

| The work is… | Reach for |
| --- | --- |
| A [ticket](https://www.aihero.dev/ai-coding-dictionary/ticket) on the tracker | `/implement #42`, one ticket per [session](https://www.aihero.dev/ai-coding-dictionary/session), [clearing](https://www.aihero.dev/ai-coding-dictionary/clearing) context between tickets |
| A spec, not yet split up, and the build spans sessions | [to-tickets](https://aihero.dev/skills-to-tickets) first, then `/implement` per ticket |
| A spec, and the build is small | `/implement` directly against the spec |
| Only in the conversation you just had, and it's still small | `/implement` right there, in the same window |
| Not written down anywhere yet | [grill-with-docs](https://aihero.dev/skills-grill-with-docs), or [grill-me](https://aihero.dev/skills-grill-me) if there's no codebase |
| One concrete behaviour you want test-first, with no spec | [tdd](https://aihero.dev/skills-tdd) directly |
| Already built, and you want it checked | [code-review](https://aihero.dev/skills-code-review) directly |

If the agreed plan lives in the current conversation, name it as the source for review. No tracker artifact is needed for work without a PR.

## Prerequisites

`implement` verifies the repository, branch and base. PR delivery uses an Issue branch, not the target branch.

- **Solo:** The executor can create the Issue branch from the verified base.
- **Kilo worker:** The executor verifies the assigned checkout instead of silently switching it.

If the tickets came from [to-tickets](https://aihero.dev/skills-to-tickets), [setup-matt-pocock-skills](https://aihero.dev/skills-setup-matt-pocock-skills) configured the tracker they live on. `code-review` reads the same configuration to find the originating spec at close-out.

## Who merges

| Current evidence | Outcome |
| --- | --- |
| A readiness gate is outstanding | The agent keeps the same PR in draft or unpublished and names the missing evidence. |
| Readiness passes but a merge-only gate has not passed | The PR can be ready, but it cannot be merged yet. |
| Required tests, checks and reviews pass, the reviewed scope and base remain valid, risk is low, and agent merge is permitted | The agent squash merges, verifies the commit on the target branch and checks the expected Issue state: closed by this PR, open for a partial result, or open pending a closing PR to the default branch. |
| Readiness passes, but either risk condition is unproven or merge is reserved for a human | The agent hands over a ready PR and explains why manual squash is required and which merge gates remain. |

`git revert` can restore the text without undoing downstream effects. A small diff can still have broad impact. The agent uses evidence about both, and reopens the risk decision and review if the full diff or a material part of the base changes.

## Common questions

**Does a failed attempt stop the run?**

The executor diagnoses the affected step and checks what actually happened before retrying a write. Independent work continues.

- **Technical wait:** The executor records a checkpoint and resumption signal, not a request for approval.
- **Residual human action:** An authorized [to-tickets](https://aihero.dev/skills-to-tickets) handoff carries evidence and acceptance criteria.

**It finished, but my ticket is still open and the acceptance criteria are still unchecked.**

Read the delivery report:

- **Ready, awaiting manual squash:** The Issue has not closed yet.
- **Partial result:** The PR references the Issue without closing it and reports the original criterion, replacement, trade-off and limits of the evidence.
- **Closing PR merged without closure:** The executor reports the discrepancy without manually closing the Issue.

**Can I point it at all my tickets at once, or run several in parallel?**

One invocation covers one Issue. Use [implement-spec](https://aihero.dev/skills-implement-spec) to coordinate the graph. Kilo workers use separate worktrees and the same risk-based PR path; other hosts use one integration branch. Don't run several writers in the same checkout: they share its working directory, index and HEAD.

**`code-review` says it cannot see my changes.**

The ordinary committed diff excludes staged and untracked changes. For delivery, `implement` supplies both fresh reviewers the same pinned change, including intended new files:

- **Kilo worker:** A replayable prospective candidate.
- **Solo run:** An exact diff pinned to a Git tree, or a replayable candidate when supplied by the commission.

If reviewers cannot inspect the same full change, repair the review evidence before committing.

**One ticket burned 150k tokens. Am I using it wrong?**

Not necessarily. The agent explores the codebase, exercises applicable public seams, runs the required repository checks and gets independent review. If a ticket repeatedly exceeds one fresh window, split it with [to-tickets](https://aihero.dev/skills-to-tickets) rather than raising the [effort](https://www.aihero.dev/ai-coding-dictionary/effort) level.

**`/implement #2` in a fresh session worked on something completely unrelated.**

The agent resolved `#2` against another numbered list in context, such as a todo file or checklist, rather than the configured tracker. `implement` now fetches a passed reference from the issue tracker and states its title before starting, and asks when the reference is ambiguous. Check that title matches the ticket you meant; passing the issue URL or `owner/repo#2` removes the ambiguity entirely.

## It's working if

- The session opens by reading the ticket or spec and restating what it will build, rather than asking you what to build.
- You can see a `tdd` call where there is a real public seam, and the applicable repository checks are reported separately from review.
- On a PR-based tracker, one Issue produces one PR without routine approval pauses. Its report distinguishes a verified squash merge and Issue closure from a ready PR handed over for manual squash.
- The diff is one ticket's worth of change: a vertical slice through every layer, not several tickets swept together.

## Where it fits

`implement` is the build step of the main chain:

```txt
grill-with-docs → to-spec → to-tickets → implement → code-review → retro
```

Its neighbours are [to-tickets](https://aihero.dev/skills-to-tickets), which produces the tickets it consumes and declares the blocking edges that decide their order; [tdd](https://aihero.dev/skills-tdd), which it drives internally at each seam; and [code-review](https://aihero.dev/skills-code-review), which it runs before committing. It sits downstream of the planning skills and trusts them. It does not re-validate the shape of what it was handed, so a badly-structured map or a horizontally-layered ticket gets built as written.

That trust is why [wayfinder](https://aihero.dev/skills-wayfinder) merges onto the chain at [to-spec](https://aihero.dev/skills-to-spec) rather than looping its map straight into `implement`. Go straight to `implement` from a map only when the effort turned out small.

[ask-matt](https://aihero.dev/skills-ask-matt) is the router over the whole set when you are not sure which flow you are in.
