---
trigger: model_decision
description: "Multi-agent clean-room audit independence (§3), Tier 0-3 review scaling, Mode D holistic review, Swarm dynamic model panel, and visual verification loop. Apply when running code/design reviews, exit audits, multi-agent-opinion, or visual screenshot verification."
---

# Multi-Agent Subagent Orchestration & Audit Rules (§3)

詳細手順は `~/.gemini/config/plugins/multi-agent-kit/skills/multi-agent-opinion/SKILL.md` を SSOT とする。サブエージェント生ログは親コンテキストへ展開せずアーティファクトへ出力する。

## 3. Audit Independence

- **3.1 内蔵独立監査の標準化と外部 API 利用規約ガード**: 通常運用では Antigravity 内蔵サブエージェント（`carbon-verifier` / `mindfulness-inspector` / `second-opinion-lite` / `ask-opus` 内蔵の最新 Claude Opus High 動的選択）および `swarm` 動的モデル解決パネルで独立検証を完遂する。外部 Claude CLI スクリプト（`exit_review.py` / `sonnet_inspect.py` / `ask_fable.py`）は **Human が明示指示（`--human-authorized`）し、かつ商用 `ANTHROPIC_API_KEY`（または Bedrock/Vertex/Foundry）が設定されている場合のみ `--bare` モードで実行**し、個人サブスクリプション OAuth（`claude.ai`）環境や未導入時は `status: external_review_unavailable` で遮断して内蔵サブエージェントへ自動フォールバックする。
- **3.2 検査対象の忠実評価**: 指定対象ファイルの実内容を基準に判定し、fixture・類似ファイルは補助資料として区別する。
- **3.3 ラウンド上限と併用**: 自動 second-opinion は通常最大2ラウンド、重要変更（認証・決済・データ破壊・状態遷移・非同期排他）は最大3ラウンド（3-Strike PDCA）。上限到達後も未収束なら `pending_human_review` で人間へ引き渡す。併用時の重複排除・採否判断は親が担う。
- **3.4 クリーンルーム規律**:
  - **入力隔離**: レビュアーには「機密マスク済み Git 差分/対象コード」と「不変条件仕様（Invariants Spec / docs / API契約）」のみを渡し、作成側の思考経緯・言い訳を含めない。
  - **ゼロバイアス照合**: 指摘は実コード（`file:line`）・一次仕様と照合し、`CONFIRMED / REJECTED / UNVERIFIED` を判定・記録する。
- **3.5 リスク・速度比例の4段階レビュー（Tiered Review Scaling & Exit Gate）**:
  - **Tier 0（軽微変更のみ即時完了）**: ドキュメント・設定値・文言/CSS微調整・テスト/型定義のみ、または**単一コードファイルかつ追加・変更 `25行未満` の自明な微修正（かつ `flash-implementer` 等の実装委譲なし）**に限り、メイン自身の差分・テスト確認（§0.5 セルフレビュー）のみで即時完了とする（自動サブエージェント起動なし）（※ただし客先・関連会社・協力会社・公開先への社外向け納品物・文面・メールは Tier 0 除外。`GEMINI.md §2.4` に従い `second-opinion-lite` で軽量クロスチェックを実施）。
  - **Tier 1（通常実装・委譲後の必須出口ゲート / 明示依頼時）**: ①**`flash-implementer` 等に実装を委譲した場合**、②**プロダクトコードのロジック変更（コード変更 `2ファイル以上` または 追加・変更 `25行以上`）**を行った場合、または ③**社外向け納品物・文面・メールの提出/送信前（`GEMINI.md §2.4`、フック非強制の行動規範・`second-opinion-lite` 軽量1体で社内固有情報クロスチェック）**は、完了報告/提出前に必ずクリーンルーム反証レビューを実行する。通常ロジックは高速な `second-opinion-lite`（Flash並列読取・1〜2分）、複雑な状態遷移・認証・決済・不変条件・視覚判定・リリース直前は `carbon-verifier`（`Model: "inherit"`, バッチ監査・12往復上限）を使い分け、親には数行の要約のみ返す（監査後の軽微手直し［単一ファイル25行未満・空 `catch` なし］は再監査不要）。
  - **Tier 2（選択的ピッキング監査 / 標準 `multi-agent-opinion`）**: 変更の性質に直結する専門レビュアー **2〜6体を選択的に並列起動**（無関係領域はスキップ；常駐コア4体以外は `~/.gemini/config/plugins/multi-agent-kit/skills/multi-agent-opinion/references/reviewers/*.md` を読み `define_subagent` で動的生成）する。
  - **Mode D（プロダクト閉ループ総合反証）**: 大型アップデートや出荷前に、Diff 単体ではなくシステム背骨ファイル（設計仕様・カタログ・状態遷移・UI導線・耐障害）を横断対象とし、直交する専門役（およびプロジェクト固有ドメイン監査エージェント導入時はそれらも併用）＋必要に応じ `swarm(action="models")` で動的選択した最新内蔵 Claude Opus (High) 統合反証 ＋ `mindfulness-inspector`（実コードとのゼロバイアス照合）で多面反証を Antigravity 単体で完結させる。
  - **Swarm 動的モデル解決パネル（節目・異種ベンダー監査レーン）**: 最新モデルの明示指名や Gemini × Claude 複眼監査が必要な場合は、`~/.gemini/config/plugins/multi-agent-kit/skills/multi-agent-opinion/SKILL.md` §4 に従い `swarm(action="models")` で最新 Fast/Frontier/Claude モデルを動的割当し、`~/.gemini/config/plugins/multi-agent-kit/agents/*.md` および `~/.gemini/config/plugins/multi-agent-kit/skills/multi-agent-opinion/references/reviewers/*.md` 理念 SSOT で Read-Only の2フェーズ独立査読（`workspace: "inherit"`、完了即 `kill`）を実行する。
  - **計画時点の横断設計 Advisor（着手前・任意）**: 複数モジュール・契約変更・不可逆改修の着手前には、スキル `planning-advisor`（`agents/planning-advisor.md` SSOT）により Swarm で最新内蔵 `claude-opus-*-high` × `gemini-4-carbon-high`（`name: "plan-opus-advisor"` / `"plan-carbon-advisor"`、標準 Dual 並列・片系 429/残 `0%` 時のみ生存側 1 本へ縮退）から短尺の横断設計助言を取得可（`plan-*-advisor` は事前相談専用であり、実装後の Tier 1+ 出口反証ゲートを代替しない）。
  - **Tier 3（リリース前全件監査・明示依頼・§0.2 3ストライク Mode B）**: 全専門レビュアー ＋ Stage 2 全3体のフルパイプラインを起動。
  - 静的チェック（`process-review-gate` 等）は `// fallback:ok` 等の意図的注釈を許容する。
- **3.6 視覚的検証の独立監査**: 画面・UI変更時はスクリーンショットを撮影し `visual-verification-loop` スキルに従い客観検証（Mode A の最終目視合否はメイン［Neon / Carbon 等］自身または `carbon-verifier`）。1項目でも崩れ・欠損・不整合があれば `CRITICAL` として最大3ラウンド修正・再撮影する。
