## What it does

`ask-matt` is the router over the skills in this repo. You describe the situation you are in (an idea you cannot start, a pile of incoming bug reports, a [session](https://www.aihero.dev/ai-coding-dictionary/session) that has run long), and it names the skill or the sequence of skills that fits, plus where the human decisions in that sequence sit.

It recommends and stops. It does not grill, write a [spec](https://www.aihero.dev/ai-coding-dictionary/spec), open a file or fire the skill it just named; what you get back is the next thing to type, and you type it. It is also a hand-written map of the skills in this repo rather than a scan of what you have installed, so it will not route you over your own skills or another author's.

## When to reach for it

You invoke this by typing `/ask-matt`; the agent won't reach for it on its own.

| Your situation | What the router gives back |
| --- | --- |
| An idea, and no idea where to start | The head of the main flow, and whether the build is small enough to skip the spec |
| Bugs and requests arriving from other people | The [triage](https://aihero.dev/skills-triage) on-ramp, and why [tickets](https://www.aihero.dev/ai-coding-dictionary/ticket) you generated yourself don't belong on it |
| Two skills that look interchangeable | The line between them, and it is usually one concrete test rather than a matter of taste. [grill-me](https://aihero.dev/skills-grill-me) or [grill-with-docs](https://aihero.dev/skills-grill-with-docs) turns on whether you are in a working directory; [grill-with-docs](https://aihero.dev/skills-grill-with-docs) or [wayfinder](https://aihero.dev/skills-wayfinder) turns on whether the effort fits one session |
| A long session and a decision about the [context](https://www.aihero.dev/ai-coding-dictionary/context) | The ordered tree over the five options at a phase boundary |
| One next step for an existing Issue, PR or workbook in this fork | Type `/co-dalej` in the Kilo checkout to inspect the current evidence without executing the recommendation |
| A skill you have already picked | Nothing useful. Invoke that skill directly. |
| A repo that needs Excel workbook versioning or the shared Excel review standard | Opt in during [setup](https://aihero.dev/skills-setup-matt-pocock-skills) to include Excel in one proposal, or explicitly run the [standalone `/setup-excel-repo` beta](https://github.com/ciahciach/skills/tree/main/skills/in-progress#standalone-excel-setup) for Excel and the missing engineering minimum. Neither needs a workbook. |
| An Excel workbook task in Kilo VS Code on Windows | The optional `excel-router` beta, if available; it uses current exports or sufficient passive reads directly. For runtime or save, it uses scoped evidence or separately authorized synthetic qualification, otherwise it reports a blocker |

## Prerequisites

The router names skills; it does not install them. Everything it points at has to be available in your [harness](https://www.aihero.dev/ai-coding-dictionary/harness) for the recommendation to be actionable.

The tracker-dependent routes (triage, `to-spec`, `to-tickets`, `implement`) assume the repo already has tracker guidance. Use [setup-matt-pocock-skills](https://aihero.dev/skills-setup-matt-pocock-skills) or, for a workbook versioning repo, the standalone Excel setup if that guidance is missing.

## Flows, not skills

The skill's leading word is **flow**, a path *through* the skills rather than a single skill. When you name your situation, the router places you at a step on a flow. That is a different answer from "here is the skill that matches your keywords". The skill describes these routes in full:

- **The main flow**, idea to ship: grill, build and review, then [retro](https://aihero.dev/skills-retro) to feed lessons back into the agent's environment. Add a spec and tickets if the work spans multiple sessions. Prototype first when a question needs runnable code to settle it.
- **One Issue:** [implement](https://aihero.dev/skills-implement) delivers one PR with a risk-based squash decision when the tracker uses PRs.
- **Blocked delivery:** The executor uses the [PR delivery flow](https://aihero.dev/skills-pr) to recover the affected step.
- **Human action remains after recovery:** [to-tickets](https://aihero.dev/skills-to-tickets) records the authorized human handoff.
- **Issue graph in Kilo VS Code:** [implement-spec](https://aihero.dev/skills-implement-spec) coordinates workers that each follow the same PR delivery path.
- **Issue graph on other hosts:** `implement-spec` coordinates one integration branch.
- **On-ramps**, for a situation that generates work and then merges onto the main flow: incoming bug reports, something broken, or an effort too foggy and too large to hold in one session.
- **Codebase health**, upkeep rather than feature work. [improve-codebase-architecture](https://aihero.dev/skills-improve-codebase-architecture) surveys the code for deepening opportunities, and each one it finds re-enters the main flow as an idea.
- **Standalones**, which sit off every flow and which you use on their own: the prototype, the questionnaire, the research run.
- **A vocabulary layer underneath**, the two references the other skills pull in when the words rather than the process are the problem.

## The phase boundary

The skill's other key idea is the **phase boundary**. A phase is a chunk of work inside a session (the [grilling](https://www.aihero.dev/ai-coding-dictionary/grilling), the implementation, the QA), and the boundary between two of them is the only place the question "what do I do with this context?" belongs. Mid-phase there is nothing to decide: continue, or split what is left into [subagents](https://www.aihero.dev/ai-coding-dictionary/subagent).

| Option | Take it when |
| --- | --- |
| **Continue** | The next phase wants this one verbatim, or you have [smart zone](https://www.aihero.dev/ai-coding-dictionary/smart-zone) left. It is the only move that keeps the session as a [primary source](https://www.aihero.dev/ai-coding-dictionary/primary-source), so rule it out first |
| **`/clear`** | Everything behind you is disposable. The cheapest option, and you cannot undo it if you were wrong |
| **[handoff](https://aihero.dev/skills-handoff)** | Something has to travel: a new harness, a new directory, a colleague, a side task forked mid-phase |
| **Subagent** | The task is scoped tightly enough to run with you [away from the keyboard](https://www.aihero.dev/ai-coding-dictionary/afk) |
| **`/compact`** | None of the above. It is the default, and the tree often ends here |

People often get two of these wrong, which is why the router gives the order and not only the list. In Kilo VS Code, `/handoff` routes same-checkout continuation to [`kilo-handoff`](kilo-handoff.md); `/handoff --portable` writes a document that travels. Outside Kilo VS Code, `/handoff` uses the portable route by default. `/compact` remains the last option in the tree because each earlier option is cheaper or more precise when it applies.

## Common questions

**Isn't there just a list of the skills in the right order?**

People keep asking for one in the README. This skill is that list. A static table would say `wayfinder → to-spec → to-tickets → implement → code-review → retro` and be wrong for most situations. The important parts are the branches: is there a codebase, does the build span sessions, can talking settle this question. The cost is that the router is maintained by hand, so it lags behind the repo. `/grilling` shipped long before the router named it.

**It told me half the skills aren't installed.**

This is a known bug, and it is not fixed. Most of the skills the router routes you through set `disable-model-invocation: true`, which means the harness leaves them out of the skill list it injects into the agent's context. The agent reads that list as exhaustive and reports them missing. In one reported session, it declared the whole spec-and-tickets flow absent and rerouted to bare `/grilling` and `/tdd`. For a skill you installed, type the slash command directly. If you use the plugin, check `.claude-plugin/plugin.json` for what it ships. The optional `/setup-excel-repo` beta is listed in the fork's [in-progress bucket](https://github.com/ciahciach/skills/tree/main/skills/in-progress), not shipped in the plugin.

**It described a skill's behaviour, and the skill doesn't do that.**

This is also a real bug, and also not fixed. The router answers from its own one-line summary of each skill rather than from the skill. One detailed report tracked three instances in a single session, including a recommendation to skip [to-spec](https://aihero.dev/skills-to-spec) based only on the summary "turn the thread into a spec". The router never opened `to-spec/SKILL.md`. In every case it verified only after the user pushed back, and never on its own initiative. Skipping `to-spec` there cost a real seam check, and the tickets that came out undercounted the work. When the router states something about another skill that you will act on, ask it to open that `SKILL.md` first. The same applies to questions the map does not cover at all, such as whether to use [plan mode](https://www.aihero.dev/ai-coding-dictionary/agent-mode): that answer is the [model](https://www.aihero.dev/ai-coding-dictionary/model)'s inference, not something written down here.

**Why is it prose instead of a numbered checklist?**

It is a fair complaint. An open issue argues that most of the routing is deterministic and that the narrative makes it hard to scan. Nothing stops you asking for the compressed form: "just give me the sequence" gets you the sequence. The prose carries the conditional part: the branches, where a human decision is expected, and where to clear or compact between steps. A flat checklist drops exactly that.

**Can it route over my own skills, or another author's?**

No. Three separate proposals have asked for a router that reads your local `skills/` directory and recommends from whatever is installed. `ask-matt` is not that. It is a map of one set, maintained by hand, and it knows nothing about skills you wrote or installed from elsewhere.

**It told me to edit a SKILL.md.**

An older recommendation was to edit [implement](https://aihero.dev/skills-implement) to close tickets. That is no longer needed for a commissioned Issue on a PR-based tracker: the complete closing PR closes the Issue on merge into the default branch, while a partial PR keeps it open. For other standing preferences use your own `CLAUDE.md` or `AGENTS.md`, or say them in the invocation. Skill updates can overwrite edits to installed skills.

**It named a skill I don't have, or missed one I do.**

Check the changelog for a rename before assuming it is gone. `writing-great-skills` became [writing-for-agents](https://aihero.dev/skills-writing-for-agents) with no alias, `to-prd` became [to-spec](https://aihero.dev/skills-to-spec), and `pathfinder` became [wayfinder](https://aihero.dev/skills-wayfinder). Four skills were retired outright into the skills that absorbed them: `ubiquitous-language`, `design-an-interface`, `qa` and `request-refactor-plan`. If it misses a skill you have, that is the router's own lag, described above.

## It's working if

- It ends by naming what to type and stops there, instead of starting the work itself.
- The route it gives back mentions where to clear or compact context and where you are expected to review, not just a list of skill names.
- Where two skills are close, it says which one and why the other is wrong for you.
- Any claim it makes about another skill's behaviour shows up in the trace as it reading that skill's `SKILL.md`.
- You recognise your own situation in what it hands back, rather than the nearest generic scenario.

## Where it fits

- To pass the same assignment and its write scope to a fresh Kilo VS Code session in the same checkout, use [kilo-handoff](https://aihero.dev/skills-kilo-handoff). The Kilo [implement-spec](https://aihero.dev/skills-implement-spec) profile uses this route when the coordinator returns a submitted worker candidate for changes.
- To continue an open Kilo issue graph after verified worker delivery, [implement-spec](https://aihero.dev/skills-implement-spec) transfers graph control to a fresh session in the coordinator's existing checkout. Worker assignments stay in place.
- To start a Kilo VS Code Agent Manager session without transferring write ownership, use [spawn](https://aihero.dev/skills-spawn). It checks uncertain starts before trying again and can isolate an assignment in its own worktree.

`ask-matt` is a **standalone router** that sits over the whole set. It is never a step in a chain. It points into every chain, and the other docs pages link back to it so none of them has to redraw the graph. From here you most often land on [grill-with-docs](https://aihero.dev/skills-grill-with-docs), the head of the main flow, or [triage](https://aihero.dev/skills-triage), the on-ramp for work that arrived rather than work you started.

It is a [secondary source](https://www.aihero.dev/ai-coding-dictionary/secondary-source) over the skills it describes. Where the router and a `SKILL.md` disagree, the `SKILL.md` is right.
