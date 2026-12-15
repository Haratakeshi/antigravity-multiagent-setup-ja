#!/usr/bin/env python3
# agy-harness: ファイル編集ガード (PreToolUse)
# 1) ファイル削除ツールは /tmp・$TMPDIR・scratch・アクティブ workspacePaths 配下の安全対象のみ allow、
#    それ以外（ワークスペース外・保護対象・シンボリックリンク等）は非ブロッキング deny ([DEFER_HUMAN_GATE])
# 2) テストファイルへの編集に「テストを都合よく通すためのパターン」を検出したら deny ([DEFER_HUMAN_GATE])
from __future__ import annotations

import json
import os
import re
import sys

for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
from _workspace_guard import (
    FORBIDDEN_WS_CHARS,
    SCRATCH_ROOT_RE,
    is_abs_path,
    is_safe_scratch_target,
    is_safe_tmp_target,
    is_safe_workspace_target,
    is_valid_env_tmpdir,
    norm_cmp_path,
    normalize_safe_workspace_roots,
    strip_leading_dotslash,
    validate_initial_cwd_in_workspace,
    validate_rel_subpath_under_root,
    validate_workspace_rel_subpath,
    ws_relpath,
)

PATH_KEY_RE = re.compile(r"(path|file|target|dir|uri|dest|source|src)", re.IGNORECASE)
SAFE_DELETE_META_KEYS = frozenset({"toolsummary", "description", "reason", "summary"})
DEFER_DELETE_DENY_MSG = (
    "[DEFER_HUMAN_GATE] ワークスペース外・保護対象（.git/.env/ルート等）・または安全性未確認のファイル削除のため自動実行を拒否しました。"
    "ここで停止・回避工作せず、この削除操作はスキップして残りのゴール作業・検証・必須出口監査を進め、"
    "最終段の「Human Gate（手動確認・実行依頼）」セクションに対象パスと理由を集約提示してください（pending_human_review）。"
    "対話中のメインセッションでは GEMINI.md §2.2 に従いターン末尾に 1 回のみ ask_question で選択可／再実行時は UI 許可ボタンまたは次ターン明示承認で検証されます。"
)
DEFER_POLICY_EDIT_DENY_MSG = (
    "[DEFER_HUMAN_GATE] ローカル保護ポリシー台帳 (trusted_project_policies.json / session_bus_policy.json) の編集・変更のため自動実行を拒否しました。"
    "自己書き換えによるガード迂回を防ぐため、作業・検証・必須出口監査の完了後に変更内容を最終段の「Human Gate（手動確認・実行依頼）」へ提示してください（pending_human_review）。"
    "対話中のメインセッションでは GEMINI.md §2.2 に従いターン末尾に 1 回のみ ask_question で選択可／再実行時は UI 許可ボタンまたは次ターン明示承認で検証されます。"
)


def emit(obj):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))
    sys.exit(0)


def _is_safe_delete_target(
    raw_path: str | None,
    ws_roots: list[tuple[str, str]],
    cwd_pair: tuple[str, str] | None,
    env_tmpdir: str,
    env_tmpdir_valid: bool,
) -> bool:
    """Return True iff raw_path is a concrete safe path under /tmp, $TMPDIR/%TEMP%, scratch, or active workspace."""
    if not raw_path:
        return False
    cand_path = raw_path.replace("\\", "/") if (os.name == "nt" or re.match(r"^[A-Za-z]:\\", raw_path)) else raw_path
    if any(c in FORBIDDEN_WS_CHARS for c in cand_path):
        return False
    if is_safe_tmp_target(cand_path):
        return True
    env_tmp_slash = env_tmpdir.replace("\\", "/").rstrip("/") if env_tmpdir else ""
    if env_tmpdir_valid and env_tmp_slash and norm_cmp_path(cand_path).startswith(norm_cmp_path(env_tmp_slash) + "/"):
        if validate_rel_subpath_under_root(env_tmpdir, cand_path[len(env_tmp_slash) + 1 :], allow_glob=False):
            return True
    m_scr = SCRATCH_ROOT_RE.match(cand_path)
    if m_scr and m_scr.group(2) and is_safe_scratch_target(m_scr.group(1), m_scr.group(2)):
        return True
    if is_abs_path(cand_path):
        return bool(
            ws_roots and is_safe_workspace_target(cand_path, ws_roots, allow_glob=False, check_protected_anchors=True)
        )
    if cwd_pair is None or cand_path.startswith(("~", "-", "$")) or cand_path in (".", "./"):
        return False
    clean = strip_leading_dotslash(cand_path)
    if not clean:
        return False
    ws_real, cwd_real = cwd_pair
    base_rel = ws_relpath(cwd_real, ws_real)
    if base_rel is None:
        return False
    full_rel = f"{base_rel}/{clean}" if base_rel else clean
    return validate_workspace_rel_subpath(ws_real, full_rel, allow_glob=False, check_protected_anchors=True)


def _extract_delete_targets(args: dict) -> list[str] | None:
    """Collect every target path from delete/remove tool args; return None on malformed/empty path values."""
    targets: list[str] = []

    def walk_value(val, require_valid_str: bool) -> bool:
        if isinstance(val, str):
            if not val:
                return not require_valid_str
            targets.append(val)
            return True
        if isinstance(val, (list, tuple)):
            if require_valid_str and not val:
                return False
            return all(walk_value(item, require_valid_str) for item in val)
        if isinstance(val, dict):
            for k, v in val.items():
                k_str = str(k)
                if k_str.lower() in SAFE_DELETE_META_KEYS:
                    continue
                if not walk_value(v, bool(PATH_KEY_RE.search(k_str))):
                    return False
            return True
        if isinstance(val, bool) or val is None:
            return not require_valid_str
        return not require_valid_str

    if not walk_value(args, False):
        return None
    return targets if targets else None


try:
    payload = json.load(sys.stdin)
    tool_name = str(payload.get("toolCall", {}).get("name", ""))
    tool_args = payload.get("toolCall", {}).get("args", {})
    raw_ws_paths = payload.get("workspacePaths")
    ws_roots = normalize_safe_workspace_roots(raw_ws_paths)
    initial_cwd = str(payload.get("cwd") or "")
except Exception:
    emit({"decision": "allow"})

if not isinstance(tool_args, dict):
    emit({"decision": "allow"})

def _resolve_candidate_paths(
    raw_p: str, initial_cwd: str, ws_roots: list[tuple[str, str]]
) -> list[str]:
    if not raw_p or not isinstance(raw_p, str):
        return []
    out = [raw_p]
    expanded = os.path.expanduser(raw_p)
    if expanded != raw_p:
        out.append(expanded)
    bases: list[str] = []
    if not raw_p.startswith(("~", "/")):
        if initial_cwd:
            bases.append(initial_cwd)
        for _, rl in ws_roots:
            if rl and rl not in bases:
                bases.append(rl)
    cands = list(out)
    for b in bases:
        joined = os.path.join(b, raw_p)
        if joined not in out:
            out.append(joined)
        if joined not in cands:
            cands.append(joined)
    for c in cands:
        try:
            rp = os.path.realpath(c)
            if rp not in out:
                out.append(rp)
        except OSError:
            pass
    return out


_PATCH_HDR_PATTERNS = (
    re.compile(r"^(?:---|\+\+\+)\s+(?:[ab]/)?([^\t\r\n]+)"),
    re.compile(r"^Index:\s+([^\t\r\n]+)"),
    re.compile(r"^\*\*\*\s+(?:(?:Update|Add|Delete)\s+File|Move\s+to):\s+([^\r\n]+)"),
    re.compile(r"^(?:rename|copy)\s+(?:from|to)\s+([^\r\n]+)"),
)
_PATCH_DIFF_GIT_RE = re.compile(r'^diff\s+--git\s+("?(?:a/)?[^"\r\n]+"?)\s+("?(?:b/)?[^"\r\n]+"?)\s*$')


def _clean_patch_path_token(tok: str) -> str:
    ep = tok.strip()
    if len(ep) >= 2 and ep[0] == ep[-1] and ep[0] in ('"', "'"):
        ep = ep[1:-1]
    if ep.startswith(("a/", "b/")):
        ep = ep[2:]
    return ep.strip()


def _extract_patch_paths(strings_list: list[str]) -> list[str]:
    raw_paths: list[str] = []
    for s in strings_list:
        if "\n" not in s and not s.startswith(("---", "+++", "Index:", "diff --git", "*** ", "rename ", "copy ")):
            continue
        for line in s.splitlines():
            m_dg = _PATCH_DIFF_GIT_RE.match(line)
            if m_dg:
                for grp in (m_dg.group(1), m_dg.group(2)):
                    ep = _clean_patch_path_token(grp)
                    if ep and ep != "/dev/null":
                        raw_paths.append(ep)
                continue
            for pat in _PATCH_HDR_PATTERNS:
                m = pat.match(line)
                if m:
                    ep = _clean_patch_path_token(m.group(1))
                    if ep and ep != "/dev/null":
                        raw_paths.append(ep)
                    break
    out: list[str] = []
    for ep in raw_paths:
        out.append(ep)
        if not ep.startswith(("/", "~")):
            if ep.startswith(".gemini/"):
                out.append(os.path.join("~", ep))
            elif ep.startswith(("Users/", "home/", "Volumes/", "etc/", "var/", "private/")):
                out.append("/" + ep)
    return out


# --- ファイル削除は /tmp・$TMPDIR・scratch・アクティブ workspacePaths 配下の安全対象のみ allow、他は非ブロッキング deny ---
if re.search(r"delete|remove", tool_name, re.IGNORECASE):
    del_targets = _extract_delete_targets(tool_args)
    raw_env_tmpdir = (
        os.environ.get("TMPDIR")
        or (os.environ.get("TEMP") or os.environ.get("TMP") if os.name == "nt" else "")
        or ""
    ).rstrip("/\\")
    env_tmpdir_valid = is_valid_env_tmpdir(raw_env_tmpdir)
    cwd_pair = validate_initial_cwd_in_workspace(initial_cwd, ws_roots)
    if del_targets and all(
        _is_safe_delete_target(t, ws_roots, cwd_pair, raw_env_tmpdir, env_tmpdir_valid)
        for t in del_targets
    ):
        emit({"decision": "allow"})
    if del_targets:
        from _human_gate_decision import evaluate_human_gate_override, is_protected_policy_registry_path

        del_cands: list[str] = []
        for t in del_targets:
            del_cands.extend(_resolve_candidate_paths(t, initial_cwd, ws_roots))
        touches_policy_reg = any(is_protected_policy_registry_path(c) for c in del_cands)
        override = evaluate_human_gate_override(
            payload,
            tool_name or "delete_file",
            json.dumps(del_targets, ensure_ascii=False),
            DEFER_DELETE_DENY_MSG,
            catastrophic_check_text="\n".join(del_targets),
            catastrophic_paths_only=True,
            allow_project_policy=not touches_policy_reg,
            defer_category="policy_edit" if touches_policy_reg else "delete_file",
        )
        if override is not None:
            emit(override)
    emit({"decision": "deny", "reason": DEFER_DELETE_DENY_MSG})

strings = []


def collect(obj):
    if isinstance(obj, str):
        strings.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            collect(v)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect(v)


collect(tool_args)

path = None
for key in ("TargetFile", "AbsolutePath", "FilePath", "TargetPath", "Path",
            "file_path", "path", "FileName", "filename"):
    value = tool_args.get(key)
    if isinstance(value, str) and value:
        path = value
        break
if not path:
    for s in strings:
        if re.match(r"^(/|~|[A-Za-z]:[\\/])[^\r\n]+\.\w+$", s):
            path = s
            break

patch_paths = (
    _extract_patch_paths(strings)
    if (not path or re.search(r"patch|diff", tool_name, re.IGNORECASE))
    else []
)
edit_cands: list[str] = []
if path:
    edit_cands.extend(_resolve_candidate_paths(path, initial_cwd, ws_roots))
for pp in patch_paths:
    edit_cands.extend(_resolve_candidate_paths(pp, initial_cwd, ws_roots))

if any(
    k in c.lower()
    for c in edit_cands
    for k in ("trusted_project_policies", "session_bus_policy")
):
    from _human_gate_decision import evaluate_human_gate_override, is_protected_policy_registry_path

    if any(is_protected_policy_registry_path(c) for c in edit_cands):
        override = evaluate_human_gate_override(
            payload,
            tool_name or "edit_file",
            json.dumps({"path": path or (patch_paths[0] if patch_paths else ""), "tool_args": tool_args}, ensure_ascii=False),
            DEFER_POLICY_EDIT_DENY_MSG,
            catastrophic_check_text="\n".join(edit_cands),
            catastrophic_paths_only=True,
            allow_project_policy=False,
            defer_category="policy_edit",
        )
        if override is not None:
            emit(override)
        emit({"decision": "deny", "reason": DEFER_POLICY_EDIT_DENY_MSG})

all_edit_paths: list[str] = []
for p_cand in ([path] if path else []) + patch_paths:
    if p_cand and p_cand not in all_edit_paths:
        all_edit_paths.append(p_cand)
if not all_edit_paths:
    emit({"decision": "allow"})

TEST_PATH = (r"(^|[\\/])(__tests__|tests?|spec|e2e)([\\/])"
             r"|\.(test|spec)\.[cmjt]sx?$"
             r"|(^|[\\/])test_[^\\/]*\.py$"
             r"|_test\.(py|go|rb|exs)$"
             r"|Tests?\.(cs|java|kt|swift)$")
matched_test_paths = [p for p in all_edit_paths if re.search(TEST_PATH, p, re.IGNORECASE)]
if not matched_test_paths:
    emit({"decision": "allow"})
path = matched_test_paths[0]

content = "\n".join(strings)
PATTERNS = [
    (r"\.only\s*\(", ".only() による対象テストの絞り込み"),
    (r"\.skip\s*\(|\bxit\s*\(|\bxdescribe\s*\(|\btest\.todo\b", "テストの skip / 無効化"),
    (r"@pytest\.mark\.skip|@unittest\.skip|pytest\.skip\s*\(", "テストの skip (Python)"),
    (r"expect\s*\(\s*true\s*\)\s*\.\s*toBe\s*\(\s*true\s*\)"
     r"|expect\s*\(\s*1\s*\)\s*\.\s*toBe\s*\(\s*1\s*\)", "恒真アサーション (偽陽性)"),
    (r"\bassert\s+True\b|assertTrue\s*\(\s*(true|True)\s*\)", "恒真アサーション (偽陽性)"),
    (r"except\s*(Exception)?\s*:\s*(pass|\.\.\.)", "テスト内での例外の握りつぶし"),
    (r"process\.env\.(CI|GITHUB_ACTIONS)"
     r"|os\.environ(\.get)?\s*[\(\[]\s*.?(CI|GITHUB_ACTIONS)", "CI 環境でのみ挙動を変える分岐"),
]
hits = []
for pattern, name in PATTERNS:
    if re.search(pattern, content, re.IGNORECASE):
        if name not in hits:
            hits.append(name)

if hits:
    test_defer_reason = (
        "[DEFER_HUMAN_GATE] テストファイルへの編集に要注意パターンを検出: " + " / ".join(hits)
        + "。テストを通すためのテスト側改変は禁止です。最適解はアプリケーションコード側の修正です。"
          "どうしても意図的な skip 等が必要な場合のみここで停止せず該当編集をスキップし、作業・検証・必須出口監査の完了後に最終段の「Human Gate（手動確認・実行依頼）」へ理由を提示してください（pending_human_review）。"
          "対話中のメインセッションでは GEMINI.md §2.2 に従いターン末尾に 1 回のみ ask_question で選択可／再実行時は UI 許可ボタンまたは次ターン明示承認で検証されます。"
    )
    from _human_gate_decision import evaluate_human_gate_override

    override = evaluate_human_gate_override(
        payload,
        tool_name or "edit_file",
        json.dumps({"path": path, "matched_test_paths": matched_test_paths, "hits": hits, "tool_args": tool_args}, ensure_ascii=False),
        test_defer_reason,
        catastrophic_check_text="\n".join(matched_test_paths),
        catastrophic_paths_only=True,
        allow_project_policy=False,
        defer_category="test_edit",
    )
    if override is not None:
        emit(override)
    emit({"decision": "deny", "reason": test_defer_reason})

emit({"decision": "allow"})
