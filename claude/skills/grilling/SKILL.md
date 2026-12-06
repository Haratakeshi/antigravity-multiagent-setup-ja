---
name: grilling
description: Risk-scaled adaptive requirement alignment workflow (/grill-me, /grilling) with 3 tiers (Lite 4-step default, Standard 6-step, Deep 9-step) for fast, low-quota alignment without sacrificing precision.
---

# Grill-Me (Grilling): リスク比例・3段階 適応型アラインメント (`/grill-me`, `/grilling`)

ユーザーが `/grill-me` または `/grilling` を指定した際、または曖昧・複合的な要件のすり合わせを行う際は、場当たり的な小出し質問ループおよび一律9ステップの過剰コストを避け、変更規模と不可逆リスクに応じて以下 **3 段階（Tier S / M / L）** を選択して実行してください。

着手時の最初の出力に、必ず 1 行だけ判定理由を宣言してください：
`Grilling Mode: <Lite (4 steps) | Standard (6 steps) | Deep (9 steps)> — <1行理由>`
（明示オーバーライド：`/grill-me lite`・`/grilling lite` → **Tier S**、`/grill-me deep`・`/grilling deep` → **Tier L**）

---

## 0. 不変ガード（全ティア共通・絶対厳守）

1. **ゴール未合意のまま細部 TODO に飛びつかない**。
2. **「浅い調査 → 1問Ask → 浅い調査 → 1問Ask」の場当たり小出しループ禁止**（1 ラウンド内の論点は `AskUserQuestion` 配列へ集約）。
3. **1 項目 1 Ask 厳守**：異なるセクションや独立設計判断を 1 問に混ぜない（1 要素＝1 論点）。
4. **選択肢の先頭は `(Recommended)`＋根拠**、コードや仕様書を読めば判明する事実は絶対に質問しない。
5. **実装後の出口監査は弱めない**：事前フローを軽量化しても、実装完了後の独立レビューは必ず実施する。

---

## 1. ティア選定マトリクス

| Tier | ステップ数 | 適用対象 | Ask 上限 | 事前レビュー上限 |
|---|---|---|---|---|
| **Tier S: Lite** *(既定・軽量)* | **4 Steps** | 局所バグ修正、数値調整、既存設計内の追加、範囲が明確な中小規模タスク | **最大 1 回**（明確なら 0 回） | **0 体**（契約/スキーマ曖昧時のみ軽量1体） |
| **Tier M: Standard** | **6 Steps** | 複数モジュール改修、UI/UX 再構築、中程度の曖昧性 | **最大 2 回**（②方針 + 必要時④境界値） | 並列調査 + 統合反証 1 ラウンド |
| **Tier L: Deep** | **9 Steps** | 大規模グリーンフィールド設計、DB/セーブ不可逆マイグレーション、契約破壊を伴う刷新、明示 `/grilling deep` | **最大 3 回** | 多軸調査 + Step 6/8 反証（必要に応じ `/advisor` 併用） |

---

## 2. Tier S: Lite Grilling（4 Steps — 既定）
1. **Step 1 — 単発並列初期調査**: 現行コード・不変条件・仕様を並列読取で確認。
2. **Step 2 — 統合 Ask（最大 1 回）**: ゴール再確認と実質的な設計分岐（最大 2〜4 論点）を `1論点1Ask`・`(Recommended)` 先頭でまとめて確認。明白なら省略。
3. **Step 3 — 簡潔 Plan**: 変更対象 `file:line`・不変条件・検証コマンドを整理（高リスク契約変更時のみ事前反証1回）。
4. **Step 4 — 実装・検証・独立レビュー**（明示 GO 待機指示時は Step 3 で停止）。

## 3. Tier M: Standard Grilling（6 Steps）
1. **Step 1 — 初期並列調査** / 2. **Step 2 — Ask ①（ゴール＋領域別方針、`1論点1Ask`）** / 3. **Step 3 — 標的調査＋統合軽量反証（1ラウンド）** / 4. **Step 4 — Ask ②（反証で露出した残論点のみ）** / 5. **Step 5 — Plan 確定** / 6. **Step 6 — 実装・検証・独立レビュー**。

## 4. Tier L: Deep Grilling（9 Steps — フル版）
1. **Step 1: 初期調査** → 2. **Step 2: Ask ① ゴール合意** → 3. **Step 3: 多軸並列調査** → 4. **Step 4: Ask ② 領域別基本方針 (`1項目1Ask`)** → 5. **Step 5: 詳細 `file:line` 調査** → 6. **Step 6: 調査結果の独立反証レビュー** → 7. **Step 7: Ask ③ TODO詳細数値・境界値 (`1項目1Ask`)** → 8. **Step 8: Plan 策定＆反証レビュー** → 9. **Step 9: 実装開始**。
