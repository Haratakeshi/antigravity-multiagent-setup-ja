#!/usr/bin/env python3
"""Portable installer for antigravity-multiagent-setup-ja (v2.1).

Features:
- Zero third-party dependencies (Python 3.9+ standard library only)
- Full macOS / Linux / Windows 10 & 11 support (UTF-8 I/O, Windows Store python3 stub avoidance, agy-batch.cmd wrapper)
- `--check`: Inspects target machine capabilities (Python, Node, pnpm, uv, Claude CLI, Phase-1.5/2 & Stop Decision-1 Human Gate)
- `--dry-run`: Previews all file operations without writing anything
- Persistent baseline backup (`~/.gemini/backups/setup-baseline/`) that preserves the user's true
  pre-install state across repeated `install.py` runs and tracks newly created files for clean uninstall
- Ignores `__pycache__`, `*.pyc`, `*.pyo`, and `.DS_Store` when copying or backing up
- Dynamically resolves `~` rule paths in custom agent & on-demand reviewer frontmatters for target `$HOME`
- Adapts hook runner (`python3` vs working `python` / `py -3` with `-X utf8` on Windows) avoiding WindowsApps stubs
- Never clobbers `~/.gemini/config/config.json`, `trusted_project_policies.json`, or `allowed_domains.local.txt`
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
from datetime import datetime
from pathlib import Path

for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

REPO_ROOT = Path(__file__).resolve().parent.parent
PAYLOAD_GEMINI = REPO_ROOT / "gemini"
PAYLOAD_TOOLS = REPO_ROOT / "tools" / "antigravity-project-setup"
PAYLOAD_CLAUDE_SKILLS = REPO_ROOT / "claude" / "skills"

PLUGINS = [
    "agy-harness",
    "multi-agent-kit",
    "multi-axis-investigation-kit",
    "claude-orchestrator-kit",
]

SKILLS = [
    "grill-me",
    "grilling",
    "package-supply-chain",
    "antigravity-project-setup",
]

COMMANDS = [
    "antigravity-setup.toml",
]

CONFIG_TEMPLATES = [
    "trusted_project_policies.example.json",
    "allowed_domains.local.example.txt",
]

IGNORE_PATTERNS = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo", ".DS_Store")
BASELINE_DIR_NAME = "setup-baseline"


def detect_cli(name: str, extra_paths: list[Path] | None = None) -> str | None:
    hit = shutil.which(name)
    if hit and not _is_windows_store_python_stub(hit):
        return hit
    for p in extra_paths or []:
        if p.is_file() and (os.name == "nt" or os.access(p, os.X_OK)):
            return str(p)
    return None


def _is_windows_store_python_stub(path_str: str | None) -> bool:
    """Return True if path points to the Windows Store App Execution Alias stub that opens MS Store instead of Python."""
    if not path_str:
        return False
    low = path_str.replace("/", "\\").lower()
    return "\\microsoft\\windowsapps\\python" in low


def _is_working_python_cmd(argv: list[str]) -> bool:
    try:
        proc = subprocess.run(
            [*argv, "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        return proc.returncode == 0 and "python" in (proc.stdout + proc.stderr).lower()
    except Exception:
        return False


def resolve_python_hook_runner(*, is_windows: bool | None = None) -> str:
    """Resolve a working Python command prefix for hooks.json & agy-batch wrapper across macOS/Linux/Windows."""
    win = (os.name == "nt") if is_windows is None else is_windows
    if not win:
        py3 = shutil.which("python3")
        if py3:
            return "python3"
        py = shutil.which("python")
        if py:
            return "python"
        return f'"{sys.executable}"'

    # Windows: prefer real `python` or `python3` (excluding WindowsApps stubs), then `py -3`, then quoted sys.executable
    for name in ("python", "python3"):
        found = shutil.which(name)
        if found and not _is_windows_store_python_stub(found) and _is_working_python_cmd([found]):
            return f"{name} -X utf8"
    py_launcher = shutil.which("py")
    if py_launcher and _is_working_python_cmd([py_launcher, "-3"]):
        return "py -3 -X utf8"
    return f'"{sys.executable}" -X utf8'


def inspect_environment(target_home: Path) -> dict:
    gemini_dir = target_home / ".gemini"
    config_json = gemini_dir / "config" / "config.json"
    disabled_plugins: list[str] = []
    if config_json.is_file():
        try:
            cfg = json.loads(config_json.read_text(encoding="utf-8"))
            pmap = cfg.get("plugins") or {}
            for pname in PLUGINS:
                entry = pmap.get(pname)
                if isinstance(entry, dict) and entry.get("enabled") is False:
                    disabled_plugins.append(pname)
        except Exception:
            pass

    trusted_policy_file = gemini_dir / "config" / "trusted_project_policies.json"
    trusted_policy_enabled_count = 0
    if trusted_policy_file.is_file():
        try:
            tcfg = json.loads(trusted_policy_file.read_text(encoding="utf-8"))
            for item in tcfg.get("projects") or []:
                if isinstance(item, dict) and item.get("enabled") is True:
                    trusted_policy_enabled_count += 1
        except Exception:
            pass

    appdata = Path(os.environ.get("APPDATA", str(target_home / "AppData" / "Roaming")))
    local_appdata = Path(os.environ.get("LOCALAPPDATA", str(target_home / "AppData" / "Local")))
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))

    claude_bin = detect_cli(
        "claude",
        [
            target_home / ".local" / "bin" / "claude",
            target_home / ".local" / "bin" / "claude.exe",
            Path("/opt/homebrew/bin/claude"),
            Path("/usr/local/bin/claude"),
            local_appdata / "Programs" / "claude" / "claude.exe",
        ],
    )
    pnpm_bin = detect_cli(
        "pnpm",
        [
            Path("/opt/homebrew/bin/pnpm"),
            Path("/usr/local/bin/pnpm"),
            appdata / "npm" / "pnpm.cmd",
            local_appdata / "pnpm" / "pnpm.exe",
            local_appdata / "pnpm" / "pnpm.cmd",
        ],
    )
    uv_bin = detect_cli(
        "uv",
        [
            target_home / ".local" / "bin" / "uv",
            target_home / ".local" / "bin" / "uv.exe",
            target_home / ".cargo" / "bin" / "uv.exe",
            Path("/opt/homebrew/bin/uv"),
        ],
    )
    node_bin = detect_cli(
        "node",
        [
            Path("/opt/homebrew/bin/node"),
            Path("/usr/local/bin/node"),
            program_files / "nodejs" / "node.exe",
        ],
    )
    python3_bin = shutil.which("python3")
    if _is_windows_store_python_stub(python3_bin):
        python3_bin = None
    python_bin = shutil.which("python")
    if _is_windows_store_python_stub(python_bin):
        python_bin = None
    python_hook_runner = resolve_python_hook_runner()

    has_commercial_claude_api = False
    if os.environ.get("ANTHROPIC_API_KEY", "").strip():
        has_commercial_claude_api = True
    elif any(
        os.environ.get(k, "").strip().lower() in ("1", "true", "yes")
        for k in ("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY")
    ):
        has_commercial_claude_api = True
    else:
        dotenv_p = gemini_dir / ".env"
        if dotenv_p.is_file():
            try:
                for raw_l in dotenv_p.read_text(encoding="utf-8", errors="replace").splitlines():
                    s_l = raw_l.strip()
                    if s_l.startswith("export "):
                        s_l = s_l[7:].strip()
                    if s_l.startswith("ANTHROPIC_API_KEY="):
                        val_l = s_l.split("=", 1)[1].strip().strip("'\"")
                        if len(val_l) >= 12:
                            has_commercial_claude_api = True
                            break
            except OSError:
                pass

    has_gemini_decision_api = len(os.environ.get("GEMINI_API_KEY", "").strip()) >= 10
    if not has_gemini_decision_api:
        dotenv_p = gemini_dir / ".env"
        if dotenv_p.is_file():
            try:
                for raw_l in dotenv_p.read_text(encoding="utf-8", errors="replace").splitlines():
                    s_l = raw_l.strip()
                    if not s_l or s_l.startswith("#"):
                        continue
                    if s_l.startswith("export ") or s_l.startswith("export\t"):
                        s_l = s_l[6:].strip()
                    if "=" not in s_l:
                        continue
                    k_l, v_l = s_l.split("=", 1)
                    if k_l.strip() == "GEMINI_API_KEY":
                        val_s = v_l.strip()
                        if val_s.startswith(('"', "'")):
                            val_s = val_s.split(val_s[0], 2)[1] if val_s.count(val_s[0]) >= 2 else val_s[1:]
                        else:
                            val_s = val_s.split("#", 1)[0].strip()
                        has_gemini_decision_api = len(val_s.strip()) >= 10
            except OSError:
                pass

    return {
        "os": platform.system(),
        "platform": platform.platform(),
        "python_executable": sys.executable,
        "python3_in_path": python3_bin,
        "python_in_path": python_bin,
        "python_hook_runner": python_hook_runner,
        "node": node_bin,
        "pnpm": pnpm_bin,
        "uv": uv_bin,
        "claude_cli": claude_bin,
        "claude_commercial_api_configured": has_commercial_claude_api,
        "claude_fallback_mode": (
            "default: native_antigravity_opus_high (dynamic ask-opus/planning-advisor) | explicit_human_ask_fable: enabled (commercial_api --bare)"
            if (claude_bin and has_commercial_claude_api)
            else "default: native_antigravity_opus_high (dynamic ask-opus/planning-advisor) | explicit_human_ask_fable: blocked_until_anthropic_api_key_set (ToS protection)"
        ),
        "gemini_decision_api_configured": has_gemini_decision_api,
        "human_gate_mode": (
            "phase2_auto_allow (text + in-turn ask_question) + stop_selectable_hg_decision1 (gemini-decision-1)"
            if has_gemini_decision_api
            else "phase2_fallback_force_ask + stop_selectable_hg_deterministic (optional: set GEMINI_API_KEY in ~/.gemini/.env for gemini-decision-1)"
        ),
        "trusted_project_policies_configured": trusted_policy_enabled_count > 0,
        "phase15_project_policy_mode": (
            f"enabled ({trusted_policy_enabled_count} project(s) in trusted_project_policies.json)"
            if (trusted_policy_enabled_count > 0 and has_gemini_decision_api)
            else "inactive (optional: copy trusted_project_policies.example.json -> trusted_project_policies.json & set GEMINI_API_KEY)"
        ),
        "target_home": str(target_home),
        "existing_gemini_md": (gemini_dir / "GEMINI.md").is_file(),
        "existing_plugins": [p for p in PLUGINS if (gemini_dir / "config" / "plugins" / p).exists()],
        "existing_skills": [s for s in SKILLS if (gemini_dir / "config" / "skills" / s).exists()],
        "existing_commands": [c for c in COMMANDS if (gemini_dir / "commands" / c).exists()],
        "previously_disabled_plugins": disabled_plugins,
    }


def load_or_init_baseline(baseline_root: Path, target_home: Path) -> dict:
    manifest_file = baseline_root / "manifest.json"
    if manifest_file.is_file():
        try:
            return json.loads(manifest_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "updated_at": datetime.now().isoformat(timespec="seconds"),
        "target_home": str(target_home),
        "preexisting_top_dirs": [
            d for d in (".gemini", ".agent", ".claude", ".local") if (target_home / d).exists()
        ],
        "preexisting_items": [],
        "created_items": [],
    }


def track_target_in_baseline(
    target_path: Path,
    baseline_root: Path,
    manifest: dict,
    target_home: Path,
    dry_run: bool,
) -> None:
    rel = target_path.relative_to(target_home).as_posix()
    if rel in manifest["preexisting_items"] or rel in manifest["created_items"]:
        # Already captured during the initial baseline run; never clobber baseline state
        return

    if target_path.exists():
        manifest["preexisting_items"].append(rel)
        if not dry_run:
            dst = baseline_root / "files" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if target_path.is_dir():
                shutil.copytree(target_path, dst, dirs_exist_ok=True, ignore=IGNORE_PATTERNS)
            else:
                shutil.copy2(target_path, dst)
    else:
        manifest["created_items"].append(rel)


def count_clean_files(src: Path) -> int:
    total = 0
    for p in src.rglob("*"):
        if not p.is_file():
            continue
        if "__pycache__" in p.parts or p.name == ".DS_Store" or p.suffix in (".pyc", ".pyo"):
            continue
        total += 1
    return total


def copy_tree_clean(src: Path, dst: Path, dry_run: bool) -> int:
    count = count_clean_files(src)
    if dry_run:
        return count
    if dst.exists():
        shutil.rmtree(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(src, dst, ignore=IGNORE_PATTERNS)
    return count


def make_executable(path: Path) -> None:
    if os.name == "nt" or not path.is_file():
        return
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def patch_installed_paths(gemini_dir: Path, target_home: Path, env_info: dict, dry_run: bool) -> None:
    if dry_run:
        return

    mak_dir = gemini_dir / "config" / "plugins" / "multi-agent-kit"
    resolved_audit_rule = (mak_dir / "rules" / "audit-independence.md").resolve().as_posix()
    rule_md_dirs = [
        mak_dir / "agents",
        mak_dir / "skills" / "multi-agent-opinion" / "references" / "reviewers",
    ]
    for md_dir in rule_md_dirs:
        if not md_dir.is_dir():
            continue
        for md in md_dir.glob("*.md"):
            txt = md.read_text(encoding="utf-8")
            updated = txt.replace(
                "~/.gemini/config/plugins/multi-agent-kit/rules/audit-independence.md",
                resolved_audit_rule,
            ).replace(
                "~/.gemini/config/plugins/multi-agent-kit/rules/AGENTS.md",
                resolved_audit_rule,
            )
            if updated != txt:
                md.write_text(updated, encoding="utf-8")

    hooks_json = gemini_dir / "config" / "plugins" / "agy-harness" / "hooks.json"
    hook_runner = str(env_info.get("python_hook_runner") or "python3")
    if hooks_json.is_file() and hook_runner != "python3":
        hooks_data = json.loads(hooks_json.read_text(encoding="utf-8"))
        _rewrite_hook_commands(hooks_data, "python3 ./scripts/", f"{hook_runner} ./scripts/")
        hooks_json.write_text(json.dumps(hooks_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    for py_script in gemini_dir.rglob("*.py"):
        make_executable(py_script)
    for mjs_script in gemini_dir.rglob("*.mjs"):
        make_executable(mjs_script)
    setup_js = target_home / ".agent" / "antigravity-project-setup" / "setup.js"
    make_executable(setup_js)


def _rewrite_hook_commands(obj: object, old_prefix: str, new_prefix: str) -> None:
    if isinstance(obj, dict):
        cmd = obj.get("command")
        if isinstance(cmd, str) and cmd.startswith(old_prefix):
            obj["command"] = new_prefix + cmd[len(old_prefix) :]
        for v in obj.values():
            _rewrite_hook_commands(v, old_prefix, new_prefix)
    elif isinstance(obj, list):
        for item in obj:
            _rewrite_hook_commands(item, old_prefix, new_prefix)


def install_agy_batch_wrapper(gemini_dir: Path, target_home: Path, env_info: dict, dry_run: bool) -> str:
    src_py = gemini_dir / "config" / "plugins" / "agy-harness" / "scripts" / "agy_batch.py"
    bin_dir = target_home / ".local" / "bin"
    wrapper_name = "agy-batch.cmd" if os.name == "nt" else "agy-batch"
    dst = bin_dir / wrapper_name
    if dry_run:
        return f"would install {dst} -> {src_py}"
    if not src_py.is_file():
        return "skipped (agy_batch.py not found)"
    bin_dir.mkdir(parents=True, exist_ok=True)
    if dst.exists() or dst.is_symlink():
        dst.unlink()
    if os.name == "nt":
        runner = str(env_info.get("python_hook_runner") or f'"{sys.executable}" -X utf8').replace("%", "%%")
        # Pure-ASCII relative path from %USERPROFILE%\.local\bin\agy-batch.cmd avoids cp932 corruption on non-ASCII usernames
        rel_py = r"%~dp0..\..\.gemini\config\plugins\agy-harness\scripts\agy_batch.py"
        dst.write_text(f'@echo off\r\n{runner} "{rel_py}" %*\r\n', encoding="utf-8")
    else:
        os.symlink(src_py.resolve(), dst)
    return f"installed {dst}"


def install_process_gate(gemini_dir: Path, dry_run: bool) -> str:
    src_mjs = PAYLOAD_GEMINI / "scripts" / "process-review-gate.mjs"
    dst_mjs = gemini_dir / "scripts" / "process-review-gate.mjs"
    opt_hooks = json.loads((PAYLOAD_GEMINI / "config" / "hooks.optional.json").read_text(encoding="utf-8"))
    resolved_mjs = dst_mjs.resolve().as_posix()
    opt_hooks["process-review-gate"]["Stop"][0]["command"] = f'node "{resolved_mjs}"'

    dst_hooks = gemini_dir / "config" / "hooks.json"
    if dry_run:
        return f"would install {dst_mjs} and merge process-review-gate into {dst_hooks}"

    dst_mjs.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_mjs, dst_mjs)
    make_executable(dst_mjs)

    merged = {}
    if dst_hooks.is_file():
        try:
            merged = json.loads(dst_hooks.read_text(encoding="utf-8"))
        except Exception:
            merged = {}
    merged.update(opt_hooks)
    dst_hooks.parent.mkdir(parents=True, exist_ok=True)
    dst_hooks.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return f"installed {dst_mjs} and updated {dst_hooks}"


def main() -> int:
    ap = argparse.ArgumentParser(description="Install Antigravity Multi-Agent Setup (JA)")
    ap.add_argument("--check", action="store_true", help="Run environment preflight check only (JSON output)")
    ap.add_argument("--dry-run", action="store_true", help="Preview installation without writing files")
    ap.add_argument("--target-home", type=Path, default=Path.home(), help="Target home directory (default: ~)")
    ap.add_argument(
        "--with-process-gate",
        action="store_true",
        help="Explicitly enable Smart process-review-gate Stop hook (enabled by default when Node.js is available)",
    )
    ap.add_argument(
        "--without-process-gate",
        action="store_true",
        help="Skip installing the Smart process-review-gate Stop hook",
    )
    ap.add_argument("--with-claude-skills", action="store_true", help="Also install grilling skill into ~/.claude/skills/")
    ap.add_argument("--skip-project-bootstrapper", action="store_true", help="Skip installing ~/.agent/antigravity-project-setup")
    args = ap.parse_args()

    target_home = args.target_home.expanduser().resolve()
    env_info = inspect_environment(target_home)

    if args.check:
        print(json.dumps(env_info, indent=2, ensure_ascii=False))
        return 0

    gemini_dir = target_home / ".gemini"
    baseline_root = gemini_dir / "backups" / BASELINE_DIR_NAME
    manifest = load_or_init_baseline(baseline_root, target_home)

    # 1. Track all targets touched in this run against the persistent pre-install baseline
    managed_targets: list[Path] = [
        gemini_dir / "GEMINI.md",
        gemini_dir / "HANDOFF.md",
    ]
    managed_targets.extend(gemini_dir / "config" / "plugins" / p for p in PLUGINS)
    managed_targets.extend(gemini_dir / "config" / "skills" / s for s in SKILLS)
    managed_targets.extend(gemini_dir / "commands" / c for c in COMMANDS)
    managed_targets.extend(gemini_dir / "config" / t for t in CONFIG_TEMPLATES)

    agy_batch_wrapper_path = target_home / ".local" / "bin" / ("agy-batch.cmd" if os.name == "nt" else "agy-batch")
    managed_targets.append(agy_batch_wrapper_path)

    want_process_gate = not args.without_process_gate
    enable_process_gate = bool(want_process_gate and env_info["node"])
    if enable_process_gate:
        managed_targets.append(gemini_dir / "scripts" / "process-review-gate.mjs")
        managed_targets.append(gemini_dir / "config" / "hooks.json")
    if not args.skip_project_bootstrapper and PAYLOAD_TOOLS.is_dir():
        managed_targets.append(target_home / ".agent" / "antigravity-project-setup")
    if args.with_claude_skills:
        managed_targets.append(target_home / ".claude" / "skills" / "grilling")

    for tgt in managed_targets:
        track_target_in_baseline(tgt, baseline_root, manifest, target_home, args.dry_run)

    # 2. Install GEMINI.md & HANDOFF.md (if absent)
    if not args.dry_run:
        gemini_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(PAYLOAD_GEMINI / "GEMINI.md", gemini_dir / "GEMINI.md")
        handoff_dst = gemini_dir / "HANDOFF.md"
        if not handoff_dst.exists():
            shutil.copy2(PAYLOAD_GEMINI / "HANDOFF.template.md", handoff_dst)

    # 3. Install 4 plugins, 4 standalone skills, slash commands, and example config templates
    installed_files = 1
    for p in PLUGINS:
        installed_files += copy_tree_clean(
            PAYLOAD_GEMINI / "config" / "plugins" / p,
            gemini_dir / "config" / "plugins" / p,
            args.dry_run,
        )
    for s in SKILLS:
        installed_files += copy_tree_clean(
            PAYLOAD_GEMINI / "config" / "skills" / s,
            gemini_dir / "config" / "skills" / s,
            args.dry_run,
        )
    for c in COMMANDS:
        src_cmd = PAYLOAD_GEMINI / "commands" / c
        if src_cmd.is_file():
            installed_files += 1
            if not args.dry_run:
                dst_cmd = gemini_dir / "commands" / c
                dst_cmd.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_cmd, dst_cmd)
    for t in CONFIG_TEMPLATES:
        src_tmpl = PAYLOAD_GEMINI / "config" / t
        if src_tmpl.is_file():
            installed_files += 1
            if not args.dry_run:
                dst_tmpl = gemini_dir / "config" / t
                dst_tmpl.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_tmpl, dst_tmpl)

    # 4. Install project bootstrapper (`~/.agent/antigravity-project-setup`)
    if not args.skip_project_bootstrapper and PAYLOAD_TOOLS.is_dir():
        installed_files += copy_tree_clean(
            PAYLOAD_TOOLS,
            target_home / ".agent" / "antigravity-project-setup",
            args.dry_run,
        )

    # 5. Smart process-review-gate (enabled by default when Node.js is available) & optional Claude skills
    if args.without_process_gate:
        process_gate_status = "skipped (--without-process-gate specified)"
    elif not env_info["node"]:
        process_gate_status = "skipped (node binary not found in PATH)"
    else:
        process_gate_status = install_process_gate(gemini_dir, args.dry_run)
        installed_files += 2

    claude_skill_status = "skipped (pass --with-claude-skills to enable)"
    if args.with_claude_skills:
        installed_files += copy_tree_clean(
            PAYLOAD_CLAUDE_SKILLS / "grilling",
            target_home / ".claude" / "skills" / "grilling",
            args.dry_run,
        )
        claude_skill_status = f"installed to {target_home / '.claude' / 'skills' / 'grilling'}"

    # 6. Patch target-home paths, hook runner & permissions, and install agy-batch CLI wrapper
    patch_installed_paths(gemini_dir, target_home, env_info, args.dry_run)
    agy_batch_status = install_agy_batch_wrapper(gemini_dir, target_home, env_info, args.dry_run)
    installed_files += 1

    # 7. Persist baseline manifest
    manifest["updated_at"] = datetime.now().isoformat(timespec="seconds")
    if not args.dry_run:
        baseline_root.mkdir(parents=True, exist_ok=True)
        (baseline_root / "manifest.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    summary = {
        "status": "dry_run_ok" if args.dry_run else "installed_ok",
        "target_home": str(target_home),
        "installed_file_count": installed_files,
        "plugins_installed": PLUGINS,
        "skills_installed": SKILLS,
        "commands_installed": COMMANDS,
        "config_templates_installed": CONFIG_TEMPLATES,
        "project_bootstrapper_installed": not args.skip_project_bootstrapper,
        "process_review_gate": process_gate_status,
        "agy_batch_cli": agy_batch_status,
        "claude_code_skills": claude_skill_status,
        "backup_dir": str(baseline_root),
        "backed_up_count": len(manifest["preexisting_items"]),
        "newly_created_count": len(manifest["created_items"]),
        "environment": {
            "claude_mode": env_info["claude_fallback_mode"],
            "gemini_decision_api_configured": env_info["gemini_decision_api_configured"],
            "human_gate_mode": env_info["human_gate_mode"],
            "phase15_project_policy_mode": env_info["phase15_project_policy_mode"],
            "pnpm_found": bool(env_info["pnpm"]),
            "uv_found": bool(env_info["uv"]),
            "node_found": bool(env_info["node"]),
            "previously_disabled_plugins": env_info["previously_disabled_plugins"],
        },
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
