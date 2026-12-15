# Antigravity 実運用リファレンス事例集 (Reference Architecture & Inventory)

本ドキュメントは、汎用コア（`install.py` でそのまま導入できる4プラグイン＋4スキル＋コマンド）の上に、実際の日常開発・複数プロジェクト運用でどのような拡張エコシステムを構築・運用しているかを **「ひとつの参考事例（Reference Blueprint）」** として棚卸し・体系化したものです。

> [!NOTE]
> 本ドキュメント内の構成は、汎用的に応用できる設計パターン・ノウハウのみを抽出し、固有の個人設定・プロジェクト名・認証情報は完全に除外しています。自身の環境に合わせて必要なパターンだけを取捨選択して取り入れてください。

---

## 0. 棚卸し全体マップ：4層分離の原則

Antigravity を長期間使い込むほど、ルール・プラグイン・スキル・自動化スクリプトが増殖します。すべてを1つのリポジトリや常駐領域へ詰め込むと「ルール予算超過」「ツール肥大による推論劣化」「公開設定への機密混入」が必ず起きます。

現行運用では全アセットを次の **4層** に厳格に分離しています：

| 層 | 配置・管理場所 | 役割・基準 | 代表アセット |
|---|---|---|---|
| **Layer 1: 汎用コア（本リポジトリ配布）** | `~/.gemini/GEMINI.md` + コア4プラグイン + 4スキル + `/antigravity-setup` | どのマシン・どの案件でも土台として必ず効かせたい推論規律・機械的ガードレール・監査パイプライン | `agy-harness`, `multi-agent-kit`, `multi-axis-investigation-kit`, `claude-orchestrator-kit`, `grill-me`, `process-review-gate.mjs` |
| **Layer 2: 独立 OSS 連携** | 外部リポジトリ・独立導入 | 外部バイナリ・ブラウザ拡張・LaunchAgent 等を伴い、独立したライフサイクルで管理すべき汎用インフラ | [Haratakeshi/cdp-relay](https://github.com/Haratakeshi/cdp-relay)（ログイン済み Chrome/Edge 中継）、`gemini-api` CLI |
| **Layer 3: ドメイン・運用拡張（自作パターン）** | 必要なマシン・プロジェクトへ任意追加 | ゲーム開発・QA・リモート操作・クロスプロジェクト連携など、特定ワークフローを加速する仕組み | カルチャー駆動開発プラグイン、クリーンルームプレイテスト Swarm、Session Bus、Action Inbox、Webhook 通知フック |
| **Layer 4: 個人・業務固有（完全非公開）** | ローカル専用プラグイン / `.local` 設定 / `.env` | 固有の文体・CS対応テンプレート・顧客/案件ドメイン・実運用ポリシー台帳・API キー | 業務文体プラグイン、CS返信スキル、`trusted_project_policies.json`, `allowed_domains.local.txt`, 社外通知先 |

---

## 1. コンテキスト予算設計：`defaultRulesBudget` 超過と `GEMINI.md` 追放の対策事例

### 起きた問題（実測）
ルールやプラグインを増やし続けた結果、ある時点で以下が同時発生しました：
- 常駐ルールが **9本・合計 62,130 bytes** へ肥大化し、Antigravity の `defaultRulesBudget`（約 20,000 トークン）を超過。最上位の `~/.gemini/GEMINI.md`（当時 17KB）がシステムプロンプトから自動追放（単なるパス参照へ降格）されていた。
- 常駐カスタム Subagent が **40体**、スキルが **58個** へ膨張し、毎ターンのツール/エージェント定義トークンを圧迫。
- `PreInvocation` フックで毎ターン Python が起動し、レスポンス遅延が蓄積。
- 死蔵した Sidecar や重複 `allow` 権限ルールが設定ファイルに滞留。

### 実施した抜本リファクタリング（本リポジトリ v2.0〜v2.1 へ反映済み）
1. **常駐ルールを 3本・合計 約 17KB へ約 73% 圧縮**: 憲法（`GEMINI.md`）、実装・安全規律（`agy-harness/rules/AGENTS.md`）、オーケストレーション規律（`claude-orchestrator-kit/rules/AGENTS.md`）のみ常駐。
2. **ドメイン規律の `trigger: model_decision` 化**: 監査規律（`audit-independence.md`）、多軸調査規律（`multi-axis-investigation.md`）、およびドメイン特化プラグインのルールはすべて YAML frontmatter に `trigger: model_decision` と適用条件 `description` を付けて条件発火へ移行。
3. **専門 Subagent のオンデマンド移管**: 常駐 `agents/` にはコア4体のみ残し、専門レビュアー20体は `skills/multi-agent-opinion/references/reviewers/*.md` へ退避。必要時のみ `read_file` → `define_subagent`（または Swarm `brief` から `read_file`）で召喚。
4. **`PreInvocation` → `SessionStart` 移行**: 日付 Grounding・GC・Split-Brain 検知を会話開始時 1 回へ集約。
5. **公式 Marketplace プラグインのオンデマンド有効化**: Google Workspace（Calendar / Docs / Drive）や Cloud 系公式プラグインは、使わない期間に `config.json` で `"enabled": false` にしておくとツール定義の肥大を防げます。
6. **Dreaming（§5）による `HANDOFF.md` ローテーション**: 更新履歴が肥大したら過去ログを `~/.gemini/archive/` へ分離し、常時参照するファイルを軽量に保ちます。

---

## 2. 人間参加型ガバナンス ＆ 非同期 Webhook 通知フックの設計事例

作業を止めずに進めつつ、本当に判断が必要な瞬間だけ人間に通知を届ける全体フローの例です：

```mermaid
sequenceDiagram
    participant Agent as Antigravity (Main)
    participant Hook as agy-harness Hooks
    participant Notify as ask-question-notifier (任意)
    participant User as Human (UI / モバイル通知)

    Agent->>Hook: ワークスペース外削除や git branch -D を実行
    Hook-->>Agent: Phase-1: 非ブロッキング deny ([DEFER_HUMAN_GATE])
    Note over Agent: 停止せず代替/スキップで実装・テスト・出口監査まで完遂
    Agent->>Hook: ターン末尾で 1 回だけ ask_question を呼ぶ
    Hook->>Hook: ask-question-guard: 対話メイン(USER_EXPLICIT)を確認 -> allow
    Hook-->>Notify: (任意) PreToolUse でバックグラウンド非同期通知 (Slack/LINE/Push)
    Notify-->>User: 「承認待ち質問があります」とプッシュ通知
    User-->>Agent: UI で実行を承認（または次ターンで文字承認）
    Agent->>Hook: 保留コマンドを再実行
    Hook-->>Agent: Stage A (force_ask) または Phase-2 (gemini-decision-1 -> allow)
```

### 非同期通知フック（`ask-question-notifier`）を自作する際の設計ポイント
`~/.gemini/config/hooks.json` の `PreToolUse`（`matcher: "ask_question"`）に軽量スクリプトを接続すると、長時間タスクの完了や Human Gate 到達を席を外していても把握できます：
- **決してブロックしない**: 通知送信は `subprocess.Popen(..., start_new_session=True)` でデタッチ起動し、フック自体は即座に `{"decision": "allow"}` を返す（通知先障害でもエージェントを止めない）。
- **スパム抑止（SSOT 共有）**: `AGY_UNATTENDED=1`・`USER_INPUT` 不在の Subagent/Swarm・自律バッチターンでは通知をスキップする（`guard_ask_question.py` と同じ判定契約を使う）。
- **通知先の疎結合化**: スクリプト内に Webhook URL や認証情報を直書きせず、環境変数や `~/.gemini/.env`（`chmod 600`）から読み込む。

---

## 3. 外部ブラウザ・メディア CLI・リモート操作の役割分担事例

| 用途 | 採用手段 | 役割分担と設計ポイント |
|---|---|---|
| **ローカル開発 UI 検証** (`localhost` / 静的 HTML) | Antigravity 内蔵 **`browser`** サブエージェント / Playwright | 認証不要な画面確認で普段使いの外部ブラウザに不要タブを開かない（`GEMINI.md §2.3`）。 |
| **ログイン済み外部 Web 操作** (管理画面・SSO・Passkey 等) | 独立 OSS **[Haratakeshi/cdp-relay](https://github.com/Haratakeshi/cdp-relay)** | Chrome / Edge 144+ では MCP `chrome_devtools` 直結がモーダル承認ダイアログで完全デッドロックするため、MV3 拡張機能＋ローカル中継サーバー経由で制御。 |
| **画像・動画・音声・マルチモーダル解析** | 外部 CLI スキル（`gemini-api` CLI 等） | API キーは `.env` 管理・ログ出力禁止、重いメディア生成前は必ず `--dry-run` でパラメータ検証（`GEMINI.md §2.5`）。 |
| **macOS 画面確認・GUI 操作** | macOS 専用 CLI スキル（任意） | スリープ確認・撮影・必要時のみロック解除・完了時即再ロックをワンセット化。パスワード平文露出を厳禁。 |
| **外出先からの遠隔操作** | `tmux` ＋ `claude remote-control` スキル（任意） | 長時間タスクや別ツールの遠隔確認を永続 `tmux` セッションへ逃がし、モバイル/Web からアタッチ可能にする。 |
| **スラッシュコマンド群** | `~/.gemini/commands/*.toml` | 汎用コアでは `/antigravity-setup` を同梱。プロジェクトごとに GitHub Issue 連続処理（`/boost`）や定型トリアージ（`/inbox`）等のコマンドを追加して運用。 |

---

## 4. ドメイン特化プラグインの設計パターン事例

汎用コア（`multi-agent-kit` 等）はソフトウェア工学の一般品質を担保しますが、プロダクト固有の「体験の質」や「領域の勝ち筋」は **ドメイン特化プラグイン（`trigger: model_decision`）** として別プラグインに分離すると、他案件の邪魔をせず強力な品質ゲートを作れます。

### 事例 A: カルチャー駆動開発プラグイン（ゲーム・コンシューマアプリ向けパターン）
コードの正しさだけでは「優等生だが退屈な UI（Webアプリ臭・没個性）」への収束を防げません。以下の4要素を1プラグインにまとめるパターンが有効です：
1. **条件発火ルール（`trigger: model_decision`）**: 対象ドメインの設計・UI改修・バランス調整時だけ読み込まれる約束事。
2. **帰納的カルチャー抽出スキル**: 過去のコミット履歴・修正指示・設計メモの事実から「プレイヤーへの約束」「開発の作法」「現存する文化負債」をガイドライン化。
3. **抜本再構築プレイブック**: 既存 UI や手元素材を前提に小手先修正するのではなく、10秒のシーン脚本から体験を作り直す工程（R0〜R7）と領域別監査レンズを `references/` へ分離。
4. **ドメイン閉ループ監査エージェント（Mode D 連携）**:
   - **経済・バランス監査役**: カタログ・確率・価格・報酬曲線を横断精読し、ROI 逆転・支配戦略・広告/課金の純増価値（Marginal Utility > 0）を実数値で検算。
   - **継続率・導線監査役**: 離脱予告 ⇄ オフライン経過 ⇄ 再訪報告の契約一致、起動直後の任意画面直行（初期化順序非依存）、非同期失敗時の補償を一筆書き追跡。
   - **世界観・手触り批評役**: クリーンルームでスクリーンショットと差分を検視し、文化負債や文字切れ・Webアプリ臭を `CRITICAL` として差し戻す。

### 事例 B: ソースコード非参照・クリーンルーム QA Swarm（3ロール分離パターン）
開発者目線のバイアス（「仕組みを知っているから使い方がわかる」）を機械的に断ち切るための Swarm 構成事例です：
- **Operator（操作役・高/中推論）**: 仕様書もソースコードも読まず、ブラックボックス CLI / Playwright 経由で画面クリック・座標グリッド確認・ズーム撮影だけを実行し、客観的な視覚事実と UI 摩擦ログを返す。
- **Novice Player（初見テスター役・軽量モデル）**: ソースコードも設計書も一切与えられず、スクリーンショットだけを見て「これ何？」「押したのに何も起きない」という素朴な疑問を挙げ、**ドキュメントを見る前の純粋な理解（Pure Teach-Back）** をロックする。
- **DocChecker（資料照合役・中推論）**: Stage 1 の Pure Teach-Back が確定した **後でのみ** サニタイズ済みステージ領域（`/tmp/...`）の資料を読み、初見ユーザーの誤解が「UI 不備」「資料不足」「資料と実装の矛盾」のどれかを分類・採点する。
- **機械的クリーンルーム監査**: 完了後にワーカーの `transcript.jsonl` をスクリプト検査し、ワークスペースのソースコード参照や早期の資料リークが無かったことを保証する。

---

## 5. クロスプロジェクト連携・自律 Sidecar 運用パターン（応用事例）

複数のリポジトリ・運用プロジェクトを横断して Antigravity を使う場合、以下の設計パターンと実戦ノウハウが特に効きます：

### ① クロスプロジェクト連携（Session Bus パターン）
他リポジトリへ調査や検証を依頼するとき、既存会話へ直接メッセージを投げ込むとコンテキスト汚染や無限ループを招きます。
- **原則**: **`1 ticket = 1 fresh conversation`**（毎回新規会話で隔離）、**`max_hops = 1`**（依頼先からさらに別プロジェクトへ再 dispatch する連鎖をフックで機械禁止）、変更を伴う場合は **git worktree 必須**。
- **通信と権限制御**: ローカルの `0600` Unix Domain Socket デーモン ＋ ポリシー台帳（`from_pattern → to_project` の有向エッジごとに `read_only` / `grilling` / `implement_sandbox` 上限と時間あたりレート制限を定義）で Fail-Closed 管理する。

### ② Action Inbox パターン（Antigravity Pin 機能を人間対応キューにする）
定期巡回 Sidecar やクロスプロジェクト依頼が増えると「今どれを人間が確認すべきか」が埋もれます。
- 要対応セッションを Antigravity の会話 **Pin（ピン留め）** と標準プレフィックス（`🚨 [要対応]` / `⚠️ [確認]` / `🛠 [承認待]`）で一覧化し、トリアージ用スキル／スラッシュコマンド（`/inbox` 等）から未対応案件を一望する。
- 対話完了後はワンコマンドで「アンピン＋アーカイブ」まで片付け、Pin 欄を常に「いま人間がアクションすべきものだけ」に保つ。

### ③ Sidecar / 自動会話起動で踏んだ実戦トラップと対策
Antigravity のバックグラウンド連携を構築する際、実環境検証で判明した重要な注意点です：
1. **新規会話の起動 API 選択**: 一部の自動起動経路（`agentapi new-conversation` 等）は永続的に自動対話設定が焼き込まれ、後から人間が引き継いでも `ask_question` が即キャンセルされる挙動になる場合があります。人間との対話引き継ぎを前提とする会話作成には正規の会話作成 RPC（`ConversationService/CreateConversation`）を使用するのが安全です。
2. **環境変数 `ANTIGRAVITY_PROJECT_ID` の継承汚染防止**: あるプロジェクト配下の Sidecar から別プロジェクト用の会話を起動する際、親プロセスの `ANTIGRAVITY_PROJECT_ID` 環境変数がそのまま子プロセスへ継承されると、別プロジェクトの会話が呼び出し元プロジェクト配下へ誤格納されます。外部プロジェクト向け起動時は明示的に環境変数をクリア／指定する必要があります。
3. **複数 Hub 同時稼働（Split-Brain）の防止**: 同一の `~/.gemini/antigravity` に対して複数の Antigravity Hub プロセスが同時稼働すると会話 DB 破損や UI 停止を招きます。本リポジトリの `agy-harness`（`session_context.py`）では `SessionStart` 時に `daemon/hub_*.json` の生存 PID を自動検査して即座に警告する仕組みを標準搭載しています。
4. **外部入力の信頼境界分離**: Web サービスや外部ドキュメント経由で持ち込まれる依頼文（Turn-0 外部インテーク）は非信頼入力として扱い、Phase-1.5 の事前承認自動通過を無効化して人間確認（Human Gate）を必ず通す設計が安全です。
