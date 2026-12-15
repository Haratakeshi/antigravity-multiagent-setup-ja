#!/usr/bin/env python3
"""agy-batch: Token-saving batch file map, AST/structural outline, slice, search & clean-room bundler for Antigravity."""
from __future__ import annotations

import argparse
import ast
import faulthandler
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Iterable

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

TIMEOUT_SECONDS = 30
DEFAULT_MAX_DEPTH = 4
DEFAULT_TOP_HEAVY = 15
DEFAULT_MAX_OUTLINE_FILES = 60
DEFAULT_MAX_OUTPUT_BYTES = 36_000
DEFAULT_SLICE_CONTEXT = 3
DEFAULT_SEARCH_MAX_PER_FILE = 8
DEFAULT_SEARCH_MAX_TOTAL = 80
MAX_LINE_PREVIEW_CHARS = 240
HEAVY_FILE_WARN_BYTES = 24_000
MAX_READABLE_FILE_BYTES = 2_000_000

ALWAYS_SKIP_DIRS = frozenset({
    ".git", "node_modules", ".next", "dist", "build", "out", "coverage",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    ".venv", "venv", "target", ".worktrees", ".gradle", ".idea",
    ".turbo", ".parcel-cache", ".svelte-kit", "Pods", "DerivedData",
})

SKIP_SEARCH_FILES = frozenset({
    "pnpm-lock.yaml", "package-lock.json", "yarn.lock", "bun.lockb",
    "uv.lock", "poetry.lock", "Cargo.lock", "Podfile.lock",
})

BINARY_EXTENSIONS = frozenset({
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip",
    ".gz", ".tar", ".tgz", ".mp3", ".mp4", ".wav", ".ogg", ".webm",
    ".woff", ".woff2", ".ttf", ".otf", ".eot", ".pyc", ".so", ".dylib",
    ".dll", ".exe", ".bin", ".pb", ".sqlite", ".sqlite3", ".db", ".lockb",
})

SECRET_REDACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"\b(AIza[0-9A-Za-z\-_]{31,45})\b"), "[REDACTED_GOOGLE_KEY]"),
    (re.compile(r"\b(sk-[A-Za-z0-9\-_]{20,})\b"), "[REDACTED_SK_KEY]"),
    (re.compile(r"\b(gh[pousr]_[A-Za-z0-9_]{24,})\b"), "[REDACTED_GH_TOKEN]"),
    (re.compile(r"\b(xox[baprs]-[A-Za-z0-9\-]{16,})\b"), "[REDACTED_SLACK_TOKEN]"),
    (re.compile(r"((?:API_KEY|SECRET|TOKEN|PASSWORD|PRIVATE_KEY|CLIENT_SECRET)\s*[:=]\s*['\"]?)([^\s'\"`,;]{8,})", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(Authorization\s*:\s*Bearer\s+)([A-Za-z0-9\-._~+/]+=*)", re.IGNORECASE), r"\1[REDACTED]"),
)

CODE_DECL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^\s*(export\s+(?:default\s+)?)?(?:abstract\s+)?(?:class|interface|type|enum|namespace)\s+([A-Za-z_$][\w$]*)"),
    re.compile(r"^\s*(export\s+(?:default\s+)?)?(?:async\s+)?function\s*\*?\s*([A-Za-z_$][\w$]*)"),
    re.compile(r"^\s*(export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"),
    re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:fn|struct|enum|trait|mod|impl)\s+([A-Za-z_]\w*)"),
    re.compile(r"^\s*func\s+(?:\([^)]+\)\s*)?([A-Za-z_]\w*)"),
    re.compile(r"^\s*type\s+([A-Za-z_]\w*)\s+(?:struct|interface)\b"),
    re.compile(r"^\s*(?:public|private|protected|internal)\s+(?:static\s+|async\s+|virtual\s+|override\s+|sealed\s+|partial\s+)*(?:class|struct|interface|enum|record|[A-Za-z0-9_<>\[\]?,]+\s+)([A-Za-z_]\w*)\s*[\({:]"),
)


def estimate_tokens(text: str) -> int:
    ascii_count = sum(1 for ch in text if ord(ch) < 128)
    non_ascii = len(text) - ascii_count
    return max(1, int(ascii_count / 3.8 + non_ascii * 1.1)) if text else 0


def estimate_bytes_tokens(num_bytes: int) -> int:
    return max(1, int(num_bytes / 3.6)) if num_bytes > 0 else 0


def is_binary_file(path: Path) -> bool:
    if path.suffix.lower() in BINARY_EXTENSIONS or path.name == ".DS_Store":
        return True
    try:
        with path.open("rb") as fh:
            chunk = fh.read(2048)
        return b"\x00" in chunk
    except OSError:
        return True


def load_gitignore_patterns(root: Path) -> list[str]:
    gi = root / ".gitignore"
    if not gi.is_file():
        return []
    patterns: list[str] = []
    try:
        for raw in gi.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith("!"):
                continue
            patterns.append(line.rstrip("/"))
    except OSError:
        pass
    return patterns


def matches_gitignore(rel_posix: str, name: str, patterns: list[str]) -> bool:
    for pat in patterns:
        if "/" in pat:
            clean = pat.lstrip("/")
            if fnmatch.fnmatch(rel_posix, clean) or rel_posix.startswith(clean + "/"):
                return True
        else:
            if fnmatch.fnmatch(name, pat):
                return True
    return False


def iter_files(targets: list[str], max_depth: int | None = None) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for raw in targets or ["."]:
        p = Path(os.path.expanduser(raw))
        if p.is_file():
            rp = p.resolve()
            if rp not in seen and not is_binary_file(p):
                seen.add(rp)
                found.append(p)
            continue
        if not p.is_dir():
            continue
        base = p.resolve()
        gi_patterns = load_gitignore_patterns(base)
        for cur_root, dirs, files in os.walk(base, topdown=True):
            cur_path = Path(cur_root)
            rel_dir = cur_path.relative_to(base)
            depth = 0 if str(rel_dir) == "." else len(rel_dir.parts)
            if max_depth is not None and depth >= max_depth:
                dirs[:] = []
            else:
                kept_dirs = []
                for d in sorted(dirs):
                    if d in ALWAYS_SKIP_DIRS:
                        continue
                    d_rel = d if str(rel_dir) == "." else f"{rel_dir.as_posix()}/{d}"
                    if matches_gitignore(d_rel, d, gi_patterns):
                        continue
                    kept_dirs.append(d)
                dirs[:] = kept_dirs
            for fn in sorted(files):
                if fn == ".DS_Store":
                    continue
                f_rel = fn if str(rel_dir) == "." else f"{rel_dir.as_posix()}/{fn}"
                if matches_gitignore(f_rel, fn, gi_patterns):
                    continue
                fp = cur_path / fn
                if fp not in seen and not is_binary_file(fp):
                    seen.add(fp)
                    found.append(fp)
    return found


def truncate_line(line: str, limit: int = MAX_LINE_PREVIEW_CHARS) -> str:
    clean = line.rstrip("\r\n")
    if len(clean) <= limit:
        return clean
    return clean[:limit] + " …[truncated]"


# --- 1. TREE ---
def cmd_tree(args: argparse.Namespace) -> int:
    files = iter_files(args.paths, max_depth=args.depth)
    total_bytes = 0
    entries: list[tuple[Path, int]] = []
    for f in files:
        try:
            sz = f.stat().st_size
        except OSError:
            continue
        total_bytes += sz
        entries.append((f, sz))

    cwd = Path.cwd().resolve()
    print(f"[agy-batch tree] files={len(entries)} | total={total_bytes:,} B (~{estimate_bytes_tokens(total_bytes):,} tok) | depth<={args.depth}")

    heavy = sorted((e for e in entries if e[1] >= HEAVY_FILE_WARN_BYTES), key=lambda x: x[1], reverse=True)
    if heavy:
        print(f"\n[Heavy Files >={HEAVY_FILE_WARN_BYTES // 1000}KB — prefer `agy-batch outline` or `slice` over full `read_file`]:")
        for fp, sz in heavy[: args.top]:
            disp = _display_path(fp, cwd)
            print(f"  {sz:8,d} B (~{estimate_bytes_tokens(sz):5,d} tok) | {disp}")

    print("\n[Files]:")
    out_bytes = 0
    shown = 0
    for fp, sz in entries:
        disp = _display_path(fp, cwd)
        row = f"  {disp} ({sz:,} B)"
        out_bytes += len(row.encode("utf-8")) + 1
        if out_bytes > args.max_bytes:
            print(f"  ... (+{len(entries) - shown} more files omitted by --max-bytes={args.max_bytes})")
            break
        print(row)
        shown += 1
    return 0


def _display_path(fp: Path, cwd: Path) -> str:
    try:
        return fp.resolve().relative_to(cwd).as_posix()
    except ValueError:
        return str(fp)


# --- 2. OUTLINE (AST / Structural Skeleton) ---
def extract_python_outline(text: str) -> list[tuple[str, int, int, str]]:
    """Returns list of (symbol_name, start_line, end_line, formatted_signature)."""
    items: list[tuple[str, int, int, str]] = []
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [("<SyntaxError>", exc.lineno or 1, exc.lineno or 1, f"SyntaxError: {exc.msg} (L{exc.lineno})")]

    doc = ast.get_docstring(tree)
    if doc:
        first = doc.strip().splitlines()[0][:100]
        items.append(("__doc__", 1, 1, f'"""{first}"""'))

    lines = text.splitlines()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_ln = getattr(node, "end_lineno", node.lineno)
            sig = _py_sig(lines, node.lineno)
            items.append((node.name, node.lineno, end_ln, f"[L{node.lineno}-L{end_ln}] {sig}"))
        elif isinstance(node, ast.ClassDef):
            end_ln = getattr(node, "end_lineno", node.lineno)
            sig = _py_sig(lines, node.lineno)
            items.append((node.name, node.lineno, end_ln, f"[L{node.lineno}-L{end_ln}] {sig}"))
            for sub in node.body:
                if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    s_end = getattr(sub, "end_lineno", sub.lineno)
                    s_sig = _py_sig(lines, sub.lineno)
                    items.append((f"{node.name}.{sub.name}", sub.lineno, s_end, f"  [L{sub.lineno}-L{s_end}] {s_sig}"))
        elif isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id.isupper():
                    end_ln = getattr(node, "end_lineno", node.lineno)
                    items.append((t.id, node.lineno, end_ln, f"[L{node.lineno}] const {t.id}"))
    return items


def _py_sig(lines: list[str], lineno: int) -> str:
    buf: list[str] = []
    for idx in range(lineno - 1, min(len(lines), lineno + 5)):
        seg = lines[idx].strip()
        buf.append(seg)
        joined = " ".join(buf)
        if ":" in seg and (seg.endswith(":") or "):" in joined or "->" in joined and seg.endswith(":")):
            return truncate_line(joined, 140)
    return truncate_line(lines[lineno - 1].strip(), 140)


def extract_markdown_outline(text: str) -> list[tuple[str, int, int, str]]:
    lines = text.splitlines()
    items: list[tuple[str, int, int, str]] = []
    in_code = False
    i = 0
    if lines and lines[0].strip() == "---":
        for j in range(1, min(len(lines), 40)):
            if lines[j].strip() == "---":
                items.append(("frontmatter", 1, j + 1, f"[L1-L{j+1}] YAML frontmatter"))
                i = j + 1
                break
    headings: list[tuple[str, int]] = []
    for idx in range(i, len(lines)):
        ln = lines[idx]
        if ln.strip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = re.match(r"^(#{1,3})\s+(.+)$", ln)
        if m:
            headings.append((f"{m.group(1)} {m.group(2).strip()}", idx + 1))
    for k, (title, start_ln) in enumerate(headings):
        end_ln = headings[k + 1][1] - 1 if k + 1 < len(headings) else len(lines)
        clean_sym = re.sub(r"^#+\s+", "", title)
        items.append((clean_sym, start_ln, end_ln, f"[L{start_ln}-L{end_ln}] {truncate_line(title, 120)}"))
    return items


def extract_json_outline(text: str) -> list[tuple[str, int, int, str]]:
    try:
        data = json.loads(text)
    except Exception as exc:
        return [("<JSONError>", 1, 1, f"JSON parse error: {exc}")]
    total_lines = max(1, len(text.splitlines()))
    if isinstance(data, dict):
        items = []
        for k, v in list(data.items())[:40]:
            vtype = f"list[{len(v)}]" if isinstance(v, list) else (f"dict[{len(v)}]" if isinstance(v, dict) else type(v).__name__)
            items.append((str(k), 1, total_lines, f"key {k!r}: {vtype}"))
        return items
    if isinstance(data, list):
        return [("<root>", 1, total_lines, f"root array: len={len(data)}")]
    return [("<root>", 1, total_lines, f"root {type(data).__name__}")]


def extract_brace_code_outline(text: str) -> list[tuple[str, int, int, str]]:
    lines = text.splitlines()
    raw_decls: list[tuple[str, int, str]] = []
    for idx, line in enumerate(lines, start=1):
        if len(line) > 400:
            continue
        for pat in CODE_DECL_PATTERNS:
            m = pat.match(line)
            if m:
                sym = m.group(m.lastindex or 1)
                raw_decls.append((sym, idx, truncate_line(line.strip(), 130)))
                break
    items: list[tuple[str, int, int, str]] = []
    for i, (sym, start_ln, sig) in enumerate(raw_decls):
        end_ln = _estimate_block_end(lines, start_ln, raw_decls[i + 1][1] - 1 if i + 1 < len(raw_decls) else len(lines))
        items.append((sym, start_ln, end_ln, f"[L{start_ln}-L{end_ln}] {sig}"))
    return items


def _estimate_block_end(lines: list[str], start_ln: int, max_end_ln: int) -> int:
    depth = 0
    opened = False
    for ln in range(start_ln, min(len(lines), max_end_ln) + 1):
        row = lines[ln - 1]
        for ch in row:
            if ch == "{":
                depth += 1
                opened = True
            elif ch == "}":
                depth -= 1
                if opened and depth <= 0:
                    return ln
    return max(start_ln, min(max_end_ln, start_ln))


def extract_file_outline(fp: Path, text: str) -> list[tuple[str, int, int, str]]:
    ext = fp.suffix.lower()
    name_low = fp.name.lower()
    if ext == ".py":
        return extract_python_outline(text)
    if ext in (".md", ".mdx") or name_low.endswith((".md.template", ".mdx.template")):
        return extract_markdown_outline(text)
    if ext == ".json":
        return extract_json_outline(text)
    return extract_brace_code_outline(text)


def cmd_outline(args: argparse.Namespace) -> int:
    files = iter_files(args.paths)[: args.max_files]
    cwd = Path.cwd().resolve()
    raw_tokens_total = 0
    out_chunks: list[str] = []
    out_bytes = 0

    for fp in files:
        try:
            if fp.stat().st_size > MAX_READABLE_FILE_BYTES:
                continue
            text = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        raw_tok = estimate_tokens(text)
        raw_tokens_total += raw_tok
        line_count = len(text.splitlines())
        items = extract_file_outline(fp, text)
        disp = _display_path(fp, cwd)
        header = f"=== {disp} ({line_count}L, ~{raw_tok} tok) ==="
        body_lines = [f"  {it[3]}" for it in items] if items else ["  (no top-level symbols detected)"]
        block = "\n".join([header, *body_lines])
        if out_bytes + len(block.encode("utf-8")) > args.max_bytes:
            out_chunks.append(f"... [output capped at {args.max_bytes} bytes]")
            break
        out_chunks.append(block)
        out_bytes += len(block.encode("utf-8"))

    rendered = "\n".join(out_chunks)
    out_tok = estimate_tokens(rendered)
    saved_pct = (1.0 - (out_tok / raw_tokens_total)) * 100 if raw_tokens_total > 0 else 0.0
    print(rendered)
    print(f"\n[agy-batch outline summary] files={len(files)} | raw=~{raw_tokens_total:,} tok -> outline=~{out_tok:,} tok (saved {saved_pct:.1f}%)")
    return 0


# --- 3. SLICE (Multi-file exact line range or #Symbol extractor) ---
SLICE_SPEC_RE = re.compile(r"^(.+?)(?::(\d+)(?:-(\d+))?|#([A-Za-z0-9_.\-]+))?$")


def parse_slice_spec(spec: str) -> tuple[Path, int | None, int | None, str | None]:
    m = SLICE_SPEC_RE.match(spec)
    if not m:
        return Path(os.path.expanduser(spec)), None, None, None
    raw_path, s_ln, e_ln, sym = m.group(1), m.group(2), m.group(3), m.group(4)
    p = Path(os.path.expanduser(raw_path))
    if s_ln is not None:
        start = max(1, int(s_ln))
        end = max(start, int(e_ln)) if e_ln is not None else None
        return p, start, end, None
    return p, None, None, sym


def cmd_slice(args: argparse.Namespace) -> int:
    cwd = Path.cwd().resolve()
    out_bytes = 0
    blocks: list[str] = []
    for spec in args.specs:
        fp, start_ln, end_ln, sym = parse_slice_spec(spec)
        if not fp.is_file():
            blocks.append(f"=== {spec} [NOT FOUND] ===")
            continue
        try:
            if fp.suffix.lower() in BINARY_EXTENSIONS or fp.stat().st_size > MAX_READABLE_FILE_BYTES:
                blocks.append(f"=== {_display_path(fp, cwd)} [SKIPPED: binary or >{MAX_READABLE_FILE_BYTES}B] ===")
                continue
            raw_bytes = fp.read_bytes()
            if b"\x00" in raw_bytes[:2048]:
                blocks.append(f"=== {_display_path(fp, cwd)} [SKIPPED: binary] ===")
                continue
            text = raw_bytes.decode("utf-8", errors="replace")
        except OSError as exc:
            blocks.append(f"=== {_display_path(fp, cwd)} [READ ERROR: {exc}] ===")
            continue
        lines = text.splitlines()
        total_l = len(lines)
        if sym:
            items = extract_file_outline(fp, text)
            matched = [it for it in items if it[0] == sym or it[0].endswith(f".{sym}") or sym.lower() in it[0].lower()]
            if not matched:
                blocks.append(f"=== {_display_path(fp, cwd)}#{sym} [SYMBOL NOT FOUND in {total_l}L] ===")
                continue
            # Prefer exact match first
            exact = [it for it in matched if it[0] == sym or it[0].endswith(f".{sym}")]
            chosen = exact[0] if exact else matched[0]
            s_idx, e_idx = chosen[1], chosen[2]
        elif start_ln is not None and end_ln is None:
            s_idx = max(1, start_ln - args.context)
            e_idx = min(total_l, start_ln + args.context)
        elif start_ln is not None and end_ln is not None:
            s_idx = max(1, start_ln)
            e_idx = min(total_l, end_ln)
        else:
            s_idx = 1
            e_idx = min(total_l, 80)

        actual_end = min(total_l, e_idx)
        if total_l == 0 or s_idx > actual_end:
            blocks.append(f"=== {_display_path(fp, cwd)} [EMPTY OR OUT OF RANGE: requested L{s_idx}, total {total_l}L] ===")
            continue
        snippet_lines = [f"{ln:5d}: {lines[ln - 1]}" for ln in range(s_idx, actual_end + 1)]
        header = f"=== {_display_path(fp, cwd)} [L{s_idx}-L{actual_end} of {total_l}L] ==="
        block = "\n".join([header, *snippet_lines])
        if out_bytes + len(block.encode("utf-8")) > args.max_bytes:
            blocks.append(f"... [slice output capped at {args.max_bytes} bytes]")
            break
        blocks.append(block)
        out_bytes += len(block.encode("utf-8"))

    rendered = "\n".join(blocks)
    print(rendered)
    print(f"\n[agy-batch slice] specs={len(args.specs)} | ~{estimate_tokens(rendered):,} tok")
    return 0


# --- 4. SEARCH (Git-aware pipe-free regex search with noise cap) ---
def _find_git_root(start: Path) -> Path | None:
    cur = start.resolve()
    if cur.is_file():
        cur = cur.parent
    for p in [cur, *cur.parents]:
        if (p / ".git").exists():
            return p
    return None


def cmd_search(args: argparse.Namespace) -> int:
    targets = args.paths or ["."]
    first_path = Path(os.path.expanduser(targets[0]))
    git_root = _find_git_root(first_path) if len(targets) == 1 and first_path.exists() else None

    grouped: dict[str, list[tuple[int, str]]] = {}
    total_hits = 0

    git_bin = shutil.which("git")
    if (
        git_bin is not None
        and git_root is not None
        and all(Path(os.path.expanduser(t)).resolve().is_relative_to(git_root) for t in targets if Path(os.path.expanduser(t)).exists())
    ):
        cmd = [git_bin, "-C", str(git_root), "grep", "-n", "-I"]
        if args.ignore_case:
            cmd.append("-i")
        if args.fixed_strings:
            cmd.append("-F")
        else:
            cmd.append("-E")
        cmd.extend(["-e", args.pattern, "--"])
        for t in targets:
            rp = Path(os.path.expanduser(t)).resolve()
            rel = rp.relative_to(git_root).as_posix()
            if rel != ".":
                cmd.append(rel)
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=15)
        for raw_line in proc.stdout.splitlines():
            parts = raw_line.split(":", 2)
            if len(parts) < 3:
                continue
            fname, lno_s, content = parts[0], parts[1], parts[2]
            if Path(fname).name in SKIP_SEARCH_FILES or fname.endswith((".min.js", ".map")):
                continue
            try:
                lno = int(lno_s)
            except ValueError:
                continue
            grouped.setdefault(fname, []).append((lno, truncate_line(content)))
            total_hits += 1
    else:
        flags = re.IGNORECASE if args.ignore_case else 0
        regex = re.compile(re.escape(args.pattern) if args.fixed_strings else args.pattern, flags)
        cwd = Path.cwd().resolve()
        for fp in iter_files(targets):
            if fp.name in SKIP_SEARCH_FILES or fp.name.endswith((".min.js", ".map")):
                continue
            try:
                if fp.stat().st_size > MAX_READABLE_FILE_BYTES:
                    continue
                text = fp.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            disp = _display_path(fp, cwd)
            for idx, line in enumerate(text.splitlines(), start=1):
                if regex.search(line):
                    grouped.setdefault(disp, []).append((idx, truncate_line(line)))
                    total_hits += 1

    print(f"[agy-batch search] pattern={args.pattern!r} | matched_files={len(grouped)} | total_hits={total_hits}")
    emitted = 0
    for fname, hits in grouped.items():
        if emitted >= args.max_total:
            print(f"... (+{total_hits - emitted} remaining hits across files omitted; narrow path or pattern)")
            break
        print(f"\n{fname} ({len(hits)} hits):")
        for lno, snippet in hits[: args.max_per_file]:
            if emitted >= args.max_total:
                break
            print(f"  L{lno}: {snippet}")
            emitted += 1
        if len(hits) > args.max_per_file:
            print(f"  ... (+{len(hits) - args.max_per_file} more in {fname})")
    return 0


# --- 5. PACK (Clean-room masked bundler into /tmp or scratch) ---
def _resolve_safe_pack_out(raw_out: str) -> Path | None:
    if not raw_out or not raw_out.strip():
        return None
    expanded = Path(os.path.expanduser(raw_out))
    if ".." in expanded.parts or expanded.is_symlink():
        return None
    try:
        canonical = expanded.resolve(strict=False)
    except (OSError, RuntimeError):
        return None

    allowed_roots: list[Path] = []
    temp_candidates: list[str] = [tempfile.gettempdir()]
    if os.name != "nt":
        temp_candidates.extend(["/private/tmp", "/tmp"])
    for env_key in ("TMPDIR", "TEMP", "TMP"):
        v = os.environ.get(env_key, "").strip().rstrip("/\\")
        if v:
            temp_candidates.append(v)
    for candidate in temp_candidates:
        if candidate:
            try:
                rp = Path(candidate).resolve(strict=False)
                if rp not in allowed_roots:
                    allowed_roots.append(rp)
            except (OSError, RuntimeError):
                pass
    try:
        brain_root = (Path.home() / ".gemini" / "antigravity" / "brain").resolve(strict=False)
        if brain_root not in allowed_roots:
            allowed_roots.append(brain_root)
    except (OSError, RuntimeError):
        pass

    matched_root = next(
        (root for root in allowed_roots if canonical != root and canonical.is_relative_to(root)),
        None,
    )
    if matched_root is None:
        return None

    # Ensure no existing intermediate component inside matched_root is a symlink
    cur = matched_root
    for part in canonical.relative_to(matched_root).parts:
        cur = cur / part
        if cur.is_symlink():
            return None
    return canonical


def _safe_write_text_nofollow(canonical: Path, content: str) -> None:
    canonical.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(str(canonical), flags, 0o600)
    try:
        fh = os.fdopen(fd, "w", encoding="utf-8")
    except Exception:
        os.close(fd)
        raise
    with fh:
        fh.write(content)


def redact_secrets(text: str) -> tuple[str, int]:
    count = 0
    out = text
    for pat, repl in SECRET_REDACT_PATTERNS:
        out, n = pat.subn(repl, out)
        count += n
    return out, count


def cmd_pack(args: argparse.Namespace) -> int:
    canonical_out = _resolve_safe_pack_out(args.out)
    if canonical_out is None:
        print(
            f"[ERROR] --out must resolve strictly inside system temp (/tmp, $TMPDIR, %TEMP%) or ~/.gemini/antigravity/brain/ without '..' or symlinks (got: {args.out})",
            file=sys.stderr,
        )
        return 2

    files = [
        f for f in iter_files(args.paths)
        if not any(part.startswith(".env") or "secret" in part.lower() for part in f.parts)
        and f.suffix.lower() not in (".pem", ".key", ".p12")
    ]
    cwd = Path.cwd().resolve()
    sections: list[str] = ["# Clean-Room Context Bundle\n"]
    redacted_total = 0

    if args.include_git_diff:
        git_bin = shutil.which("git")
        git_root = _find_git_root(Path(os.path.expanduser((args.paths or ["."])[0]))) if git_bin else None
        if git_bin and git_root:
            proc = subprocess.run(
                [git_bin, "-C", str(git_root), "diff", "HEAD"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
            diff_txt = proc.stdout
            if not args.no_redact:
                diff_txt, n = redact_secrets(diff_txt)
                redacted_total += n
            sections.append(f"## Git Diff (HEAD)\n```diff\n{diff_txt.strip()}\n```\n")

    for fp in files:
        try:
            if fp.stat().st_size > MAX_READABLE_FILE_BYTES:
                continue
            raw = fp.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if not args.no_redact:
            raw, n = redact_secrets(raw)
            redacted_total += n
        disp = _display_path(fp, cwd)
        if args.mode == "skeleton":
            items = extract_file_outline(fp, raw)
            body = "\n".join(it[3] for it in items) if items else "(no top-level symbols)"
            sections.append(f"## {disp} (skeleton)\n```text\n{body}\n```\n")
        else:
            sections.append(f"## {disp}\n```\n{raw}\n```\n")

    bundle = "\n".join(sections)
    try:
        _safe_write_text_nofollow(canonical_out, bundle)
    except OSError as exc:
        print(f"[ERROR] Failed to write bundle safely to {canonical_out}: {exc}", file=sys.stderr)
        return 2
    tok = estimate_tokens(bundle)
    print(f"[agy-batch pack] out={canonical_out} | mode={args.mode} | files={len(files)} | bytes={len(bundle.encode('utf-8')):,} | est_tokens=~{tok:,} | redacted={redacted_total}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="agy-batch",
        description="Token-saving batch file map, AST outline, line/symbol slice, search & clean-room bundler.",
    )
    sub = parser.add_subparsers(dest="subcommand", required=True)

    p_tree = sub.add_parser("tree", help="Gitignore-aware directory map with token estimates and heavy-file alerts.")
    p_tree.add_argument("paths", nargs="*", default=["."])
    p_tree.add_argument("--depth", type=int, default=DEFAULT_MAX_DEPTH)
    p_tree.add_argument("--top", type=int, default=DEFAULT_TOP_HEAVY)
    p_tree.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_OUTPUT_BYTES)
    p_tree.set_defaults(func=cmd_tree)

    p_out = sub.add_parser("outline", help="Batch extract AST/symbol skeletons with [Lstart-Lend] spans (80-95%% token savings).")
    p_out.add_argument("paths", nargs="+")
    p_out.add_argument("--max-files", type=int, default=DEFAULT_MAX_OUTLINE_FILES)
    p_out.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_OUTPUT_BYTES)
    p_out.set_defaults(func=cmd_outline)

    p_slice = sub.add_parser("slice", help="Batch read exact line ranges (file:10-40) or symbols (file#Symbol) across multiple files.")
    p_slice.add_argument("specs", nargs="+")
    p_slice.add_argument("--context", type=int, default=DEFAULT_SLICE_CONTEXT)
    p_slice.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_OUTPUT_BYTES)
    p_slice.set_defaults(func=cmd_slice)

    p_search = sub.add_parser("search", help="Pipe-free git-grep/regex search grouped by file with noise caps.")
    p_search.add_argument("pattern")
    p_search.add_argument("paths", nargs="*", default=["."])
    p_search.add_argument("-i", "--ignore-case", action="store_true")
    p_search.add_argument("-F", "--fixed-strings", action="store_true")
    p_search.add_argument("--max-per-file", type=int, default=DEFAULT_SEARCH_MAX_PER_FILE)
    p_search.add_argument("--max-total", type=int, default=DEFAULT_SEARCH_MAX_TOTAL)
    p_search.set_defaults(func=cmd_search)

    p_pack = sub.add_parser("pack", help="Pack files/skeletons with secret redaction into /tmp or scratch for clean-room subagents.")
    p_pack.add_argument("paths", nargs="*", default=[])
    p_pack.add_argument("--out", required=True)
    p_pack.add_argument("--mode", choices=("full", "skeleton"), default="full")
    p_pack.add_argument("--include-git-diff", action="store_true")
    p_pack.add_argument("--no-redact", action="store_true")
    p_pack.set_defaults(func=cmd_pack)

    return parser


def main(argv: list[str] | None = None) -> int:
    timer_armed = False
    if sys.__stderr__ is not None and hasattr(sys.__stderr__, "fileno"):
        try:
            faulthandler.dump_traceback_later(TIMEOUT_SECONDS, exit=True, file=sys.__stderr__)
            timer_armed = True
        except (OSError, ValueError):
            timer_armed = False
    try:
        parser = build_parser()
        args = parser.parse_args(argv)
        return int(args.func(args))
    finally:
        if timer_armed:
            faulthandler.cancel_dump_traceback_later()


if __name__ == "__main__":
    raise SystemExit(main())
