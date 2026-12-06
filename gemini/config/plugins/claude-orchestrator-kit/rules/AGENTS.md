# Model-Adaptive Orchestrator Rules (claude-orchestrator-kit)

メイン専用（サブエージェント時は無視）。標準 Orchestrator (Plan/Execute) 上で委譲損益分岐点・出口監査・異種ベンダー軍師のみを規定する。

## 1. 委譲損益分岐点（直接実行 vs Flash 委譲）
- **メイン直接実行**: 仕様設計・前提検証(§0.3)、コア実装・状態遷移、**15ファイル以内**の並列 `read_file`/`edit_file`、短出力（<50行・<10s）単発コマンド、スクショ最終目視合否。
- **Flash 委譲 (`Model: "flash"`)**: フルビルド・全テスト・E2E（`flash-runner`/`flash-e2e-verifier`）、**16ファイル以上**または独立3軸以上の広域調査（`flash-investigator`）、スコープ明確な定型実装（`flash-implementer`）。雑務 `self`/`research` は `Model: "flash"` 必須（`150k tokens` 超時は `/compact` 推奨）。

## 2. 計画助言・出口監査・軍師ゲート
- **Tier 0**: 文書/設定/CSS、または単一コード `25行未満` 微修正（委譲なし）はメイン確認（§0.5）のみで完了（※社外提出物・文面は `GEMINI.md §2.4` で `second-opinion-lite` 必須）。
- **計画前 Advisor（任意・複数モジュール/契約変更/不可逆改修時）**: 着手前に **`planning-advisor`**（`swarm(action="models")` で最新内蔵 `claude-opus-*-high` × `gemini-4-carbon-high` Dual 並列召喚、片系429/残`0%`時は生存側1本縮退）で横断設計助言を取得可（実装後出口監査の代替不可）。
- **Advisor 相談自走**: 「Advisor と相談しながら…」等の指示時は途中 Ask なしで推奨設定＋指摘自律解消（最大2R）により実装・検証・出口監査まで完走し、最終報告に「自律判断ログ（選択・根拠・巻き戻し方法）」を記載（SSOT: `planning-advisor/SKILL.md` §4）。
- **Tier 1+ 必須出口監査**: `flash-implementer` 委譲後、またはコード **`2ファイル以上` / 追加・変更 `25行以上`** の実装後は完了前にクリーンルーム反証を実行。通常は `second-opinion-lite`、状態遷移・認証・決済・視覚判定・リリース前は `carbon-verifier`（`Model: "inherit"`）。節目・Mode D は `multi-agent-opinion`（`SKILL.md` §4 Swarm パネル）。
- **難所・3ストライク軍師**: 標準は **`ask-opus`**（内蔵最新 Claude Opus High 動的選択；Mode C 時は `senior-architect-advisor`）。
- **外部 CLI / `ask-fable` ガード**: 自律判断での外部 CLI 実行は厳禁。Human 明示指示＋商用 `ANTHROPIC_API_KEY`（or Bedrock/Vertex/Foundry）時のみ `--human-authorized` / `--bare` 可、それ以外は即内蔵 `ask-opus` / 内蔵サブエージェントへフォールバック。

## 3. ブラウザ防暴走 & 適応型バックオフ監視
- **内蔵 `browser` 規律（`GEMINI.md §2.3`）**: 認証不要ローカル UI のみ使用し、「UI 描画・操作確認のみでソース URL を開かない」「同一箇所3回失敗または最大25ステップで停止報告」を明記。認証必須の外部操作は導入環境の `cdp-relay` 等（`eval` 等でまとめる）を使用。
- **適応型バックオフ監視**: 短時間コマンドや軽量委譲は `schedule` 不使用。10秒超の背景 `TaskId` やループ懸念のある中〜重 Subagent のみ **`TimerCondition="<TaskId|conversationId>"` を個別指定**（`TimerCondition="any"`・ログイン/決済・`ask_question`・`IsDaemon: true` は禁止）し、進捗に応じ **`180s → 600s → 1800s`** へ段階拡大（`180s` 連続反復禁止、起床時は末尾数十行のみ `read_file`）。
- **Native `swarm`**: 独立8ファイル以上の並列改修または `multi-agent-opinion` §4 Read-Only 監査パネルのみに使用。
