> **AGENT PRIORITY — REQUIRED BEFORE WORK:** Read [`AGENTS.md`](AGENTS.md). A is one deliberately started, long-lived Blender session; B is one short atomic request. For rigging, each B adds exactly one bone, publishes its own QA artifact, and exits. Reuse only the currently active A; inspect actual renders before approving the next bone. Never bundle a full skeleton into B or start a new A for each bone. See [the detailed one-bone-per-job protocol](docs/rigging-one-bone-per-job.md).

# Blender-Linux-build — Character Foundry A/B worker

Two independent GitHub Actions workflows with bounded, ephemeral runners; no persistent machine.

## Automatic request flow
- **Start A manually** with `workflow_dispatch` and leave its session active. Opening a `[CFQ]` issue starts **B only**; it never starts A automatically.
- **A** checks for an existing active A, downloads official Blender 4.5 LTS once, and runs the bounded queue. Duplicate manual A starts exit without creating a second worker.
- **B** independently finds an A workflow run whose status is exactly `in_progress`. It never connects to queued, completed, cancelled, or historical A runs.
- B writes that active A run ID into the request as `target_worker_run_id`. A processes only requests explicitly addressed to its own run ID. If multiple A startup gates overlap, the oldest active run wins, avoiding a race where all startup gates could skip.
- If the selected A run ends before returning the result, B may rebind the request only to a different A run that is currently `in_progress`; otherwise it waits. It never accepts a result from an old run.
- A writes each request folder to a uniquely keyed, short-lived Actions cache while the A session stays online. B restores only that request, republishes the complete task package as its own 7-day artifact, acknowledges delivery, and exits. The A session diagnostic artifact remains 3 days.

## Manual use
1. Start A once from Actions → `A - Blender Worker` → Run workflow, selecting the default branch. Keep the session active for the production batch.
2. Create an issue titled `[CFQ] blender_info smoke test` with JSON body such as:
   `{"schema_version":1,"job_id":"smoke-01","operation":"blender_info","input_url":"","parameters":{}}`
3. The issue-open event starts B only. B binds to the active A run.
4. Alternatively, use B's `workflow_dispatch` inputs while an A session is already active.
5. If no active A exists, B fails after a short 2-minute startup grace period; it never starts A automatically.

## Initial operations
- `blender_info`: starts Blender in background mode and reports its version.
- `inspect_glb`: downloads an HTTPS GLB URL (maximum 100 MiB) and imports it read-only. Reports mesh counts, triangles, UVs, materials, armatures, actions, boundary edges, non-manifold edges and degenerate faces.
- `rig_step`: adds exactly one explicitly specified bone to a GLB, exports a candidate, and renders 42 multi-angle QA PNGs with render-only tapered bone proxies. B relays the candidate, report, and views into its own artifact. This is structural rigging only: no skin weights or deformation approval.

Inspection is diagnostic only. It does not modify the source or certify animation readiness or engine compatibility.

## Result handoff and security
- Queue labels: `cf-queued`, `cf-running`, `cf-completed`, `cf-failed`.
- A and B have independent runs and runners; their coordination channel is the queue issue and its `CF_RESULT` comment.
- Uses repository-scoped `GITHUB_TOKEN`; no PAT required.
- This repository is public. Do not put confidential model files or secret-bearing URLs in public issue bodies.
- Private storage/authenticated input transfer is required before sending commercial source assets.
- Only HTTPS inputs are accepted; download limit is 100 MiB.
- Per-request binary handoff uses a unique Actions cache key scoped to the active A run and issue number; B republishes the full task artifact. The final A session artifact remains 3 days and each B artifact remains 7 days.


## Verified smoke test
On 2026-12-04, issue #4 automatically triggered independent A and B workflows. B bound to active A run `47447186839`; A ran Blender `4.5.17 LTS` in background and returned a successful `blender_info` result. B completed successfully and published `character-foundry-result-smoke-20261204-auto3`.


## Automatic request issue cleanup
- A keeps request issues available while B reads the `CF_RESULT` and publishes its artifact.
- After the A worker session ends (idle timeout or session cap), A waits up to 4 minutes for each B client to acknowledge artifact delivery, then deletes the processed request issues through GitHub GraphQL.
- If deletion is denied by the repository token/permissions, the cleanup step emits a warning and the issue remains closed; it does not affect the B artifact.


Incremental rigging details: see [one-bone-per-job QA protocol](docs/rigging-one-bone-per-job.md).
