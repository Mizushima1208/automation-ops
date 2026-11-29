# Automation Ops

Mac・Dots・AWSにまたがる自動処理の運用監視を管理する。ここにあるコードは作業ツリーであり、登録済みのLaunchAgentや運用中のファイルを自動更新しない。

| 処理 | 現状の正本・所在 | 残作業 |
| --- | --- | --- |
| AWS GMO FX | `trade-automate-gmo` | デプロイ済みコミットと定期的に照合。取引設定と切替は別管理 |
| note記事生成・FX日誌 | `trade-automate-gmo` に加え、Mac未コミットのスクリプトと、Macローカルの `note-mcp-server` | ソースのみ仕分けてPR、テスト、切戻し手順 |
| FX Instagram | Macの `fx-instagram-bot` はGit管理外。関連する別リポジトリと同じものとはみなさない | 投稿・取得・改善コードを分け、秘密や投稿実績を除外して登録 |
| 株レビュー・速報 | `stock-trade-system`。移管後の共有起動口・排他の一部はMac未コミット | 未コミットのソースを個別PR。送信なしで排他・宛先境界を検証 |
| Mac共通監視 | このリポジトリを候補正本にする。稼働中はMacの `~/.local/bin` | 既存定刻枠後にプレビューで差分を比較してから入替え |
| Macの定刻設定・Dots | LaunchAgentはMac、Dotsの定刻・通知・指示はサービス設定 | 個人情報を除いた雛形を版管理。稼働設定と照合し、二重登録しない |

## 構成

```
src/
  monitoring/     # 運用状況を収集・分類・表示するユースケース
  note/           # 記事公開の証跡ルール
  instagram/      # Reel・Storyの投稿証跡ルール
  stock_review/   # レビュー・速報のSMTP受理証跡ルール
  fx_diary/       # 日誌の対象枠・時刻の判定ルール
tests/
```

監視の流れを読む入口は [application/review.py](src/monitoring/application/review.py) の `review()`。起動方法は `python3 -B automation_state.py --header` のまま。

```text
src/monitoring/
  domain/
    status.py              # 時刻・対象枠・証跡の純粋な判定
  application/
    review.py              # 点検順と結果の取りまとめ
    ports.py               # データ取得先との約束
    schedule_defaults.py   # 点検対象・既定の枠
  infrastructure/
    mac_runtime.py         # launchd・プロセス・AIプロバイダーの読み取り
    mac_evidence.py        # ファイル・ログ・成果物の読み取りと変換
  interface/
    cli.py                 # 部品を組み立て、結果を整形
```

依存は外から内へ。アプリケーションはポートを通して証跡を取得し、Macの読み取り実装は知らない。ドメインはファイル・OS・ネットワークにアクセスしない。現在の公開範囲は監視と証跡判定。投稿実行、送信、売買、実認証、顧客・口座・取引のデータは含まない。

## 確認

```sh
python3 -B -m unittest discover -s tests -v
bash -n automation_status.sh && bash -n automation_report_email.sh
```

現在の稼働ファイルを差し替えずに候補版を読み取り確認するには `python3 -B automation_state.py --header` を使う。起動用シェルはインストール済みコードを参照するので、候補版の機能確認は先にテスト用HOMEで行う。メールは `PREVIEW=1` のみ。注文・記事公開・既存ジョブの再実行はこのテストの対象外。

Dotsの実IDは `~/.config/automation-ai/dots-task-bindings.json`（形式は同梱の例）。運用側で検証したIDをローカル設定に入れる。キャッシュ自体を信頼元にしない。IDがない、別タスク、JSON構造が異常、予定枠や取得時刻と矛盾する場合は、無人実行の証拠にしない。

リポジトリに入れるのはソース、架空テストデータ、秘密を含まない雛形のみ。実際のID、認証、メール宛先、台帳、DB、ログ、キャッシュ、投稿データは入れない。
