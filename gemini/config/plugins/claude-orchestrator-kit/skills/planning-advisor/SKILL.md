---
name: planning-advisor
description: "計画時点の横断設計アドバイザー。着手前に Swarm 動的選択で最新内蔵 Claude Opus (High) × Gemini 4 Carbon (High) を Dual 並列召喚（429/0%時1本縮退）し、責務境界・不可逆地雷・代替案を取得する。"
---

# planning-advisor: 計画時点の横断設計アドバイザー召喚スキル

Claude Code の **Advisor Strategy**（高速な主担当＝`Orchestrator (Neon)` 等が実装を進める前段階・設計の要所で、最上位頭脳を Read-Only 相談役として呼び出し、**短尺・高密度の戦略助言**を受け取って迷走と手戻りを防ぐ設計）を Antigravity の Swarm / Subagent 機構へ統合したスキルです。

- **使い分け（`ask-opus` / `multi-agent-opinion` との境界）**:
  - **`planning-advisor`（本スキル — 着手前）**: 設計・計画段階で複数モジュール横断の責務境界・SSOT・不可逆リスク・代替構造を確認したいとき。
  - **`ask-opus`（実装中）**: 実装途中の難所・単発トレードオフ・3ストライク行き詰まり打破。
  - **`multi-agent-opinion` / `second-opinion-lite` / `carbon-verifier`（実装後）**: 変更完了後のクリーンルーム出口反証監査。
- **長時間タイムアウト緩和への最適化**: Antigravity v2.33.0 / CLI v1.5.10+ で 5分超の長考タイムアウト不具合が解消されたため、計画時の深掘りには積極的に **`High` ティア**（`claude-opus-*-high`, `gemini-4-carbon-high`）を使用できます。
- **100% Antigravity 内蔵完結**: 標準プリセットはすべて Antigravity 内蔵モデルを使用するため ToS 完全準拠・追加 API 課金ゼロです（外部 `ask-fable` は人間がチャットで明示指示し、かつ商用 `ANTHROPIC_API_KEY` が設定されている場合のみ任意併用）。

---

## 1. 発火基準（いつ呼び、いつ飛ばすか）

### 呼ぶべき場面（Call）
- 複数モジュール・パッケージ横断の変更、API / スキーマ / 契約変更、大規模リファクタの着手前
- 不可逆コストが高い作業（DB移行、永続化データ形式変更、認証/決済、状態遷移・非同期排他設計）の前
- `grill-me` / `grilling` の Step 8（最終 Plan 策定前）で横断的な blind-spot を潰したいとき
- ユーザーから「計画時点で Advisor に聞いて」「横断設計のアドバイスをもらって」等と指示されたとき

### 呼ばない場面（Skip — Break-Even 厳守）
- Tier 0 の単一ファイル・軽微修正や定型ボイラープレート（主担当 `Neon` が直接実装した方が速い）
- **初期オリエンテーション完了前**: 関連ファイル・現行契約・実装ドラフトを主担当がまだ集めていない状態で丸投げしない（まず主担当が `read_file` / `agy-batch` または `flash-investigator` で地図とドラフトを用意してから召喚する）。

---

## 2. ゲート分離規律（`process-review-gate.mjs` 非バイパス）

> [!CAUTION]
> 計画時点の Advisor 召喚は、**実装後の Tier 1+ 出口反証監査（`second-opinion-lite` / `carbon-verifier` / Swarm `review-*` パネル）の代わりになりません**。
> `process-review-gate.mjs` と整合させるため、Swarm ワーカー名には必ず `advisor` を含め（**`plan-opus-advisor` / `plan-carbon-advisor`**）、実装後に別途コード監査を実行してください。

---

## 3. 動的モデル解決 & 3つの召喚プリセット（ハードコード禁止）

### Step 1: 動的モデル・クォータ確認
起動直前に `swarm(action="models", all=True)` を 1 回呼び出し、利用可能な最新モデルと `quota_remaining` を確認します。

| プリセット | 用途・場面 | 動的選択モデルとワーカー名（`workspace: "inherit"`, ナレーター/モニター不要） |
|---|---|---|
| **Preset 1: Dual High Advisor**（**標準既定**） | 日常〜大型の横断設計（`Opus High × Carbon High` 並列） | **1ターンで並列 `swarm(action="add")`**: `plan-opus-advisor`（最新 `claude-opus-*-high`：異種ベンダー盲点反証・構造簡素化）＋ `plan-carbon-advisor`（最新 `gemini-4-carbon-high`：メタ認知・前提疑義・長距離依存鎖の構造精読）。 |
| **Preset 2: Single Carbon Deep**（明示単体 / Claude 枠 429・`0%` 時の自動縮退先） | Claude 枠枯渇時の 1 本縮退、または同系深い構造精読の明示指定 | `name: "plan-carbon-advisor"` / `model`: 最新 `gemini-4-carbon-high`（`0%` 時: `gemini-4-carbon-medium`）。 |
| **Preset 3: Single Opus Cross-Vendor**（明示単体 / Gemini 枠 429・`0%` 時の自動縮退先） | Gemini 枠枯渇時の 1 本縮退、または単発 Cross-Vendor 確認の明示指定 | `name: "plan-opus-advisor"` / `model`: 最新 `claude-opus-*-high`（`0%` 時: 最新 `claude-opus-*-medium` → `claude-sonnet-*-high`）。 |

#### 429 / クォータ `0%` 時の 1 本縮退フォールバック規律
- **起動前判定**: `swarm(action="models", all=True)` で片系が `0%`（同一枠内の次点フォールバックも `0%`）なら、残クォータがある側 **1 本のみ** 起動しユーザーへ 1 行伝える。
- **起動直後 429 発生時（表示上は残ありでも実実行で `RESOURCE_EXHAUSTED / 429` が返った場合）**:
  - **Dual 起動中に片系のみ 429 失敗した場合**: もう片系が稼働中なので、**失敗側のみ `swarm(action="kill")` して生存側 1 本でそのまま完走**する（同モデルを 2 本重複起動しない）。
  - **単体起動していた側が 429 失敗した場合**: `swarm(action="model")` で残クォータのある反対系（Opus 429 → `gemini-4-carbon-high`、Carbon 429 → 最新 `claude-opus-*-high`）へ切り替えて継続する。

※ **Human 明示指示＋商用 API キー時のみ（任意）**: ユーザーが「外部 `Fable` も入れて」等と明示した場合は、`ask_fable.py --human-authorized` を並列併用できます（API キー未設定・OAuth のみの場合は自動ブロック）。
※ **Mode C（メインが既に内蔵 Claude Opus）または `swarm` 非対応コンテキスト時**: `invoke_subagent(TypeName="planning-advisor", Role="Pre-Implementation Cross-Cutting Advisor", Model="inherit")`（親が Flash 時は `Model: "pro"`）を使用します。

---

### Step 2: 並列ブリーフ投入（Phase 1 独立助言）
- 標準既定の **Dual High** では、1ターンで `plan-opus-advisor` と `plan-carbon-advisor` の **2本を同時に `swarm(action="add", workspace="inherit", ...)`** で起動し、各 `brief` で `~/.gemini/config/plugins/multi-agent-kit/agents/planning-advisor.md` の `read_file` と Read-Only 独立回答（`@coordinator [done]`）を指示してターンを終了します。
- JSON ブリーフ全文テンプレートは [`references/brief-templates-and-autonomous.md`](./references/brief-templates-and-autonomous.md) を参照してください。

### Step 3: 収束（意見割れ時の Phase 2）とクリーンアップ
1. 起床後、`read_board(since=0)` で助言を取得します。
2. Opus と Carbon で `RETHINK` / `GO` が割れた場合のみ `#seq` を指して1回だけクロス確認し、一致時は即採用します。
3. 指摘 `file:line` を実コード照合（§3.4）して計画へ反映後、ワーカーを `swarm(action="kill", name="...")` で終了します。

---

## 4. Advisor 相談自走プロトコル（「Advisor と相談しながら進めて」依頼時・SSOT）

「Advisor と相談しながら進めて／レビューを受けてそのまま実装して」等の指示時は、途中 Ask を挟まず **推奨設定採用 → 指摘自律解消（最大2R） → 実装・検証・Tier 1+ 出口監査** まで完走し、最終報告に **「自律判断ログ（選択・根拠・巻き戻し方法）」** を記載します（優先順位: 明示 `/grill-me` ＞ Advisor 相談自走 ＞ `§0.3` 暗黙曖昧トリガ；`GEMINI.md §2.2` 安全境界・保護台帳は非緩和）。詳細な自走4規則は [`references/brief-templates-and-autonomous.md`](./references/brief-templates-and-autonomous.md) を参照してください。
