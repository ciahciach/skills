---
name: implement
description: "Implement a piece of work based on a spec or set of tickets."
disable-model-invocation: true
---

Implement the work described by the user in the spec or tickets.

For commissioned PR delivery, load `pr` with the Skill tool before a potentially hanging first tracker read, verification or publication attempt. Use its recovery procedure on a timeout, refusal, missing evidence or conflict. Continue independent work without routine re-approval.

If the user passes a ticket reference, fetch it from the issue tracker and state its title before starting. If the reference is ambiguous, ask.

Verify the actual repository, branch and base before writing. For PR delivery, use the base set by the commission or repo policy, otherwise verify and use the repository's default branch. Work on an Issue branch distinct from that base. For solo work starting on the base, create that branch from the verified base without discarding existing changes. For a mismatch, preserve the checkout and reconcile the target against the commission. Continue in the correct verified checkout only if already authorized and the commission permits switching; otherwise report the mismatch without writing. Apply the execution mandate in the repo's `AGENTS.md`: select files, methods, public test seams and fixes within scope; report progress without stopping for routine approval. Call the Skill tool with `tdd` where there is a real public seam. Use already specified seams where applicable.

Run the applicable typechecks and focused tests during implementation, and the required repository checks at the end. For work without a PR, retain the end-of-run full test suite when the repository has one. For instructions-only changes, review the affected workflows against the acceptance criteria rather than adding tests that merely repeat the prose.

Before committing a PR candidate, call the Skill tool with `code-review` with the agreed base and originating Issue/spec. When a commissioned protocol supplies a pinned helper, use prospective candidate mode and give both fresh reviewers the same replay. Otherwise supply the exact diff from the agreed base to a pinned candidate Git tree (for example, write the tree from an isolated temporary index). Include every intended path, including new files and deletions. Fix findings within scope, then review the new candidate if a fix changes the full diff. Before committing, and again after publishing, compare complete paths, modes and content against the reviewed diff, accounting for Git line-ending conversion.

For a commissioned Issue on a PR-based tracker, call the Skill tool with `pr` and follow its Issue delivery path within the commission limits. For work without a PR, call the Skill tool with `code-review` on the exact change and agreed requirements, including a plan agreed in the conversation if applicable. Commit the reviewed change and stop at the agreed deliverable.

## Wiki mode

Read `docs/agents/domain.md` before the first slice if it exists. If it is absent, use the Issue
tracker named by the repo instructions or the user. The `## Wiki mode` section, when present,
moves interview ledgers to `wiki/processes/grill/` and ADRs to
`wiki/decisions/`. Do not create `docs/adr/` in a wiki repo, and do not restate a decision that
already has a page: link to it.
