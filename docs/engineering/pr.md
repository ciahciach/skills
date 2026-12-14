## What it does

`pr` gives the [agent](https://www.aihero.dev/ai-coding-dictionary/agent) a format for a pull request body: a **Summary** that shows the change, **Evidence** that it works, and a **Merge Danger** decision. For a commissioned Issue it also gives the executor the delivery path, from publishing one PR to deciding who squash merges it. A request for the body alone does not authorize publication.

The summary is a visual, not a paragraph. A default PR body describes the diff in prose. This one picks the **smallest view** that makes the key point clear (pseudocode, a call tree, a component tree, a file tree, a Mermaid diagram, or a shaped diff) and keeps the words around it brief. The reviewer already has the diff open, so the body shows them its shape before they read it.

## When to reach for it

Type `/pr`, or the agent calls it before drafting or updating any PR body, including a draft PR.

| Your situation | Reach for |
| --- | --- |
| A branch is ready and needs a body a reviewer can scan | `pr` |
| A commissioned Issue needs delivery through a PR | [implement](https://aihero.dev/skills-implement), which uses `pr` for the delivery path |
| The next tracker read, verification or publication attempt for a commissioned Issue may hang | `pr` supplies the recovery contract before the first attempt |
| A commissioned delivery step is blocked, even before review or PR creation | `pr` supplies the recovery procedure |
| A commissioned integration PR needs recovery or a potentially hanging attempt | `pr` supplies recovery; the integration workflow still owns readiness and merge |
| You want to draft the PR body, but the code has not been reviewed | [code-review](https://aihero.dev/skills-code-review) first, then `pr` for the body |
| The PR is open and review comments are coming back | `pr` can refresh the body but does not triage the comments |

## The template

Three sections, in this order:

- **Summary**: one or more small visuals, each placed next to the short text it supports. Use one, sometimes several, rarely all of them. Keep only the calls, files, props, and boundaries the reviewer needs.
- **Evidence**: a before and after. A screenshot is the strongest evidence when the change is visual and the [environment](https://www.aihero.dev/ai-coding-dictionary/environment) can take one. Otherwise, use the exact test that failed and now passes, written as pseudocode, or the console output that changed.
- **Merge Danger**: a **one-way door**, **two-way door**, or **unverified** reversibility, and the **blast radius**. A two-way door is cheap to reverse; a one-way door is not. An unverified decision names the missing evidence and does not qualify for agent squash. Blast radius names what could break, such as consumers of an API or mobile layouts.

The door call is the leading idea. It changes "is this safe to merge?" from a gut feeling into a stated claim the reviewer can disagree with. It also tells them where to spend their [human review](https://www.aihero.dev/ai-coding-dictionary/human-review). Skim a two-way door with a small blast radius, and read a one-way door slowly.

## Common questions

**Creating the PR timed out. Does the executor open another?**

A timeout says what the client saw, not whether the tracker created a PR. The executor checks the tracker and holds retries while the outcome remains ambiguous, rather than risking a duplicate.

**Can I trust the agent's own door call?**

Not blindly. The diff can hide effects such as emails already sent or data already written in a new format. For Issue delivery, look for evidence of what must be undone outside Git, who or what can be affected, and why the impact is bounded. A body-only request provides a format, not an authorization to merge. Give the agent the relevant [ticket](https://www.aihero.dev/ai-coding-dictionary/ticket) or [spec](https://www.aihero.dev/ai-coding-dictionary/spec), and record repo-specific risk rules where it can find them.

**Does it open the PR for me?**

- **Body only:** It drafts or updates the body within the request; it does not open a PR.
- **Commissioned Issue:** It provides the shared delivery path: one PR, current review and a risk-based squash decision. [implement](https://aihero.dev/skills-implement) and Kilo workers under [implement-spec](https://aihero.dev/skills-implement-spec) use the same path.

**Won't it just produce another wall of text and diagrams?**

The skill is designed to prevent that, but it can still happen. Users' complaint about agent PR bodies is consistent: "a long summary but all I need to know is what changed, how it was verified, what could break, and whether it's safe to merge." The skill tells the agent to skip preambles, keep prose brief, and pick the smallest view, usually one visual and rarely all of them. If you still get a stack of diagrams, the agent has ignored that. If the body is huge because the diff is huge, the problem is the size of the PR, and `pr` will not split it for you.

**My repo already has a PR template. Which one wins?**

Neither, by default. `pr` has its own template and does not look for `.github/pull_request_template.md` or anything like it. Several users asked for the skill to use the repo's template. If you do nothing, the agent has two competing instructions for the same document. Settle it in your repo's agent docs, for example by filling the repo template and putting Summary, Evidence and Merge Danger under it.

**Is the output HTML? Why doesn't the Mermaid diagram render?**

The output is a markdown PR body, not an HTML page. GitHub and GitLab render Mermaid blocks in a PR description, but a terminal does not, so the diagram looks like raw text while the agent is still showing it to you locally. Users on CLI harnesses have worked around that with an ASCII Mermaid renderer or by having the agent attach an HTML version to the PR. Mermaid is one of six views. A call tree, file tree or shaped diff reads the same everywhere.

**Can it sort through the review comments that come back?**

No. Even when used for Issue delivery, it distinguishes review and merge gates but does not triage comments from developers or review bots.

**Does it keep the body up to date as the PR changes?**

- **Body only:** The result is a snapshot; ask for another edit if the PR changes.
- **Issue delivery:** If the full diff or a material part of the base changes, the executor refreshes the evidence and risk decision before restoring readiness.

**My change has no UI. What goes in Evidence?**

Everything except the screenshot. The screenshot is the strongest evidence only when the change is visual. For a migration, a background job or a refactor, the evidence is the exact test that failed before and passes now, or the console output that changed. "Tests are green" on its own is a claim, not a before and after.

**Can it mark the body as written by an LLM?**

Not by itself. One user's approach is a standing instruction in the repo's agent docs that every issue, comment, and PR the agent writes ends with a disclosure line. That rule belongs in the repo, where it covers everything the agent posts, rather than in a template for one kind of document.

## It's working if

- You can tell what the PR changes from the Summary visual alone, before opening the diff.
- The body has no preamble: it starts at the Summary heading.
- The Evidence section shows a before and an after, not a claim that tests pass.
- Every PR states a door classification or identifies reversibility as unverified, and names the blast radius.

## Where it fits

`pr` comes between review and retro when the build ships as a pull request: `to-spec → to-tickets → implement → code-review → pr → retro`. It is model-invoked, so it also fires on its own any time the agent writes a PR body outside that chain.

During commissioned delivery, `pr` can also run before a verification or publication attempt that may hang, or when a delivery step is blocked.

- [code-review](https://aihero.dev/skills-code-review) runs before drafting the body, because it should describe a diff that has already been reviewed.
- [implement](https://aihero.dev/skills-implement) produces the commits the body describes.

[ask-matt](https://aihero.dev/skills-ask-matt) routes across the whole set when you are unsure which skill the situation wants.
