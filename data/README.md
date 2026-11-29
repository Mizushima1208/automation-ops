# ローカルの入出力

`data/<フロー名>/input/` と `data/<フロー名>/output/` を、`src/` の各フロー名と揃える。Gitには説明ファイルだけを置き、実ファイルはローカルに保持する。認証情報は [`secret/`](../secret/) にまとめる。

| フロー | 入力 | 出力 |
| --- | --- | --- |
| [`content_improvement`](../src/content_improvement/) | [input](content_improvement/input/) | [output](content_improvement/output/) |
| [`fx_market_analysis`](../src/fx_market_analysis/) | [input](fx_market_analysis/input/) | [output](fx_market_analysis/output/) |
| [`fx_review`](../src/fx_review/) | [input](fx_review/input/) | [output](fx_review/output/) |
| [`instagram`](../src/instagram/) | [input](instagram/input/) | [output](instagram/output/) |
| [`monitoring`](../src/monitoring/) | [input](monitoring/input/) | [output](monitoring/output/) |
| [`note`](../src/note/) | [input](note/input/) | [output](note/output/) |
| [`stock_review`](../src/stock_review/) | [input](stock_review/input/) | [output](stock_review/output/) |

noteのMac起動口は `src/note/interface/mac/run.sh`。他のフローは既存の保存先を変更していない。
