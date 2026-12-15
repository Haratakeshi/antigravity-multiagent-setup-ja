---
name: batch-context
description: Save 70-95% context tokens on multi-file exploration and audits via `agy-batch` (tree, AST outline, line/symbol slice, search, redacted pack), parallel `read_file`, and `/run-workflow`.
---

# Batch Context & Multi-File Processing (`batch-context`)

大量ファイルの逐次読取（Sequential Read）による $O(N^2)$ の履歴再送コストと、全文ダンプによる注意力希釈（Lost in the Middle）を同時に防ぐための標準バッチ手順です（macOS / Linux / Windows 共通）。

## 1. 手段の使い分け（トークン損益分岐点）

| 状況 | 最適手段 | トークン・速度特性 |
|---|---|---|
| 対象パス既知かつ 5〜15 件の小〜中ファイル/行範囲 | `read_file` を **1ターンに 5〜15 件並列呼び出し**（`StartLine`/`EndLine` 併用） | 審査 `0ms`・往復1回で完結 |
| 未知ディレクトリの構造把握・巨大ファイル特定 | `agy-batch tree [dir] --depth 4` | `.gitignore` 準拠＋24KB超の重量ファイル事前警告 |
| 複数ファイルのクラス/関数シグネチャ・行番号把握 | `agy-batch outline <paths...>` | Python `ast` / TS・Go・Rust・MD 骨格抽出で **80〜95% トークン削減** |
| 複数ファイルの該当関数・行範囲だけをまとめて読む | `agy-batch slice fileA.py#ClassName.method fileB.ts:40-90 ...` | 全文を入れず必要箇所だけを単発1出力で一括取得 |
| パイプなし高速コード検索 | `agy-batch search "<regex>" [paths...]` | Git リポジトリ内は `git grep` 高速実行、1ファイル8件・全体80件でノイズ自動遮断 |
| クリーンルーム監査・外部相談用の機密マスク束ね | `agy-batch pack <paths...> --include-git-diff --out <tmp_or_scratch>/bundle.md` | APIキー等を `[REDACTED]` 化し、メイン履歴を汚さずファイルパスのみ受け渡し（macOS/Linux は `/tmp`、Windows は `%TEMP%` または `brain/<cid>/scratch`） |
| 16ファイル以上の独立監査・一括定型改修 | `run_workflow`（`parallel(..., model="flash")` + JSON Schema 返却） | 各ファイルの全文読取を子会話へ隔離し、構造化結果のみ回収 |

## 2. 黄金パターン：`Map → Filter → Outline → Slice`

1. **Map**: `agy-batch tree src/` で全体構造と重量ファイル（`>=24KB`）を確認する。
2. **Filter / Outline**: `agy-batch search "targetSymbol" src/` または `agy-batch outline src/moduleA src/moduleB` で変更対象シンボルと `[Lstart-Lend]` を特定する。
3. **Slice / Parallel Read**: 特定した行範囲・シンボルのみを `agy-batch slice ...` または 1ターン並列 `read_file(Path=..., StartLine=..., EndLine=...)` でピンポイント取得し、`edit_file` で一括編集する。

> [!WARNING]
> **アンチパターン**: リポジトリ全文を1ファイルに固めてメイン会話へ読み込ませる行為は、以降の全ターンで数万トークンを再課金させ、ファイル編集のたびに Prompt Cache を破棄するため行わないこと（外部AIへの単発相談や一時領域経由での `second-opinion-lite` 入力時のみ `agy-batch pack` を使う）。
