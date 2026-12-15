# planning-advisor ブリーフテンプレート & Advisor 相談自走プロトコル詳細

## 1. Dual High 並列ブリーフ投入テンプレート（Step 2 JSON）

標準既定の **Dual High** では、1ターンで `plan-opus-advisor` と `plan-carbon-advisor` の **2 本を同時に `swarm(action="add", ...)`** で起動し、**そのターンは他のボードツールを呼ばずに終了**して返信を待ちます（同一会話で名前が `kill` 済みの場合は `plan-opus-advisor-2` / `plan-carbon-advisor-2` のように連番）。片系が `0%` のときのみ生存側 1 本を起動します。

```json
[
  {
    "action": "add",
    "name": "plan-opus-advisor",
    "model": "<Step 1 で動的選択した最新 claude-opus-*-high>",
    "workspace": "inherit",
    "brief": "あなたは計画時点の横断設計アドバイザー（Read-Only）です。最初に理念 SSOT ファイル `~/.gemini/config/plugins/multi-agent-kit/agents/planning-advisor.md` を read_file で読み込み、その制約・横断チェック6軸・探索予算・5セクション簡潔フォーマットを厳守してください。\n\n- 製品コード編集・実行コマンド・ボード上の他メンバーへの追随は禁止です。\n- 完了時は `@coordinator [done]` を先頭に付けて1投稿のみ返してください（追加ヘルパーは起動しないこと）。\n\n【達成ゴール】\n<この実装で実現したいこと・非ゴール>\n\n【主担当の初期調査・実装計画ドラフト】\n<方針・変更予定概要>\n\n【参照対象ファイル・横断接続先（実コードを確認すること）】\n<対象ファイル・呼び出し元・契約・設定ファイルの絶対パス一覧>\n\n【守るべき不変条件・制約】\n<後方互換・データ移行・SLA・運用規約>"
  },
  {
    "action": "add",
    "name": "plan-carbon-advisor",
    "model": "<Step 1 で動的選択した最新 gemini-4-carbon-high>",
    "workspace": "inherit",
    "brief": "あなたは計画時点の横断設計アドバイザー（Read-Only・メタ認知/構造精読担当）です。最初に理念 SSOT ファイル `~/.gemini/config/plugins/multi-agent-kit/agents/planning-advisor.md` を read_file で読み込み、その制約・横断チェック6軸・探索予算・5セクション簡潔フォーマットを厳守してください。\n\n- 製品コード編集・実行コマンド・ボード上の他メンバーへの追随は禁止です。\n- 完了時は `@coordinator [done]` を先頭に付けて1投稿のみ返してください（追加ヘルパーは起動しないこと）。\n\n【達成ゴール】...\n【主担当の初期調査・実装計画ドラフト】...\n【参照対象ファイル・横断接続先】...\n【守るべき不変条件・制約】..."
  }
]
```

---

## 2. Advisor 相談自走プロトコル詳細（§4 SSOT）

ユーザーから「Advisor と相談しながら進めて／組み込んで」「レビューを受けて課題解消したらそのまま実装して」等の指示を受けた場合は、**方針・細部の途中 Ask を挟まず推奨設定でゴール（実装・検証・Tier 1+ 出口監査）まで一気通貫で完走**します。

1. **優先順位（`GEMINI.md §0.3` と整合）**:
   - **明示的 `/grill-me`・`/grilling` ＞ Advisor 相談自走指示 ＞ `§0.3` 暗黙の曖昧トリガ**。
   - 自走中は `§0.3` の暗黙曖昧トリガで人間へ Ask する代わりに **Advisor へ相談して推奨設計へ収束**させます（例外: ゴール自体が不明で着手不能な場合のみ冒頭に 1 回だけ `ask_question`）。
2. **冒頭チェックと推奨既定の自動採用**:
   - 冒頭で `§0.3` の前提検証（目的・確認済み事実・完了条件）を 1 回出力します。
   - `planning-advisor` の `【着手前確認事項】` や軽微な設計分岐は人間へ横流しせず、**推奨設定（ローカル `~/.gemini/` 先行反映・最小変更 SSOT・安全側フォールバック・Advisor 推奨案）**で自律採用し、採用した決定は最終報告の **「自律判断ログ（選択・根拠・巻き戻し方法）」** に記録します。
3. **Advisor 指摘の自律解消（最大 2 ラウンド）**:
   - Advisor の指摘は必ず `file:line` の一次コード・実測事実で照合してから修正・計画反映し、1 指摘あたり最大 2 ラウンドで収束させます（Dual 割れ時は Step 3 の 1 回突合のみ）。
   - `RETHINK` かつ前提崩壊など推奨既定では吸収不能な場合のみ `ask_question` で人間確認へ切り替え、未解消の検証仮定は `status: unverified` として開示します。
4. **安全境界・ローカル先行反映・出口監査の不変条件**:
   - `GEMINI.md §2.2` の非緩和項目（`staging`/`prod` デプロイ、`git push --force`、復旧困難破壊操作、外部送信・課金・権限変更）および `[DEFER_HUMAN_GATE]` は緩和しません。スキップして達成可能な実装・テスト・出口監査を完走した上で、ターン末尾の 1 回に集約して `pending_human_review` ＋ `ask_question`（対話時）へ送ります。
   - ガード・フック・ルール変更をローカル先反映する場合は、**変更前バックアップ・既存/新規テスト通過・セキュリティ観点の Tier 1+ 出口監査（`carbon-verifier` 等。Advisor は出口監査を代替しない）・差分報告**を必須とします（`trusted_project_policies.json` 等の保護台帳は自律改変禁止のまま維持）。
   - 実装途中の同期相談で Stop ゲートのターン境界（`USER_INPUT`）を乱さない設計が望ましい場面では、`invoke_subagent` 経由を優先できます。
