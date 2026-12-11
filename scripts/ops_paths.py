"""Private tooling paths for the primary checkout and the retained migration worktree."""
from pathlib import Path

def private_root(root):
    root = Path(root).resolve()
    if root.name == "local-cms-worktree" and root.parent.name == "backups":
        return root.parent
    return root / "backups"

def ops_dir(root):
    return private_root(root) / "local-cms-ops"

def wrangler_path(root):
    return private_root(root) / "wrangler-tooling/node_modules/wrangler/bin/wrangler.js"

def require_release_branch(branch):
    if branch not in ("master", "migration/local-wordpress"):
        raise RuntimeError("Run only on master or the retained migration branch")
