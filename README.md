# Antigravity Multi-Agent Setup (JA)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](./LICENSE)
[![PRs: Not Accepted (Fork Friendly)](https://img.shields.io/badge/PRs-Not%20Accepted%20(Fork%20Friendly)-orange.svg)](./CONTRIBUTING.md)
[![Antigravity: v2.33+ Ready](https://img.shields.io/badge/Google%20Antigravity-v2.1%20Cross--Platform%20Core-4285F4.svg)](#-v21-アップデート-強制-ask_question--gemini-decision-1-確率検知--agy-batch--windows-1011-フル対応)

Google **Antigravity** 上で、**公式ベストプラクティス準拠の軽量常駐設計（常駐ルール `約 17KB`（20KB 予算内）＋ 条件発火 `trigger: model_decision` ＋ 専門レビュアー20体オンデマンド化）**、**推論の自己監視（Internal-First PAC・前提検証・確信度校正・軽量規律 §0.8）**、**機械的ガードレール（強制 `ask_question` × `gemini-decision-1` 3バンド確率検知・Phase-1.5 事前承認台帳 × Phase-2 `ask_question` 直接自動通過 × `ask-question-guard` × `SessionStart` Split-Brain 検知）**、**多ファイル探索 70〜95% トークン圧縮 CLI（`agy-batch`）**、**3ティア適応型要件定義（`grill-me` Lite 4-step 既定）**、および **Dual High Advisor（最新内蔵 Claude Opus High × Gemini 4 Carbon High）とモデル適応オーケストレーション** を **macOS / Linux / Windows 10・11** のいずれでも即座に再現するための汎用セットアップ集 ＆ 実運用リファレンスです。

> [!NOTE]
> **📖 オープン公開ポリシー（閲覧・利用・Fork 自由 / PR 受付なし）**
> 本リポジトリは [@Haratakeshi](https://github.com/Haratakeshi) 個人の日常開発環境を棚卸しし、**「他の環境へそのまま導入できる汎用コア（コード配布）」** と **「実運用の応用エコシステム（設計リファレンス事例）」** に整理して共有するものです。MIT ライセンスのもとで**複製・導入・Fork・改変は完全に自由**ですが、個人運用と密結合しているため **Pull Request や Issue は受け付けておりません**（[CONTRIBUTING.md](./CONTRIBUTING.md) 参照）。ぜひご自身のアカウントへ Fork してカスタマイズしてください！

---

## 🆕 v2.1 アップデート: 強制 `ask_question` × `gemini-decision-1` 確率検知 × `agy-batch` × Windows 10/11 フル対応

v2.0 の軽量コア設計（常駐ルール `< 20KB`）を維持したまま、実運用で判明した 5 つのボトルネックを解消し、**Windows 10/11 環境でもそのまま完全動作**するよう強化しました：

1. **強制 `ask_question` ガバナンス × `gemini-decision-1` 3バンド確率検知（`stop_selfreview.py` + `GEMINI.md`）**:
   - 対話セッション（通常の対話型 Sidecar / Remote MCP 含む）で `pending_human_review` の残課題が「選択可能な項目のみ（Yes/No・複数案・方針選択・実行承認可否）」のとき、**テキスト出力のみで終了することを禁止し `Stop` Hook で機械ブロック**。
   - 通常ターンは **`0ms / 0 API call`**（遅延 import ファストパス）。未解決 `pending_human_review`（`<!-- GOAL_COMPLETE -->` 誤併記含む）停止時のみ **`gemini-decision-1`（直交 3 問 `noul`・実測 ~370ms・予算 `.stopdec1`＆ログ `stop_hg_decisions.jsonl` 完全分離）** で 3 バンド判定し、高確信 Selectable → 強制 `continue`、高確信 Non-Selectable/Resolved（実機手順・自由記述・ログイン待ち等）→ 即 `allow`、グレーゾーン／オフライン／鍵未設定時 → 改善版決定論フォールバック。
   - ターン序盤 `ask_question` → 実質作業 → 終盤 Human Gate の状態遷移（`asked_since_last_action`）、`Other` 回答後の非ループ保証、`ArtifactMetadata.RequestFeedback: true` 構造検知を実装。
2. **Phase-2 同一ターン `ask_question` 承認の `gemini-decision-1` 直接自動通過（`_human_gate_decision.py`）**:
   - 旧 v2.0 の Stage A（`force_ask` 橋渡し）から進化し、同一ターン内の `ask_question` で承認を選択した直後のコマンド実行も **`gemini-decision-1` で直接 `allow`（`in_turn_ask_auto_allow`）** できるようになりました（従来挙動へ戻す場合は `AGY_HUMAN_GATE_IN_TURN_MODE=force_ask`）。
3. **トークン 70〜95% 圧縮バッチ CLI `agy-batch` ＆ `batch-context` スキル**:
   - `agy-harness/scripts/agy_batch.py`（標準ライブラリのみ・外部依存ゼロ）と `batch-context` スキルを同梱。`tree` / `outline`（Python AST + TS/JS/Go/Rust/MD） / `slice`（行範囲・`#Symbol`） / `search` / `pack`（機密マスク＋パストラバーサル/symlink 遮断）で大量ファイル探索を圧縮。
   - `install.py` が macOS/Linux へ `~/.local/bin/agy-batch`、**Windows へ `%USERPROFILE%\.local\bin\agy-batch.cmd`** を自動配置。
4. **旧ツール名 35 件根絶 ＆ `flash-investigator` サンドボックス探索バグ修正**:
   - 全エージェント・専門レビュアー20体・スキルから旧ツール名（`view_file`/`grep_search`/`list_dir`/`write_to_file`/`replace_file_content`）を完全撤去し、現行 `read_file`/`edit_file`/`write_file`＋`agy-batch` へ統一。
   - `flash-investigator` へ `commandExecutionPolicy: sandbox` ＋ `run_command` を付与してディレクトリ探索不能バグを解消し、`planning-advisor` の詳細テンプレートを `references/` へ分離、`plugin.json` を最新スキーマへ正規化。
5. **Windows 10/11 フル対応**:
   - 全 Python フック・`agy_batch.py`・`install.py`・`uninstall.py`・`verify.py` に **UTF-8 `reconfigure`** を組み込み、日本語 Windows（`cp932`）での JSON 出力クラッシュを根治。
   - `install.py` が **Windows Store の `WindowsApps\python3.exe` スタブを自動検出・回避**し、実働する `python -X utf8`（または `py -3 -X utf8`）へ `hooks.json` を自動書き換え。
   - `session_context.py` のプロセス生存確認を Windows 向け Win32 API（`OpenProcess` / `GetExitCodeProcess`）対応にし、`agy_batch.py pack` で `%TEMP%` をネイティブ許可。

---

## 🪟 Windows 10 / 11 クイックスタート（PowerShell）

Python 3.9+（[python.org](https://www.python.org/) または `winget install Python.Python.3.12`）と Git があればそのまま導入できます（外部 Python パッケージ不要）：

```powershell
git clone https://github.com/Haratakeshi/antigravity-multiagent-setup-ja.git
cd antigravity-multiagent-setup-ja

# 1. 環境診断（WindowsApps スタブ回避済みの Python ランナー・Node・pnpm・uv を自動検出）
python scripts\install.py --check

# 2. インストール実行（hooks.json を自動で実働 `python -X utf8` へ書換・agy-batch.cmd 自動生成）
python scripts\install.py

# 3. 自己検証（全 Hook・agy-batch・Windows 互換・往復ロールバック検証）
python scripts\verify.py
```

- **`agy-batch` をコマンド名だけで呼ぶ場合**: `%USERPROFILE%\.local\bin` をユーザー環境変数 `PATH` に追加してください（未追加でも `python "%USERPROFILE%\.gemini\config\plugins\agy-harness\scripts\agy_batch.py"` で利用可能）。
- **推奨ツール（任意）**: `winget install pnpm.pnpm astral-sh.uv OpenJS.NodeJS.LTS`
- **`gemini-decision-1`（強制 `ask_question` 確率判定・Phase-1.5/2 自動承認）を使う場合**: `%USERPROFILE%\.gemini\.env` に `GEMINI_API_KEY="YOUR_KEY"` を記載（未設定でも安全な決定論フォールバック／`force_ask` でそのまま動作します）。

---

## 📦 v2.0 からの主な基盤構成（常駐ルール75%圧縮 × 人間参加型ガバナンス）

公開初期（v1.x）から大量の運用改善を経て、Antigravity の使い方と設計そのものが大きく進化しました。v2.0 では「ルールやエージェントを増やすほどシステムプロンプト予算（`defaultRulesBudget`）を圧迫して性能と速度が落ちる」という実測課題を踏まえ、**「立ち回りは軽量に、契約は厳密に（`GEMINI.md §0.8`）」** へ抜本再設計しました：

1. **常駐ルール 75% 圧縮 ＆ オンデマンド化（`defaultRulesBudget` 超過・`GEMINI.md` 自動追放の根治）**:
   - 常駐ルールを **`GEMINI.md`（§0〜§2）・`agy-harness/rules/AGENTS.md`（§4〜§11）・`claude-orchestrator-kit/rules/AGENTS.md`** の3本・**合計 約 17KB** へ圧縮（`verify.py` で `< 20KB` 予算を機械監視）。
   - ドメイン特化ルール（`multi-agent-kit/rules/audit-independence.md`, `multi-axis-investigation-kit/rules/multi-axis-investigation.md`）を YAML frontmatter **`trigger: model_decision`** による条件発火へ移行。
   - `multi-agent-kit` の専門レビュアー20体を `agents/` 常駐から **`skills/multi-agent-opinion/references/reviewers/*.md`** へ移管し、常駐コア4体＋必要時のみ `define_subagent` で動的ロードする構成へ刷新。
   - `agy-harness` の `session-grounding` フックを `PreInvocation` → **`SessionStart`** へ移行し、毎ターンの Python 起動コストを削減しつつ **Split-Brain Multi-Hub 検知** を追加。
2. **提案型 `ask_question` × `ask-question-guard` × Phase-1.5 プロジェクト事前承認ポリシー**:
   - 対話メインの Human Gate（`[DEFER_HUMAN_GATE]` 集約含む）は提示と同一ステップで **`ask_question` を1ターン1回** 呼ぶ運用へ統合（Ask しない 5 除外を明文化）。一方、Subagent / Swarm ワーカー / 無人バッチ環境（`AGY_UNATTENDED=1`・`[AGY_UNATTENDED_JOB]`・`AGY_UNATTENDED_PROMPT_PATTERNS`）では新設の **`ask-question-guard`**（`guard_ask_question.py`）が `ask_question` を機械遮断し、`guard_urls.py` も無人時は非ブロッキング `deny` へ切替。
   - **`trusted_project_policies.json`（Phase-1.5）**: プロジェクト単位で事前承認した定常クリーンアップ等を `gemini-decision-1` で1ターン目から安全判定（SHA-256 固定ルールファイル検証＋ポリシー台帳の自己改変防御＋テンプレート `trusted_project_policies.example.json` 同梱）。
   - **Phase-2 同一ターン `ask_question` 直接自動通過**: `ask_question` で承認を選択した直後のコマンド実行も `gemini-decision-1` で直接自動通過（次ターン文字承認も同様に Phase-2 検証；従来どおり 1 クリック確認にしたい場合は `AGY_HUMAN_GATE_IN_TURN_MODE=force_ask`）。
3. **Dual High Advisor 既定・Advisor 相談自走・3ティア適応型 `grill-me`**:
   - **`planning-advisor`**: 着手前の横断設計助言を **Dual High（最新内蔵 `Claude Opus High` × `Gemini 4 Carbon High` 並列）** 既定へ昇格し、片系 429 / 残 `0%` 時は生存側 1 本へ自動縮退。さらに「Advisor と相談しながら進めて」依頼時に途中 Ask なしで推奨設定＋指摘自律解消（最大2R）→ 実装・検証・出口監査まで完走する **§4 Advisor 相談自走プロトコル** を追加。
   - **`grill-me` / `grilling`**: 一律9ステップの過剰コストを解消し、変更規模とリスクに応じた **3ティア（Tier S: Lite 4-step 既定 / Tier M: Standard 6-step / Tier L: Deep 9-step）** へ刷新（`grilling` は9行の軽量エイリアスへ統合）。
4. **対外漏洩クロスチェック（§2.4）・ブラウザ役割分担（§2.3）・Stop ゲート強化**:
   - **§2.4 社外提出物・対外文面の漏洩クロスチェック**: 客先・協業先・OSS公開前の文面・納品物を Tier 0 除外とし、`second-opinion-lite` クリーンルーム監査を必須化。
   - **§2.3 ブラウザ使い分け**: 認証不要ローカル UI は内蔵 `browser` サブエージェント、認証必須セッションは外部 `cdp-relay`（独立 OSS）へ分離。
   - **`stop_selfreview.py` / `process-review-gate.mjs` v2.0**: 64KB 逆順チャンク復元、ネスト `self` サブエージェント変更追跡（監査バイパス防止）、未完意図/`promised_ask_no_tool` 検知、構造化 Human Gate 認識を追加。
5. **汎用コア（配布物）と実運用リファレンス事例（`docs/REFERENCE_ARCHITECTURE.md`）の明確な分離**:
   - どの環境にもそのまま導入できる軽量な汎用コアだけを `install.py` で配布し、ドメイン特化プラグイン設計（カルチャー駆動開発・クリーンルームプレイテスト Swarm）、クロスプロジェクト連携（Session Bus・Action Inbox・Sidecar 運用）、認証済み外部ブラウザ（`cdp-relay`）、通知フック設計は **[docs/REFERENCE_ARCHITECTURE.md](./docs/REFERENCE_ARCHITECTURE.md)** に体系化しました。

**既存環境からのアップデート方法**（初回導入時のバックアップベースラインはそのまま安全に保持されます）：
```bash
cd antigravity-multiagent-setup-ja
git pull
python3 scripts/install.py
# Claude Code 用 grilling スキルも同期する場合:
# python3 scripts/install.py --with-claude-skills
```

---

## 🚀 最速セットアップ（他の Antigravity に丸投げするだけ）

新しい PC や別の Antigravity 環境を開き、チャット欄に**次の1文を貼るだけ**でセットアップが完了します：

```text
https://github.com/Haratakeshi/antigravity-multiagent-setup-ja をクローンして、リポジトリ内の AGENTS.md を読んで私の Antigravity 環境をセットアップして。
```
（すでにローカルにクローン済みの場合は：*「`/path/to/antigravity-multiagent-setup-ja` の中身を見てセットアップして」* と伝えるだけで OK です。）

### 手動コマンドで導入する場合（Python 3 標準ライブラリのみ・外部依存ゼロ）

```bash
git clone https://github.com/Haratakeshi/antigravity-multiagent-setup-ja.git
cd antigravity-multiagent-setup-ja

# 1. 環境診断（OS, Node, pnpm, uv, Claude CLI, Phase-1.5/2 Human Gate 状態）
python3 scripts/install.py --check

# 2. ドライラン確認（書き込みなし）
python3 scripts/install.py --dry-run

# 3. インストール実行（既存 ~/.gemini は ~/.gemini/backups/setup-baseline/ に自動退避）
python3 scripts/install.py

# オプション: Claude Code 用 grilling スキルも同時導入する場合（process-review-gate 除外は --without-process-gate）
python3 scripts/install.py --with-claude-skills
```

- **再起動不要**: `~/.gemini/config/plugins/` への配置により、次のターンから自動でロードされます。
- **ワンコマンド復元**: 元に戻したいときは `python3 scripts/uninstall.py` で直前のベースラインへ完全復元できます。

---

## 🧭 棚卸し全体像：配布する汎用コア vs 実運用リファレンス事例

本リポジトリでは、過剰な常駐負荷や個人依存の混入を防ぐため、以下のように役割を切り分けています：

| レイヤー | 収録場所 | 内容 | 導入対象 |
|---|---|---|---|
| **① 汎用コア（配布ペイロード）** | `gemini/`, `tools/`, `scripts/install.py` | `GEMINI.md`（§0〜§2）、4コアプラグイン（`agy-harness`, `multi-agent-kit`, `multi-axis-investigation-kit`, `claude-orchestrator-kit`）、4スキル（`grill-me`, `grilling`, `package-supply-chain`, `antigravity-project-setup`）、`/antigravity-setup` コマンド、`process-review-gate.mjs`、設定テンプレート2種 | 全ユーザー・自分の別マシンへ `install.py` で即導入 |
| **② 独立公開 OSS 連携** | [Haratakeshi/cdp-relay](https://github.com/Haratakeshi/cdp-relay) 等 | ログイン済み Chrome/Edge 外部ブラウザ操作（Chrome 144+ デッドロック回避） | 認証必須サイトを自動操作したい環境で別途導入 |
| **③ 応用設計リファレンス事例** | [docs/REFERENCE_ARCHITECTURE.md](./docs/REFERENCE_ARCHITECTURE.md) | 20k ルール予算最適化レシピ、Webhook 通知フック、ドメイン特化プラグイン（カルチャー駆動・クリーンルームプレイテスト Swarm）、クロスプロジェクト連携（Session Bus / Action Inbox / Sidecar 実戦ノウハウ） | 運用を拡張・自作したいときの設計リファレンス |
| **④ 個人・業務専用（非公開維持）** | 各人のローカル専用プラグイン | 特定クライアント・社名・独自文体・実運用 ID / Webhook / 実ドメインリスト | 公開リポジトリへ絶対に混ぜない |

---

## 🧠 アーキテクチャ概要

```mermaid
flowchart TB
    subgraph L1["1. 軽量常駐コア (約 17KB / defaultRulesBudget 準拠)"]
        G["~/.gemini/GEMINI.md (§0〜§2)\nPAC・前提検証・軽量規律§0.8・Human Gate・§2.4漏洩検査"]
        AHR["agy-harness/rules/AGENTS.md (§4〜§11)\n実装・供給網・Fast-Path・Hooks概要"]
        COR["claude-orchestrator-kit/rules/AGENTS.md\n損益分岐点分業・Dual Advisor・バックオフ監視"]
    end

    subgraph L2["2. 条件発火ルール & オンデマンド専門資産"]
        MAK["multi-agent-kit (trigger: model_decision)\n常駐コア4体 + references/reviewers/*.md 20体動的生成"]
        MAI["multi-axis-investigation-kit (trigger: model_decision)\n直交多軸探索・内外両面観測"]
        GM["grill-me (Lite 4 / Standard 6 / Deep 9)\n& /antigravity-setup コマンド"]
    end

    subgraph L3["3. 機械的ガードレール (agy-harness 6 Hooks + Smart Exit Gate)"]
        CG["command-guard & test-integrity-guard\nワークスペースrm許容・台帳改ざん防御・Phase-1.5/2 Decision-1"]
        AQ["ask-question-guard & trust-boundary-guard\n無人/Subagent 誤停止・ハング防止"]
        SG["SessionStart grounding & Smart Stop Gates\nSplit-Brain 検知・証拠ゲート・ネストself変更追跡"]
    end

    L1 --> L2 --> L3
```

詳しい設計背景は [docs/PHILOSOPHY.md](./docs/PHILOSOPHY.md) を、応用構成の事例集は [docs/REFERENCE_ARCHITECTURE.md](./docs/REFERENCE_ARCHITECTURE.md) をご覧ください。

---

## 📦 同梱されている汎用コア一覧

### 1. コア憲法 (`gemini/GEMINI.md`)
| 節 | 内容 |
|---|---|
| **§0 Reasoning Protocol** | Internal-First PAC（高シグナル4地点開示）、サプライズ・KPI乖離解明、3ストライク視点リセット（`mindfulness` → `ask-opus` / `multi-agent-opinion`）、前提検証、確信度校正、完了前セルフレビュー、**§0.8 軽量規律・厳密契約** |
| **§1 Output Discipline** | 証拠必須（コマンド＋exit code / `file:line`）、機能役割名、失敗開示順、疑問文の中立解釈 |
| **§2 Side-Effect Boundary** | 書き込み境界、**提案型 `ask_question`（1ターン1回・5除外）・プロジェクト事前承認（Phase-1.5）・非ブロッキング `[DEFER_HUMAN_GATE]`**、**§2.3 ブラウザ使い分け**、**§2.4 社外提出物・対外文面の漏洩クロスチェック**、§2.5 外部生成 CLI 規律 |

### 2. コアプラグイン (`gemini/config/plugins/`)

| プラグイン名 | ルール発火 | 役割・主な機能 | 同梱スキル / サブエージェント |
|---|---|---|---|
| **`agy-harness`** | 常駐 (`AGENTS.md`) | 実装・安全規律（§4〜§11）＋ 6種のクロスプラットフォーム Lifecycle Hooks（強制 `ask_question` × `gemini-decision-1` 3バンド検知、Phase-1.5/2 Human Gate、`ask-question-guard`、`SessionStart` Win32/POSIX Split-Brain 検知）＋ `agy-batch` CLI | `batch-context`, `second-opinion-lite` スキル ＋ `agy_batch.py` ＋ 6 Hooks（`guard_commands`, `guard_file_edits`, `guard_urls`, `guard_ask_question`, `session_context`, `stop_selfreview` ＋ `_workspace_guard`, `_human_gate_decision`） |
| **`multi-agent-kit`** | 条件発火 (`trigger: model_decision`) | 監査独立性規律（§3）＋ Tier 0〜3 リスク比例 3-Strike PDCA パイプライン ＋ Lane 2 Swarm 動的モデル解決パネル | スキル: `multi-agent-opinion`, `mindfulness`, `visual-verification-loop`<br>常駐コア4体（`multi-agent-opinion`, `mindfulness-inspector`, `planning-advisor`, `second-opinion-lite`）＋ オンデマンド専門レビュアー20体（`references/reviewers/*.md`） |
| **`multi-axis-investigation-kit`** | 条件発火 (`trigger: model_decision`) | 認知的閉鎖を防ぐ直交多軸探索・内外両面観測・リフレーミング自己検知 | スキル: `multi-axis-investigation` |
| **`claude-orchestrator-kit`** | 常駐 (`AGENTS.md`) | 委譲損益分岐点・並列バッチ・適応型バックオフ監視（`180s → 600s → 1800s`）・Dual High Advisor ＆ 内蔵 Opus 軍師 | スキル: `planning-advisor`（Dual High 既定・429自動縮退・§4 相談自走）, `ask-opus`, `claude-exit-review`, `ask-fable`（Human明示＋商用API限定）<br>サブエージェント6体: `carbon-verifier`, `senior-architect-advisor`, `flash-runner`, `flash-implementer`, `flash-investigator`, `flash-e2e-verifier` |

### 3. 日常スキル・コマンド・スクリプト・テンプレート
| 種類 | 名前 | 使いどころ |
|---|---|---|
| **スキル** | `grill-me` / `grilling` | `/grill-me`（または `/grilling`）で起動。Tier S（Lite 4-step 既定）/ Tier M（Standard 6-step）/ Tier L（Deep 9-step）のリスク比例アラインメント。 |
| **スキル** | `package-supply-chain` | `pnpm` / `uv` 優先、固定バージョン、lockfile 同期コマンド置換表。 |
| **スキル＋コマンド** | `antigravity-project-setup` ＋ `/antigravity-setup` | 新規プロジェクトで `/antigravity-setup` を実行し、`~/.agent/antigravity-project-setup/setup.js` でプロジェクト専用ルール・サブエージェント一式を自動生成。 |
| **Stop Hook** | `process-review-gate.mjs` | Tier 0 素通し・空 `catch` 検知・コード変更（2ファイル以上/25行以上/`flash-implementer`/ネスト `self`）後の必須出口監査ゲート（Node.js 利用可能時に自動導入）。 |
| **設定テンプレート** | `trusted_project_policies.example.json` / `allowed_domains.local.example.txt` | Phase-1.5 事前承認ポリシー台帳と信頼ドメイン拡張のサンプルテンプレート（既存のローカル設定ファイルは上書きしません）。 |

---

## 🛡️ 内蔵モデル完結の標準設計と利用規約ガード（ToS 完全準拠）

通常運用は **すべて Antigravity 内蔵ファーストパーティ機能だけで完結** し、個人向け定額サブスクリプション（`claude.ai` Pro/Max OAuth）への自動アクセスや意図しない API 従量課金を機械的に遮断しています：

| 機能・スキル | 標準動作（デフォルト・追加課金ゼロ・規約100%クリーン） | Human 明示指示 ＋ 商用 `ANTHROPIC_API_KEY` 設定時のオプション動作 |
|---|---|---|
| **`planning-advisor` / `ask-opus`** | `swarm(action="models")` で最新内蔵 `Claude Opus (High)` / `Gemini 4 Carbon (High)` を動的選択（`planning-advisor` は Dual High 既定・429/0% 時 1 本自動縮退） | **`ask-fable`**: Human 明示（`--human-authorized`）＋ `--bare`（OAuth 非読取）＋商用 API キー時のみ実行 |
| **`claude-exit-review`** | 内蔵 `carbon-verifier` / `second-opinion-lite` が差分＋画像を高速バッチ監査 | Human 明示時のみ `exit_review.py --human-authorized`（`--bare` + 商用 API キー必須） |
| **`multi-agent-opinion`** | Lane 1: `invoke_subagent`（常駐コア＋オンデマンド20体）＋ `mindfulness-inspector`<br>Lane 2 (§4): `swarm(action="models")` 動的解決パネル | Human 明示時のみ `sonnet_inspect.py --human-authorized`（`--bare` + 商用 API キー必須） |

カスタマイズ手順の詳細は [docs/CUSTOMIZATION_GUIDE.md](./docs/CUSTOMIZATION_GUIDE.md) をご覧ください。

---

## 🧪 リポジトリの自己検証

ルール単体 `< 24,000B`・常駐ルール合計 `< 20,000B` チェック、個人情報・固有パス・プライベート語句のゼロ件スキャン、JSON / YAML frontmatter / Python / Node 構文チェック、全6種 Hook（Phase-1.5 / Phase-2 同一ターン `ask_question` / 強制 `ask_question` Stop + `gemini-decision-1` 3バンド / `ask-question-guard` / Split-Brain / `process-review-gate` 含む）スモークテスト、および隔離ディレクトリへのインストール＆アンインストール往復テストを1コマンドで実行できます：

```bash
python3 scripts/verify.py
```

---

## 📄 ライセンス

[MIT License](./LICENSE) © 2026 Haratakeshi
