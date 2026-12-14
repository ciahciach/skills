<p>
  <a href="https://www.aihero.dev/s/skills-newsletter">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://res.cloudinary.com/total-typescript/image/upload/v1777382277/skills-repo-dark_2x.png">
      <source media="(prefers-color-scheme: light)" srcset="https://res.cloudinary.com/total-typescript/image/upload/v1777382277/skill-repo-light_2x.png">
      <img alt="Skills" src="https://res.cloudinary.com/total-typescript/image/upload/v1777382277/skill-repo-light_2x.png" width="369">
    </picture>
  </a>
</p>

# Skills For Real Engineers

[![skills.sh](https://skills.sh/b/mattpocock/skills)](https://skills.sh/mattpocock/skills)

My agent skills that I use every day to do real engineering - not vibe coding.

Developing real applications is hard. Approaches like GSD, BMAD, and Spec-Kit try to help by owning the process. But while doing so, they take away your control and make bugs in the process hard to resolve.

These skills are designed to be small, easy to adapt, and composable. They work with any model. They're based on decades of engineering experience. Hack around with them. Make them your own. Enjoy.

If you want to keep up with changes to these skills, and any new ones I create, you can join ~60,000 other devs on my newsletter:

[Sign Up To The Newsletter](https://www.aihero.dev/s/skills-newsletter)

## Installation (30-second setup)

A plugin updates itself. [skills.sh](https://skills.sh/mattpocock/skills) copies editable files into your project, and you update them by hand. Pick one per agent, because installing both gives you every skill twice.

### 1. Get the skills

<details>
<summary><strong>Claude Code</strong></summary>

```bash
claude plugin install mattpocock-skills@claude-plugins-official
```

Updates itself by default.

</details>

<details>
<summary><strong>Codex</strong></summary>

```bash
codex plugin marketplace add mattpocock/skills
codex plugin add mattpocock-skills@mattpocock
```

Updates itself at startup.

</details>

<details>
<summary><strong>GitHub Copilot</strong> (CLI and VS Code)</summary>

```bash
copilot plugin marketplace add mattpocock/skills
copilot plugin install mattpocock-skills@mattpocock
```

Then, once, add to `~/.copilot/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "mattpocock": { "source": { "source": "github", "repo": "mattpocock/skills" }, "autoUpdate": true }
  }
}
```

In VS Code, run **Chat: Install Plugin From Source** and enter `https://github.com/mattpocock/skills`. It updates daily.

</details>

<details>
<summary><strong>Gemini CLI</strong> (manual updates)</summary>

```bash
gemini skills install https://github.com/mattpocock/skills.git --path skills/engineering
gemini skills install https://github.com/mattpocock/skills.git --path skills/productivity
```

Re-run both commands to update.

</details>

<details>
<summary><strong>Any other agent, or editable files</strong> (manual updates)</summary>

```bash
npx skills@latest add mattpocock/skills -a <agent>  # cursor, opencode, devin, windsurf, amp, pi; omit -a to choose
```

When the installer asks which skills to take, include `setup-matt-pocock-skills`. To update, run `npx skills@latest update`, and re-run `add` to pick up new skills.

</details>

### 2. Run `/setup-matt-pocock-skills`

In your agent, run it once per repo. It will:

- Ask you which issue tracker you want to use (GitHub, GitLab, local files, or anything else you describe)
- Ask you what labels you apply to tickets when you triage them (`/triage` uses labels)
- Ask you where you want to save any docs we create

### 3. Bam - you're ready to go.

## Why These Skills Exist

I built these skills as a way to fix common failure modes I see with Claude Code, Codex, and other coding agents.

### #1: The Agent Didn't Do What I Want

> "No-one knows exactly what they want"
>
> David Thomas & Andrew Hunt, [The Pragmatic Programmer](https://www.amazon.co.uk/Pragmatic-Programmer-Anniversary-Journey-Mastery/dp/B0833F1T3V)

**The Problem**. The most common failure mode in software development is misalignment. You think the dev knows what you want. Then you see what they've built - and you realize it didn't understand you at all.

This is just the same in the AI age. There is a communication gap between you and the agent. The fix for this is a **grilling session** - getting the agent to ask you detailed questions about what you're building.

**The Fix** is to use:

- [`/grill-me`](./skills/productivity/grill-me/SKILL.md) - for non-code uses
- [`/grill-with-docs`](./skills/engineering/grill-with-docs/SKILL.md) - same as [`/grill-me`](./skills/productivity/grill-me/SKILL.md), but adds more goodies (see below)

These are my most popular skills. They help you align with the agent before you get started, and think deeply about the change you're making. Use them _every_ time you want to make a change.

### #2: The Agent Is Way Too Verbose

> With a ubiquitous language, conversations among developers and expressions of the code are all derived from the same domain model.
>
> Eric Evans, [Domain-Driven-Design](https://www.amazon.co.uk/Domain-Driven-Design-Tackling-Complexity-Software/dp/0321125215)

**The Problem**: At the start of a project, devs and the people they're building the software for (the domain experts) are usually speaking different languages.

I felt the same tension with my agents. Agents are usually dropped into a project and asked to figure out the jargon as they go. So they use 20 words where 1 will do.

**The Fix** for this is a shared language. It's a document that helps agents decode the jargon used in the project.

<details>
<summary>
Example
</summary>

Here's an example [glossary](https://github.com/mattpocock/course-video-manager/blob/076a5a7a182db0fe1e62971dd7a68bcadf010f1c/CONTEXT.md) (still named `CONTEXT.md` at that pinned commit, from before the skills renamed the convention), from my `course-video-manager` repo. Which one is easier to read?

- **BEFORE**: "There's a problem when a lesson inside a section of a course is made 'real' (i.e. given a spot in the file system)"
- **AFTER**: "There's a problem with the materialization cascade"

This concision pays off session after session.

</details>

This is built into [`/grill-with-docs`](./skills/engineering/grill-with-docs/SKILL.md). It's a grilling session, but that helps you build a shared language with the AI, and document hard-to-explain decisions in ADR's.

It's hard to explain how powerful this is. It might be the single coolest technique in this repo. Try it, and see.

> [!TIP]
> A shared language has many other benefits than reducing verbosity:
>
> - **Variables, functions and files are named consistently**, using the shared language
> - As a result, the **codebase is easier to navigate** for the agent
> - The agent also **spends fewer tokens on thinking**, because it has access to a more concise language

### #3: The Code Doesn't Work

> "Always take small, deliberate steps. The rate of feedback is your speed limit. Never take on a task that’s too big."
>
> David Thomas & Andrew Hunt, [The Pragmatic Programmer](https://www.amazon.co.uk/Pragmatic-Programmer-Anniversary-Journey-Mastery/dp/B0833F1T3V)

**The Problem**: Let's say that you and the agent are aligned on what to build. What happens when the agent _still_ produces crap?

It's time to look at your feedback loops. Without feedback on how the code it produces actually runs, the agent will be flying blind.

**The Fix**: You need the usual tranche of feedback loops: static types, browser access, and automated tests.

For automated tests, a red-green-refactor loop is critical. This is where the agent writes a failing test first, then fixes the test. This helps give the agent a consistent level of feedback that results in far better code.

I've built a **[`/tdd`](./skills/engineering/tdd/SKILL.md) skill** you can slot into any project. It encourages red-green-refactor and gives the agent plenty of guidance on what makes good and bad tests.

For debugging, I've also built a **[`/diagnosing-bugs`](./skills/engineering/diagnosing-bugs/SKILL.md)** skill that wraps best debugging practices into a disciplined loop, gated phase by phase.

### #4: We Built A Ball Of Mud

> "Invest in the design of the system _every day_."
>
> Kent Beck, [Extreme Programming Explained](https://www.amazon.co.uk/Extreme-Programming-Explained-Embrace-Change/dp/0321278658)

> "The best modules are deep. They allow a lot of functionality to be accessed through a simple interface."
>
> John Ousterhout, [A Philosophy Of Software Design](https://www.amazon.co.uk/Philosophy-Software-Design-2nd/dp/173210221X)

**The Problem**: Most apps built with agents are complex and hard to change. Because agents can radically speed up coding, they also accelerate software entropy. Codebases get more complex at an unprecedented rate.

**The Fix** for this is a radical new approach to AI-powered development: caring about the design of the code.

This is built in to every layer of these skills:

- [`/to-spec`](./skills/engineering/to-spec/SKILL.md) quizzes you about which modules you're touching before creating a spec

And crucially, [`/improve-codebase-architecture`](./skills/engineering/improve-codebase-architecture/SKILL.md) surveys a codebase for deepening opportunities and hands you the candidates. I recommend running it on your codebase once every few days. It is a survey, not a rescue: on a genuinely old codebase it will find real candidates, but it won't untangle the mud for you.

### Summary

Software engineering fundamentals matter more than ever. These skills are my best effort at condensing these fundamentals into repeatable practices, to help you ship the best apps of your career. Enjoy.

## Kilo VS Code Workflow

This diagram shows the intended workflow for this fork, not a record of a successful runtime test. The [#51 preflight report](./docs/evidence/kilo-vscode-acceptance-51.md) verified the published `v1.4.0` package, but runtime acceptance was `BLOCKED`: Kilo had loaded an older local copy of `kilo-handoff`, and the A/B/C trials did not run. [Final acceptance #70](https://github.com/ciahciach/skills/issues/70) will check the workflow in Kilo VS Code and provide evidence for any corrections to this diagram.

```mermaid
flowchart TD
    Wayfinder["wayfinder: resolve decisions on a shared map"] --> Spec["to-spec: publish the agreed spec"]
    Grill["grill-with-docs: clarify scope and decisions"] --> Spec
    Spec --> Tickets["to-tickets: split work and record blockers"]
    Tickets --> Scope{"What did the human commission?"}
    Scope -->|One issue| Single["implement: work on the selected issue"]
    Scope -->|Explicit issue graph| Graph["implement-spec: confirm scope, base and concurrency limit"]
    Graph --> Frontier["Select ready issues with free slots and verified prerequisites"]
    Frontier -->|Starts authorized| Spawn["spawn: fresh Agent Manager worktree per issue"]
    Spawn -->|Worker start verified| Work["Implement and test"]
    Spawn -->|Start uncertain| Reconcile["Check Agent Manager, Git and GitHub before any retry"]
    Reconcile -->|Existing start verified| Work
    Reconcile -->|Confirmed rejection before creation; retry authorized| Spawn
    Single --> Work

    Work -->|Native question| Question["Human answers in Kilo"]
    Work -->|Native permission| Permission["Human approves in Kilo"]
    Question -->|Resolution allows work| Work
    Permission -->|Approval allows work| Work

    Work -->|Human requests a fresh session| Successor["kilo-handoff uses spawn local: verify read-only successor in same checkout"]
    Successor --> Release["Predecessor: RELEASED write scope"]
    Release --> Check["Successor: CHECKED same checkout and staged, unstaged and untracked work"]
    Check -->|State matches| Claim["Successor: CLAIMED scope before first write"]
    Claim -->|Standalone handoff| Work
    Claim -->|Returned graph candidate| Reassign["Coordinator verifies claim and updates worker assignment"]
    Reassign --> Work

    Work --> Review["Independent code-review of the current diff"]
    Review -->|Coordinator returns submitted graph candidate for changes| Successor
    Review -->|Fixes within the round or solo implementation| Work
    Review -->|Review passes| Commit["Commit the reviewed diff"]
    Commit -->|Publication authorized| PR["Push and open or reuse the one Issue PR"]
    PR -->|Reviewed scope changes| Hold["Hold readiness and merge on the existing PR"]
    Hold -->|Coordinator returns candidate for changes| Successor
    Hold -->|Refresh review, checks and risk| PR
    PR -->|Readiness gates pass| Ready["Mark PR ready"]
    Ready --> Risk{"Cheap to reverse, small blast radius and agent merge authorized?"}
    Ready -->|Reviewed scope becomes stale| Hold
    Risk -->|Yes; all merge gates pass| AgentMerge["Implementer squash merges"]
    Risk -->|No or uncertain| HumanMerge["Hand over for human review and manual squash merge"]
    AgentMerge --> Landing["Verify squash on the target branch and verify Issue state"]
    Landing -->|Graph only| Verify["Verify the result required by each dependency on its base"]
    HumanMerge -->|After manual squash| Landing
    HumanMerge -->|Graph only; ready handover verified| Delivery["Worker stage finished; pending merge keeps its edges closed"]
    Verify -->|First verified delivery for this worker stage| Delivery
    Verify -->|Already transferred on ready handover| Refill["Current coordinator refills independent work or waits for a verified signal"]
    Delivery -->|Graph open| Transfer["Fresh coordinator in the same worktree: freeze, release, reconcile, claim"]
    Transfer --> Refill
    Refill -->|Work is unblocked| Frontier
    Delivery -->|All deliveries and intended closures verified| Done["Report graph complete"]
    Refill -->|All deliveries and intended closures verified| Done
```

- A queued prompt is not a worker start. Retry only if the host confirms rejection before creation and reconciliation rules out a session, worktree or PR from that attempt. An unresolved start stays blocked.
- In a `kilo-handoff` write transfer, `RELEASED`, `CHECKED` and `CLAIMED` share a transfer ID. If the state does not match, the successor does not write. If the successor's start or ownership is uncertain, reconcile the transfer record before starting another session or resuming writes.
- Native question and permission gates can apply at start, during work or at publication. They pause affected steps, not independent issues. Review must cover the published diff, and a PR cannot be marked ready until any required combined review across PRs passes.
- A commissioned Issue follows the [same PR delivery path](./skills/engineering/pr/ISSUE-DELIVERY.md) solo or in Kilo. The coordinator never merges for the worker. The complete PR merged into the default branch carries the closing reference.
- After verified worker delivery, an open graph [transfers graph control](./skills/engineering/implement-spec/KILO-VSCODE.md#transfer-graph-control-after-worker-delivery) in the coordinator's existing worktree. A ready PR handed to a human finishes the worker stage but does not unblock a dependency that requires verified merge. Neither delivery path replaces an active worker or starts another coordinator for a finished graph.
- In the planned A/B/C acceptance trial, A and B run in parallel. C waits for A's verified human merge, not a ready PR or green CI, and should start while B is still running. That trial's human-merge condition is unchanged. The coordinator resumes through a supported notification or scheduled recheck; if neither is available, it reports that manual resume is needed. Merge does not authorize a release or deployment.

## Reference

These split on one axis: who can invoke them. **User-invoked** skills are reachable only when you type them (e.g. `/grill-me`); their job is to orchestrate. **Model-invoked** skills can be invoked by you _or_ reached for automatically by the agent when the task fits; they hold the reusable discipline. A user-invoked skill may invoke model-invoked skills, but never another user-invoked one.

### Engineering

Skills I use daily for code work.

**User-invoked**

- **[ask-matt](./skills/engineering/ask-matt/SKILL.md)**: Ask which skill or flow fits your situation. A router over the user-invoked skills in this repo.
- **[co-dalej](./skills/engineering/co-dalej/SKILL.md)** (local to this fork): Type `/co-dalej` in the Kilo checkout for one evidence-based next step, without executing it. [Usage and verification](./docs/engineering/co-dalej.md).
- **[granica](./skills/engineering/granica/SKILL.md)**: Decide the phase boundary: continue, `/clear`, `/handoff`, subagent or `/compact`, from what actually happened in the session.
- **[grill-with-docs](./skills/engineering/grill-with-docs/SKILL.md)**: Grilling session that also builds your project's domain model, sharpening terminology and updating `GLOSSARY.md` and ADRs inline.
- **[triage](./skills/engineering/triage/SKILL.md)**: Move issues through a state machine of triage roles.
- **[improve-codebase-architecture](./skills/engineering/improve-codebase-architecture/SKILL.md)**: Scan a codebase for deepening opportunities, present them as a visual HTML report, then grill through whichever one you pick.
- **[setup-matt-pocock-skills](./skills/engineering/setup-matt-pocock-skills/SKILL.md)**: Configure this repo for the engineering skills (issue tracker, triage labels, domain doc layout). Run once per repo before using the other engineering skills.
- **[to-spec](./skills/engineering/to-spec/SKILL.md)**: Turn the current conversation into a spec and publish it to the issue tracker. No interview, just synthesizes what you've already discussed.
- **[implement](./skills/engineering/implement/SKILL.md)**: Build and independently verify a commissioned change; for an Issue, deliver one PR and use risk to decide who squash merges it.
- **[implement-spec](./skills/engineering/implement-spec/SKILL.md)**: Implement an issue graph in parallel. Kilo VS Code coordinates one PR per Issue; other hosts use one integration branch.
- **[wayfinder](./skills/engineering/wayfinder/SKILL.md)**: Plan a huge chunk of work, more than one agent session can hold, as a shared map of decision tickets on the issue tracker, and resolve them one at a time until the way to the destination is clear.
- **[retro](./skills/engineering/retro/SKILL.md)**: Suggest improvements to the coding agent's environment (navigation, automated checks, coding standards, steering files, tooling) after a session, most severe first.

**Model-invoked**

- **[to-tickets](./skills/engineering/to-tickets/SKILL.md)**: Split a requested plan into tracer-bullet tickets with blocking edges, or hand off a confirmed human-only step from commissioned Issue delivery.

- **[spawn](./skills/engineering/spawn/SKILL.md)**: Start or reconcile an explicitly requested Kilo VS Code Agent Manager session in the same checkout or an isolated worktree.
- **[kilo-handoff](./skills/engineering/kilo-handoff/SKILL.md)**: Transfer write ownership for the same assignment to a fresh Kilo VS Code session without changing checkout or losing local Git changes.
- **[prototype](./skills/engineering/prototype/SKILL.md)**: Build a throwaway prototype to answer a design question, either a single shareable HTML file for state/logic questions, or several radically different UI variations toggleable from one route.
- **[diagnosing-bugs](./skills/engineering/diagnosing-bugs/SKILL.md)**: Disciplined diagnosis loop for hard bugs and performance regressions: build a feedback loop that goes red on this bug → minimise → hypothesise → instrument → fix → regression-test.
- **[research](./skills/engineering/research/SKILL.md)**: Investigate a question against high-trust primary sources and capture the findings as a cited Markdown file in the repo, run as a background agent.
- **[tdd](./skills/engineering/tdd/SKILL.md)**: Test-driven development with a red-green-refactor loop. Builds features or fixes bugs one vertical slice at a time.
- **[domain-modeling](./skills/engineering/domain-modeling/SKILL.md)**: Actively build and sharpen a project's domain model: challenge terms against the glossary, stress-test with edge-case scenarios, and update `GLOSSARY.md` and ADRs inline.
- **[codebase-design](./skills/engineering/codebase-design/SKILL.md)**: Shared discipline and vocabulary for designing deep modules: a lot of behaviour behind a small interface, placed at a clean seam, testable through that interface.
- **[code-review](./skills/engineering/code-review/SKILL.md)**: Two-axis review of the diff since a fixed point: **Standards** (does it follow the repo's coding standards, plus a Fowler smell baseline?) and **Spec** (does it faithfully implement the originating issue/spec?), run as parallel sub-agents so neither pollutes the other.
- **[pr](./skills/engineering/pr/SKILL.md)**: Format PR evidence and merge risk; for a commissioned Issue, apply the shared readiness and squash decision.
- **[wizard](./skills/engineering/wizard/SKILL.md)**: Generate an interactive bash wizard that walks a human through steps only they can perform: provisioning infrastructure, setting up credentials or CI secrets, walking an unfamiliar third-party dashboard, or running a one-off migration or cutover.

### Productivity

General workflow tools, not code-specific.

**User-invoked**

- **[grill-me](./skills/productivity/grill-me/SKILL.md)**: Get relentlessly interviewed about a plan or design until every branch of the design tree is resolved.
- **[handoff](./skills/productivity/handoff/SKILL.md)**: Compact the conversation for a fresh Kilo VS Code session, or use `--portable` for a handoff document.
- **[teach](./skills/productivity/teach/SKILL.md)**: Teach the user a new skill or concept over multiple sessions, using the current directory as a stateful teaching workspace.
- **[to-questionnaire](./skills/productivity/to-questionnaire/SKILL.md)**: Turn a decision you can't answer alone into a Markdown questionnaire for the one person who can, filled in async, or together over a meeting. It grills you about the send (who it's for, what you need back), not the subject.
- **[wait-what](./skills/productivity/wait-what/SKILL.md)**: Fire this the moment a message doesn't land. The agent re-pitches it with the context you're missing, in plain Polish, using your `GLOSSARY.md` vocabulary.
- **[worktrees-from-issue](./skills/productivity/worktrees-from-issue/SKILL.md)**: Prepare Kilo VS Code Agent Manager worktrees from a GitHub map, spec, or ticket.

**Model-invoked**

- **[grilling](./skills/productivity/grilling/SKILL.md)**: Interview the user relentlessly about a plan, decision, or idea until every branch of the design tree is resolved. The reusable interview primitive behind `grill-me`, `grill-with-docs`, `triage`, `wayfinder` and `improve-codebase-architecture`.
- **[writing-for-agents](./skills/productivity/writing-for-agents/SKILL.md)**: Writing documents for agents: skills, AGENTS.md/CLAUDE.md, and any doc an agent reaches by a pointer.
