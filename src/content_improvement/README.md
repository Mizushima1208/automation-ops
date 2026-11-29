# 投稿の改善

`application/review.sh` が入口。 `note-snapshot`（実績取得）、`note-weekly`（集計）、`affiliate`（提供済み広告実績の検証）に分岐する。 `domain/note_metrics.py` は集計・帰属ルール、`infrastructure/` はブラウザ・ファイルの入出力。Instagramの実績取得・分析は未移管。公開やメール配信は行わない。
