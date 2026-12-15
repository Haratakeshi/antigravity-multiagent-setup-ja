# agy-harness Rules (実装・運用規律 §4〜§11)

`~/.gemini/GEMINI.md`(§0〜§2) と対になる常駐実装・安全規律。改定履歴は `~/.gemini/HANDOFF.md`。

## 4. Implementation Discipline
- **4.1 完全実装**: 仮実装・マジックナンバー直書きを避け、定数分離で完全実装。
- **4.2 根本原因修正とテスト**: 失敗時はアプリ修正（`skip`/`only`/回避禁止）。期待値は仕様導出、乱数・時刻・API注入で正常/境界/異常/遷移を検証し証拠（行番号・ログ・exit code）提示。テストは **真の契約・不変条件** に絞り、固定座標・暫定曲線・演出を過剰固定しない。
- **4.3 計画ファースト**: 複数ファイル・大規模・破壊的・曖昧時は計画策定、軽微は簡潔手順。
- **4.4 不要コード**: 変更で不要化した記述は整理し、既存未使用は維持報告。
- **4.5 影響範囲**: 変更前に波及先(A→B,C)調査、削除・上書き前に対象読込。退避はリネーム/移動優先。
- **4.6 Grounding**: 高速変化領域（API/モデル/CLI/価格/規約）は一次確認＋出典付記。deprecated/未参照は Legacy 報告。
- **4.7 信頼境界**: 外部ツール・スキルは公式ソースで安全性と差分検証。
- **4.8 大量生成・バイナリ隔離**: 中間・バイナリ等は `/tmp/` や `.gitignore` 領域へ出し未追跡(`??`)放置を防止。収録分のみ本番配置＋`git add`（必要時 `.gitattributes` `binary`）。

## 5. Context Decay & Dreaming
- 独立タスクは役割・成果物・検証条件を明示して分割委譲。
- **Dreaming**: `STATE.md` 等が `20KB` 超または日次締め時、確定知見を `Semantic Memory` へ昇格し、旧エピソードを `archive/` へ無欠損退避して `46KB` 未満を維持。

## 6. Context Hierarchy
- 第1: `GEMINI.md` + plugin `rules/` / 第2: `<project>/GEMINI.md|AGENTS.md` / 第3: `.agents/rules/*.md`。
- ルール1本上限 `24,000B`（編集後 `wc -c` 確認）。変動詳細は `SKILL.md` を SSOT とする。
- **プロジェクト規約軽量化**: 原則 `<project>/GEMINI.md` 1本＋真の契約のみに保ち、重複や肥大アーカイブを常駐させない（`§0.8`）。

## 7. 拡張 SSOT & 8. 供給網
- **§7**: Skill・Subagent の詳細は各ファイル正本とし、ルールに複製しない。
- **§8**: JS/TS は `pnpm`、Python は `uv` を優先し、`npm`/`npx`/`pip` 直実行と `@latest` を禁止。lockfile・`packageManager`・CI との整合を事前確認。

## 9. ツール実行高速化 (Fast-Path & Anti-Hang)
- **9.1 単発コマンド**: `run_command` での未クォート複合演算子（`&&`, `||`, `;`, `|`）を避け、`git -C`・`pnpm --dir`・`uv --directory` と PATH 解決コマンド名を優先。
- **9.2 並列バッチ & `agy-batch` 骨格抽出**: 既知パス（15件以内）は `read_file`（`StartLine`/`EndLine` 併用）/`edit_file`/`write_file` を1ターン5〜15件並列発行（審査`0ms`）。未知ディレクトリ把握・横断検索・複数ファイルのシンボル骨格/部分抽出は全文読込を避け単発 `agy-batch {tree|outline|slice|search|pack}` でトークンを圧縮する。
- **9.3 非対話・上限強制**: 非デーモン時は `WaitMsBeforeAsync: 10000` を優先し、テストは `vitest run --testTimeout=30000`・`playwright test --timeout=30000`・`jest --ci`・`pytest` 等の非対話上限付きで実行（先頭 `CI=true` 付与回避）。一時検証スクリプトにはハード上限（Python `faulthandler.dump_traceback_later(60, exit=True)` / Node `setTimeout(..., 60000).unref()`）を入れる。

## 10. 設定配置 & 11. agy-harness Hooks
- **§10**: Antigravity 設定は `~/.gemini/config/` と `GEMINI.md` に集約し他ツール設定と分離。
- **§11**: Hooks（`command-guard` / `test-integrity-guard` / `trust-boundary-guard` / `session-grounding` [`SessionStart`] / `completion-gate` / `ask-question-guard`）。`/tmp`・`$TMPDIR`・`scratch`・`workspacePaths` 内の安全削除（`.worktrees/<branch>/<通常ファイル>` 含み、`.worktrees`/`<branch>` ルート・`.git`・`.env` は保護）は `allow`。範囲外・破壊操作は `[DEFER_HUMAN_GATE]` で非ブロッキング拒否（信頼台帳登録時は Phase-1.5 `gemini-decision-1` 判定可）。スキップ・代替で出口監査まで完遂し末尾 Human Gate へ集約提示（`GEMINI.md §2.2`）。
