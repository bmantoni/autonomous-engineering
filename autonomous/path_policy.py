"""Project exclusions are additive. Only the trusted planner stamps a flexible milestone."""
import re

from .controller import require
from .planning_context import safe_path, read_blob

# Hidden components (including workflows, policy and task records), credential
# names, traversal and non-portable characters are already rejected by safe_path.
RESERVED = {"agents.md", "agents.override.md", "codeowners", "infra", "infrastructure",
            "terraform", "kubernetes", "k8s", "ansible", "deploy", "deployment", "deployments",
            "dockerfile", "compose.yml", "compose.yaml", "docker-compose.yml", "docker-compose.yaml",
            "jenkinsfile", "credentials", "id_rsa", "id_ed25519", "kubeconfig"}
SUFFIXES = (".tf", ".tfvars", ".tf.json", ".tfvars.json", ".tfstate", ".pem", ".key",
            ".p12", ".pfx", ".jks", ".keystore", ".dockerfile", ".bicep", ".env")


def exclusions(paths):
    require(type(paths) is list and len(paths) <= 100 and all(
        isinstance(p, str) and len(p) <= 160 and re.fullmatch(r"[a-zA-Z0-9_.-]+(?:/[a-zA-Z0-9_.-]+)*", p)
        and not any(part.endswith(".") for part in p.split("/")) for p in paths)
        and len({p.casefold() for p in paths}) == len(paths), "Invalid protected paths")
    return paths


def allowed(path, protected):
    if not safe_path(path):
        return False
    name = path.casefold()
    parts = name.split("/")
    return (not any(p.endswith(".") or p in RESERVED or p.startswith(("dockerfile.", "id_rsa.", "id_ed25519."))
                    or p.endswith(SUFFIXES) for p in parts)
            and not any(name == p.casefold() or name.startswith(p.casefold() + "/")
                        or p.casefold().startswith(name + "/") for p in protected))


def stamp(api, entries, items):
    """Called only after rejecting any planner-supplied authorization fields."""
    entry = entries.get(".engineering/verification.json")
    if not entry:
        return
    from .scoped_worker import _json, digest
    policy = _json(read_blob(api, entry).decode())
    if "protected" not in policy:
        return
    require(not {"editable", "milestones"}.intersection(policy), "Choose one path policy")
    protected = exclusions(policy["protected"])
    for item in items:
        if item["approval"] == "review" and {"edit", "test"} <= set(item["capabilities"]):
            require(all(allowed(p, protected) for p in item["scope"]), "Plan includes a protected path")
            item["path_policy"] = digest(protected)


def correction_paths(items, accepted):
    """Include previously verified discoveries in the correction scope."""
    paths = {p for item in items for p in item["scope"]}
    if any("path_policy" in i for i in items):
        paths.update(p for step in accepted for p in step["files"])
    return paths
