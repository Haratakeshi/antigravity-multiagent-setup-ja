# AGENTS.md — Antigravity 自動セットアップ実行手順書 (Agent Runbook)

[事実] このファイルは、ユーザーがあなた（Antigravity エージェント）に対して **「このリポジトリの中身を見て私の環境をセットアップして」** と依頼した際に、あなたが macOS / Linux / Windows 10・11 上で安全かつ確実に v2.1 汎用コア環境を構築するための公式手順書です。

---

## 1. あなたがセットアップする全体像（v2.1 汎用コア・クロスプラットフォーム対応）

本リポジトリ（`antigravity-multiagent-setup-ja`）は、常駐ルールを合計 約 17KB（`defaultRulesBudget` 20,000 token 予算内・20KB 機械上限未満）に収めた汎用コア一式を `~/.gemini/`（および `~/.agent/antigravity-project-setup/`、`~/.local/bin/agy-batch`［Windows は `agy-batch.cmd`］）へ配備します：

1. **`~/.gemini/GEMINI.md`（常駐・グローバル憲法 §0〜§2）**:
   - Internal-First PAC（高シグナル4地点開示）、前提検証、確信度校正、3ストライク視点リセット、完了前セルフレビュー（未解決 Human Gate と `<!-- GOAL_COMPLETE -->` 併記禁止）、軽量規律・厳密契約（§0.8）、**強制 `ask_question` 運用**（選択可能項目のみの `pending_human_review` でテキスト出力のみ終了を禁止・5除外・Phase-1.5 事前承認・Phase-2 同一ターン `ask_question`/次ターン承認の `gemini-decision-1` 検証・非ブロッキング `[DEFER_HUMAN_GATE]`、§2.2）、ローカル内蔵 `browser` vs 認証必須外部ブラウザ使い分け（§2.3）、社外提出物・対外文面の漏洩クロスチェック（§2.4）。
2. **4つのコアプラグイン（`~/.gemini/config/plugins/` — 配置のみで自動ロード）**:
   - **`agy-harness`（常駐 `AGENTS.md` §4〜§11）**: 6種のクロスプラットフォーム機械的 Lifecycle Hooks（`command-guard`・`test-integrity-guard`［ワークスペース/`.worktrees` 安全削除・ポリシー台帳保護・Phase-1.5/2 `gemini-decision-1`］、`trust-boundary-guard`［無人時非ブロッキング化］、`ask-question-guard`［Subagent/Swarm/無人バッチ遮断］、`session-grounding`［`SessionStart` 日付注入＋Win32/POSIX Split-Brain 検知］、`completion-gate`［証拠ゲート・**強制 `ask_question` × `gemini-decision-1` 3バンド確率検知**・未追跡バイナリ検知］）＋ `agy-batch` CLI（`batch-context` スキル）＋ `second-opinion-lite` スキル。
   - **`multi-agent-kit`（条件発火 `rules/audit-independence.md` `trigger: model_decision`）**: 監査独立性規律（§3）＋ Tier 0〜3 リスク比例 3-Strike PDCA パイプライン。常駐コア4体（`multi-agent-opinion`, `mindfulness-inspector`, `planning-advisor`, `second-opinion-lite`）＋ オンデマンド専門レビュアー20体（`skills/multi-agent-opinion/references/reviewers/*.md`、`define_subagent` で動的ロード）＋ Lane 2 Swarm 動的モデル解決パネル。
   - **`multi-axis-investigation-kit`（条件発火 `rules/multi-axis-investigation.md` `trigger: model_decision`）**: 認知的閉鎖を防ぐ直交多軸探索・内外両面観測・リフレーミング自己検知。
   - **`claude-orchestrator-kit`（常駐 `AGENTS.md`）**: 委譲損益分岐点・並列バッチ・適応型バックオフ監視（`180s → 600s → 1800s`）＋ 6サブエージェント（`carbon-verifier`, `senior-architect-advisor`, `flash-runner`, `flash-implementer`, `flash-investigator`, `flash-e2e-verifier`）＋ `planning-advisor`（Dual High 既定・429自動縮退・§4 相談自走）/ `ask-opus` / `claude-exit-review` / `ask-fable`（Human明示＋商用API限定）。
3. **4つの単体スキル・スラッシュコマンド・テンプレート**:
   - `grill-me`（リスク比例3ティア: Lite 4-step 既定 / Standard 6-step / Deep 9-step）＆ `grilling`（軽量エイリアス）
   - `package-supply-chain`（`pnpm` / `uv`・lockfile 規律）
   - `antigravity-project-setup` ＋ `~/.gemini/commands/antigravity-setup.toml`（`/antigravity-setup` コマンド）＋ `~/.agent/antigravity-project-setup/setup.js`
   - テンプレート: `~/.gemini/config/trusted_project_policies.example.json`、`~/.gemini/config/allowed_domains.local.example.txt`（※ユーザーの既存設定ファイルは上書きしません）

※ さらに発展的な運用（`cdp-relay`・Webhook 通知・ドメイン特化プラグイン・Session Bus / Action Inbox / Sidecar パターン）はリポジトリの `docs/REFERENCE_ARCHITECTURE.md` を参照するようユーザーへ案内できます。

---

## 2. セットアップ実行ステップ（エージェント用手順）

ユーザーからセットアップ（または v2.1 へのアップデート）を依頼されたら、以下のステップを順番に実行してください。

### Step 1: リポジトリの取得・更新確認
- すでにローカルにクローン済みのパスが開かれている場合はそのディレクトリを使用します（アップデート依頼の場合は `git pull` で最新化します）。
- GitHub URL のみが渡された場合は、作業ディレクトリ（例: `~/antigravity-multiagent-setup-ja` または scratch 領域）へ `git clone https://github.com/Haratakeshi/antigravity-multiagent-setup-ja.git` を実行します。

### Step 2: ターゲット環境の事前診断（`--check`）
まず書き込みを行わずに、マシンの環境（OS、Python、Node、`pnpm`、`uv`、`claude` CLI、`GEMINI_API_KEY`、`trusted_project_policies.json` の有無）を診断します：

```bash
python3 scripts/install.py --check
```
（※Windows PowerShell / CMD では `python scripts\install.py --check` を使用してください。Windows Store の `WindowsApps\python3.exe` スタブは自動で検出・除外され、インストール時に `hooks.json` が実働する `python -X utf8` / `py -3 -X utf8` へ自動変換されます。）

診断結果から以下を確認します：
- **既存の `~/.gemini/GEMINI.md` や同名プラグインが存在する場合**: インストーラが自動で `~/.gemini/backups/setup-baseline/` に初回ベースラインバックアップを作成・維持することをユーザーに伝えます（旧版からのアップデート時は、旧 `rules/AGENTS.md` や常駐していた旧専門レビュアー20体もプラグインディレクトリ置換により自動で v2.1 構造へクリーン移行されます）。
- **外部 `claude` CLI や `GEMINI_API_KEY` が無い場合でも追加設定は一切不要**: 通常運用は **100% Antigravity 内蔵モデルのみ** で完結します。`GEMINI_API_KEY` 未設定時は Human Gate 第2フェーズが自動で安全な `force_ask` 確認ボタンへフォールバックし、設定すればチャット承認・`ask_question` 承認での自動通過（および `trusted_project_policies.json` による Phase-1.5 事前承認・Stop 強制 `ask_question` 確率判定）が有効化されます。
- **`node` が存在する場合**: 標準インストール（`python3 scripts/install.py`）で Smart `process-review-gate.mjs`（Tier 0 素通し・空 `catch` 検知・ネスト `self` 追跡・Tier 1 出口監査確認 Stop Hook）が `~/.gemini/config/hooks.json` へ自動マージされます（除外したい場合は `--without-process-gate`）。
- **`claude_cli` が存在する場合**: `--with-claude-skills` を付けることで `~/.claude/skills/grilling/` にも 3ティア適応型 `grilling` スキルを同期できます。

### Step 3: インストールの実行
環境に応じたフラグでインストーラを実行します（重要: `~/.gemini/config/config.json`・`trusted_project_policies.json`・`allowed_domains.local.txt` はインストーラが上書きしません）：

```bash
# 標準インストール（推奨: Node.js があれば Smart process-review-gate も自動導入）
python3 scripts/install.py

# Claude Code も併用している場合のフルインストール例
python3 scripts/install.py --with-claude-skills
```

### Step 4: 整合性・バイト上限・動作の自動検証
インストール後、以下の検証スクリプトを実行して `status: "PASS"`（exit code `0`）を確認します：

```bash
python3 scripts/verify.py
```

### Step 5: プラグイン有効状態の確認とユーザーへの完了報告
1. Step 2/3 の出力 JSON の `previously_disabled_plugins` が空であれば、4つのプラグインはすべて **次ターンから自動で有効化** されます（再起動不要）。
2. もし過去に手動で無効化されていたプラグインがある場合、または管理画面を案内する場合は以下の公式リンク形式で案内してください：
   - [agy-harness](customization://agy-harness)
   - [multi-agent-kit](customization://multi-agent-kit)
   - [multi-axis-investigation-kit](customization://multi-axis-investigation-kit)
   - [claude-orchestrator-kit](customization://claude-orchestrator-kit)
3. `pnpm` または `uv` が未導入だった場合は、`agy-harness` の `command-guard` が `npm install` / `pip install` をブロックして `pnpm` / `uv` を推奨するため、導入方法（macOS: `brew install pnpm uv` / Windows: `winget install pnpm.pnpm astral-sh.uv` 等）を一言添えてください。
4. 任意拡張として、`~/.gemini/.env` への `GEMINI_API_KEY` 設定（Human Gate 自動通過）、`trusted_project_policies.example.json` からの Phase-1.5 台帳作成、および応用事例 `docs/REFERENCE_ARCHITECTURE.md` の存在を簡潔に案内してください。
5. ロールバック方法は `python3 scripts/uninstall.py` でいつでも直前のベースラインへ戻せることを伝えてください。
