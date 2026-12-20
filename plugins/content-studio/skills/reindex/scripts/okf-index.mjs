// Compatibility entry point for the OKF index generator.
import { existsSync, realpathSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { main } from "../../../../tools/workspace/okf-index.mjs";

export { BUCKETS, parseFrontmatter, buildIndexContent, workspaceBundles, derivedTags,
  reindexTree, checkTree } from "../../../../tools/workspace/okf-index.mjs";

if (process.argv[1] && existsSync(process.argv[1]) && fileURLToPath(import.meta.url) === realpathSync(process.argv[1])) {
  main(process.argv.slice(2));
}
