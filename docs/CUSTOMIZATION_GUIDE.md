# カスタマイズ・環境別運用ガイド (Customization & Compliance Guide)

他の PC や異なる開発環境へ導入した際のカスタマイズ方法、Phase-1.5 / Phase-2 Human Gate の設定、外部 API 利用時の規約保護設計、および各種環境変数をまとめています。

---

## 1. 標準の内蔵モデル完結運用 (`planning-advisor` / `ask-opus` / 2レーン監査) と外部 API ガード

本セットアップは **外部 CLI や API キーが一切なくても、Antigravity 内蔵モデルだけで 100% 動作** し、Anthropic / Google 双方の利用規約（ToS）を厳格に遵守する2段構成を採っています。

### ① 日常・標準運用（100% Antigravity 内蔵・世代自動追従）
- **計画前 (`planning-advisor`)**: `swarm(action="models", all=True)` から最新内蔵 **`Claude Opus (High)` × `Gemini 4 Carbon (High)`** を標準既定（Dual High）で並列召喚し、片系が 429 または残 `0%` のときは生存側 1 本へ自動縮退します（メインが既に内蔵 Claude の Mode C では内蔵 `planning-advisor` サブエージェントを使用）。
- **実装中 (`ask-opus`)**: 難所・3ストライク時に最新内蔵 `Claude Opus (High)` を動的選択して召喚します。
- **実装後 (`multi-agent-opinion` / `second-opinion-lite` / `carbon-verifier`)**:
  - **Lane 1（通常）**: `invoke_subagent`（常駐コア4体＋必要時のみ `references/reviewers/*.md` から `define_subagent` で動的ロードする専門20体）。
  - **Lane 2（節目・Mode D・異種ベンダー監査）**: `swarm(action="models")` で最新 Fast / Frontier / Cross-Vendor を動的解決する 2フェーズ独立査読パネル。

### ② 重要タスク限定の外部 API 呼び出し: `ask-fable`（Human 明示指示 ＋ 商用 API キー必須）
Anthropic の個人向け利用規約（Consumer Terms of Service）では、個人定額サブスクリプション（`claude.ai` Free/Pro/Max/Ultra の OAuth セッション）へ外部スクリプトから自動アクセスすることが禁止されています。そのため `ask_fable.py` / `exit_review.py` / `sonnet_inspect.py` には二重ロックが組み込まれています：
1. **Human 明示承認ロック（`--human-authorized` 必須）**: エージェントの自律判断による実行を禁止。
2. **商用 API 認証ロック ＆ 公式 `--bare` モード強制**: 環境変数または `~/.gemini/.env`（パーミッション `600` 推奨）に有効な商用 `ANTHROPIC_API_KEY`（または Bedrock / Vertex AI / Foundry 認証）が無い場合は `exit code 2`（`[BLOCKED_CONSUMER_OAUTH]`）で即遮断し、内蔵モデルへフォールバックします。

---

## 2. Human Gate（Phase-1.5 事前承認 / Phase-2 `ask_question`・文字承認自動通過 / Stop 強制 `ask_question` 確率検知）の設定

`agy-harness` v2.1 の Human Gate は4つの仕組みで動作します：

1. **Phase-1（通常時）**: ワークスペース外・保護対象・`git branch -D` 等の要注意操作を UI 確認で即停止させず、非ブロッキング `deny`（`[DEFER_HUMAN_GATE]`）でスキップ → 残りの作業・検証・出口監査を完遂 → ターン末尾の「Human Gate（手動確認・実行依頼）」（`pending_human_review`）へ集約提示し、対話メインでは1回だけ `ask_question` を出します。
2. **Stop Hook 強制 `ask_question` × `gemini-decision-1` 3バンド確率検知（`stop_selfreview.py`）**: 対話セッションで選択可能項目のみの `pending_human_review` をテキスト出力のみで終了しようとした場合、`gemini-decision-1`（直交 3 問 `noul`・実測 ~370ms）が高確信 Selectable と判定したら `decision: "continue"` で機械ブロックして `ask_question` 呼び出しを強制します（実機操作・ログイン・自由記述等の非選択待ちは高確信 `allow` で誤爆回避；API キー未設定・オフライン時は改善版決定論フォールバック；予算 `.stopdec1` ＆監査ログ `stop_hg_decisions.jsonl` は Phase-2 から完全分離）。
3. **Phase-2（同一ターン `ask_question` 承認 & 次ターン文字承認 — `gemini-decision-1`）**: 同一ターン内の `ask_question` でユーザーが承認を選択した直後の再実行、または次ターンでの文字承認返信のいずれも、`GEMINI_API_KEY` が設定されていれば **`gemini-decision-1`**（4問 `noul`・約 300〜500 ms）で承認・スコープ一致・非難読化・非壊滅的を判定して直接 `allow`（キー未設定時は `force_ask` フォールバック；同一ターンを従来どおり `force_ask` 橋渡しにしたい場合は `AGY_HUMAN_GATE_IN_TURN_MODE=force_ask`、完全 `deny` は `AGY_HUMAN_GATE_FALLBACK=deny`）。
4. **Phase-1.5（プロジェクト事前承認ポリシー台帳 — オプション）**: 特定プロジェクトで定常的に許可したい操作（例: マージ済み feature ブランチ・一時 worktree の片付け）をローカル台帳へ登録しておくと、1ターン目から `gemini-decision-1` がポリシーと照合して自動許可できます。

### ① `GEMINI_API_KEY` の設定（Phase-1.5 / Phase-2 有効化）
```bash
# ~/.gemini/.env に追記（絶対に Git コミットしない・chmod 600 推奨）
GEMINI_API_KEY="YOUR_GEMINI_API_KEY"
```

### ② Phase-1.5 信頼プロジェクトポリシー台帳の設定（任意）
`install.py` が配置するテンプレート `~/.gemini/config/trusted_project_policies.example.json` をコピーして編集します：

```bash
cp ~/.gemini/config/trusted_project_policies.example.json ~/.gemini/config/trusted_project_policies.json
chmod 600 ~/.gemini/config/trusted_project_policies.json
```

- `workspace_root` にプロジェクトの絶対パス、`allow_categories` に許可カテゴリ（`rm`, `git_discard`, `delete_file` の部分集合）、`policy_text` に許可・禁止境界を記述し、`enabled: true` に設定します。
- プロジェクト内のルールファイルを SHA-256 ハッシュ固定で参照させたい場合は、以下のヘルパーでハッシュを取得できます：
  ```bash
  python3 ~/.gemini/config/plugins/agy-harness/scripts/_human_gate_decision.py --hash /path/to/repo/GEMINI.md
  ```
- **改ざん防御**: `trusted_project_policies.json` 自体の編集・削除・コマンド改変は `guard_file_edits.py` / `guard_commands.py` によりエージェントからの自律実行が常に拒否されます（`staging`/`prod` デプロイ、`git push --force`、壊滅的レッドラインも台帳記載に関わらず常にバイパス不能）。
- **監査ログ**: 判定ログ（API キー非出力）は `~/.local/state/agy-harness/human_gate_decisions.jsonl` に記録されます。

---

## 3. 無人実行・バッチジョブ向けの `ask-question-guard` カスタマイズ

`agy-harness` v2.1 の `guard_ask_question.py` は以下を自動遮断します：
- 環境変数 `AGY_UNATTENDED=1`
- `USER_INPUT` を持たない Subagent / Swarm ワーカー
- プロンプト先頭が `[AGY_UNATTENDED_JOB ...]` で始まる定期実行ジョブ

独自の定期ジョブヘッダを追加遮断したい場合は、環境変数 **`AGY_UNATTENDED_PROMPT_PATTERNS`** に正規表現を `||` または改行区切りで設定できます：
```bash
export AGY_UNATTENDED_PROMPT_PATTERNS='^\s*\[NIGHTLY_REPORT\]||^\s*\[CRON_CHECK\]'
```

---

## 4. ブラウザ操作環境（内蔵 `browser` vs 外部 `cdp-relay`）

- Chrome / Edge 144 以降では MCP の `chrome_devtools` / `edge_devtools` 直結が承認ダイアログでデッドロックするため、`GEMINI.md §2.3` で使用を禁止しています。
- **ローカル・認証不要 UI（`localhost` / `127.0.0.1`）**: Antigravity 標準内蔵の **`browser` サブエージェント**（または Playwright）を使用します。
- **認証必須・ログイン済み外部ブラウザ**: 別途公開している独立リポジトリ **[Haratakeshi/cdp-relay](https://github.com/Haratakeshi/cdp-relay)**（MV3 拡張機能 ＋ ローカル中継サーバー）を導入すると、普段使いのログイン済みプロファイルをデッドロックなしで安全操作できます（詳細は [docs/REFERENCE_ARCHITECTURE.md](./REFERENCE_ARCHITECTURE.md) 参照）。

---

## 5. ルール予算と編集時の鉄則（単体 `< 24KB` ＆ 常駐合計 `< 20KB`）

Antigravity のルールファイルには **1ファイルあたり 24,000 バイト上限** があるだけでなく、常駐ルール全体の合計が大きすぎると **`defaultRulesBudget`（約 20,000 トークン）を超過して最上位の `~/.gemini/GEMINI.md` がシステムプロンプトから自動追放** されます。

- 特定領域の手順やチェックリストは常駐 `GEMINI.md` / `AGENTS.md` に追記せず、**`trigger: model_decision` 付き条件発火ルール** または **`skills/<name>/SKILL.md` / `references/*.md`** へ切り出してください。
- 編集後は必ずサイズを確認してください：
  ```bash
  wc -c ~/.gemini/GEMINI.md ~/.gemini/config/plugins/agy-harness/rules/AGENTS.md ~/.gemini/config/plugins/claude-orchestrator-kit/rules/AGENTS.md
  # リポジトリ側で編集した場合の一括検証（単体 < 24KB & 常駐合計 < 20KB を自動検査）:
  python3 scripts/verify.py
  ```

---

## 6. 個別フック・信頼ドメイン・環境変数のチューニング一覧

| 設定 / 環境変数 | 役割 |
|---|---|
| `~/.gemini/config/allowed_domains.local.txt` | `guard_urls.py` のユーザー固有許可ドメイン（`allowed_domains.local.example.txt` をコピーして作成・1行1ドメイン・`install.py` 非上書き）。 |
| `AGY_HUMAN_GATE_FALLBACK=deny` | `GEMINI_API_KEY` 未設定時の Phase-2 フォールバックを `force_ask` から完全 `deny` へ切替。 |
| `AGY_HUMAN_GATE_IN_TURN_MODE=force_ask` | 同一ターン `ask_question` 承認後の挙動を `decision1` 自動通過（既定）から 1 クリック `force_ask`（または `deny`）へ切替。 |
| `AGY_DISABLE_STOP_DECISION1=1` | `stop_selfreview.py` の `gemini-decision-1` 確率判定を無効化し、決定論フォールバックのみを使用。 |
| `AGY_SKIP_STOP_MARKER_GATE=1` | `stop_selfreview.py` の完了マーカー引き止めのみスキップ（未追跡バイナリストーム検知は維持）。 |
| `AGY_SKIP_SPLIT_BRAIN_GUARD=1` | `session_context.py` の複数 Hub 同時稼働警告を抑止。 |
| `AGY_STATE_TTL_DAYS=14` | `~/.local/state/agy-harness/` 配下のフック状態ファイル GC 保持日数（既定 14 日）。 |
| `hooks.json` 内 `"enabled": false` | プラグイン全体を維持したまま個別の Hook（例: `"completion-gate"`, `"ask-question-guard"`, `"process-review-gate"`）だけを一時無効化。 |
