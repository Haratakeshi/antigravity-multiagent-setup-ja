#!/usr/bin/env python3
# agy-harness: セッションGrounding注入 & Split-Brain Multi-Hub 検知 (SessionStart)
# セッション開始時(n==0)（および再呼び出し時40回ごと）に本日日付と最小リマインドを公式 systemMessage 形式で注入する。
# また同一 ~/.gemini/antigravity に対し複数の生存 Antigravity Hub (daemon/hub_*.json) が
# 同時稼働している場合、会話ステップ破損・UI停止を防ぐため即座に Split-Brain 警告を注入する。
from __future__ import annotations

import datetime
import json
import os
import re
import sys
import time
from typing import Callable

for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

GC_INTERVAL_SEC = 86400
DEFAULT_TTL_DAYS = 14
DEFAULT_DAEMON_DIR = os.path.expanduser("~/.gemini/antigravity/daemon")
HUB_FILE_RE = re.compile(r"^hub_\d+\.json$")


def _is_pid_alive(pid: int) -> bool:
    if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
        return False
    if os.name == "nt":
        if pid > 0xFFFFFFFF:
            return False
        try:
            import ctypes
            from ctypes import wintypes

            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            open_proc = kernel32.OpenProcess
            open_proc.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            open_proc.restype = wintypes.HANDLE
            get_exit = kernel32.GetExitCodeProcess
            get_exit.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
            get_exit.restype = wintypes.BOOL
            close_handle = kernel32.CloseHandle
            close_handle.argtypes = [wintypes.HANDLE]
            close_handle.restype = wintypes.BOOL

            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            handle = open_proc(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return ctypes.get_last_error() == 5  # ERROR_ACCESS_DENIED -> process exists
            try:
                exit_code = wintypes.DWORD(0)
                if get_exit(handle, ctypes.byref(exit_code)):
                    return exit_code.value == STILL_ACTIVE
                return True
            finally:
                close_handle(handle)
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def detect_split_brain_hubs(
    daemon_dir: str | None = None,
    *,
    is_pid_alive: Callable[[int], bool] = _is_pid_alive,
) -> list[dict]:
    """Return sorted list of currently alive Hub server entries sharing daemon_dir."""
    target = daemon_dir if daemon_dir is not None else os.environ.get("AGY_DAEMON_DIR", DEFAULT_DAEMON_DIR)
    if not target or not os.path.isdir(target):
        return []
    by_pid: dict[int, dict] = {}
    try:
        with os.scandir(target) as it:
            for entry in it:
                if not entry.is_file() or not HUB_FILE_RE.match(entry.name):
                    continue
                try:
                    with open(entry.path, encoding="utf-8") as fh:
                        data = json.load(fh)
                except Exception:
                    continue
                if not isinstance(data, dict):
                    continue
                pid = data.get("pid")
                if not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0:
                    continue
                if not is_pid_alive(pid):
                    continue
                by_pid[pid] = {
                    "pid": pid,
                    "httpPort": data.get("httpPort", "?"),
                    "lsVersion": str(data.get("lsVersion", "?")),
                    "file": entry.name,
                }
    except OSError:
        return []
    return [by_pid[p] for p in sorted(by_pid)]


def format_split_brain_warning(hubs: list[dict]) -> str:
    summary = ", ".join(
        f"pid={h['pid']}(port={h['httpPort']}, v{h['lsVersion']})" for h in hubs
    )
    return (
        f"[agy-harness SPLIT-BRAIN 警告] 同一 ~/.gemini/antigravity に対し複数の Antigravity Hub が同時稼働中です "
        f"({summary})。複数 Hub が同一会話 DB を同時書込すると step_index 破損・UI 停止・重複編集が発生します。"
        "不要な孤児 `agy --hub` や未分離の Antigravity IDE を終了・再起動してから続行してください。"
    )


def prune_stale_state(target_dir: str) -> None:
    marker = os.path.join(target_dir, ".last_gc")
    now = time.time()
    try:
        if os.path.exists(marker) and (now - os.path.getmtime(marker)) < GC_INTERVAL_SEC:
            return
    except OSError:
        pass
    try:
        ttl_days = max(1, int(os.environ.get("AGY_STATE_TTL_DAYS", str(DEFAULT_TTL_DAYS))))
    except ValueError:
        ttl_days = DEFAULT_TTL_DAYS
    cutoff = now - (ttl_days * 86400)
    try:
        with os.scandir(target_dir) as it:
            for entry in it:
                if not entry.name.endswith(
                    (
                        ".count",
                        ".hubsig",
                        ".stopgate",
                        ".bingate",
                        ".procgate",
                        ".catchgate",
                        ".intentgate",
                        ".hgturn",
                        ".hgp15",
                        ".hgask",
                        ".stopdec1",
                    )
                ):
                    continue
                try:
                    if entry.stat(follow_symlinks=False).st_mtime < cutoff:
                        os.unlink(entry.path)
                except OSError:
                    pass
        with open(marker, "w", encoding="utf-8") as mf:
            mf.write(str(int(now)))
    except OSError:
        pass


def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))
    sys.exit(0)


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        raw_cid = str(payload.get("conversationId", "")).strip()
    except Exception:
        emit({})

    cid = re.sub(r"[^A-Za-z0-9_-]", "_", raw_cid)
    if not cid:
        emit({})

    state_dir = os.path.join(
        os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
        "agy-harness",
    )
    try:
        os.makedirs(state_dir, exist_ok=True)
    except OSError:
        emit({})
    prune_stale_state(state_dir)
    state_file = os.path.join(state_dir, cid + ".count")

    n = 0
    if os.path.exists(state_file):
        try:
            with open(state_file, encoding="utf-8") as f:
                n = int(f.read().strip())
        except Exception:
            n = 0
    try:
        with open(state_file, "w", encoding="utf-8") as f:
            f.write(str(n + 1))
    except OSError:
        pass

    today = datetime.date.today().isoformat()
    parts: list[str] = []

    if n == 0:
        parts.append(
            f"[agy-harness] 本日: {today}。"
            "高速変化領域(API・モデル名・CLI・価格)は§4.6 Groundingで一次確認し、"
            "完了報告は§0.5の証拠(コマンド+exit code / file:line)と完了マーカーを添えること。"
        )
    elif n % 40 == 0:
        parts.append(
            f"[agy-harness] リマインド({today}): 期待値は仕様から導出 / 報告は客観証拠つき / 削除・上書き前に影響確認。"
        )

    if os.environ.get("AGY_SKIP_SPLIT_BRAIN_GUARD") != "1":
        hubsig_file = os.path.join(state_dir, cid + ".hubsig")
        alive_hubs = detect_split_brain_hubs()
        if len(alive_hubs) > 1:
            sig = ",".join(str(h["pid"]) for h in alive_hubs)
            prev_sig = ""
            if os.path.exists(hubsig_file):
                try:
                    with open(hubsig_file, encoding="utf-8") as f:
                        prev_sig = f.read().strip()
                except OSError:
                    prev_sig = ""
            if n == 0 or sig != prev_sig:
                parts.append(format_split_brain_warning(alive_hubs))
                try:
                    with open(hubsig_file, "w", encoding="utf-8") as f:
                        f.write(sig)
                except OSError:
                    pass
        elif os.path.exists(hubsig_file):
            try:
                os.unlink(hubsig_file)
            except OSError:
                pass

    if not parts:
        emit({})

    emit({"injectSteps": [{"systemMessage": {"systemMessage": "\n".join(parts)}}]})


if __name__ == "__main__":
    main()
