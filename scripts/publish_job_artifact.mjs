import { DefaultArtifactClient } from "@actions/artifact";
import fs from "node:fs";
import path from "node:path";

const [name, root] = process.argv.slice(2);
if (!name || !root) throw new Error("Usage: publish_job_artifact.mjs <name> <directory>");
const files = [];
function walk(dir) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full);
    else if (entry.isFile()) files.push(full);
  }
}
walk(root);
if (!files.length) throw new Error("Refusing to publish an empty per-job artifact");
const client = new DefaultArtifactClient();
const result = await client.uploadArtifact(name, files, root, { retentionDays: 3, compressionLevel: 1 });
process.stdout.write(JSON.stringify({ id: result.id, size: result.size, name }) + "\n");
