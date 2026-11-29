# Instagram投稿

現在は `domain/publication.py` に投稿完了証跡の判定だけがある。相場・日報・週報の投稿本体はまだMacで実行する。移管時は `application/` の入口でモードを切り替え、動画生成・投稿APIは `infrastructure/` に分ける。実績集計は [投稿の改善](../content_improvement) の担当。

## Codex → HyperFrames → VOICEVOX Nemo（試作、投稿なし）

Codexの台本JSONの `scenes` 3件（ID、画面見出し、補足、読み上げ）を入力として、`infrastructure/mac/hyperframes_reel.py` が縦型動画を生成する。Nemoの各文の音声長からシーンの切替時刻を決め、字幕・図形アニメーションと一緒にHyperFramesで書き出す。VOICEVOX Nemoのクレジットを動画内に表示する。

- HyperFramesはローカル版。試作の検証版は 0.9.106、GSAP 3.13.0、VOICEVOX Nemo 0.26.0。Chrome Headless Shell、FFmpeg、日本語フォントを用意する。
- Nemoは通常のVOICEVOXから独立したループバックポートに起動する。別エンジンを指している、音声生成できない、レンダリングに失敗する場合は止める。クラウドレンダー・Instagram投稿は呼び出さない。
- `hyperframes_reel.py --help` で入力、ローカルのnpm実行ファイル、フォント、およびNemoのポート・話者を指定する。レンダリングの作業ディレクトリは新しい場所を指定する。架空の1分足欠損を扱うサンプルだけに `--demo` を付ける。
- 既存の相場・日報・週報の起動、公開ルート、FX連携は変更していない。

### ぽんちゃんのケージ日記

台本は [ぽんちゃん用テンプレート](../../data/instagram/input/templates/ponchan_comedy.md) で作り、 `--hamster` を指定する。人力 → AIの一瞬 → ケージをガジガジ、の3区分を検査する。各セリフをNemoで別々に合成し、実音声長から字幕の切替と場面の長さを計算する。Nemoの速度は0.85、場面の余白は0.8秒以上。字幕に合わせて映像を伸ばすので音声は切り詰めない。クレジットは動画内に表示する。これは投稿なしのプレビュー入口。

`--opening` は同じシリーズの差し替え可能な冒頭。台本は [出社・脱出・作業の3カット](../../data/instagram/input/templates/ponchan_opening.json)。白と灰色の同じハムスターを全カットで再利用し、主人の退場、ケージ扉、ハムスターの移動、キーボードの両手を別々にアニメーション化する。このパートはパソコンで仕事するところで止まり、AIの登場や後半のオチは含まない。
