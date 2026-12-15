#!/usr/bin/env python3
"""agy-harness: ask_question ガード (PreToolUse)

サブエージェント、Swarm ワーカー、無人実行環境 (AGY_UNATTENDED=1)、
自律バッチヘッダ ([AGY_UNATTENDED_JOB ...] / 環境変数 AGY_UNATTENDED_PROMPT_PATTERNS)、
および任意導入の Session Bus 自律モード (mode != grilling / deliveries.jsonl 一致)
からの ask_question 呼び出しを機械的に拒否する。
対話中メインセッション（無人起動後に人間が UI で引き継いだターンを含む）では allow。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from pathlib import Path

for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

DEFAULT_SESSION_BUS_DELIVERIES_PATH = os.path.expanduser("~/.local/state/session-bus/deliveries.jsonl")
MAX_SESSION_BUS_DELIVERIES_TAIL_BYTES = 512 * 1024

_WRAPPER_TAG_RE = re.compile(
    r"<(CONTEXT_SUMMARY|ADDITIONAL_METADATA|USER_SETTINGS_CHANGE)>.*?</\1>",
    re.DOTALL,
)
_ANCHORED_USER_REQ_RE = re.compile(
    r"^\s*<USER_REQUEST>(.*)</USER_REQUEST>\s*$",
    re.DOTALL,
)
_SB_SYS_BOILERPLATE_RE = re.compile(
    r"^\s*(?:(?:The following is a <SYSTEM_MESSAGE>.*?)?<SYSTEM_MESSAGE>\s*)+",
    re.DOTALL | re.IGNORECASE,
)
_SB_HEADER_DIRECT_RE = re.compile(
    r"^\s*(?:/grilling\s+)?\[AGY_SESSION_BUS\s+([^\]]+)\]",
    re.IGNORECASE,
)
_UNATTENDED_JOB_HEADER_RE = re.compile(
    r"^\s*\[AGY_UNATTENDED_JOB(?:\s+[^\]]+)?\]",
    re.IGNORECASE,
)
_SB_HEADER_MSG_RE = re.compile(
    r"^\s*\[Message\]\s+timestamp=[^\n]*?\bcontent=\s*(?:/grilling\s+)?\[AGY_SESSION_BUS\s+([^\]]+)\]",
    re.IGNORECASE,
)
_SB_MODE_RE = re.compile(r"\bmode=([a-z0-9_]+)", re.IGNORECASE)


def _load_extra_unattended_patterns() -> list[re.Pattern[str]]:
    """Optional user-configured unattended prompt regexes via AGY_UNATTENDED_PROMPT_PATTERNS (delimited by `||` or newline)."""
    raw = os.environ.get("AGY_UNATTENDED_PROMPT_PATTERNS", "").strip()
    if not raw:
        return []
    compiled: list[re.Pattern[str]] = []
    for part in re.split(r"\|\||\r?\n", raw):
        pat = part.strip()
        if not pat:
            continue
        try:
            compiled.append(re.compile(pat, re.IGNORECASE))
        except re.error:
            continue
    return compiled


def _unwrap_user_prompt(raw: str) -> str:
    cleaned = _WRAPPER_TAG_RE.sub("", raw).strip()
    if _SB_HEADER_DIRECT_RE.match(cleaned) or _UNATTENDED_JOB_HEADER_RE.match(cleaned):
        return cleaned
    m_req = _ANCHORED_USER_REQ_RE.match(cleaned)
    if m_req:
        return m_req.group(1).strip()
    return cleaned


def _extract_unattended_mode(content: str, *, is_system: bool = False) -> str | None:
    """Extract mode from anchored Session Bus / unattended job headers or user-configured patterns."""
    if not content:
        return None
    if is_system:
        if "agy_session_bus" not in content.lower():
            return None
        body = _SB_SYS_BOILERPLATE_RE.sub("", content)
        m_msg = _SB_HEADER_MSG_RE.match(body)
        hdr = m_msg.group(1) if m_msg else None
        if hdr is None:
            m_dir = _SB_HEADER_DIRECT_RE.match(body)
            hdr = m_dir.group(1) if m_dir else None
        if hdr is None:
            return None
        m_mode = _SB_MODE_RE.search(hdr)
        return m_mode.group(1).lower() if m_mode else "unknown"

    inner = _unwrap_user_prompt(content)
    m_usr = _SB_HEADER_DIRECT_RE.match(inner)
    if m_usr:
        m_mode = _SB_MODE_RE.search(m_usr.group(1))
        return m_mode.group(1).lower() if m_mode else "unknown"
    if _UNATTENDED_JOB_HEADER_RE.match(inner):
        return "unattended_auto_job"
    for pat in _load_extra_unattended_patterns():
        if pat.match(inner):
            return "unattended_custom_job"
    return None


def _derive_cid_from_transcript(tp: Path) -> str:
    try:
        if tp.parent.name == "logs" and tp.parents[1].name == ".system_generated":
            return tp.parents[2].name
    except Exception:
        pass
    return ""


def _matches_delivery_ledger(cid: str, raw_content: str, deliveries_path: str | None = None) -> bool:
    """Return True if raw_content (or unwrapped USER_REQUEST) matches an optional Session Bus delivery SHA-256."""
    ledger = os.path.expanduser(
        deliveries_path or os.environ.get("AGY_SESSION_BUS_DELIVERIES_PATH") or DEFAULT_SESSION_BUS_DELIVERIES_PATH
    )
    if not os.path.isfile(ledger):
        return False
    raw_trimmed = (raw_content or "").strip()
    inner = _unwrap_user_prompt(raw_content)
    candidates = {
        hashlib.sha256(txt.encode("utf-8", errors="replace")).hexdigest()
        for txt in (raw_trimmed, inner)
        if txt
    }
    if not candidates:
        return False
    try:
        with open(ledger, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            sz = fh.tell()
            if sz > MAX_SESSION_BUS_DELIVERIES_TAIL_BYTES:
                fh.seek(sz - MAX_SESSION_BUS_DELIVERIES_TAIL_BYTES, os.SEEK_SET)
                fh.readline()
            else:
                fh.seek(0, os.SEEK_SET)
            raw_lines = fh.read().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return False
    for raw in raw_lines:
        s = raw.strip()
        if not s:
            continue
        try:
            rec = json.loads(s)
        except Exception:
            continue
        if not isinstance(rec, dict):
            continue
        rec_sha = str(rec.get("sha256") or "").strip().lower()
        if rec_sha not in candidates:
            continue
        rec_cid = str(rec.get("conversation_id") or "").strip()
        if not rec_cid or not cid or rec_cid == cid:
            return True
    return False


def _read_full_steps_content(tp: Path, needed: dict[int, str]) -> dict[int, str]:
    """Read target truncated step contents via reverse 64KB chunks in a single pass (O(1) tail scan)."""
    if not needed:
        return {}
    full_tp = tp.with_name("transcript_full.jsonl")
    if not full_tp.is_file():
        return {}
    found: dict[int, str] = {}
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
                    if b'"USER_INPUT"' not in s_b and b'"SYSTEM_MESSAGE"' not in s_b:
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
                        and isinstance(obj.get("content"), str)
                    ):
                        found[idx] = obj["content"]
                        if len(found) >= len(needed):
                            break
            if tail.strip() and len(found) < len(needed):
                s_b = tail.strip()
                if b'"USER_INPUT"' in s_b or b'"SYSTEM_MESSAGE"' in s_b:
                    try:
                        obj = json.loads(s_b.decode("utf-8", errors="replace"))
                        if isinstance(obj, dict):
                            idx = obj.get("step_index")
                            if (
                                isinstance(idx, int)
                                and not isinstance(idx, bool)
                                and idx in needed
                                and obj.get("type") == needed[idx]
                                and isinstance(obj.get("content"), str)
                            ):
                                found[idx] = obj["content"]
                    except Exception:
                        pass
    except OSError:
        return found
    return found


def emit(obj: dict[str, str]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))
    sys.exit(0)


def _inspect_transcript_for_ask(
    transcript_path: str,
    *,
    cid: str = "",
    deliveries_path: str | None = None,
) -> tuple[bool | None, str | None]:
    """Return `(has_user_input, unattended_mode)` evaluating ONLY the latest USER_INPUT and subsequent SYSTEM_MESSAGEs."""
    if not transcript_path:
        return None, None
    tp = Path(os.path.expanduser(transcript_path))
    try:
        if not tp.is_file():
            return None, None
        last_user: dict | None = None
        sys_after_user: list[dict] = []
        with tp.open("r", encoding="utf-8", errors="replace") as fh:
            for raw in fh:
                s = raw.strip()
                if not s:
                    continue
                if '"USER_INPUT"' not in s and '"SYSTEM_MESSAGE"' not in s:
                    continue
                try:
                    obj = json.loads(s)
                except Exception:
                    continue
                if not isinstance(obj, dict):
                    continue
                tp_name = obj.get("type")
                if tp_name == "USER_INPUT":
                    last_user = obj
                    sys_after_user = []
                elif tp_name == "SYSTEM_MESSAGE" and last_user is not None:
                    sys_after_user.append(obj)
        if last_user is None:
            return False, None

        needed: dict[int, str] = {}
        for st, expected_tp in [(last_user, "USER_INPUT")] + [(sm, "SYSTEM_MESSAGE") for sm in sys_after_user]:
            raw_trunc = st.get("truncated_fields")
            s_idx = st.get("step_index")
            if (
                isinstance(raw_trunc, (list, tuple, set))
                and "content" in raw_trunc
                and isinstance(s_idx, int)
                and not isinstance(s_idx, bool)
            ):
                needed[s_idx] = expected_tp

        full_map = _read_full_steps_content(tp, needed) if needed else {}

        for sm in reversed(sys_after_user):
            s_idx = sm.get("step_index")
            c = full_map[s_idx] if (isinstance(s_idx, int) and not isinstance(s_idx, bool) and s_idx in full_map) else str(sm.get("content") or "")
            mode = _extract_unattended_mode(c, is_system=True)
            if mode is not None and mode != "grilling":
                return True, mode

        src = last_user.get("source")
        if isinstance(src, str) and src and src != "USER_EXPLICIT":
            return True, f"non_explicit_{src.lower()}"

        u_idx = last_user.get("step_index")
        u_content = (
            full_map[u_idx]
            if (isinstance(u_idx, int) and not isinstance(u_idx, bool) and u_idx in full_map)
            else str(last_user.get("content") or "")
        )
        u_mode = _extract_unattended_mode(u_content, is_system=False)
        if u_mode is not None:
            return True, u_mode

        eff_cid = cid or _derive_cid_from_transcript(tp)
        if _matches_delivery_ledger(eff_cid, u_content, deliveries_path=deliveries_path):
            return True, "session_bus_ledger"

        return True, None
    except OSError:
        return None, None


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except Exception:
        emit({"decision": "allow"})

    if not isinstance(payload, dict):
        emit({"decision": "allow"})

    if os.environ.get("AGY_UNATTENDED", "").strip() == "1":
        emit({
            "decision": "deny",
            "reason": (
                "[agy-harness] 無人実行環境（AGY_UNATTENDED=1）では ask_question を使用できません。"
                "pending_human_review で安全停止してログ・報告へ残してください。"
            ),
        })

    has_user_input, bus_mode = _inspect_transcript_for_ask(
        str(payload.get("transcriptPath") or ""),
        cid=str(payload.get("conversationId") or "").strip(),
    )
    if has_user_input is False:
        emit({
            "decision": "deny",
            "reason": (
                "[agy-harness] サブエージェント／Swarmワーカーからは ask_question を呼び出せません。"
                "判断が必要な場合は親エージェント（send_message）または @coordinator（post_message）へ報告してください。"
            ),
        })

    if bus_mode is not None and bus_mode != "grilling":
        emit({
            "decision": "deny",
            "reason": (
                f"[agy-harness] 無人自律モード (mode={bus_mode}) では ask_question を呼び出せません。"
                "確認事項や承認待ちは pending_human_review / waiting_human として記録し、テキスト報告で終了してください。"
            ),
        })

    emit({"decision": "allow"})


if __name__ == "__main__":
    main()
