# FX日報との連携

15時の定例日報のコードと起動口は自動売買リポジトリ側の `ops/daily_report/run.sh` に統合した。AWSの売買経路は別で、日報はMacで読み取り専用。日報の保存先とnoteの入力は変えない。従来の `application/collect_diary.sh` は互換試験用に残し、定期タスクは呼ばない。 `domain/diary.py` は監視用の証跡判定。執行・戦略・保守レビューは定期実行しない。
