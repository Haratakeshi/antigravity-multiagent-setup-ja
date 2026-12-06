#!/usr/bin/env python3
# agy-harness: スマート完了ゲート & 未追跡バイナリ大量放置ガード (Stop)
# Antigravity v2.30+ ("NO_TOOL_CALL" / 旧 "model_stop") 対応。
# 以下のケースでは無駄な再推論ターンを発生させず即座に allow 素通しする:
#   1. サブエージェントのトランスクリプト（USER_INPUT が存在しない — CHECKPOINT 有無に関わらず全件素通し）
#   2. 直近の USER_INPUT 以降に実ファイル変更もコマンド実行（委譲ランナー含む）も行っていない会話
#   3. 未追跡(??)バイナリの大量放置（30件以上）がなく、かつ実ファイル変更がないか完了マーカー出力済み
#      （または AGY_SKIP_STOP_MARKER_GATE=1 指定時）の場合
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
import guard_ask_question as _gaq  # noqa: E402

MUTATION_TOOLS = {
    "write_file",
    "write_to_file",
    "create_file",
    "edit_file",
    "replace_file_content",
    "multi_replace_file_content",
    "multi_edit",
    "apply_diff",
    "apply_patch",
    "delete_file",
    "remove_file",
}
DELEGATED_MUTATION_SUBAGENTS = {"flash-implementer", "self"}
DELEGATED_COMMAND_SUBAGENTS = {"flash-runner", "flash-e2e-verifier"}
COMMAND_TOOLS = {"run_command"}
PATH_ARG_KEYS = (
    "Path",
    "TargetFile",
    "AbsolutePath",
    "FilePath",
    "TargetPath",
    "path",
    "file_path",
)
BINARY_EXTS = {
    ".gz",
    ".tgz",
    ".bz2",
    ".xz",
    ".zst",
    ".zip",
    ".7z",
    ".rar",
    ".tar",
    ".bin",
    ".dat",
    ".wasm",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".gif",
    ".ico",
    ".mp3",
    ".ogg",
    ".wav",
    ".mp4",
    ".webm",
    ".pdf",
    ".sqlite",
    ".sqlite-wal",
    ".sqlite-shm",
    ".db",
    ".db-wal",
    ".db-shm",
    ".parquet",
    ".npy",
    ".npz",
    ".onnx",
    ".pt",
    ".safetensors",
}
UNTRACKED_BINARY_THRESHOLD = 30
MAX_UNTRACKED_WALK_ENTRIES = 10_000
MAX_NESTED_GIT_PROBES = 5
INTENT_STATE_TTL = 1800
MAX_INTENT_NUDGES_PER_TURN = 2

SUBAGENT_ENVELOPE_ID_RE = re.compile(
    r'Created the following subagent:\s*\{[\s\S]*?"conversationId"\s*:\s*"([0-9a-fA-F-]{8,})"'
)
SUBAGENT_PURE_JSON_ID_RE = re.compile(
    r'^\s*\{\s*"conversationId"\s*:\s*"([0-9a-fA-F-]{8,})"\s*\}\s*$'
)
CHILD_MUTATING_CMD_TOKENS_RE = re.compile(
    r"(?:^|[;&|()\s])(?:git\s+(?:-\S+(?:\s+\S+)?\s+)*(?:commit|apply|checkout|restore|reset|clean|rm|mv|merge|rebase|cherry-pick|revert|stash|am)\b"
    r"|patch\b|sed\s+-[^\s]*i|perl\s+-[^\s]*i|tee\b|mv\b|cp\b|rm\b|install\b|touch\b|truncate\b|dd\b|rsync\b|tar\b"
    r"|python\S*\s+(?:-\S+\s+)*-c\b|node\s+(?:-\S+\s+)*-e\b|ruby\s+(?:-\S+\s+)*-e\b"
    r"|(?:npm|pnpm|yarn|uv)\s+(?:install|add|remove|uninstall|update|upgrade|sync|init)\b)",
    re.IGNORECASE,
)
SWARM_AUDIT_NAME_RE = re.compile(
    r"(?:^|[-_])(review|reviewer|audit|auditor|verify|verifier|refute|refuter|inspector|critic|panel)(?:[-_0-9]|$)",
    re.IGNORECASE,
)
SWARM_NON_AUDIT_NAME_RE = re.compile(
    r"(?:^|[-_])(advisor|monitor|narrator|author|implementer|editor|writer|fixer|coder|builder|developer)(?:[-_0-9]|$)",
    re.IGNORECASE,
)


def _extract_anchored_subagent_id(content: str) -> str:
    if not content:
        return ""
    m = SUBAGENT_ENVELOPE_ID_RE.search(content)
    if m:
        return m.group(1)
    m2 = SUBAGENT_PURE_JSON_ID_RE.match(content)
    if m2:
        return m2.group(1)
    return ""


def _is_child_mutating_command(cmd: str) -> bool:
    if not cmd:
        return False
    if CHILD_MUTATING_CMD_TOKENS_RE.search(cmd):
        return True
    unquoted = re.sub(r"'[^']*'", " ", cmd)
    unquoted = re.sub(r'"(?:\\.|[^"\\])*"', " ", unquoted)
    unquoted = re.sub(r"=>|->", " ", unquoted)
    unquoted = re.sub(r"(?:[0-9]&?|&)?>\s*/dev/null\b", " ", unquoted)
    unquoted = re.sub(r"[0-9]?>&[0-9-]+", " ", unquoted)
    return ">" in unquoted


def _is_swarm_audit_invocation(args: dict) -> bool:
    if unwrap_arg(args.get("action")).lower() != "add":
        return False
    ws = unwrap_arg(args.get("workspace")).lower()
    if ws and ws != "inherit":
        return False
    name = unwrap_arg(args.get("name"))
    if not name or SWARM_NON_AUDIT_NAME_RE.search(name):
        return False
    return bool(SWARM_AUDIT_NAME_RE.search(name))

# Structured Human Gate marker regex (shared contract with process-review-gate.mjs):
# (a) Standalone line (with optional list bullet, bold, HTML comment, trailing `— desc` or `(desc)`)
# (b) Explicit status label line (`status:` / `状態:` / `ステータス:`)
# (c) Line-end bracketed marker (`(pending_human_review)` / `[pending_human_review]`)
HUMAN_GATE_MARKER_RE = re.compile(
    r"^\s*(?:[-*・]\s*)?(?:<!--\s*)?(?:\*\*)?`?(?:pending_human_review|waiting_human)`?(?:\*\*)?(?:\s*-->)?"
    r"(?:\s*[—–\-:：]\s*[^\n]+|\s*[（(\[][^\n）)\]]*[）)\]])?\s*$"
    r"|^\s*(?:[-*・]\s*)?(?:\*\*)?(?:status|状態|ステータス)(?:\*\*)?\s*[:：]\s*(?:\*\*)?`?(?:pending_human_review|waiting_human)`?(?:\*\*)?"
    r"(?:\s*[—–\-:：]\s*[^\n]+|\s*[（(\[][^\n）)\]]*[）)\]])?\s*$"
    r"|[（(\[]`?(?:pending_human_review|waiting_human)`?[）)\]](?:\s*[。\.])?\s*$",
    re.MULTILINE | re.IGNORECASE,
)

UNFINISHED_EXCLUDE_RE = re.compile(
    r"(でしょうか|ですか|ますか|いかが|教えてください|お申し付けください|"
    r"ご指示(?:を)?いただけ|ご希望(?:であれ|があれ|でしたら)|"
    r"ご?選択(?:を)?いただけ|お選びいただけ|揃い次第|届き次第|"
    r"承認(?:後|をいただ|いただき次第)|確認いただき次第|"
    r"よろしければ|問題なければ|ご判断ください|どうしましょう|"
    r"どちらで進め|お知らせください|ご回答ください)"
)
IDLE_WAIT_RE = re.compile(
    r"(完了を待機しています|待機しています|待機中です|結果を待っています|報告を待機中)[。\.！!）\)]*$"
)
DECLARED_ACTION_NO_TOOL_RE = re.compile(
    r"(並列召喚し.*?(?:反証|レビュー|検証|調査|確認|監査)します|並列召喚します|召喚します|"
    r"並列レビューを開始します|レビューを開始します|再監査を依頼します|"
    r"実行します|着手します|開始します|開始いたします|起動します|修正します|"
    r"調査を進めます|検証を進めます|作業を再開します|(?:順|続け)て.*?進めます|一気に進めます)"
    r"[。\.！!）\)]*$"
)
PROMISED_ASK_UI_RE = re.compile(
    r"(?:続く|以下の|次の|この後の)?\s*(?:質問\s*UI|選択\s*UI|`?ask_question`?\s*(?:UI|ツール)?)\s*(?:から|で|にて|を|へ)"
    r"|`?ask_question`?\s*を(?:直接)?(?:呼び出し|実行|発行)します"
)
# Tier 2 generic choice prompt (ONLY evaluated when is_human_gate is True to avoid false nudges on plain Q&A)
PROMISED_ASK_HG_CHOICE_RE = re.compile(
    r"(?:下記|以下|こちら)(?:の?\s*\d+\s*点|の?\s*選択肢|から|より|について)?[^。\n]{0,24}(?:ご?選択|お選び)(?:ください|いただけます)"
    r"|(?:どちら|どれ|どの[^。\n]{0,16})(?:にするか|へ[^。\n]{0,12}か|を)?[^。\n]{0,16}(?:ご?選択|お選び)ください"
)
PROMISED_ASK_NEG_RE = re.compile(
    r"(?:呼び出せない|できな|使えな|廃止|不要|呼び出さず|出さず|出しません|スキップ|"
    r"手動(?:で|実行|操作|送信)|実機|プレビュー|テキスト(?:で|にて)?(?:返信|承認|ご返信)|"
    r"次ターン|Proceed|確認コード)"
)
SUPPRESS_REASK_GENERIC_RE = re.compile(
    r"(?:再\s*ask_question|HumanGate不許可|HumanGate上限|HumanGate 1クリック最終確認|HumanGate確認フォールバック)"
)
HOLD_ANSWER_RE = re.compile(r"(?:保留|実行しない|キャンセル|スキップ|中止)")


def allow():
    sys.stdout.write(json.dumps({"decision": "allow"}, ensure_ascii=False))
    sys.exit(0)


def check_cooldown(state_dir: str, cid: str, suffix: str) -> bool:
    os.makedirs(state_dir, exist_ok=True)
    gate_file = os.path.join(state_dir, f"{cid}.{suffix}")
    now = int(time.time())
    if os.path.exists(gate_file):
        try:
            with open(gate_file, encoding="utf-8") as f:
                last = int(f.read().strip())
            if now - last < 1800:
                return True
        except Exception:
            pass
    try:
        with open(gate_file, "w", encoding="utf-8") as f:
            f.write(str(now))
    except Exception:
        pass
    return False


def unwrap_arg(val) -> str:
    """Unwrap protojson/stringified JSON values in transcript.jsonl tool_calls.args (e.g. '"foo"' -> 'foo')."""
    if not isinstance(val, str):
        return ""
    s = val.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        try:
            parsed = json.loads(s)
            if isinstance(parsed, str):
                return parsed.strip()
        except Exception:
            return s[1:-1].strip()
    return s


def resolve_target_path(raw_target: str, ws_dir: str) -> str:
    expanded = os.path.expanduser(raw_target)
    if not os.path.isabs(expanded) and ws_dir:
        expanded = os.path.join(ws_dir, expanded)
    return os.path.realpath(expanded)


def build_artifact_prefixes(artifact_dir: str) -> tuple[str, ...]:
    if not artifact_dir:
        return ()
    real_art = Path(os.path.realpath(os.path.expanduser(artifact_dir)))
    prefixes = [str(real_art) + os.sep]
    if real_art.parent.name == "brain":
        prefixes.append(str(real_art.parent) + os.sep)
    return tuple(prefixes)


def _read_truncated_steps_reverse(tp: Path, needed: dict[int, str]) -> dict[int, dict]:
    """Read target step dicts from transcript_full.jsonl via 64KB reverse chunks (avoids full-file load)."""
    if not needed:
        return {}
    full_tp = tp.with_name("transcript_full.jsonl")
    if not full_tp.is_file():
        return {}
    found: dict[int, dict] = {}
    chunk_size = 65536
    try:
        with full_tp.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            pos = fh.tell()
            tail = b""
            while pos > 0 and len(found) < len(needed):
                read_sz = min(chunk_size, pos)
                pos -= read_sz
                fh.seek(pos, os.SEEK_SET)
                buf = fh.read(read_sz) + tail
                lines = buf.split(b"\n")
                tail = lines[0]
                for raw_b in reversed(lines[1:]):
                    s_b = raw_b.strip()
                    if not s_b:
                        continue
                    try:
                        obj = json.loads(s_b.decode("utf-8", errors="replace"))
                    except Exception:
                        continue
                    if not isinstance(obj, dict):
                        continue
                    idx = obj.get("step_index")
                    if (
                        isinstance(idx, int)
                        and not isinstance(idx, bool)
                        and idx in needed
                        and obj.get("type") == needed[idx]
                    ):
                        found[idx] = obj
                        if len(found) >= len(needed):
                            break
            if tail.strip() and len(found) < len(needed):
                try:
                    obj = json.loads(tail.decode("utf-8", errors="replace"))
                    if isinstance(obj, dict):
                        idx = obj.get("step_index")
                        if (
                            isinstance(idx, int)
                            and not isinstance(idx, bool)
                            and idx in needed
                            and obj.get("type") == needed[idx]
                        ):
                            found[idx] = obj
                except Exception:
                    pass
    except OSError:
        return found
    return found


def _child_subagent_mutated_real_file(
    parent_tp: Path,
    child_cid: str,
    art_prefixes: tuple[str, ...],
    norm_ws: str,
) -> bool:
    """Return True if a delegated `self` subagent actually mutated non-artifact files (fail-closed if unreadable)."""
    if not child_cid:
        return True
    try:
        # parent_tp = <brain>/<parent_cid>/.system_generated/logs/transcript.jsonl -> parents[3] == <brain>
        if len(parent_tp.parents) < 4:
            return True
        brain_root = parent_tp.parents[3]
        child_tp = brain_root / child_cid / ".system_generated" / "logs" / "transcript.jsonl"
        if not child_tp.is_file():
            return True
        raw_lines = child_tp.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return True

    child_steps: list[dict] = []
    needed_tcs: dict[int, str] = {}
    for raw in raw_lines:
        s = raw.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        child_steps.append(obj)
        trunc = obj.get("truncated_fields") or ()
        if isinstance(trunc, list) and "tool_calls" in trunc:
            s_idx = obj.get("step_index")
            if isinstance(s_idx, int) and not isinstance(s_idx, bool):
                needed_tcs[s_idx] = str(obj.get("type") or "PLANNER_RESPONSE")
            else:
                return True

    full_map = _read_truncated_steps_reverse(child_tp, needed_tcs) if needed_tcs else {}
    if needed_tcs and any(k not in full_map for k in needed_tcs):
        return True

    for st in child_steps:
        s_idx = st.get("step_index")
        hst = full_map[s_idx] if (isinstance(s_idx, int) and not isinstance(s_idx, bool) and s_idx in full_map) else st
        for tc in hst.get("tool_calls") or []:
            if not isinstance(tc, dict):
                continue
            nm = str(tc.get("name") or tc.get("toolName") or "")
            args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
            if nm == "run_workflow":
                return True
            if nm == "swarm" and unwrap_arg(args.get("action")).lower() == "add":
                if not _is_swarm_audit_invocation(args):
                    return True
                continue
            if nm == "invoke_subagent":
                sub_t = unwrap_arg(args.get("TypeName"))
                if sub_t in DELEGATED_MUTATION_SUBAGENTS:
                    return True
                continue
            if nm == "run_command":
                cmd = unwrap_arg(args.get("CommandLine"))
                if cmd and _is_child_mutating_command(cmd):
                    return True
                continue
            if nm not in MUTATION_TOOLS:
                continue
            target = ""
            for k in PATH_ARG_KEYS:
                v = unwrap_arg(args.get(k))
                if v:
                    target = v
                    break
            if target and art_prefixes:
                abs_t = resolve_target_path(target, norm_ws)
                if any(abs_t.startswith(pfx) for pfx in art_prefixes):
                    continue
            return True
    return False


def detect_untracked_binaries(ws_dir: str) -> list[str]:
    """Return untracked ('?? ') binary/archive file paths in workspace (tracked & gitignored files are naturally excluded)."""
    if not ws_dir:
        return []
    ws_real = os.path.realpath(os.path.expanduser(ws_dir))
    if not os.path.isdir(ws_real):
        return []
    git_bin = shutil.which("git")
    if not git_bin:
        return []
    cmd = [
        git_bin,
        "--no-optional-locks",
        "-C",
        ws_real,
        "-c",
        "core.quotePath=false",
        "status",
        "--porcelain",
        "-z",
        "-unormal",
    ]
    try:
        fast = subprocess.run(
            cmd,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=2,
        )
    except Exception:
        return []
    if fast.returncode != 0:
        return []

    found: list[str] = []
    untracked_dirs: list[str] = []
    for entry in fast.stdout.split("\x00"):
        if not entry.startswith("?? "):
            continue
        rel = entry[3:]
        if not rel:
            continue
        if rel.endswith("/"):
            untracked_dirs.append(rel.rstrip("/"))
            continue
        ext = os.path.splitext(rel)[1].lower()
        if ext in BINARY_EXTS:
            found.append(rel)
            if len(found) >= UNTRACKED_BINARY_THRESHOLD:
                return found

    try:
        with os.scandir(ws_real) as it:
            nested_probes = 0
            for de in it:
                if de.name == ".git" or de.is_symlink() or not de.is_dir(follow_symlinks=False):
                    continue
                if de.name not in untracked_dirs and os.path.exists(os.path.join(de.path, ".git")):
                    if nested_probes >= MAX_NESTED_GIT_PROBES:
                        break
                    nested_probes += 1
                    r_trk = subprocess.run(
                        [git_bin, "--no-optional-locks", "-C", ws_real, "ls-files", "--error-unmatch", "--", de.name],
                        capture_output=True,
                        timeout=1,
                    )
                    if r_trk.returncode != 0:
                        untracked_dirs.append(de.name)
    except Exception:
        pass

    scanned = 0
    for rel_dir in untracked_dirs:
        abs_dir = os.path.join(ws_real, rel_dir)
        if os.path.islink(abs_dir) or not os.path.isdir(abs_dir):
            continue
        for root, dirs, files in os.walk(abs_dir, followlinks=False):
            dirs[:] = [d for d in dirs if d != ".git"]
            for fname in files:
                scanned += 1
                ext = os.path.splitext(fname)[1].lower()
                if ext in BINARY_EXTS:
                    full_p = os.path.join(root, fname)
                    found.append(os.path.relpath(full_p, ws_real))
                    if len(found) >= UNTRACKED_BINARY_THRESHOLD:
                        return found
                if scanned >= MAX_UNTRACKED_WALK_ENTRIES:
                    return found
    return found


def check_intent_cooldown(state_dir: str, cid: str, last_user_idx: int) -> bool:
    """Allow at most MAX_INTENT_NUDGES_PER_TURN nudges per user turn to prevent loops."""
    os.makedirs(state_dir, exist_ok=True)
    gate_file = os.path.join(state_dir, f"{cid}.intentgate")
    now = int(time.time())
    count = 0
    if os.path.exists(gate_file):
        try:
            parts = Path(gate_file).read_text(encoding="utf-8").strip().split(":")
            if len(parts) == 3:
                stored_turn = int(parts[0])
                stored_count = int(parts[1])
                stored_ts = int(parts[2])
                if stored_turn == last_user_idx and (now - stored_ts) < INTENT_STATE_TTL:
                    if stored_count >= MAX_INTENT_NUDGES_PER_TURN:
                        return True
                    count = stored_count
        except Exception:
            pass
    try:
        with open(gate_file, "w", encoding="utf-8") as f:
            f.write(f"{last_user_idx}:{count + 1}:{now}")
    except Exception:
        pass
    return False


def is_structured_human_gate(content: str) -> bool:
    """Return True iff content contains a genuine Human Gate marker (and not unquoted GOAL_COMPLETE)."""
    low = (content or "").lower()
    if "pending_human_review" not in low and "waiting_human" not in low:
        return False
    cleaned = re.sub(r"```.*?```", "", content, flags=re.S)
    cleaned_no_inline = re.sub(r"`[^`\n]*`", "", cleaned)
    if "GOAL_COMPLETE" in cleaned_no_inline:
        return False
    return bool(HUMAN_GATE_MARKER_RE.search(cleaned))


def detect_promised_ask_no_tool(content: str, *, is_human_gate: bool = False) -> bool:
    """Detect responses promising a question UI / ask_question (or Human Gate choice selection) without calling ask_question."""
    if not content or not content.strip():
        return False
    cleaned = re.sub(r"```.*?```", "", content, flags=re.S)
    cleaned = re.sub(r"\[[^\]]*\]\([^)]*\)", "", cleaned)
    raw_paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned.strip()) if p.strip()]
    if not raw_paragraphs:
        return False
    tail_window = "\n".join(raw_paragraphs[-2:])[-400:]
    if PROMISED_ASK_NEG_RE.search(tail_window):
        return False
    if PROMISED_ASK_UI_RE.search(tail_window):
        return True
    if is_human_gate and PROMISED_ASK_HG_CHOICE_RE.search(tail_window):
        return True
    return False


def detect_unfinished_intent(content: str) -> str | None:
    """Detect zero-tool-call turn endings asserting idle wait or imminent tool dispatch."""
    if not content or not content.strip():
        return None
    cleaned = re.sub(r"```.*?```", "", content, flags=re.S)
    cleaned = re.sub(r"\[[^\]]*\]\([^)]*\)", "", cleaned)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", cleaned.strip()) if p.strip()]
    if not paragraphs:
        return None
    tail = paragraphs[-1][-240:].strip()
    if not tail or tail.endswith(("?", "？")):
        return None
    if UNFINISHED_EXCLUDE_RE.search(tail):
        return None
    if IDLE_WAIT_RE.search(tail):
        return "idle_waiting"
    if DECLARED_ACTION_NO_TOOL_RE.search(tail):
        return "declared_action_no_tool"
    return None


def inspect_turn(
    transcript_path: str, artifact_dir: str, ws_dir: str, *, raw_cid: str = ""
) -> tuple[bool, bool, bool, bool, bool, int, str | None]:
    """Return (is_main_turn, mutated_real_file, ran_command, has_marker, is_human_gate, last_user_idx, unfinished_intent_kind)."""
    tp = Path(os.path.expanduser(transcript_path)) if transcript_path else None
    if not tp or not tp.is_file():
        return False, False, False, True, False, -1, None

    try:
        lines = tp.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return False, False, False, True, False, -1, None

    steps = []
    for raw in lines:
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                steps.append(obj)
        except Exception:
            continue

    last_user_idx = -1
    for i, st in enumerate(steps):
        if st.get("type") == "USER_INPUT":
            last_user_idx = i

    # Subagent transcripts never contain USER_INPUT (even when CHECKPOINT is present)
    if last_user_idx < 0:
        return False, False, False, True, False, -1, None

    turn_steps = steps[last_user_idx + 1 :]
    art_prefixes = build_artifact_prefixes(artifact_dir)
    norm_ws = os.path.realpath(os.path.expanduser(ws_dir)) if ws_dir else ""
    mutated = False
    ran_command = False
    called_hg_ask_in_turn = False
    suppress_ask_nudge = False
    hold_after_last_mutation = False
    seen_defer_in_turn = False
    last_planner = None

    # Hydrate truncated last_planner content, truncated tool_calls, and truncated ask_question step content in one reverse pass
    needed_full: dict[int, str] = {}
    for st in turn_steps:
        if st.get("type") == "PLANNER_RESPONSE":
            last_planner = st
            trunc = st.get("truncated_fields") or ()
            s_idx = st.get("step_index")
            has_ask_tc = any(
                isinstance(tc, dict) and str(tc.get("name") or tc.get("toolName") or "") == "ask_question"
                for tc in (st.get("tool_calls") or [])
            )
            if (
                isinstance(trunc, list)
                and ("tool_calls" in trunc or (has_ask_tc and "content" in trunc))
                and isinstance(s_idx, int)
                and not isinstance(s_idx, bool)
            ):
                needed_full[s_idx] = "PLANNER_RESPONSE"
    if last_planner:
        trunc_lp = last_planner.get("truncated_fields") or ()
        lp_idx = last_planner.get("step_index")
        if isinstance(trunc_lp, list) and "content" in trunc_lp and isinstance(lp_idx, int) and not isinstance(lp_idx, bool):
            needed_full[lp_idx] = "PLANNER_RESPONSE"
    full_map = _read_truncated_steps_reverse(tp, needed_full) if needed_full else {}

    for st_i, raw_st in enumerate(turn_steps):
        s_idx = raw_st.get("step_index")
        st = full_map[s_idx] if (isinstance(s_idx, int) and not isinstance(s_idx, bool) and s_idx in full_map) else raw_st

        if st.get("type") == "GENERIC":
            g_txt = str(st.get("content") or "") + "\n" + str(st.get("error") or "")
            if "[DEFER_HUMAN_GATE]" in g_txt:
                seen_defer_in_turn = True
            if SUPPRESS_REASK_GENERIC_RE.search(g_txt):
                suppress_ask_nudge = True
            continue

        tcs = st.get("tool_calls") or []
        if not tcs:
            continue

        # Resolve invoke_subagent -> conversationId (callId-first, then positional 1:1, then exact-count anchored fallback)
        invoke_id_by_call_idx: dict[int, str] = {}
        invoke_calls = [
            (ci, str(tc.get("id") or tc.get("toolCallId") or tc.get("tool_call_id") or ""))
            for ci, tc in enumerate(tcs)
            if isinstance(tc, dict) and str(tc.get("name") or tc.get("toolName") or "") == "invoke_subagent"
        ]
        if invoke_calls:
            all_generics: list[dict] = []
            for k in range(st_i + 1, len(turn_steps)):
                nxt = turn_steps[k]
                if nxt.get("type") in ("PLANNER_RESPONSE", "USER_INPUT"):
                    break
                if nxt.get("type") == "GENERIC":
                    all_generics.append(nxt)
            used_gi: set[int] = set()
            for ci, cid_key in invoke_calls:
                if not cid_key:
                    continue
                for gi, g in enumerate(all_generics):
                    if gi in used_gi:
                        continue
                    g_key = str(g.get("tool_call_id") or g.get("toolCallId") or g.get("id") or "")
                    if g_key and g_key == cid_key:
                        used_gi.add(gi)
                        matched_cid = _extract_anchored_subagent_id(str(g.get("content") or ""))
                        if matched_cid:
                            invoke_id_by_call_idx[ci] = matched_cid
                        break
            rem_calls = [(ci, ck) for ci, ck in invoke_calls if ci not in invoke_id_by_call_idx and not ck]
            if rem_calls:
                if len(all_generics) == len(tcs):
                    for ci, _ in rem_calls:
                        g = all_generics[ci]
                        if g.get("status") in ("ERROR", "INVALID") or g.get("error"):
                            continue
                        matched_cid = _extract_anchored_subagent_id(str(g.get("content") or ""))
                        if matched_cid:
                            invoke_id_by_call_idx[ci] = matched_cid
                else:
                    anchored = []
                    for gi, g in enumerate(all_generics):
                        if gi in used_gi:
                            continue
                        if g.get("status") in ("ERROR", "INVALID") or g.get("error"):
                            continue
                        matched_cid = _extract_anchored_subagent_id(str(g.get("content") or ""))
                        if matched_cid:
                            anchored.append(matched_cid)
                    if len(anchored) == len(rem_calls):
                        for (ci, _), matched_cid in zip(rem_calls, anchored):
                            invoke_id_by_call_idx[ci] = matched_cid

        step_had_hold = False
        step_had_mutation = False
        for call_idx, tc in enumerate(tcs):
            if not isinstance(tc, dict):
                continue
            name = str(tc.get("name") or tc.get("toolName") or "")
            args = tc.get("args") if isinstance(tc.get("args"), dict) else {}

            if name == "ask_question":
                # Track whether this ask_question was a Human Gate ask (or answered with hold/cancel)
                step_txt = str(st.get("content") or "") + "\n" + json.dumps(args, ensure_ascii=False)
                if "pending_human_review" in step_txt.lower() or seen_defer_in_turn or "human gate" in step_txt.lower():
                    called_hg_ask_in_turn = True
                # Also check immediate GENERIC answer for hold/cancel/deny so we never nudge re-asking
                for k in range(st_i + 1, len(turn_steps)):
                    nxt = turn_steps[k]
                    if nxt.get("type") in ("PLANNER_RESPONSE", "USER_INPUT"):
                        break
                    if nxt.get("type") == "GENERIC":
                        ans_txt = str(nxt.get("content") or "")
                        if nxt.get("status") != "DONE" or nxt.get("error") or HOLD_ANSWER_RE.search(ans_txt):
                            suppress_ask_nudge = True
                        if "A1:" in ans_txt and HOLD_ANSWER_RE.search(ans_txt):
                            step_had_hold = True
                continue

            if name in COMMAND_TOOLS:
                ran_command = True
                continue

            if name == "invoke_subagent":
                sub_type = unwrap_arg(args.get("TypeName"))
                child_cid = invoke_id_by_call_idx.get(call_idx, "")
                if sub_type == "flash-implementer":
                    mutated = True
                    step_had_mutation = True
                elif sub_type == "self":
                    if _child_subagent_mutated_real_file(tp, child_cid, art_prefixes, norm_ws):
                        mutated = True
                        step_had_mutation = True
                elif sub_type in DELEGATED_COMMAND_SUBAGENTS:
                    ran_command = True
                continue

            if name not in MUTATION_TOOLS:
                continue

            target = ""
            for k in PATH_ARG_KEYS:
                v = unwrap_arg(args.get(k))
                if v:
                    target = v
                    break

            if target and art_prefixes:
                abs_t = resolve_target_path(target, norm_ws)
                if any(abs_t.startswith(pfx) for pfx in art_prefixes):
                    continue
            mutated = True
            step_had_mutation = True

        if step_had_mutation:
            hold_after_last_mutation = False
        if step_had_hold:
            hold_after_last_mutation = True

    hydrated_lp = last_planner
    if last_planner:
        lp_idx = last_planner.get("step_index")
        if isinstance(lp_idx, int) and not isinstance(lp_idx, bool) and lp_idx in full_map:
            hydrated_lp = full_map[lp_idx]
    content = str((hydrated_lp or {}).get("content") or "")

    cleaned_lp = re.sub(r"```.*?```", "", content, flags=re.S)
    cleaned_lp_no_inline = re.sub(r"`[^`\n]*`", "", cleaned_lp)
    has_goal_complete = "GOAL_COMPLETE" in cleaned_lp_no_inline
    is_human_gate = is_structured_human_gate(content) or (hold_after_last_mutation and not has_goal_complete)
    has_marker = is_human_gate or has_goal_complete or ("status: unverified" in cleaned_lp_no_inline)
    last_has_tools = bool(hydrated_lp and hydrated_lp.get("tool_calls"))

    # Reuse guard_ask_question's SSOT unattended check (covers AGY_UNATTENDED, [AGY_UNATTENDED_JOB],
    # optional AGY_UNATTENDED_PROMPT_PATTERNS, and optional Session Bus mode!=grilling / deliveries.jsonl ledger)
    is_unattended_run = os.environ.get("AGY_UNATTENDED", "").strip() == "1"
    if not is_unattended_run:
        _, bus_mode = _gaq._inspect_transcript_for_ask(str(tp), cid=raw_cid)
        if bus_mode is not None and bus_mode != "grilling":
            is_unattended_run = True

    if (
        not last_has_tools
        and not has_goal_complete
        and not called_hg_ask_in_turn
        and not suppress_ask_nudge
        and not is_unattended_run
        and detect_promised_ask_no_tool(content, is_human_gate=is_human_gate)
    ):
        unfinished_intent_kind = "promised_ask_no_tool"
    else:
        unfinished_intent_kind = (
            None
            if (has_marker or is_human_gate or not last_planner or last_has_tools or is_unattended_run)
            else detect_unfinished_intent(content)
        )
    return True, mutated, ran_command, has_marker, is_human_gate, last_user_idx, unfinished_intent_kind


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        allow()

    term = str(payload.get("terminationReason", ""))
    if term not in ("NO_TOOL_CALL", "model_stop"):
        allow()
    if payload.get("fullyIdle") is not True:
        allow()

    raw_cid = str(payload.get("conversationId", "")).strip()
    cid = re.sub(r"[^A-Za-z0-9_-]", "_", raw_cid)
    if not cid:
        allow()

    raw_ws_paths = payload.get("workspacePaths")
    ws_list = [str(p) for p in raw_ws_paths if p] if isinstance(raw_ws_paths, list) else []
    ws_first = ws_list[0] if ws_list else ""

    is_main, mutated, ran_command, has_marker, is_human_gate, last_user_idx, unfinished_intent_kind = inspect_turn(
        str(payload.get("transcriptPath", "")),
        str(payload.get("artifactDirectoryPath", "")),
        ws_first,
        raw_cid=raw_cid,
    )
    if not is_main:
        allow()

    state_dir = os.path.join(
        os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")),
        "agy-harness",
    )

    if unfinished_intent_kind == "promised_ask_no_tool" and os.environ.get("AGY_SKIP_STOP_INTENT_GATE") != "1":
        if not check_intent_cooldown(state_dir, cid, last_user_idx):
            ask_reason = (
                "[agy-harness 質問UI未発行検知] 応答内で選択肢の選択や質問 UI を案内していますが、"
                "このターンで `ask_question` ツールが呼び出されていません。"
                "今すぐ同一ステップで `ask_question` ツールを呼び出して選択肢を提示するか、"
                "テキスト承認・手動確認のみを求める場合は選択 UI 誘導文言を削除してください。"
            )
            sys.stdout.write(json.dumps({"decision": "continue", "reason": ask_reason}, ensure_ascii=False))
            sys.exit(0)

    if is_human_gate:
        allow()

    if unfinished_intent_kind and os.environ.get("AGY_SKIP_STOP_INTENT_GATE") != "1":
        if not check_intent_cooldown(state_dir, cid, last_user_idx):
            if unfinished_intent_kind == "idle_waiting":
                intent_reason = (
                    "[agy-harness 未起動・空待機検知] 「完了を待機しています」と応答しましたが、現在稼働中のサブエージェント／"
                    "バックグラウンドタスクが存在しません（fullyIdle=true）。"
                    "invoke_subagent / swarm(action=\"add\") / send_message 等を実際に呼ぶか、"
                    "既に終了・完了している場合は結果と完了マーカー（`<!-- GOAL_COMPLETE -->` / `pending_human_review` / `status: unverified`）を出力してください。"
                )
            else:
                intent_reason = (
                    "[agy-harness 宣言のみ未実行検知] 直前の応答末尾で次の実行・召喚（「召喚します」「開始します」「進めます」等）を宣言していますが、"
                    "ツール呼び出しがゼロのまま終了しています。"
                    "今すぐ必要なツール（`swarm(action=\"add\")` / `invoke_subagent` / `exit_plan_mode` 等）を呼び出して続行するか、"
                    "ユーザー確認・完了であれば完了マーカー（`<!-- GOAL_COMPLETE -->` / `pending_human_review`）を明示して終了してください。"
                )
            sys.stdout.write(json.dumps({"decision": "continue", "reason": intent_reason}, ensure_ascii=False))
            sys.exit(0)

    if not mutated and not ran_command:
        allow()

    untracked_bins: list[str] = []
    for ws_root in ws_list:
        untracked_bins.extend(detect_untracked_binaries(ws_root))
        if len(untracked_bins) >= UNTRACKED_BINARY_THRESHOLD:
            break

    if len(untracked_bins) >= UNTRACKED_BINARY_THRESHOLD:
        if not check_cooldown(state_dir, cid, "bingate"):
            samples = ", ".join(untracked_bins[:3])
            bin_reason = (
                f"[agy-harness 未追跡バイナリ検知] ワークスペース内に未追跡(??)のバイナリ/圧縮ファイルが {len(untracked_bins)} 件以上放置されています"
                f"（例: {samples}）。Antigravity の UTF-8 差分生成ストーム(repo.go)を防ぐため、"
                "(A) リポジトリへ収録する意図のデータなら `git add`（必要に応じ `.gitattributes` で `binary` 指定）、"
                "(B) 一時生成物・キャッシュなら `/tmp` 等への移動または該当ディレクトリの `.gitignore` 追加を行ってから完了してください。"
            )
            sys.stdout.write(json.dumps({"decision": "continue", "reason": bin_reason}, ensure_ascii=False))
            sys.exit(0)

    if os.environ.get("AGY_SKIP_STOP_MARKER_GATE") == "1":
        allow()

    if not mutated or has_marker:
        allow()

    if check_cooldown(state_dir, cid, "stopgate"):
        allow()

    reason = (
        "[agy-harness 完了ゲート] ファイル変更を伴う作業ですが、完了前セルフレビューマーカーが未出力です。"
        "GEMINI.md §0.5 に従い、(1) 要求項目ごとの 済/未/不能、(2) コマンド+exit code または file:line の客観証拠、"
        "(3) 完了マーカー（`<!-- GOAL_COMPLETE -->` / `pending_human_review`［提案型 Human Gate は同一ステップで `ask_question` 併用］ / `status: unverified`）を含めて報告してください。"
    )
    sys.stdout.write(json.dumps({"decision": "continue", "reason": reason}, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
