"""Schedule defaults used by this integration; not an installer."""
import datetime as dt

MOVES={
"com.fx.insights-analyze":("Instagram改善分析","instagram"),
"com.fx.note-quality-loop":("note週次改善","note"),
"com.user.stock-review":("株レビュー・速報","stock")}
DOTS={
"instagram":(23,0,(6,),dt.date(2026,11,29)),
"note":(23,0,(6,),dt.date(2026,11,29)),
"stock":(7,0,None,dt.date(2026,11,29)),
"diary":(15,0,None,dt.date(2026,11,29))}
MAC={
"note":("com.fx.note-daily","note記事投稿（毎日21:00）",21,0,None,90),
"ig-market":("com.fx.market-post","Instagram市場投稿（毎日07:30）",7,30,None,90),
"ig-daily":("com.fx.daily-post","Instagramデイリー投稿（毎日10:00）",10,0,None,60),
"ig-week":("com.fx.weekly-post","Instagram週次投稿（日11:00）",11,0,(6,),90),
"ig-data":("com.fx.daily-report","Instagram用日報（毎日07:00）",7,0,None,60),
"ig-insights":("com.fx.insights-fetch","Instagram実績取得（毎日11:30）",11,30,None,60),
"fx-strats":("com.fx.dump-strategies","FX戦略データ（毎日06:30）",6,30,None,45),
"fx-regime":("com.fx.regime-triggers","FX相場トリガー計算（毎日06:40）",6,40,None,45),
}
