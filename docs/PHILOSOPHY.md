# 設計思想とアーキテクチャ解説 (Philosophy)

本ドキュメントでは、`antigravity-multiagent-setup-ja`（v2.1）がなぜこの軽量ルール体系・機械的フック・オンデマンド専門サブエージェント・人間参加型ガバナンスを採用しているのか、その背後にある設計思想を解説します。

---

## 1. なぜ「心がけ」でも「ルール肥大」でもなく「軽量規律 × 厳密契約」なのか

LLM エージェントの運用を続けると、初期の典型的な失敗モードに加えて **「ルール・ツール・サブエージェントの肥大化そのものによる劣化」** が発生します：

1. **誤前提の無検証受容**: 指示や古い設計書に含まれる誤前提を検証せず突き進む。
2. **認知的閉鎖（Premature Closure）**: 最初に1つ辻褄が合う発見をした瞬間に探索を打ち切り、別モジュールや契約断裂を見落とす。
3. **テスト通過のための汚染**: テストが落ちたときアプリの真因を直さず `.skip` や恒真アサーションでごまかす。
4. **3ストライク固着（視野狭窄ループ）**: 同じ仮説で微修正を3回以上繰り返し泥沼化する。
5. **コンテキスト肥大とルール追放（Rule Eviction）**: 常駐ルールや常駐サブエージェントを増やしすぎると、Antigravity のルール予算（`defaultRulesBudget`: 約 20,000 トークン）を超過し、最上位の `~/.gemini/GEMINI.md` 自体がシステムプロンプトから自動追放（パス参照へ降格）されて規律が効かなくなる。
6. **過剰な確認ダイアログ停止 vs 無人実行のハング**: 安全のために何でも `ask` で止めると人間が画面に張り付く羽目になり、逆に無人バッチやサブエージェントが `ask_question` を呼ぶとそのままタイムアウト・ハングする。

v2.1 の合言葉は **`GEMINI.md §0.8`「過剰なテストとルール化をせず、立ち回りは軽量に、契約は厳密に」** です。

---

## 2. 6つのコアメカニズム

### ① 軽量常駐コア ＋ 条件発火（`trigger: model_decision`）＋ オンデマンド専門資産
- **常駐は最小3本（合計 約 17KB）**: `GEMINI.md`（§0〜§2）、`agy-harness/rules/AGENTS.md`（§4〜§11）、`claude-orchestrator-kit/rules/AGENTS.md` だけを常駐させ、ルール予算に十分な余白を保ちます（`verify.py` が `< 20,000B` を機械検証）。
- **ドメイン規律は条件発火**: `multi-agent-kit/rules/audit-independence.md` と `multi-axis-investigation-kit/rules/multi-axis-investigation.md` は YAML frontmatter の `trigger: model_decision` により、レビューや多軸調査の局面でのみロードされます。
- **専門レビュアー20体はオンデマンド化**: `multi-agent-kit/agents/` には常駐コア4体のみ残し、専門20体は `skills/multi-agent-opinion/references/reviewers/*.md` に格納。必要なときだけ `define_subagent`（Lane 1）または Swarm `brief` からの `read_file`（Lane 2）で読み込みます。

### ② Internal-First PAC と確信度の校正 (`GEMINI.md` §0.1, §0.4)
- 順調な中間ステップの Predict → Act → Compare は内部思考で行い、冗長な中間報告を省きます。
- 可視出力は **高シグナル4地点**（①着手前の前提検証 §0.3、②サプライズ・KPI乖離 §0.2、③不可逆操作の Human Gate §2.2、④証拠つき完了前セルフレビュー §0.5）に集中させます。
- 確信度は証拠の出自で校正し、高速変化領域（API・モデル・CLI・価格）は `< 50%` 扱いとして一次確認（§4.6）を義務づけます。

### ③ 6種の機械的ガードレール (`agy-harness` Lifecycle Hooks)
プロンプトの規律は長い会話で風化しますが、`hooks.json` のプロセス外スクリプトは 100% 発火します：
- **`guard_commands.py` (`PreToolUse`)**: `npm install` / `pip install` / `@latest` / `--no-verify` / `curl | sh` をブロック。`/tmp`・`$TMPDIR`/`%TEMP%`・`scratch`・**アクティブな `workspacePaths` 配下（`.worktrees/<branch>/<通常ファイル>` 含む）の安全 `rm`** は自動許可しつつ、範囲外・破壊操作・ポリシー台帳改変は非ブロッキング `deny`（`[DEFER_HUMAN_GATE]`）でスキップし、Phase-1.5（事前承認台帳）/ Phase-2（同一ターン `ask_question` 承認・次ターン明示承認 `gemini-decision-1`）で段階検証します。
- **`guard_file_edits.py` (`PreToolUse`)**: 安全削除判定、`trusted_project_policies.json` 等のポリシー台帳改ざん防御、テストファイルへの `.only()` / `.skip()` / 恒真アサーション / 例外握り潰し検知。
- **`guard_urls.py` (`PreToolUse`)**: `localhost` / 公式ドメインを素通ししつつ未知ドメインを確認へ回します（無人実行・サブエージェントではハング防止のため自動で非ブロッキング `[DEFER_HUMAN_GATE]` `deny` に切替）。
- **`guard_ask_question.py` (`PreToolUse`)**: サブエージェント・Swarm ワーカー・無人環境（`AGY_UNATTENDED=1`・`[AGY_UNATTENDED_JOB]`・`AGY_UNATTENDED_PROMPT_PATTERNS`）からの `ask_question` を機械遮断し、対話中メインセッションのみ許可します。
- **`session_context.py` (`SessionStart`)**: 毎ターンの `PreInvocation` ではなく `SessionStart` で本日日付と1行リマインドを軽量注入し、さらに **Split-Brain Multi-Hub 検知**（同一 `~/.gemini/antigravity` に対する複数 Hub 同時稼働による DB 破損警告）と14日超ステートの GC を実行します。
- **`stop_selfreview.py` (`Stop`)**: 実ファイル変更（ネスト `self` サブエージェント含む）後の完了マーカー欠落、未追跡バイナリ30件超放置、「確認します」と言ったままツールを呼ばずに終わる未完意図、および選択可能項目のみの `pending_human_review` でテキスト出力のみ終了するケース（`gemini-decision-1` 3バンド確率検知ハイブリッド）を検知し `ask_question` 呼び出しを強制します。

### ④ リスク比例 3ティア適応型 `grill-me` / `grilling`
一律9ステップの要件定義は小〜中規模タスクでは過剰なクォータと往復を生みます。v2.0 以降は不変ガード（ゴール未合意での細部着手禁止・1項目1Ask・`(Recommended)` 先頭）を維持したまま、**Tier S（Lite 4-step 既定）・Tier M（Standard 6-step）・Tier L（Deep 9-step）** へ自動スケールします。

### ⑤ 理念 SSOT × 動的モデル解決の 2レーン監査 ＆ Dual High Advisor (`multi-agent-kit` / `claude-orchestrator-kit`)
- **計画時点の Dual High Advisor (`planning-advisor`)**: 複数モジュール・契約変更・不可逆改修の着手前に、`swarm(action="models")` で最新内蔵 **Claude Opus High × Gemini 4 Carbon High** を並列召喚して短尺の戦略助言を取得（片系 429 / 残 `0%` 時は生存側1本へ自動縮退）。さらに **§4 Advisor 相談自走プロトコル** により、相談→推奨採用→実装→検証→出口監査まで途中 Ask なしで完走できます。
- **実装後の Tier 0〜3 出口ゲート (`process-review-gate.mjs` v2.0)**:
  - **Tier 0**: 文書・設定・単一コード `25行未満`（委譲なし）はメイン確認のみで即時完了（※社外提出物・対外文面は `GEMINI.md §2.4` で Tier 0 除外・`second-opinion-lite` 必須）。
  - **Tier 1**: `flash-implementer` / ネスト `self` 委譲後、またはコード `2ファイル以上` / `25行以上` 変更後は `second-opinion-lite` または `carbon-verifier` でクリーンルーム反証必須。
  - **Tier 2 / Mode D / Tier 3**: 専門20体カタログから必要最小限の 2〜6 体を選抜（または Lane 2 Swarm 動的モデル解決パネル）し、`mindfulness-inspector` による事実照合（`CONFIRMED / UNVERIFIED / REJECTED`）でハルシネーション指摘を排除します。

### ⑥ 損益分岐点オーケストレーション & 適応型バックオフ監視 (`claude-orchestrator-kit`)
- 15ファイル以内の読取・編集や10秒以内の単発コマンドはメイン自身が 1ターン5〜15件の並列ツールバッチで即決し、16ファイル以上の広域調査（`flash-investigator`）・長大ログのフルビルド/テスト（`flash-runner`）・定型実装（`flash-implementer`）のみ Flash ワーカーへ委譲します。
- 長時間タスクの監視には **`TimerCondition="<TaskId|conversationId>"`** と段階バックオフ（`180s → 600s → 1800s`）を規定し、無駄なポーリング起動を排除しています。

実運用での応用エコシステム（ブラウザ中継・Webhook 通知・ドメイン特化プラグイン・Session Bus / Action Inbox / Sidecar パターン）については [docs/REFERENCE_ARCHITECTURE.md](./REFERENCE_ARCHITECTURE.md) を参照してください。
