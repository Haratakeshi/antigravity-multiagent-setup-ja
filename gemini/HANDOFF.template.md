# ~/.gemini 設定引き継ぎ履歴 (HANDOFF)

本ファイルは `~/.gemini/GEMINI.md` および `~/.gemini/config/plugins/` 配下のルール・スキル・エージェント構成の変更履歴と判断背景を記録する SSOT です。
（各ルールファイルは 24,000 バイト上限および常駐合計 20,000 バイト未満の軽量規律を維持するため、改定の経緯や過去の議論は本ファイルへ集約し、肥大時は `~/.gemini/archive/` へ Dreaming 退避します。）

## 初期導入記録
- `antigravity-multiagent-setup-ja` (v2.1 軽量常駐コア・強制 `ask_question`・Windows 対応版) より構成を導入:
  - `~/.gemini/GEMINI.md`（常駐）: Internal-First PAC (§0.1)、前提検証・3ティア `grill-me` (§0.3)、完了前セルフレビュー (§0.5)、軽量規律・厳密契約 (§0.8)、出力規律 (§1)、強制 `ask_question` 運用・Phase-1.5 事前承認・Phase-2 同一ターン `ask_question`/次ターン承認・`[DEFER_HUMAN_GATE]` (§2.2)、ブラウザ使い分け (§2.3)、社外提出物漏洩クロスチェック (§2.4)
  - `agy-harness`（常駐 `AGENTS.md` §4〜§11）: 6種 Lifecycle Hooks（ワークスペース/`.worktrees` 安全削除・ポリシー台帳保護・Phase-1.5/2 `gemini-decision-1`・`ask-question-guard`・`SessionStart` 日付注入＆Win32/POSIX Split-Brain 検知・強制 `ask_question` × `gemini-decision-1` 3バンド Stop ゲート）＋ `agy-batch` CLI（`batch-context`）＋ `second-opinion-lite`
  - `multi-agent-kit`（条件発火 `rules/audit-independence.md`）: 監査独立性規律 (§3) ＋ Tier 0〜3 リスク比例複眼レビュー (`multi-agent-opinion`: 常駐コア4体＋オンデマンド専門20体＋Swarm 動的モデル解決パネル) ＋ `mindfulness` ＋ `visual-verification-loop`
  - `multi-axis-investigation-kit`（条件発火 `rules/multi-axis-investigation.md`）: 直交多軸探索・内外両面観測・リフレーミング自己検知 (`multi-axis-investigation`)
  - `claude-orchestrator-kit`（常駐 `AGENTS.md`）: 損益分岐点＆並列バッチ最適化・適応型バックオフ監視 ＋ `planning-advisor`（Dual High 既定・429縮退・§4 相談自走）＋ `ask-opus` ＋ `carbon-verifier` / `flash-*` ワーカー群
  - 単体スキル・コマンド・テンプレート: `grill-me` (Lite 4 / Standard 6 / Deep 9), `grilling` (エイリアス), `package-supply-chain`, `antigravity-project-setup` ＋ `/antigravity-setup` コマンド、`process-review-gate.mjs`、`trusted_project_policies.example.json`, `allowed_domains.local.example.txt`
