---
name: grill-me
description: Risk-scaled adaptive requirement alignment workflow (/grill-me, /grilling) with 3 tiers (Lite 4-step default, Standard 6-step, Deep 9-step) for fast, low-quota alignment without sacrificing precision.
---

# Grill-Me: リスク比例・3段階 適応型アラインメント (`/grill-me`, `/grilling`)

ユーザーが `/grill-me`（`<GRILL_ME>`）または `/grilling` を指定した際、または曖昧・複合的な要件のすり合わせを行う際は、内蔵 `<GRILL_ME>` の小出しループおよび**一律9ステップの過剰コスト・クォータ浪費を避け**、変更規模と不可逆リスクに応じて以下 **3 段階（Tier S / M / L）** を選択して実行してください（`~/.gemini/config/skills/grilling/SKILL.md` は本ファイルのエイリアスです）。

着手時の最初の出力に、必ず 1 行だけ判定理由を宣言してください：
`Grilling Mode: <Lite (4 steps) | Standard (6 steps) | Deep (9 steps)> — <1行理由>`
（明示オーバーライド：`/grill-me lite`・`/grilling lite` → **Tier S**、`/grill-me deep`・`/grilling deep` → **Tier L**）

---

## 0. 不変ガード（全ティア共通・絶対厳守）

1. **ゴール未合意のまま細部 TODO に飛びつかない**。
2. **「浅い調査 → 1問Ask → 浅い調査 → 1問Ask」の場当たり小出しループ禁止**（1 ラウンド内の論点は `ask_question` 配列へ集約）。
3. **1 項目 1 Ask 厳守**：異なるセクションや独立設計判断を 1 問に混ぜない（`questions` 配列の 1 要素＝1 論点）。
4. **選択肢の先頭は `(Recommended)`＋根拠**、コードや仕様書を読めば判明する事実は絶対に質問しない。
5. **実装後の出口監査は弱めない**：事前フローを軽量化しても、実装完了後の **Tier 1+ 出口監査（`second-opinion-lite` / `carbon-verifier`）は規定通り必ず実施**する。

---

## 1. ティア選定マトリクス

| Tier | ステップ数 | 適用対象 | Ask 上限 | 事前サブエージェント上限 |
|---|---|---|---|---|
| **Tier S: Lite** *(既定・軽量)* | **4 Steps** | 局所バグ修正、難易度/数値調整、既存設計内の追加、範囲が明確な中小規模タスク | **最大 1 回**（明確なら 0 回でスキップ） | **0 体**（契約/スキーマ曖昧時のみ `second-opinion-lite` 1 体） |
| **Tier M: Standard** | **6 Steps** | 複数モジュール改修、UI/UX 再構築、中程度の曖昧性 | **最大 2 回**（②方針 + 必要時④境界値） | 調査 `0〜2` 体 + **統合反証 1 体**（`second-opinion-lite`） |
| **Tier L: Deep** | **9 Steps** | 大規模グリーンフィールド設計、DB/セーブ不可逆マイグレーション、契約破壊を伴う刷新、明示 `/grill-me deep` | **最大 3 回** | 多軸調査 + Step 6/8 反証（必要に応じ `planning-advisor`） |

---

## 2. Tier S: Lite Grilling（4 Steps — 既定・低クォータ）

1. **Step 1 — 単発並列初期調査**: メイン自身が `read_file` 並列バッチ（15 ファイル以内、サブエージェント起動なし）で現行コード・不変条件・仕様を確認する。
2. **Step 2 — 統合 Ask（最大 1 回・実質分岐のみ）**: ゴール再確認と設計上の実質分岐（最大 2〜4 論点）を **1 回の `ask_question` 配列**（`1論点1Ask`・`(Recommended)` 先頭）にまとめて確認する。ゴールと仕様が明白なら Ask 自体を省略する。
3. **Step 3 — 簡潔 Plan（＋必要時のみ事前 1 体チェック）**: 変更対象 `file:line`・不変条件・検証コマンドを整理する。可逆な小〜中規模変更では事前反証サブエージェントを省き（実装後 `second-opinion-lite` 等へ集約）、外部契約・スキーマ不整合リスクが高い場合のみ `second-opinion-lite` を 1 体だけ事前起動する。
4. **Step 4 — 実装・検証・出口監査**: Plan に従い実装・テストを実行し、規定の Tier 1+ 出口監査を通す（※ユーザーから明示的な GO 待機指示がある場合のみ Step 3 で停止）。

---

## 3. Tier M: Standard Grilling（6 Steps）

1. **Step 1 — 初期並列調査**: `read_file` 並列（16 ファイル超の時のみ `flash-investigator` 最大 2 軸）で関連モジュール・テスト・仕様を把握。
2. **Step 2 — Ask ①（ゴール ＋ セクション別方針）**: 合意すべきゴールと各領域の方針を 1 回の `ask_question` 配列（`1論点1Ask`）で確定する。
3. **Step 3 — 標的調査 ＋ 統合軽量反証（1 ラウンド）**: `file:line` 特定後、`second-opinion-lite` 1 体で「既存機能の見落とし・呼び出し元漏れ・不変条件衝突」を検証する（旧 Step 6 と Step 8 の重複事前監査を 1 回へ統合）。
4. **Step 4 — Ask ②（条件付き・残論点のみ）**: 反証で露出した未決の数値・境界値・文言のみを `ask_question` で確認する（残論点 0 件なら即スキップ）。
5. **Step 5 — Plan 確定**: `implementation_plan.md` または実装手順を確定する（複数モジュール不可逆変更時のみ `planning-advisor` を併用可）。
6. **Step 6 — 実装・検証・出口監査**。

---

## 4. Tier L: Deep Grilling（9 Steps — フル版）

大規模・不可逆設計または `/grill-me deep` 指定時のみ実行する：
1. **Step 1: 初期調査**（全体像・仕様書把握）
2. **Step 2: Ask ① — ゴール再確認とスコープ合意**（合意まで各論へ進まない）
3. **Step 3: 多軸並列調査**（`flash-investigator` 等を直交軸で並列起動）
4. **Step 4: Ask ② — 領域別基本方針のすり合わせ**（`1項目1Ask`）
5. **Step 5: 詳細 `file:line` 調査**
6. **Step 6: 調査結果の独立反証レビュー**（`second-opinion-lite` / `carbon-verifier`）
7. **Step 7: Ask ③ — TODO 確定用の数値・境界条件 Ask**（`1項目1Ask`）
8. **Step 8: Ask 反映後の Plan 策定 ＆ 反証レビュー**（`planning-advisor` / `carbon-verifier`）
9. **Step 9: 実装開始**（または明示待機時は GO 待ち）
