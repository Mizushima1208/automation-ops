# noteの記事フォーマット

| テンプレート | 用途 | 記事の順序 |
| --- | --- | --- |
| [ai_updates.md](ai_updates.md) | AIアップデートのFX運用への活用 | 何が変わった？ → 何に使えそう？ → おすすめと注意点 → まずこれから |
| [fx_experiment.md](fx_experiment.md) | 記録のあるFXの試行錯誤 | 仮説 → 試したこと → 結果・限界 → 次に試すこと |
| [methodology_fallback.md](methodology_fallback.md) | 未掲載の補欠題材 | 読者の課題 → 手順 → 架空の例 → 限界 |

ここでは本文の構成だけを管理する。日付による分岐、題材の切替、投稿・重複防止は `src/note/application/publish_article.sh`、画像などの組み立ては `src/note/infrastructure/image/`。週次の改善ルール、広告設定、実績や認証情報はここに置かない。各記事のmanifestに使ったテンプレート名とSHA-256が残る。
