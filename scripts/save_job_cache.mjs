import * as cache from "@actions/cache";
import fs from "node:fs";
const [key, root] = process.argv.slice(2);
if (!key || !root || !fs.statSync(root).isDirectory()) throw new Error("Usage: save_job_cache.mjs <key> <directory>");
const cacheId = await cache.saveCache([root], key);
process.stdout.write(JSON.stringify({ key, cacheId }) + "\n");
