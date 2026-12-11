// Known private tooling layouts: primary checkout and retained migration worktree.
import { basename, dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
export const root = fileURLToPath(new URL("../", import.meta.url));
export const privateRoot = basename(root) === "local-cms-worktree" && basename(dirname(root)) === "backups" ? dirname(root) : join(root, "backups");
export const opsDir = join(privateRoot, "local-cms-ops");
export const toolingUrl = (name, relative) => pathToFileURL(join(privateRoot, name, relative)).href;
