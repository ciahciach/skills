---
name: implement-spec
description: "Implement a spec's issue graph: separate PRs in Kilo VS Code, one integration branch on other hosts."
disable-model-invocation: true
---

You have been provided a spec. This spec should have tickets associated with it, describing how to implement the spec.

**Choose the host profile first.** In Kilo VS Code, read [KILO-VSCODE.md](KILO-VSCODE.md) and follow it **instead of** the integration-branch workflow below. If a required Kilo capability is missing, report the blocker; do not fall back to the workflow below. On other hosts, continue below.

The issue tracker should have been provided to you. If not, tell the user to run `/setup-matt-pocock-skills`.

The goal is the entire spec implemented on a single **integration branch**, with every ticket resolved the way the issue tracker closes work.

The tickets are not a list of steps. They are a **task graph** with blocking relationships between them. This means there is always a **frontier** of tickets which are ready to be grabbed.

Start every subagent with a fresh context window.

Communication to and from subagents should be sparse. Communicate primarily through **context pointers**: to the spec, tickets, research notes, and previous commits. Don't duplicate information already available via pointers.

**Implementer subagents** should be run in the background where possible for maximum concurrency.

## Steps

For PR-based integration, call the Skill tool with `pr` for Recovery and resumption before potentially hanging tracker reads, verification or publication attempts and when a PR step is blocked. Use it to reconcile and recover the same integration PR. During recovery, apply its automation and draft safeguards before changes that could land an unverified diff. If recovery changes its full diff or material base state, repeat the integration review and applicable checks before readiness. For a partial result, verify that the PR cannot close unfinished Issues. Keep the integration branch and the authorized merge path below; single-Issue delivery gates do not replace them.

If an exhausted human-only step remains, the session coordinating the integration is the sole handoff publisher only when the commission covers that tracker write and identifies the source Issue. Otherwise retain the brief and report the publication blocker; do not infer an Issue or tracker mandate from the integration PR.

1. Read the spec and tickets to understand the task graph.

2. (optional) Use an **exploration subagent** to conduct any exploration required by the tickets - relevant codebase files or external documentation. Ensure the exploration subagent can save files - it should save its markdown notes in a directory outside the repo, accessible by all future subagents. This lets **implementer subagents** focus on implementation rather than exploration.

3. Create the integration branch. If the issue tracker closes work through PRs, or the user asks for one, open a draft PR after the first merge in step 5 (a branch with no commits ahead of main can't open one). Reference the spec and tickets without closing unfinished work.

4. Use a fresh **implementer subagent** for each ticket, each in its own worktree on its own branch. Each implementer subagent:
   - confirms its worktree is based on the integration branch before starting, and resets onto it if not;
   - calls the Skill tool with `tdd` to build the ticket;
   - merges the integration branch tip into its own branch before reporting done

5. Once an **implementer subagent** completes, merge its work to the integration branch with a **merger subagent**.

6. If this changes the **frontier** of available tickets, kick off more **implementer subagents** to work on the new tickets. This allows for maximum concurrency.

7. Choose the review scope before calling the Skill tool with `code-review` on the integration branch. For a complete result, review against the full spec once all tickets are complete. For an authorized partial PR after recovery, review the actual integration diff against the named partial scope and identify the remaining blockers. Do not present this as whole-spec review or unblock unfinished dependencies. Fix findings in a single fresh **implementer subagent**. Before readiness, ensure current review covers the actual published full diff and material base state; repeat applicable review and checks if either changed.

8. If a PR is required or requested, verify the same integration PR exists and that any recovery revalidation above is complete. Check automation and queue state under the `pr` safeguards before writing to that PR, including changing links or readiness. Before readiness, add and verify `Closes` for verified complete Issues that this PR is intended and able to close, including the spec only if its full scope is verified. Keep `Refs` for unfinished work or where this PR is not the closing PR, and verify neither PR metadata nor commit messages close those Issues. Once those gates pass, mark the same PR ready if authorized and read back its readiness and head. If the required PR could not be published, checkpoint the blocked publication, keep Issues open, and resume that publication when the prerequisite returns. Before a later merge, the authorized merger must recheck the actual full diff, material base state, required checks and closing links against the current review evidence; readiness is not merge authorization. Only for a workflow that does not require a PR, resolve each ticket the way the issue tracker closes work and report the integration branch.

9. Clean up completed **implementer subagent** worktrees only when no pending work, recovery checkpoint or publication depends on them. Preserve worktrees needed for a blocked or partial result.

