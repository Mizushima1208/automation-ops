# note定期処理の接続

このフォルダは既存タスクを接続するための説明。タスクの再登録・スケジュール変更は行わない。

| 処理 | 入口と役割 |
| --- | --- |
| 日誌 | 自動売買リポジトリ側の `ops/daily_report/run.sh` で試読、既存の定例枠だけ `--write-current`。取引・戦略の読み取り集計があれば一時JSONを `NOTE_MCP_SUMMARY_FILE` へ指定し、欠損は未取得とする。日誌だけを書き、投稿は起動しない。 |
| 日次投稿 | `application/publish_article.sh`。JSTの日付で2026-11-29を検証記録の起点とし、検証記録と公式AI更新のFX活用案を毎日交互に選ぶ。スキップしても順番は日付で固定。本文・画像準備から公開確認までの順番はこの1ファイル。登録していない試験では `--feedback-fixture` を使う。実データ準備は明示の `NOTE_RUN_MODE=prepare`、公開する定例の入口だけ `NOTE_RUN_MODE=publish`。不明・重複は再投稿しない。 |
| 週次改善 | `src/content_improvement/application/review.sh note-snapshot <一時領域>` で認証済みの統計を読み、`src/content_improvement/application/review.sh note-weekly --current <現在> --previous <比較元>`。同じ指標定義・対象期間で比較する。鮮度、件数、実行枠、読み込みの検証を経て、既存タスクだけが改善仮説と履歴を更新する。失敗は正本を上書きしない。 |
| 広告レビュー | `src/content_improvement/application/review.sh affiliate --input <検証済みレポート>`。実データがなければ未取得とし、PVからクリック・成約は推定しない。案件の掲載資格・期限を公式条件で照合する。新規提携・広告差替えは行わない。 |
| 公開結果の確認 | 監視から `application/review_publication.py` を呼ぶ。ローカル証跡の読み取りのみ。 |

このコードはMac上の既存定例入口に接続済み。AWSの戦略・取引データ収集、AI実行コマンド、ComfyUI本体・モデル・素材、noteの認証状態、広告実績、Dotsの稼働設定はリポジトリに置かない。設定は `NOTE_TRADE_ROOT` 、`NOTE_RUNTIME_ROOT`、`NOTE_ENV_FILE`、`NOTE_STATS_AUTH_STATE`。Node依存はブラウザアダプターの `package.json`、画像依存は画像アダプターの `requirements.txt` を参照。ローカルのFirefox等に置き換えるのではなく、既存経路に合わせPlaywright Chromiumが必要。

AI更新日の入力は `NOTE_AI_UPDATES_DIR`（既定は `reports/note-feedback/ai-updates`）。既存の公開情報監視が公式発表日・提供段階・HTTPS出典と実際の取得日時を日付別JSONに保存する。記事は直近の検証済み資料だけを使い、同じ出典を再利用しない。公式情報と未検証のFX活用案を区別し、FXの本番設定や注文には接続しない。

元の経路で題材不足・重複・生成拒否なら別の未使用の根拠で再試行し、それでも候補がなければ未掲載の方法論に分岐する。補欠記事の例は架空と明記する。公開済みか不明、記事一覧を確認不能、または安全な候補を使い切ったときは公開しない。

Macの定例起動は `src/note/interface/mac/run.sh`。記事テンプレートは `data/note/input/templates/`、題材・改善ルール・画像素材・広告設定は `data/note/input/`、原稿・画像・試行記録・公開結果・実行ログは `data/note/output/`。ログイン設定とPlaywrightセッションは `secret/`。FX共通履歴は入力側のリンクから読み、FX側の収集・取引は変更しない。移行前の絶対参照を含む試行記録を上書きせず、旧経路の互換リンクで参照できるようにする。
