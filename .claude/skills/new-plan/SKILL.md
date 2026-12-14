---
name: new-plan
description: Create or split a feature plan in plans/ (the plan format). Use before writing a new plan for feature work (a new or changed feature, a multi-step change) or when a plan is over its size cap. Not for small ad-hoc changes the owner asks for directly, nor when the owner says no plan.
argument-hint: <plan>
---

# Plan files (`plans/<feature>.md`)

Create a DETAILED IMPLEMENTATION PLAN ONLY for $ARGUMENTS in `plans/`. Do NOT implement anything
yet; after creating the plan, wait for the owner's approval.

## Creating a plan
A plan file has:
1. A clear overview of the project.
2. The architecture/design approach; for a package with a design doc, name the design IDs it
   changes and check the change against that doc's invariants and extension points.
3. Numbered steps in logical phases.
4. Dependencies and notes for each step.
5. Steps marked `[TODO]`, `[IN_PROGRESS]` or `[DONE]`, and a `## Status` section.
6. Which knowledge homes it will update (the homes table in root `CLAUDE.md`). If the result changes the
   architecture, the Close step updates the design doc (K-4.1 gate).
7. A last step `Close: done per doc/KNOWLEDGE.md#K-6` (the plan carries this pointer, so closing
   needs nothing from this skill).

Content: open work and hypotheses only, hypotheses
marked as such, no learnings until CONFIRMED. A step that tests unit behaviour names the device
fact (`<ID>` or `[ASSUMED]` line) it settles. `.github/scripts/check_knowledge_layout.py` fails
CI for a plan without a Status section or a `Close:` step.

## Splitting a plan
Over its warn cap (`doc/KNOWLEDGE.md#K-1.2`), first collapse finished steps. Still too big: it
becomes a master `plans/<feature>.md` holding the goal, the ordered sub-plans with dependencies
and status, the binding decisions, Status and Close. Each sub-plan `plans/<feature>-<part>.md`
follows the implementation order, is a complete self-contained plan (all items above), starts with
the line `Master: plans/<feature>.md`, never contradicts the master, and its Close ticks it off in
the master. The layout check fails a `Master:` naming a missing plan or a master that does not
name the sub-plan.
