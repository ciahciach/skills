---
name: to-tickets
description: Use when the user requests a plan, spec or conversation split into tracer-bullet tickets, or when commissioned Issue delivery has exhausted recovery and a concrete human-only step remains.
---

# To Tickets

Break a plan, spec, or conversation into a set of **tickets**: tracer-bullet vertical slices, each declaring the tickets that **block** it.

The issue tracker and triage label vocabulary should have been provided to you. If not, tell the user to run `/setup-matt-pocock-skills`.

Choose the path before drafting. A user request to split work uses the breakdown below and keeps its approval gate. Use [Commissioned human handoff](#commissioned-human-handoff) only when invoked to transfer a confirmed residual human action during commissioned delivery, not as a substitute for an explicitly requested breakdown.

## Process

### 1. Gather context

Work from whatever is already in the conversation context. If the user passes a reference (a spec path, an issue number or URL) as an argument, fetch it and read its full body and comments.

### 2. Explore the codebase (optional)

If you have not already explored the codebase, do so to understand the current state of the code. Ticket titles and descriptions should use the project's domain glossary vocabulary, and respect ADRs in the area you're touching.

Look for opportunities to prefactor the code to make the implementation easier. "Make the change easy, then make the easy change."

### 3. Draft vertical slices

Break the work into **tracer bullet** tickets.

<vertical-slice-rules>

- Each slice cuts a narrow but COMPLETE path through every layer (schema, API, UI, tests): vertical, NOT a horizontal slice of one layer
- A completed slice is demoable or verifiable on its own
- Each slice is sized to fit in a single fresh context window
- Any prefactoring should be done first

</vertical-slice-rules>

Give each ticket its **blocking edges**: the other tickets that must complete before it can start. A ticket with no blockers can start immediately.

**Wide refactors are the exception to vertical slicing.** A **wide refactor** is one mechanical change (rename a column, retype a shared symbol) whose **blast radius** fans across the whole codebase, so a single edit breaks thousands of call sites at once and no vertical slice can land green. Don't force it into a tracer bullet; sequence it as **expand–contract**. First expand: add the new form beside the old so nothing breaks. Then migrate the call sites over in batches sized by blast radius (per package, per directory), each batch its own ticket blocked by the expand, keeping CI green batch to batch because the old form still exists. Finally contract: delete the old form once no caller remains, in a ticket blocked by every migrate batch. When even the batches can't stay green alone, keep the sequence but let them share an integration branch that all block a final integrate-and-verify ticket; green is promised only there.

### 4. Quiz the user

Present the proposed breakdown as a numbered list. For each ticket, show:

- **Title**: short descriptive name
- **Blocked by**: which other tickets (if any) must complete first
- **What it delivers**: the end-to-end behaviour this ticket makes work

Ask the user:

- Does the granularity feel right? (too coarse / too fine)
- Are the blocking edges correct: does each ticket only depend on tickets that genuinely gate it?
- Should any tickets be merged or split further?

Iterate until the user approves the breakdown.

### 5. Publish the tickets to the configured tracker

Publish the approved tickets. **How** depends on the tracker `/setup-matt-pocock-skills` configured; the tickets are the same either way, only the shape of the blocking edges changes:

- **Local files** → write one file per ticket under `.scratch/<feature-slug>/issues/<NN>-<slug>.md`, numbered from `01` in dependency order (blockers first). Each file's "Blocked by" lists the numbers/titles it depends on. Use the per-ticket file template below: one ticket per file, never a single combined file.
- **A real issue tracker (GitHub, Linear, …)** → publish one issue per ticket in dependency order (blockers first) so each ticket's blocking edges can reference real identifiers. Use the platform's native blocking relationship where it has one; otherwise set each ticket's "Blocked by" to the blocking issues. If the source was an existing issue, make each ticket its sub-issue (tracker doc's operation). Apply the `ready-for-agent` triage label unless instructed otherwise; the tickets are agent-grabbable by construction.

Work the **frontier**: any ticket whose blockers are all done. For a purely linear chain that means top to bottom.

Do NOT close or modify any parent issue.

## Commissioned human handoff

Use this path when sensible recovery options for the affected step are exhausted; continue independent work. Prepare one follow-up with the source Issue, attempted remedies and observed result, the specific human action and why it requires a person, how to verify acceptance, and what evidence resumes the original work. Redact local paths, raw transcripts and sensitive details from the tracker evidence. A source link is required; the handoff alone does not authorize a new blocking edge.

In a coordinated run, verify this session is the recorded publisher before any write. Otherwise send the brief and evidence to the recorded publisher; do not publish independently.

Before any creation attempt, recover the human follow-up ID already recorded for the commission, including on solo resume. Before first publication record and read back the ID and source in the run record or, for solo work, the saved execution checkpoint accessible on resume. Retain the ID across attempts and publisher changes. Check the run record and tracker for the source Issue and that ID, including entries missing the expected role or native link. If the record cannot distinguish plausible entries, hold creation until reconciled. Reuse the unambiguous match; reconcile and repair missing metadata on that Issue when authorized. Keep all known pending human actions and acceptance conditions in the same open handoff. Publish the single handoff without the breakdown quiz when covered by the commission or repo mandate, including its ID and source in the body. If write scope is excluded or permission is unavailable, report the prepared brief and exact obstacle to publishing.

A closed matching handoff is evidence of the earlier write, not an open assignment for new work. If the applicable scope and tracker rules allow a lifecycle change or a separate follow-up, reconcile that write under its own authorization. Otherwise retain the brief, report that there is no active tracker handoff, and name the permission or tracker decision needed to resume. The default single-follow-up mandate is not permission to create a duplicate.

- **Local tracker:** Use the local template with `ready-for-human` in `Status` and the source Issue reference in the follow-up. If there is no separate lifecycle field, verify pending work from this status and the outstanding acceptance criteria, not a separate open flag.
- **Real tracker:** Include the source Issue reference in the body at creation, use the tracker mapping of `ready-for-human` and establish the configured relationship to the source Issue, including a native link if required by that tracker convention and authorized.

Read back the new or reused follow-up to verify its ID, open state for pending work, role, source reference, required tracker relationship, human actions, acceptance conditions and resume evidence. Reconcile an uncertain creation by the source and handoff ID. For any uncertain update, read back the specific field, link or content the update was meant to change; finding the Issue does not prove the update landed. Retry only when the evidence rules out success and any pending attempt for that mutation, and that specific write remains authorized and safe.

If publication is blocked, the existing publisher checkpoints the brief, human follow-up ID, attempted operation, latest evidence and exact resumption signal (for example, tracker access restored). Apply the commissioned Issue's recovery and resumption procedure to this write, including its notification, delayed recheck or manual trigger, and any host gates. If the procedure is not already loaded, call the Skill tool with `pr` and use the run's pinned revision where specified. On resume reconcile the same operation and ID before retrying; the checkpoint does not expand tracker write scope. A technical wait for the follow-up is distinct from the human action it describes. Leave the original Issue state unchanged and report the linked follow-up and unresolved human outcome separately from verified AFK work.

<local-ticket-template>

# <NN>: <Ticket title>

**What to build:** the end-to-end behaviour this ticket makes work, from the user's perspective, not a layer-by-layer implementation list.

**Blocked by:** the numbers/titles of the tickets that gate this one, or "None (can start immediately)".

**Status:** ready-for-agent

- [ ] Acceptance criterion 1
- [ ] Acceptance criterion 2

</local-ticket-template>

<issue-template>

## Parent

A reference to the parent issue on the tracker (if the source was an existing issue, otherwise omit this section).

## What to build

The end-to-end behaviour this ticket makes work, from the user's perspective, not layer-by-layer implementation.

## Acceptance criteria

- [ ] Criterion 1
- [ ] Criterion 2

## Blocked by

- A reference to each blocking ticket, or "None (can start immediately)". Omit this section when blockers were set as native edges.

</issue-template>

In either form, avoid specific file paths or code snippets: they go stale fast. Exception: if a prototype produced a snippet that encodes a decision more precisely than prose can (state machine, reducer, schema, type shape), inline it and note briefly that it came from a prototype. Trim to the decision-rich parts, not a working demo, just the important bits.

## Wiki mode

Tickets stay in the tracker the repo declared. In a wiki repo the wiki gets a link and a `log.md`
entry, never copies of ticket bodies: blocking edges and status live in one place, or they lie.
