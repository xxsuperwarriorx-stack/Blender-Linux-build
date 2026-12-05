> **CRITICAL AGENT RULE — A/B separation (mandatory; see also root `AGENTS.md`)**
>
> **A = one long-lived Blender session. B = one short, atomic job.**
> Start A deliberately and reuse that active session for sequential work. Each B request must do exactly one bone (or one explicitly named segment), publish its own candidate/report/visual-QA artifact, acknowledge delivery, and exit. Do not run an entire skeleton or a long production phase as one B job. Do not start a new A for every bone. B must bind only to an A run whose status is exactly `in_progress`; never use a queued, completed, cancelled, or historical A run.
>
> **Required loop:** accepted candidate → B adds one bone → A processes that request → B publishes one result and exits → inspect real multi-angle renders → approve or revise the same bone → only then submit the next B. A green exit code is not visual approval.
>
> If no active A exists, B must fail clearly (or use only a documented short startup grace period); it must not silently create/own a long-lived A session. Preserve A=3-day and B=7-day artifact retention. Do not make unnecessary duplicates.

# Character Foundry — Rigging one bone per B job

## Required workflow

A rig is built incrementally. A B request may add exactly one bone (or one explicitly named segment) to the current working armature, or adjust one already existing bone in place. It must not silently create the rest of the skeleton.

For every step:
1. Load the latest working GLB and verify its mesh signature (85,940 vertices / 172,304 triangles for Shadow Star Girl v2).
2. Add exactly one named bone with explicit head, tail, parent, deform flag, roll, and display-width settings.
3. Save a candidate GLB and a machine-readable step report.
4. Render the candidate from at least 12 views: 8 azimuths at elevations +30°, 0°, and -30° for a full set, plus top and bottom checks where the region requires them. For hands/fingers, use tighter framing and add +60°/-60° views.
5. Inspect for bone placement outside the anatomy, wrong pivot, implausible width, intersections with neighboring bones, and clipping through skin.
6. Return the candidate, renders, exact bone parameters, topology signature, and pass/fail findings to B.
7. Do not mark the step approved automatically. The next bone step is queued only after inspection accepts the current result; otherwise revise the same bone.

## Display and anatomy rules

- The skeleton follows the model's Y-up axis.
- Use a restrained display scale. No default oversized octahedra or thick cylinders.
- Bone display width is independent of mesh deformation. Never enlarge the mesh or alter topology to make a bone look visible.
- Where variable bone visualization is required, use B-Bone display dimensions or a dedicated non-deforming visualization layer. Keep deformation bones anatomically centered.
- Widths must be proportional to local anatomy: pelvis/chest are broader than wrists/fingers, but no bone may exceed the body's silhouette or dominate the region it controls.
- Finger bones must remain legible at the hand inspection scale; never reduce them to sub-pixel lines. Each digit has its own chain; thumb orientation is independent.
- Place pivots at anatomical centers (shoulder, elbow, wrist, knuckles, finger joints, hip, knee, ankle). Heads and tails remain inside the skin envelope.
- Preserve source mesh geometry. No decimation, face removal, or vertex merging.

## Required B result package

Each B job must return:
- candidate GLB;
- per-view PNGs and one labeled contact sheet;
- JSON containing bone name, head/tail, parent, roll, display dimensions, vertex/triangle counts, and validation results;
- a short text note listing any issue that blocks acceptance.

## Approval gates

Reject and revise the same step if:
- the bone leaves the body envelope or is visibly misplaced from any view;
- the width is disproportionate to the local body region;
- the bone pivot does not match the joint center;
- adjacent bones overlap confusingly or leave a gap at the articulation;
- topology changes unexpectedly;
- a finger chain is merged with another digit;
- the neutral mesh changes shape.

No pose/deformation test is considered passed until the resulting rig has been exercised in Blender and inspected over the full viewing sphere.


## Persistent A code refresh (mandatory)

- A keeps one Blender installation and one long-lived queue session. It must not require a new A run for every bone.
- Before processing queued work, the A worker checks `origin/main` for updates. If the repository changed, it fast-forwards its workspace and re-executes the worker process in the same Actions run, preserving the existing Blender binary, run ID, output directory, and session.
- The refreshed worker then invokes the current `scripts/rig_step.py` for the next B request. This makes fixes committed to main available to the active A between jobs without reinstalling Blender or discarding the session.
- A currently running session that predates this refresh mechanism cannot retroactively acquire it. Let that session finish; the next A session will have hot-refresh enabled. Never claim that a commit has reached an already-running A until its worker log confirms the refreshed commit SHA.
- Do not refresh/reset the repository while a B job is executing. Refresh only between jobs, before claiming the next queued request.

## Coordinate and render QA corrections

- Incoming bone coordinates are expressed in the source GLB's glTF Y-up frame. Before creating Blender edit bones, the rig_step script converts each point to Blender's Z-up scene frame as (x, -z, y).
- The JSON report records the converted Blender-space head/tail coordinates. The request remains in glTF Y-up coordinates.
- Orbit cameras use an orthonormal camera basis derived from the world Z-up vector. This avoids inverted/sideways views and avoids a left-handed camera matrix.
- QA renders temporarily apply a translucent ghost material to the mesh so the internal bone can be inspected. The original material slots are restored before GLB export; QA proxy meshes and the temporary material are not exported.
- GLB export may split shared vertex records at per-corner attribute boundaries (for example normals); validation should therefore compare unique vertex positions and triangle connectivity, not only the raw accessor vertex count.

### Chaining working candidates and hierarchy

- A follow-up rig request may provide input_artifact_id instead of input_url. The worker resolves the artifact metadata (including its actual artifact name and owning run), downloads that exact immutable artifact with its GitHub token, and extracts its single candidate.glb. This supports per-request A artifacts and prior B result artifacts without extra Dropbox copies.
- A B job still adds exactly one new bone. It may also list reparent_children to attach existing bones beneath the new bone and connect matching endpoints. This allows the hierarchy to be built in anatomical order even when the head bone was created first.

## Implemented worker operation: `rig_step`

The queue worker now accepts `operation: "rig_step"`. Required request shape:

```json
{
  "schema_version": 1,
  "job_id": "shadow-root-001",
  "operation": "rig_step",
  "input_url": "https://…/source.glb",
  "parameters": {
    "bone": {
      "name": "root",
      "head": [0.0, -0.45, 0.0],
      "tail": [0.0, -0.25, 0.0],
      "parent": null,
      "width": 0.025,
      "segments": 3
    }
  }
}
```

Coordinates are armature/model coordinates with Y up. The example coordinates are illustrative only and must not be used as Shadow Star Girl landmarks without measurement. Each `action: "add"` request adds exactly one bone. `action: "adjust"` edits only the named existing bone; `head`, `tail`, `parent`, `roll`, `width`, and `segments` are optional in an adjustment, and omitted properties remain unchanged. Both actions write `candidate.glb`, `rig_step.json`, a Blender log, and 42 multi-angle PNGs (8 azimuths at 0°, ±30°, ±60°, plus zenith and nadir). Render-only tapered bone proxies make width visible; those proxies are excluded from the exported GLB. A writes each per-request result folder to a unique Actions cache key immediately after processing the issue, without ending the session. B restores that exact cache key, packages it as its own 7-day artifact, acknowledges delivery, and exits. This avoids the 10-artifact-per-job limit while preserving the final A session archive at 3 days.

This operation currently adds structural bones only. It does not assign skin weights, animate, or certify deformation. Those are separate later stages and must not be reported as completed by this operation.


### In-place correction request example

Use the same `operation: "rig_step"` and provide the latest accepted candidate as input. This changes only the neck tail coordinate; the neck head, parent, roll, width, segments, other bones, and mesh remain unchanged:

```json
{
  "schema_version": 1,
  "job_id": "shadow-neck-adjust-001",
  "operation": "rig_step",
  "input_artifact_id": 15947239675,
  "parameters": {
    "bone": {
      "action": "adjust",
      "name": "neck",
      "tail": [0.0, 0.66, 0.01]
    }
  }
}
```

An adjustment is still one atomic B job. It must be visually reviewed before another bone is added. The input artifact ID above is an example from the current review and must be replaced by the latest accepted B artifact when submitting a real correction.
