> **AGENT PRIORITY — REQUIRED BEFORE WORK:** Read [`AGENTS.md`](AGENTS.md). A is one deliberately started, long-lived Blender session; B is one short atomic request. For rigging, each B adds exactly one bone, publishes its own QA artifact, and exits. Reuse only the currently active A; inspect actual renders before approving the next bone. Never bundle a full skeleton into B or start a new A for each bone. See [the detailed one-bone-per-job protocol](docs/rigging-one-bone-per-job.md).

# Blender-Linux-build — Character Foundry A/B worker

Two independent GitHub Actions workflows with bounded, ephemeral runners; no persistent machine.

## Automatic request flow
- Creating a GitHub issue whose title starts with `[CFQ]` automatically triggers **A** and **B** as two independent workflows.
- **A** checks whether another A run is already active. If none exists, it downloads official Blender 4.5 LTS once and starts its bounded queue worker. If an A session is already active, the extra A trigger exits without creating a second worker.
- **B** independently finds an A workflow run whose status is exactly `in_progress`. It never connects to queued, completed, cancelled, or historical A runs.
- B writes that active A run ID into the request as `target_worker_run_id`. A processes only requests explicitly addressed to its own run ID. If multiple A startup gates overlap, the oldest active run wins, avoiding a race where all startup gates could skip.
- If the selected A run ends before returning the result, B may rebind the request only to a different A run that is currently `in_progress`; otherwise it waits. It never accepts a result from an old run.
- B receives the per-request `CF_RESULT` and publishes its own job artifact. A remains available for other requests until its idle timeout or maximum session length.

## Manual use
1. Create an issue titled `[CFQ] blender_info smoke test` with JSON body such as:
   `{"schema_version":1,"job_id":"smoke-01","operation":"blender_info","input_url":"","parameters":{}}`
2. The issue-open event starts A and B independently. B binds to the active A run.
3. Alternatively, use B's `workflow_dispatch` inputs while an A session is already active.
4. For an explicitly managed long session, start A through its `workflow_dispatch` inputs.

## Initial operations
- `blender_info`: starts Blender in background mode and reports its version.
- `inspect_glb`: downloads an HTTPS GLB URL (maximum 100 MiB) and imports it read-only. Reports mesh counts, triangles, UVs, materials, armatures, actions, boundary edges, non-manifold edges and degenerate faces.
- `rig_step`: adds exactly one explicitly specified bone to a GLB, exports a candidate, and renders 50 multi-angle QA PNGs with render-only tapered bone proxies. B relays the candidate, report, and views into its own artifact. This is structural rigging only: no skin weights or deformation approval.

Inspection is diagnostic only. It does not modify the source or certify animation readiness or engine compatibility.

## Result handoff and security
- Queue labels: `cf-queued`, `cf-running`, `cf-completed`, `cf-failed`.
- A and B have independent runs and runners; their coordination channel is the queue issue and its `CF_RESULT` comment.
- Uses repository-scoped `GITHUB_TOKEN`; no PAT required.
- This repository is public. Do not put confidential model files or secret-bearing URLs in public issue bodies.
- Private storage/authenticated input transfer is required before sending commercial source assets.
- Only HTTPS inputs are accepted; download limit is 100 MiB.
- The current result channel is JSON comments. Binary model exports need a separate artifact relay before those operations are enabled.


## Verified smoke test
On 2026-12-04, issue #4 automatically triggered independent A and B workflows. B bound to active A run `47447186839`; A ran Blender `4.5.17 LTS` in background and returned a successful `blender_info` result. B completed successfully and published `character-foundry-result-smoke-20261204-auto3`.


## Automatic request issue cleanup
- A keeps request issues available while B reads the `CF_RESULT` and publishes its artifact.
- After the A worker session ends (idle timeout or session cap), A waits up to 4 minutes for each B client to acknowledge artifact delivery, then deletes the processed request issues through GitHub GraphQL.
- If deletion is denied by the repository token/permissions, the cleanup step emits a warning and the issue remains closed; it does not affect the B artifact.


Incremental rigging details: see [one-bone-per-job QA protocol](docs/rigging-one-bone-per-job.md).
