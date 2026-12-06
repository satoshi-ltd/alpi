"""Recipe launch from supplied YAML or a profile-local saved recipe."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
import uuid
from pathlib import Path, PurePosixPath
from typing import Any

from alpi.host import server as host_server


class LaunchError(ValueError):
    pass


_STAGING = ".recipe-staging"
_parse_pool = None


async def _off_loop(fn, *args):  # noqa: ANN001, ANN202
    from concurrent.futures import ThreadPoolExecutor

    global _parse_pool
    if _parse_pool is None:
        _parse_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="alpi-recipe-parse")
    return await asyncio.get_running_loop().run_in_executor(_parse_pool, fn, *args)


async def _parse_off_loop(text: str, recipe_id: str):  # noqa: ANN202
    from alpi import recipes as recipes_mod

    return await _off_loop(recipes_mod.parse_recipe, text, recipe_id)
_CLONE_TIMEOUT = 300


def register(server: host_server.Server) -> None:
    server.register("host.workgroup.recipes.list", _list)
    server.register("host.workgroup.recipes.describe", _describe)
    server.register("host.workgroup.launch_recipe", _launch)


def _resolve_home(profile: str) -> Path:
    from alpi.host.handlers import _resolve_home as _r
    return _r(profile)


def _workspace(home: Path) -> Path:
    from alpi import config as cfg_mod
    return cfg_mod.load(home).workspace_path or home


def _git(args: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=str(cwd) if cwd else None, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=_CLONE_TIMEOUT,
    )
    if proc.returncode != 0:
        raise LaunchError(f"git {args[0]} failed: {(proc.stderr or proc.stdout).strip()[:300]}")
    return proc.stdout.strip()


def _json_merge(base: Any, patch: dict) -> Any:
    if not isinstance(base, dict) or not isinstance(patch, dict):
        return patch
    out = dict(base)
    for k, v in patch.items():
        out[k] = _json_merge(out.get(k), v) if isinstance(v, dict) else v
    return out


def _apply_seed(root: Path, seed: dict) -> None:
    for rel, patch in (seed.get("json_merge") or {}).items():
        target = (root / rel).resolve()
        target.relative_to(root.resolve())
        if not target.is_file():
            raise LaunchError(f"seed json_merge target missing in template: {rel}")
        data = json.loads(target.read_text())
        target.write_text(json.dumps(_json_merge(data, patch), ensure_ascii=False, indent=2) + "\n")
    for rel, content in (seed.get("files") or {}).items():
        target = (root / rel).resolve()
        target.relative_to(root.resolve())
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(content))


def _write_input(root: Path, rel: str, content: str) -> None:
    target = (root / rel).resolve()
    target.relative_to(root.resolve())
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content)


def _nested(a: PurePosixPath, b: PurePosixPath) -> bool:
    return len(b.parts) > len(a.parts) and b.parts[: len(a.parts)] == a.parts


def _validate_input_dests(inputs: dict) -> None:
    seen: list[tuple[str, PurePosixPath]] = []
    for name, ispec in inputs.items():
        dest = str(ispec.get("dest") or "")
        p = PurePosixPath(dest)
        if not dest or dest == "." or p.is_absolute() or ".." in p.parts:
            raise LaunchError(f"input {name!r} resolves to an invalid dest: {dest!r}")
        seen.append((name, p))
    for i, (n1, p1) in enumerate(seen):
        for n2, p2 in seen[i + 1:]:
            if p1 == p2:
                raise LaunchError(f"inputs {n1!r} and {n2!r} resolve to the same dest: {p1}")
            if _nested(p1, p2) or _nested(p2, p1):
                raise LaunchError(f"inputs {n1!r} and {n2!r} resolve to nested dests: {p1} vs {p2}")


def _clone(repo: str, tmp: Path, exclude: list[str]) -> None:
    if not exclude:
        _git(["clone", "--quiet", "--", repo, str(tmp)])
        return
    _git(["clone", "--quiet", "--depth", "1", "--no-checkout", "--", repo, str(tmp)])
    # Non-cone patterns: excluded paths stay skip-worktree, so the clone's git status never reports them.
    patterns = ["/*", *(f"!/{path}" for path in exclude)]
    _git(["sparse-checkout", "set", "--no-cone", "--", *patterns], cwd=tmp)
    _git(["checkout", "--quiet"], cwd=tmp)


def _prepare_project(workspace: Path, spec_project: dict) -> tuple[Path, str]:
    dest = (workspace / spec_project["dest"]).resolve()
    dest.relative_to(workspace.resolve())
    if dest.exists():
        raise LaunchError(f"project destination already exists: {spec_project['dest']}")
    staging = workspace / _STAGING
    staging.mkdir(parents=True, exist_ok=True)
    tmp = staging / uuid.uuid4().hex
    repo = str(spec_project["template_repo"])
    if repo.startswith("-"):
        raise LaunchError(f"template_repo must not start with '-': {repo!r}")
    exclude = [str(e) for e in (spec_project.get("exclude") or [])]
    try:
        _clone(repo, tmp, exclude)
        commit = _git(["rev-parse", "HEAD"], cwd=tmp)
        _apply_seed(tmp, spec_project.get("seed") or {})
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            tmp.replace(dest)
        except OSError as e:
            raise LaunchError(f"could not place project at {spec_project['dest']}: {e}")
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return dest, commit


def _kickoff_text(task: str, launch_chain: tuple[str, ...], steps: dict) -> str:
    if task:
        return task
    if not launch_chain:
        return ""
    first = launch_chain[0]
    step = steps.get(first) or {}
    owner = step.get("owner")
    if not owner:
        return ""
    body = step.get("task") or f"run the {first} phase"
    return f"@{owner} #task #{first} · {body}"


async def launch(
    home: Path, recipe_yaml: str, params: dict[str, str],
    briefing_override: str | None = None, recipe_id: str = "recipe",
    inputs: dict[str, str] | None = None,
) -> dict[str, Any]:
    from alpi import home as home_mod
    from alpi import recipes as recipes_mod
    from alpi.alp import peers as peers_mod
    from alpi.alp import workgroup as wg_mod
    from alpi.alp import workgroup_client as wc
    from alpi.alp.keys import load_or_generate

    recipe = await _parse_off_loop(recipe_yaml, recipe_id)
    spec = recipes_mod.resolve(recipe, params)

    profile = home_mod.profile_name(home)
    if spec["hub"] != profile:
        raise LaunchError(f"recipe hub {spec['hub']!r} is not this profile {profile!r}")
    peers = {p.id: p for p in peers_mod.load(home)}
    unpinned = [m for m in spec["members"] if m != profile and m not in peers]
    if unpinned:
        raise LaunchError(f"recipe members not pinned as peers of {profile}: {unpinned}")
    pipelines = wg_mod.normalize_pipelines(spec.get("pipelines"))
    launch_pipeline = wg_mod.normalize_launch_pipeline(
        pipelines, spec.get("launch_pipeline"),
    )
    steps = wg_mod.validate_pipeline_steps(pipelines, spec["pipeline_steps"])
    roster = set(spec["members"]) | {profile}
    for phase, st in steps.items():
        if st["owner"] not in roster:
            raise LaunchError(f"pipeline_steps[{phase!r}].owner {st['owner']!r} is not in the roster")
        # Re-checked after resolve(): a {param} owner only takes its final value here.
        if st.get("gate") and st["owner"].lower() == profile.lower():
            raise LaunchError(
                f"pipeline_steps[{phase!r}] declares a gate on a hub-owned phase; "
                "a gate verifies a member's delivery — assign a member owner or drop the gate"
            )

    declared_inputs = spec.get("inputs") or {}
    supplied_inputs = {str(k): v for k, v in (inputs or {}).items()}
    unknown_inputs = set(supplied_inputs) - set(declared_inputs)
    if unknown_inputs:
        raise LaunchError(f"unknown input(s) supplied: {sorted(unknown_inputs)}")
    for iname, ispec in declared_inputs.items():
        val = supplied_inputs.get(iname)
        if ispec.get("required", True) and not (val is not None and str(val).strip()):
            raise LaunchError(f"required input {iname!r} is empty")
    _validate_input_dests(declared_inputs)

    workspace = _workspace(home)
    project_path: str | None = None
    template_commit = ""
    created_dest: Path | None = None
    created_wg_dir: Path | None = None
    briefing = spec["briefing"]
    if briefing_override is not None:
        briefing = recipes_mod._PARAM_TOKEN.sub(
            lambda m: spec["params"].get(m.group(1), m.group(0)), briefing_override,
        )
    try:
        if spec["project"]:
            created_dest, template_commit = await asyncio.to_thread(
                _prepare_project, workspace, spec["project"],
            )
            project_path = str(created_dest)
            for iname, ispec in declared_inputs.items():
                val = supplied_inputs.get(iname)
                if val is None or str(val) == "":
                    continue
                await asyncio.to_thread(_write_input, created_dest, ispec["dest"], str(val))
        provenance = {
            "recipe_id": recipe.recipe_id,
            "recipe_digest": recipe.digest,
            "params": spec["params"],
            "project": (spec["project"] or {}).get("dest") if spec["project"] else None,
            "template_commit": template_commit or None,
        }
        wg = wg_mod.create(
            home, name=spec["name"], hub_kp=load_or_generate(home),
            member_pubkeys=[peers[m].pubkey for m in spec["members"] if m in peers],
            budget={"max_usd": spec["budget_usd"]} if spec["budget_usd"] else {},
            briefing=briefing,
            pipelines=pipelines, launch_pipeline=launch_pipeline,
            pipeline_steps=steps,
            quorum_timeout_seconds=spec["quorum_timeout_seconds"],
            launch=provenance,
        )
        created_wg_dir = home / "alp" / "workgroups" / wg.meta.id
        kick = _kickoff_text(spec["task"], wg.meta.launch_chain, steps)
        if kick:
            if wg.meta.launch_pipeline:
                launch_result = await wc.trigger_pipeline(
                    home, wg.meta.id, wg.meta.launch_pipeline, _opener=kick,
                )
            else:
                # No guard bypass: a deliberation kickoff must pass the normal post contract.
                await wc.post(home, wg.meta.id, kick.encode())
    except BaseException:
        if created_wg_dir is not None:
            wg_mod.destroy(home, created_wg_dir.name)
        if created_dest is not None:
            shutil.rmtree(created_dest, ignore_errors=True)
        raise
    return {
        "workgroup_id": wg.meta.id,
        "project_path": project_path,
        **({
            "queued": bool(launch_result.get("queued")),
            "queue_position": launch_result.get("position"),
        } if kick and wg.meta.launch_pipeline else {}),
    }


async def _describe(params: dict[str, Any], _server: host_server.Server) -> dict[str, Any]:
    from alpi import recipes as recipes_mod
    yaml_text = str((params or {}).get("yaml") or "")
    recipe_id = str((params or {}).get("recipe_id") or "recipe")
    if not yaml_text.strip():
        raise host_server.HandlerError(-32602, "invalid-params", data={"detail": "empty recipe yaml"})
    try:
        r = await _parse_off_loop(yaml_text, recipe_id)
    except recipes_mod.RecipeError as e:
        raise host_server.HandlerError(-32602, "invalid-params", data={"detail": str(e)})
    return _recipe_meta(r)


def _recipe_meta(r: Any) -> dict[str, Any]:
    return {
        "id": r.recipe_id, "digest": r.digest, "hub": r.hub,
        "members": list(r.members), "name": r.name, "briefing": r.briefing,
        "task": r.task, "params": r.params, "inputs": r.inputs,
        "pipelines": {k: list(v) for k, v in r.pipelines.items()},
        "launch_pipeline": r.launch_pipeline,
        "pipeline_mode": bool(r.pipelines),
        "has_project": r.project is not None,
    }


async def _list(params: dict[str, Any], _server: host_server.Server) -> dict[str, Any]:
    from alpi import recipes as recipes_mod

    home = _resolve_home(str((params or {}).get("profile") or ""))
    profile = str((params or {}).get("profile") or "default")
    try:
        recipes, invalid = await _off_loop(recipes_mod.scan_saved_recipes, home)
    except (OSError, UnicodeError, recipes_mod.RecipeError) as e:
        raise host_server.HandlerError(-32602, "invalid-recipe", data={"detail": str(e)})
    valid = []
    for recipe in recipes:
        if recipe.hub != profile:
            invalid.append({
                "id": recipe.recipe_id,
                "detail": f"recipe declares hub {recipe.hub!r}, expected {profile!r}",
            })
        else:
            valid.append(recipe)
    return {
        "recipes": [_recipe_meta(r) for r in valid],
        "invalid_recipes": invalid,
    }


async def _launch(params: dict[str, Any], _server: host_server.Server) -> dict[str, Any]:
    from alpi import recipes as recipes_mod

    home = _resolve_home(str((params or {}).get("profile") or ""))
    yaml_text = str((params or {}).get("yaml") or "")
    recipe_id = str((params or {}).get("recipe_id") or "recipe")
    if not yaml_text.strip():
        try:
            _, yaml_text = await _off_loop(recipes_mod.load_saved_recipe, home, recipe_id)
        except (OSError, UnicodeError, recipes_mod.RecipeError) as e:
            raise host_server.HandlerError(-32602, "invalid-recipe", data={"detail": str(e)})
    supplied = (params or {}).get("params") or {}
    if not isinstance(supplied, dict):
        raise host_server.HandlerError(-32602, "invalid-params", data={"detail": "params must be a mapping"})
    briefing = (params or {}).get("briefing")
    supplied_inputs = (params or {}).get("inputs") or {}
    if not isinstance(supplied_inputs, dict):
        raise host_server.HandlerError(-32602, "invalid-params", data={"detail": "inputs must be a mapping"})
    for k, v in supplied_inputs.items():
        if not isinstance(v, str):
            raise host_server.HandlerError(-32602, "invalid-params", data={"detail": f"input {k!r} must be a string"})
    try:
        result = await launch(
            home, yaml_text, supplied, briefing_override=briefing,
            recipe_id=recipe_id, inputs={str(k): v for k, v in supplied_inputs.items()},
        )
    except ValueError as e:
        raise host_server.HandlerError(-32602, "invalid-params", data={"detail": str(e)})
    from alpi.host import workgroup_admin
    workgroup_admin._emit_workgroup_changed(home, result["workgroup_id"], "created")
    return result
