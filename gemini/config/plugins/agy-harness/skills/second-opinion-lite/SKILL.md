---
name: second-opinion-lite
description: Run zero-context-pollution Tier 1 diff or outbound message leak audit via single `second-opinion-lite` Flash subagent.
---

# Second Opinion Lite（コンテキスト汚染ゼロ・軽量1体監査）

メイン会話のコンテキストを汚さずに、実装差分（Tier 1 出口ゲート）または社外向け納品物・対外文面（`GEMINI.md §2.4` 社内固有情報漏洩クロスチェック）を高速監査する手順です。プロンプト正本（SSOT）は `~/.gemini/config/plugins/multi-agent-kit/agents/second-opinion-lite.md` にあります。

## 手順

1. **クリーンルーム入力の用意（思考経緯・言い訳は渡さない）**:
   - **コード実装差分の場合**: `agy-batch pack <changed_files...> --include-git-diff --out /tmp/so_bundle_<タスク名>.md`（Windows は `--out "%TEMP%\so_bundle_<タスク名>.md"`）で機密自動マスク済みバンドルを作成する（または対象ファイル絶対パス＋不変条件仕様のみを列挙）。
   - **社外提出物・対外文面（`§2.4`）の場合**: 「提出先・想定読者」と「対象文面/ファイルパス」のみを用意する。
2. **単一サブエージェント起動（1体のみ・3体多重起動はしない）**:
   - `invoke_subagent(TypeName="second-opinion-lite", Role="Clean-Room Second Opinion Auditor", Model="flash", Prompt="...")` を1体起動する。
3. **結果の反映**:
   - サブエージェントは自身の artifact ディレクトリへ詳細レポートを書き出し、親へは `CRITICAL: n件 / WARNING: m件` と `file://` パス（または `[CLEAN]` 1行）のみを返す。
   - `CRITICAL` は実コード・原文と照合（`§3.4`）のうえ修正し、修正後の再確認は最大1回までとする（単一ファイル25行未満の軽微手直しは再監査不要）。
