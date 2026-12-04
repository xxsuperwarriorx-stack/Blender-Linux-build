# Blender-Linux-build — Character Foundry A/B worker

This repository provides a bounded, ephemeral GitHub Actions worker, not a persistent machine.

## Architecture
- A (worker-a.yml) downloads official Blender 4.5 LTS once per session, verifies background execution, and polls a GitHub Issues queue.
- B (worker-b.yml) submits a request as an issue, starts A if no session is queued/running, waits only for its task result, and publishes a job-specific artifact.
- Queue labels: cf-queued, cf-running, cf-completed, cf-failed. The issue body is JSON; worker comments include a machine-readable CF_RESULT record.
- A remains available after completing a task and exits at its maximum duration (up to 300 minutes) or after its idle timeout. GitHub destroys the runner after the workflow ends.

## Initial operations
- blender_info: starts Blender in background mode and reports its version.
- inspect_glb: downloads an HTTPS GLB URL (maximum 100 MiB) and imports it read-only. Reports mesh counts, triangles, UVs, materials, armatures, actions, boundary edges, non-manifold edges and degenerate faces.

Inspection is diagnostic only. It does not modify the source or certify animation readiness or engine compatibility.

## Result handoff
A posts a compact JSON result comment as soon as each task finishes. B reads that response and uploads result.json plus summary.json as its own artifact; B does not wait for A's session to end. A continues polling the queue for more requests. A also uploads its session logs and aggregate results when it eventually shuts down.

The first B run starts A automatically. Later B requests can reuse an active A session.

## Run
1. Open Actions.
2. Select B - Character Foundry Job Client.
3. Choose Run workflow.
4. Select an operation. For inspect_glb, provide an HTTPS input URL.
5. Download the character-foundry-result artifact from B.

## Security and current handoff limits
- Uses repository-scoped GITHUB_TOKEN; no PAT required.
- Actions and Issues must be enabled.
- Do not place confidential model files in public issue bodies or public URLs. This repository is public; private storage/authenticated inputs are needed before sending commercial source assets.
- Blender is fetched from the official HTTPS release directory.
- Only HTTPS inputs are accepted; download limit is 100 MiB.
- The first handoff channel is JSON comments, suitable for reports and metadata. Binary model exports need a separate artifact relay before those operations are enabled.
