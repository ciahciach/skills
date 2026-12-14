---
name: ask-matt
description: Ask which skill or flow fits your situation. A router over the skills in this repo.
disable-model-invocation: true
---

# Ask Matt

You don't remember every skill, so ask.

Before stating what a skill does or recommending a step be skipped, read that skill's SKILL.md: the summaries here are for orientation only.

A **flow** is a path through the skills. Most paths run along one **main flow**, and two **on-ramps** merge onto it. Everything else is standalone, or a vocabulary layer that runs underneath.

## The main flow: idea → ship

The route most work travels. You have an idea and want it built.

1. **`/grill-with-docs`** sharpens the idea by interview. Start here whenever you are **working in a working directory**: it's stateful, retaining what it learns in `GLOSSARY.md` and ADRs. (No working directory? Use `/grill-me` instead, covered under Standalone. Both run the same `/grilling` primitive; `grill-with-docs` is the one that leaves a paper trail, which makes it the better of the two whenever a repo is there to leave it in.)
2. **Branch: can you settle every question in conversation?** If a question needs a runnable answer (state, business logic, a UI you have to see), detour through a prototype, bridged by the **portable `handoff` skill** in both directions because a prototype lives in its own directory (see Phase boundaries for the command):
   - Hand off the context, then open a fresh session against that file,
   - **`/prototype`** to answer the question with throwaway code,
   - Hand off the [prototype result](../prototype/SKILL.md#hand-off-the-result) back, and reference it from the original idea thread.
3. **Branch: is this a multi-session build?**
   - **Yes** → **`/to-spec`** (turn the thread into a spec), then **`/to-tickets`** to split it into tracer-bullet tickets, each declaring its **blocking edges**. Then work the tickets one of two ways:
     - **`/implement`** per ticket, **`/clear`ing context between each one**. On a local tracker that's one file per ticket under `.scratch/<feature>/issues/`, worked blockers-first by hand; on a real tracker the edges become native blocking links, so any ticket whose blockers are done can be grabbed. Each ticket is self-contained, so the last one's context is disposable.
     - **`/implement-spec`** to coordinate an issue **graph** rather than drive each issue yourself. In Kilo VS Code, commission a closed list for Agent Manager execution with one PR per Issue and the same risk-based squash decision as `/implement`. After verified worker delivery, an open graph passes to a fresh coordinator in the same coordinator worktree. A worker whose submitted candidate is returned for changes instead transfers its write scope with `/kilo-handoff`. On other hosts, implementer subagents work the ready **frontier** and land the spec on one **integration branch**.
   - **No** → **`/implement`** right here, in the same context window.

   Either way, drive **`/tdd`** at real public seams and use **`/code-review`** for Standards and Spec. `/implement` and Kilo workers give both reviewers the same pinned candidate before commit, including intended untracked files. On other hosts `/implement-spec` reviews the integration branch at the end. Reach for **`/tdd`** on its own to build a concrete behaviour test-first without a full spec, and **`/code-review`** on its own to review a branch or PR against a fixed point.

   On a PR-based tracker, **`/implement`** delivers one PR per commissioned Issue. **`/pr`** supplies the body format and the shared readiness and risk-based squash path for Issue delivery. Use the body format alone when the request is only to draft or edit the description.

   On a blocked Issue delivery, **`/pr`** provides the shared recovery procedure. A technical wait stays with the executor; exhausted work that actually needs a person uses the **`/to-tickets`** commissioned handoff.

4. **`/retro`** closes the loop. After a build, and especially one that went sideways, it looks back over the session and suggests changes to the agent's **environment**, not the code: navigation pointers, automated checks, the coding standards `/code-review` enforces, steering files, tooling. Mechanical mistakes become deterministic checks; judgement calls become coding standards. The next build then starts from a better environment.

### Context hygiene

Keep steps 1–3 in **one unbroken context window** (don't compact or clear until after `/to-tickets`) so the grilling, spec, and tickets all build on the same thinking. Each `/implement` then starts fresh, working from the ticket. Run `/retro` in the session it's looking back on, before you clear; after clearing, point it at that session's log instead.

The limit on this is the **[smart zone](https://www.aihero.dev/ai-coding-dictionary/smart-zone)**: the window (~150k tokens on state-of-the-art models) within which the model still reasons sharply. If a session approaches it before `/to-tickets`, don't push on degraded; `/compact` at the nearest phase boundary and carry on (see Phase boundaries).

## On-ramps

A starting situation that generates work, then merges onto the main flow.

- **Bugs and requests piling up** → **`/triage`**. It moves issues through triage roles and produces agent-ready issues, which **`/implement`** later picks up.

  Triage is only for issues **you didn't create**: bug reports, incoming feature requests, anything that arrives raw. Tickets from `to-tickets` already carry their execution role, so **don't triage them**.

- **Something's broken** → **`/diagnosing-bugs`**. For the hard ones: the bug that resists a first glance, the intermittent flake, the regression that crept in between two known-good states. It refuses to theorise until it has a **tight feedback loop** (one command that already goes red on *this* bug), then fixes with a regression test. Once the fix is in, run **`/retro`** in the same session to ask what would have prevented the bug; where the real finding is that there's no good seam to lock it down, that's a job for **`/improve-codebase-architecture`**.

- **A huge, foggy effort: a greenfield project or a huge feature build, too big for one session** → **`/wayfinder`**, the most cognitively demanding flow here. When the way from here to the destination isn't visible yet, it charts a **shared map** of **decision tickets** on the issue tracker and resolves them one at a time, producing **decisions, not deliverables**, until the fog is pushed back and the way is clear. Where **`/grill-with-docs`** sharpens an idea you can hold in one session, wayfinder is for the idea you can't, and it's slower and denser, so save it for exactly that, never a well-scoped feature.

  When the map clears, **it hands off, it doesn't build**: merge onto the main flow at **`/to-spec`**, which collapses the map's linked decisions into a buildable plan, then `/to-tickets` and `/implement` as usual. Looping the map straight into `/implement` skips that collapse and throws the linked detail away, so go straight to `/implement` only when the effort turned out genuinely small.

**Existing repo that never adopted this setup** → `/retrofit-repo`: audit, plan, and one ticket per batch, so each batch fits a single context window.

## Codebase health

Not feature work, just upkeep.

- **`/improve-codebase-architecture`** runs whenever you have a spare moment to keep the codebase good for agents to operate in. It surfaces **deepening opportunities**; picking one _generates an idea_ you can take into the main flow at `/grill-with-docs`. It's the survey that finds the candidates; **`/codebase-design`** (below) is the bench you design the chosen one on.

## Vocabulary underneath

Two model-invoked references that run *beneath* the other skills, each the single source of truth for its vocabulary. Reach for them directly when the **words**, not the process, are the problem; or let the skills above pull them in.

- **`/domain-modeling`**: sharpen the project's *domain* language: challenge a fuzzy term, resolve an overloaded word ("account" doing three jobs), record a hard-to-reverse decision as an ADR. It's the active discipline `/grill-with-docs` drives to keep `GLOSSARY.md` a clean glossary.
- **`/codebase-design`** is the deep-module vocabulary (module, interface, depth, seam, adapter, leverage, locality) for designing a module's *shape*: a lot of behaviour behind a small interface at a clean seam. `/tdd` and `/improve-codebase-architecture` both speak it.

## Phase boundaries

A **phase** is a chunk of work inside a session: the grilling, the implementation, the QA. At the **boundary** between two of them you have five options, and picking between them is the fuzziest decision in this whole map:

- **Continue**: stay put. Costs nothing, loses nothing.
- **`/clear`**: empty the window, when nothing here matters to what's next.
- **`/handoff --portable`** writes a portable markdown file for a **new harness**, a **new directory**, a **colleague**, or a side task **mid-phase**. Outside Kilo VS Code, `/handoff` uses this route by default.
- **Subagent**: send a tightly-scoped task to its own window and get a report back.
- **`/compact`** compresses this context and seeds a fresh session with it. The **default**, at the bottom of the tree rather than the first reach.

Read [PHASE-BOUNDARIES.md](PHASE-BOUNDARIES.md) for the ordered tree: the five questions, the reasoning behind each branch, and why the primary-source cost makes **Continue** the one to rule out first. Make the decision **at** a boundary; mid-phase, continue or split the rest into subagents.

Licznikiem tego nie rozstrzygniesz: model nie widzi swojego zużycia tokenów, a harness zwykle nie
wstawia go do rozmowy. Gdy nie wiesz, na której gałęzi drzewa jesteś, wywołaj **`/granica`** — czyta
stan tej sesji i mówi, co wpisać.

## Standalone

Off the main flow entirely.

- **`/co-dalej`** (local to this fork): type it yourself to get one read-only recommendation for the current Issue, PR, graph or workbook. It uses actual evidence and stops before carrying out the recommendation. Use `/granica` instead for a context/session boundary decision.
- **`/handoff`** in Kilo VS Code routes same-checkout continuation to **`/kilo-handoff`**. On explicit request it seeds a fresh session with the condensed context, then records release, verification of local Git changes, and claim before the successor writes.
- **`/spawn`**: start an authorized Kilo VS Code Agent Manager session without transferring write ownership or graph control. Use `local` for a fresh session in the same checkout, including worker handoffs and coordinator transfers, and `worktree` for isolation on an agreed base. `spawn` reconciles uncertain starts, but does not schedule an issue graph. Internal subagents are not Agent Manager sessions.
- **`/worktrees-from-issue`**: prepare a one-time batch of Kilo VS Code Agent Manager worktrees from a GitHub map, spec, or ticket. It routes verified decision tickets to `/wayfinder` and ready implementation tickets to `/implement`. Use `/implement-spec` instead to coordinate delivery of an entire spec graph.

- **`/grill-me`**: the same relentless interview as `/grill-with-docs`, but **stateless**: it saves nothing locally and builds no `GLOSSARY.md`. Reach for it when you are **not working in a working directory** (sharpening a plan, a design, a piece of writing, anything with no repo under it). If you are in a working directory, use `/grill-with-docs` instead: it runs the same interview and leaves a paper trail, so it is strictly the better one.
- **`/grilling`** is the interview primitive itself: rounds, the frontier, facts are the agent's job and decisions are yours. `/grill-me` and `/grill-with-docs` are the two named ways in, and `/triage`, `/wayfinder` and `/improve-codebase-architecture` all run it internally. Reach for it directly only when you want the interview with no wrapper around it.
- **`/prototype`** is a small, throwaway program that answers one design question: does this state model feel right, or what should this UI look like. Throwaway is a constraint on how the code is written, not a promise to destroy it: the answer folds into the real code, and the [handoff](../prototype/SKILL.md#hand-off-the-result) says how to find the prototype itself. It's the detour in step 2 of the main flow, but reach for it any time a design question is hard to settle on paper.
- **`/research`**: delegate reading legwork to a **background agent**: it investigates a question against **primary sources**, then leaves a cited Markdown file in the repo. Keep working while it reads. The file it produces is something to take *into* the main flow at `/grill-with-docs`, since research feeds the thinking rather than replacing it.
- **`/to-questionnaire`** comes in when the thing blocking you isn't in your head or the codebase but in **someone else's**, and it writes them a questionnaire to fill in. It's the inverse of `/grill-me`: instead of interviewing you about the subject, it interviews you about the **send** (who it's going to, what you need back) and aims the questions at the gap. What comes back is material for `/grill-with-docs` or `/to-spec`.
- **`/wizard`** is for the steps only a **human** can take: provisioning infrastructure, setting up credentials or CI secrets, clicking through an unfamiliar third-party dashboard, running a one-off migration or cutover. It generates an interactive bash script that opens each URL, captures each value, and writes it into `.env` and GitHub secrets, so the procedure stops being something you re-explain to an agent every time. Model-invoked, so the agent reaches for it the moment it hits a wall only you can pass. If the agent could just do it itself, it should; this is for where a human is genuinely in the loop.
- **`/wait-what`** is the corrective for a message that didn't land. Use it mid-conversation, inside any other skill, and the agent re-pitches what it just said with the context you were missing, in plain Polish, using the `GLOSSARY.md` vocabulary. It works after the fact; `/grill-with-docs` is the upfront cure, because a shared language agreed early is what stops the jargon arriving at all.
- **`/teach`**: learn a concept over multiple sessions, using the current directory as a stateful workspace.
- **`/writing-for-agents`** is the reference for writing documents agents consume: skills, AGENTS.md, pointed-at docs.


**Several independent tickets** → in Kilo VS Code, use `/implement-spec` for a tracked spec or `/implement` for one ticket at a time. On profiles that enable `/implement-wave`, it runs parallel subagents over disjoint file sets, with the parent committing per ticket.

## Precondition

**`/setup-matt-pocock-skills`**: run before your first engineering flow to configure the issue tracker, triage labels, domain docs and shared glossary. Opt in to workbook versioning to include the Excel scaffold and standard in the same proposal, even before the first workbook. Rerun explicitly to review updates.

**`/setup-excel-repo`** (optional beta): run it yourself when you want only Excel versioning setup and any missing engineering minimum. It uses the same Excel procedure as Matt's opt-in and proposes the versioned Excel section in the project's `CODING_STANDARDS.md`. The beta has a [standalone install](https://github.com/ciahciach/skills/tree/main/skills/in-progress#standalone-excel-setup) and is not shipped in the plugin.

**`excel-router`** (Kilo VS Code on Windows, optional beta): for workbook work rather than repo setup, load this skill first when available. It uses current exports or sufficient passive reads directly. For runtime or save it selects scoped interfaces by evidence or guides separately authorized synthetic qualification. If no route is allowed, it reports a blocker. It is not shipped in the plugin.
