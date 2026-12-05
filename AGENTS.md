# AGENTS.md — CRITICAL Character Foundry orchestration rules

> **PRIORITY: HIGHEST. Read this before changing workflows, queue logic, or running rig jobs.**
> These rules are mandatory. If another note, issue, default, or convenience behavior conflicts with this file, follow this file and update the conflicting documentation/code.

## Non-negotiable A/B architecture

- **A is the long-lived Blender session.** Start A deliberately (normally with `workflow_dispatch`) and keep one active A worker available to accept a sequence of short jobs. A owns Blender startup, the bounded queue loop, and the session lifetime.
- **B is one short, atomic request.** Every B job performs exactly one bounded unit of work, returns its result artifact, acknowledges delivery, and exits. For rigging, one B = exactly one bone (or one explicitly named segment) plus its report and visual QA renders.
- **Never use a long-running A session as if it were the B task. Never bundle an entire skeleton, several bones, or an entire character-production phase into one B request.**
- **Do not start a fresh A for every bone.** Reuse the currently active A session. B must bind to an A run whose workflow path is `.github/workflows/worker-a.yml` and whose status is exactly `in_progress`. Never bind to queued, completed, cancelled, or historical A runs.
- **One A owner at a time.** If an A startup trigger finds an older active A, it must exit without creating a second worker. Keep the existing active A as the owner.
- **B must remain a client, not a worker-session supervisor.** It may wait only for its own single request's result, then package/publish that request's artifact and exit. Do not make B perform Blender setup, own the long-lived queue, or process other jobs.
- If no active A exists, B must fail clearly or wait only for the explicitly documented short startup grace period; it must not silently create a long-lived A session or attach to an old run.

## Refresh code inside the same A session (HIGH PRIORITY)

- A must refresh `origin/main` between B jobs, before claiming the next queued request.
- If tracked code changed, update the workspace and restart only the Python worker process with `exec`; preserve the same GitHub Actions run, Blender installation/process environment, queue owner, output directory, and session. Do not start another A and do not reinstall Blender.
- The refreshed worker must run the latest `scripts/worker.py` and `scripts/rig_step.py` from main for the next B.
- Never reset or refresh the workspace during a running B job.
- A session created before this refresh mechanism was deployed cannot gain it retroactively. Wait for that A to finish, then start one new A with the updated worker. Do not claim an update is active until logs verify the new commit.

## Keep B requests minimal and fast (HIGH PRIORITY)

- Keep every B payload short: one operation, one bone name, and only the coordinates/fields required for that operation.
- For ADD, include only the new bone's name, head, tail, parent, and a conservative width; include roll/segments only when needed.
- For ADJUST, include only the bone name and the exact field(s) being corrected. Omitted fields must remain unchanged.
- Never repeat the full rig plan, prior history, or unrelated bone definitions in a B issue. Put durable rules in this file/docs, not in every request.
- Do not combine multiple bones, broad cleanup, weighting, animation, or unrelated QA into one B request. Those are separate atomic jobs.
- Keep the mandatory visual QA output; optimize request scope and input payload, not by skipping inspection or topology checks.
- B should return one concise summary plus its candidate, report, and required renders, then exit.

## Mandatory per-bone loop

1. Select the latest visually accepted candidate GLB.
2. Submit one B request containing one bone's explicit anatomical parameters.
3. A processes only that request and posts its result.
4. B publishes its own artifact (candidate GLB, JSON report, per-view PNGs/contact sheet, logs as applicable) and exits.
5. Inspect the actual rendered images from multiple angles; a successful exit code alone is not acceptance.
6. Accept or revise that same bone. A revision uses `action: "adjust"` on the existing bone and changes only explicitly supplied fields; it must start from the latest candidate. Do not queue the next bone until the current one passes visual review.
7. Use the accepted candidate as the next B request's input. Preserve the source mesh geometry and topology; do not decimate or remove polygons unless explicitly authorized.

## Rigging QA and reporting

- Exactly one bone is added per rigging B job. Reparenting existing bones is allowed only when explicitly requested as part of that single-bone step.
- Every result must include the candidate GLB, machine-readable bone parameters and topology checks, multiple inspection views, and a concise pass/fail note.
- Do not claim a structural bone is a functional deformation rig: skin weights, animation, and deformation validation are separate stages.
- Keep artifact retention unchanged unless the user explicitly authorizes a change: A = 3 days; B = 7 days.
- Avoid unnecessary duplicate model or artifact copies.

## Before changing orchestration

- Inspect both `.github/workflows/worker-a.yml`, `.github/workflows/worker-b.yml`, and `scripts/worker.py` together. Preserve the separation of responsibilities above.
- Update `README.md` and `docs/rigging-one-bone-per-job.md` if orchestration behavior changes.
- Test the key path: one manually started A remains active; several sequential B requests each bind to that same active A; each B publishes exactly one result artifact and exits; no B binds to a stale A.
- Do not report a workflow as fixed based only on YAML syntax or a green gate. Verify the actual run, result comment, B artifact, and rendered images.
