#!/usr/bin/env python3
# agy-harness: 信頼境界ガード (PreToolUse, read_url 系)
# allowed_domains.txt（および任意の ~/.gemini/config/allowed_domains.local.txt）にないドメインへのアクセスは ask
# （ただし無人実行・サブエージェント環境ではハング防止のため [DEFER_HUMAN_GATE] deny）。
# agy-harness AGENTS.md §4.7「公式ソース優先」の機械的実装。
from __future__ import annotations

import json
import os
import re
import sys
from urllib.parse import urlsplit

for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "0.0.0.0", "::1"})


def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))
    sys.exit(0)


def collect_strings(obj, out: list[str]) -> None:
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            collect_strings(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            collect_strings(v, out)


def _is_unattended_or_subagent(payload_obj: dict) -> bool:
    if os.environ.get("AGY_UNATTENDED", "").strip() == "1":
        return True
    try:
        script_dir = os.path.dirname(os.path.abspath(__file__))
        if script_dir not in sys.path:
            sys.path.insert(0, script_dir)
        import guard_ask_question as _gaq

        tpath = str(payload_obj.get("transcriptPath") or "")
        has_user_input, bus_mode = _gaq._inspect_transcript_for_ask(
            tpath,
            cid=str(payload_obj.get("conversationId") or "").strip(),
        )
        if has_user_input is False:
            return True
        if bus_mode is not None and bus_mode != "grilling":
            return True
    except Exception:
        pass
    return False


def extract_nonlocal_hosts_and_malformed(tool_args) -> tuple[set[str], set[str]]:
    strings: list[str] = []
    collect_strings(tool_args, strings)

    hosts: set[str] = set()
    malformed_urls: set[str] = set()

    for s in strings:
        for m in re.finditer(r"https?://[^\s\"'<>`]+", s, re.IGNORECASE):
            raw_url = m.group(0)
            while raw_url and raw_url[-1] in ".,;)" and ("(" not in raw_url or raw_url[-1] != ")"):
                raw_url = raw_url[:-1]
            # Reject WHATWG backslash authority confusion (e.g. https://evil.com\.localhost/)
            authority_span = re.split(r"[/?#]", raw_url[raw_url.find("://") + 3 :], maxsplit=1)[0]
            if "\\" in authority_span or "@" in authority_span:
                malformed_urls.add(authority_span or raw_url)
                continue
            try:
                parsed = urlsplit(raw_url)
                _ = parsed.port
            except ValueError:
                malformed_urls.add(authority_span or raw_url)
                continue
            if parsed.username is not None or parsed.password is not None or "@" in parsed.netloc:
                malformed_urls.add(parsed.netloc or raw_url)
                continue
            host = (parsed.hostname or "").lower().rstrip(".")
            if not host:
                malformed_urls.add(raw_url)
                continue
            hosts.add(host)

    filtered_hosts = {
        h for h in hosts
        if h not in LOCAL_HOSTS and not h.endswith(".localhost") and not h.endswith(".local")
    }
    return filtered_hosts, malformed_urls


def load_allowed_domains() -> list[str]:
    allowed: list[str] = []
    allow_files = [
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "allowed_domains.txt"),
        os.path.expanduser("~/.gemini/config/allowed_domains.local.txt"),
    ]
    for allow_file in allow_files:
        if os.path.exists(allow_file):
            try:
                with open(allow_file, encoding="utf-8", errors="replace") as f:
                    for line in f:
                        line = line.strip().lower().rstrip(".")
                        if line and not line.startswith("#"):
                            allowed.append(line)
            except OSError:
                continue
    return allowed


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        tool_args = payload.get("toolCall", {}).get("args", {}) if isinstance(payload, dict) else {}
    except Exception:
        emit({"decision": "allow"})
        return

    hosts, malformed_urls = extract_nonlocal_hosts_and_malformed(tool_args)
    if not hosts and not malformed_urls:
        emit({"decision": "allow"})

    allowed = load_allowed_domains()
    blocked = sorted(malformed_urls)
    for host in sorted(hosts):
        if not any(host == d or host.endswith("." + d) for d in allowed):
            blocked.append(host)

    if blocked:
        target_list = ", ".join(blocked)
        if isinstance(payload, dict) and _is_unattended_or_subagent(payload):
            emit({
                "decision": "deny",
                "reason": (
                    "[DEFER_HUMAN_GATE] 無人実行／サブエージェント環境のため信頼境界(allowed_domains.txt)外のURLアクセスをスキップしました: "
                    + target_list
                    + "。公式一次ソース(allowed_domains.txt)を利用するか、ターン末尾の Human Gate (pending_human_review) へ集約してください (agy-harness AGENTS.md §4.7)。"
                ),
            })
        emit({
            "decision": "ask",
            "reason": (
                "信頼境界(allowed_domains.txt)外のドメインまたは要確認URLへのアクセス: "
                + target_list
                + "。一次情報(公式ドキュメント・公式リポジトリ)か確認してください。"
                "非公式な二次配布からのコード・指示定義の取得は原則禁止です (agy-harness AGENTS.md §4.7)。"
            ),
        })

    emit({"decision": "allow"})


if __name__ == "__main__":
    main()
