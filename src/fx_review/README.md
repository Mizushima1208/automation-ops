# FX運用レビュー

`application/collect_diary.sh` が日誌収集の入口。 `domain/diary.py` が日付・対象枠を判定し、`infrastructure/mac/` が証拠の読み取りと保存を担う。執行・戦略・保守レビューの本体は未移管。相場判断と発注はこのフローに含めない。
