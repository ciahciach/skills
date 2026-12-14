## What it does

`implement-spec` coordinates a [spec](https://www.aihero.dev/ai-coding-dictionary/spec) split into implementation issues. It reads them as a **task graph**, not a list: the **frontier** is the work whose blockers have landed. The host profile determines how work lands:

| Host | Landing model |
| --- | --- |
| Kilo VS Code | The coordinating [agent](https://www.aihero.dev/ai-coding-dictionary/agent) uses `spawn` for isolated Agent Manager sessions. Each worker owns one PR and follows the risk-based squash path from [implement](https://aihero.dev/skills-implement). |
| Other hosts | Implementer [subagents](https://www.aihero.dev/ai-coding-dictionary/subagent) work across the frontier and land on one **integration branch**, with [code-review](https://aihero.dev/skills-code-review) over the result. |

## When to reach for it

You invoke this by typing `/implement-spec`, and the agent won't reach for it on its own.

| Your situation | Reach for |
| --- | --- |
| Kilo VS Code: a closed list of issues to coordinate with separate PRs | `/implement-spec` with the issue list and agreed base |
| Other hosts: a spec with blocking edges to land on one integration branch | `/implement-spec` with the spec pointer |
| One ticket at a time, in your own [context window](https://www.aihero.dev/ai-coding-dictionary/context-window), [clearing](https://www.aihero.dev/ai-coding-dictionary/clearing) between tickets | [implement](https://aihero.dev/skills-implement) |
| A spec that isn't split into tickets yet | [to-tickets](https://aihero.dev/skills-to-tickets) first |
| A small piece of work with no real graph to it | [implement](https://aihero.dev/skills-implement) directly |

## Prerequisites

- **An issue tracker.** The skill reads the issues from the tracker [setup-matt-pocock-skills](https://aihero.dev/skills-setup-matt-pocock-skills) configured. If none has been configured, it stops and tells you to run that first rather than guessing.
- **Issues with blocking edges**, as [to-tickets](https://aihero.dev/skills-to-tickets) writes them. Without edges the graph is flat, but Kilo still applies its execution limit.
- **Kilo VS Code:** Agent Manager, Git and Node.js for the read-only review helper, an explicit commission covering a closed issue list and worktree starts, an agreed base, and a tracker with verifiable PR merges. Transferring an open graph also needs authorized durable storage for the run record and worker reports, accessible without the predecessor's transcript.
- **Other hosts:** A [harness](https://www.aihero.dev/ai-coding-dictionary/harness) that runs subagents in the background and gives each one a git worktree.

## The Kilo Frontier

See the [Kilo VS Code workflow diagram](https://github.com/ciahciach/skills/blob/main/README.md#kilo-vs-code-workflow) for the intended path from planning to verified merge and the current runtime acceptance status.

In Kilo VS Code, invoke `/implement-spec` with the spec, the exact Issues to execute, the target base, and any override to the default of three active execution slots. State any narrower publication or merge limits. The coordinator distinguishes a queued prompt from a worker start, PR readiness from verified merge, and merge from Issue closure. It unlocks dependents only after verifying the required landed result on the correct base and refills the frontier without waiting for an entire wave. An integration branch is a separately agreed exception.

## The Integration Branch on Other Hosts

Everything lands on one branch. Each implementer:

1. confirms its worktree is based on the integration branch before it starts,
2. builds its ticket with [tdd](https://aihero.dev/skills-tdd), red-green one slice at a time,
3. merges the integration branch tip into its own branch before reporting done, so landing it is a fast-forward.

The tracker convention and your commission decide whether a pull request is needed.

- **With a PR:** The skill opens a draft after the first integration merge and marks it ready after integration review and any recovery checks. If publication is interrupted, [pr](https://aihero.dev/skills-pr) supplies recovery for that same integration PR rather than treating the run as complete.
- **Without a PR:** The run stops on the integration branch with each ticket resolved according to the tracker convention. This can work fully offline with a local Markdown tracker.

Implementers talk to the orchestrator through [context pointers](https://www.aihero.dev/ai-coding-dictionary/context-pointer) (the spec, the ticket, shared exploration notes, earlier commits) rather than pasted summaries. This keeps each subagent's prompt small and leaves room in the orchestrator's window for the graph.

## Common questions

**Can the reviewers see files that have not been added to Git yet?**

Yes. Before committing, the worker pins the base and the full changes for the intended files. Both reviewers verify the same candidate ID independently without requiring the worker to stage new files first. If the bytes change or a reviewer cannot read the whole package, the worker cannot use that review to publish the candidate.

**Why is my PR still a draft?**

- **Draft:** The worker names the outstanding readiness gate and continues on the same PR when it can. A documented partial-result limitation, merge-only check, or later release acceptance is not itself a readiness gate.
- **Merge-only gate pending:** The PR can be ready while a check, queue result or required approval is outstanding. Once the gate passes, the worker rechecks the current evidence and continues the authorized route. Waiting alone does not make merge a human task.
- **Worker squash:** The worker can merge once all merge gates pass, with evidence of cheap reversal and a small blast radius, if authorized.
- **Manual squash:** A ready PR goes to a human when risk is high or uncertain, or the commission or enforced rules reserve the merge itself for a human. The coordinator never merges on the worker's behalf.

**Where does my manual test result go if the Kilo session disappears?**

Report the result in Kilo. The agreed recorder saves it as a human-reported result on the issue or in agreed shared storage, with a reference a successor can open. The coordinator agrees that destination and write permission before requesting the test. You do not need to post it again yourself. Recording the result neither publishes code nor closes the issue.

**What happens while Kilo waits for a human or a merge?**

- **Human gate:** `HITL wymagany` identifies an actual human action, such as a native question, permission or manual merge.
- **Technical wait:** An API outage or pending CI or queue result holds the affected step, not independent work. If a worker cannot wake itself, the coordinator can resume the same assignment after verifying the signal.

The coordinator returns on a verifiable notification or a scheduled recheck. Without either, it reports that automatic continuation is unavailable. Sessions, worktrees and branches stay in place for separate cleanup.

The questions below about the integration branch and whole-spec review describe the other-host profile. Kilo reviews each candidate before commit and reviews changes together when they affect a shared contract or accumulate risk. A PR awaiting required combined review stays unpublished or in draft. If review on an open PR becomes stale:

- **Authorized and safe to change PR status:** The coordinator checks auto-merge and queue enrollment. If either could land the PR outside the verified path, the coordinator must confirm it is paused before returning the PR to draft. Otherwise the coordinator flags the live state and tells the human not to merge.
- **Not authorized:** The coordinator asks the human to hold the merge.

The coordinator arranges fresh checks and review on the same assignment and PR. Review alone does not consume a worker slot. If the worker must act, even just to restore readiness, the coordinator resumes that assignment rather than starting a second worktree or PR.

**Who coordinates after a worker delivers?**

- **Verified landed PR:** The worker stage is finished, and the landed result can satisfy a merge dependency. If the coordinator transfer for this delivery completed at ready handover, its later merge does not trigger another.
- **Verified ready PR handed over for manual merge:** The worker stage is finished, but merge dependencies stay blocked.
- **Graph still open:** One fresh session takes over in the existing coordinator worktree using the shared run record. Active workers stay in place. The successor dispatches independent work or waits on the recorded signal if only blocked Issues remain. The original commission covers the start unless you narrowed it; native permissions still apply.
- **Graph complete:** The current coordinator reports completion without starting another session.

**Who fixes a candidate the coordinator returns for changes?**

- **Returned for changes:** The assigned writer passes the whole correction package to one fresh session in the same worktree with [kilo-handoff](https://aihero.dev/skills-kilo-handoff), even before a first commit. Unless you narrowed the graph commission, it covers that start. Kilo's native permissions still apply.
- **Evidence only, CI wait or fixes within the same review round:** The current writer keeps the assignment. There is no review-triggered session transfer in solo `/implement` or on other hosts.

**How is this different from running `/implement` on each issue myself?**

With `implement` you are the dispatcher: one [session](https://www.aihero.dev/ai-coding-dictionary/session) per Issue, keeping track of what is unblocked. `implement-spec` hands dispatch to a coordinator. In Kilo VS Code you explicitly commission the Issue list and worktree starts, without changing how each PR is delivered. On other hosts you start with a spec pointer and review the integration branch at the end. For a small change with no real graph, use `implement` directly.

**Does it need GitHub? I want it to stop at the branch.**

- **Kilo VS Code:** The tracker must provide verifiable PR merges. A local branch on its own cannot unlock dependencies.
- **Other hosts:** The workflow can run offline and stop at the integration branch. A PR opens only when the configured tracker closes work through PRs or you ask for one.

**Its review and fix loop ran for hours, or kept "fixing" tickets that hadn't been built yet.**

For a complete integration result, review against the whole spec after the planned tickets land. For an authorized partial PR, review only the declared partial scope and report what remains.

- **Unchanged full diff and no material base change:** Focused checks cover the affected findings.
- **Changed full diff or material base:** Review the current integration scope before readiness.

**Does it drive tdd like implement does?**

Yes. Earlier implementers did not inherit the `tdd` directive, so the loop stopped when work scaled from one Issue to many. Use the spec or Issue to constrain test seams when it matters. For choices delegated by the commission, the worker chooses public seams and says what they cover instead of waiting for routine approval.

**Two implementers running in parallel collided on the same file, or picked different names for the same thing.**

Worktrees don't remove collisions; they postpone them to merge time. A blocking edge written from ticket text is a guess about which files each ticket will touch, and two tickets on "different parts of the codebase" still share a message catalogue, a config registry, or a type. Each implementer sees only its own ticket and the shared notes, never the other's work in progress, so one user's web and mobile tickets added the same string as `blockedSince` and `blockedOn`. When two frontier tickets touch one shared file, either add a blocking edge between them so they run one after the other, or have the exploration notes fix the exact names each ticket adds.

**Blocked tickets never start, even after their blocker has merged.**

This is a known problem on GitHub. The tracker's blocked-by count only drops when a blocker *closes*, and tickets typically close when the PR merges, which is the end of the run. The tracker is the right source for the starting graph but a stale one mid-run. Tell the orchestrator to track which tickets have merged into the integration branch itself and compute the frontier from that.

**Does this replace Sandcastle or an AFK script?**

No. People ask because the skills now reach into implementation: "is Sandcastle still relevant? Your skills now seem to be able to handle implementation as well." `implement-spec` puts an agent in charge of orchestration so you can watch and steer. For work that is truly [AFK](https://www.aihero.dev/ai-coding-dictionary/afk), a deterministic loop ([Sandcastle](https://github.com/mattpocock/sandcastle), a shell script, a CI job) is faster, cheaper, and more reliable, because no agent makes the orchestration decisions.

**A ticket's key test was skipped inside its worktree, and it reported green.**

A worktree holds only what git tracks. Tests that read gitignored fixtures, local databases, or credentials can silently skip there. For a ticket whose verification depends on untracked material, tell the orchestrator to run it in the main checkout instead.

## It's working if

- Several implementers are running at once whenever the graph and host allow.
- In Kilo VS Code, a dependent Issue starts only after the required result is verified on its base. Each PR shows both review axes covered the published diff; a ready PR alone never opens an edge.
- For a returned candidate, the coordinator verifies the successor's claim before changing the assigned session. The Issue attempt, branch and any existing PR stay the same, and the successor reports directly to the coordinator.
- For an open graph, the checkpoint, `RELEASED` entry and matching successor `CLAIMED` entry are visible before the successor first dispatches or schedules a recheck. Existing worker assignments and merge dependencies survive the transfer.
- A successor can find a recorded human acceptance result without the original Kilo session and tell what the human reported apart from what the agent ran.

On other hosts:

- An issue starts as soon as its last blocker lands on the integration branch, not when the whole run ends.
- Every issue's trace shows `tdd` running, with a failing test before the code.
- Merges into the integration branch are fast-forwards, not conflict resolutions.
- The run reports the integration branch and distinguishes a complete result, a partial PR with unfinished Issues left open, and a publication that is still blocked.

## Where it fits

`implement-spec` is the build step of the main chain, as the parallel alternative to running [implement](https://aihero.dev/skills-implement) once per ticket:

```txt
grill-with-docs → to-spec → to-tickets → implement-spec → retro
```

Its neighbours are [to-tickets](https://aihero.dev/skills-to-tickets), which declares blocking edges, and [code-review](https://aihero.dev/skills-code-review), which checks the candidate PR diff in Kilo VS Code or the integration branch on other hosts. [ask-matt](https://aihero.dev/skills-ask-matt) routes between workflows.
