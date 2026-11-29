// note 全記事の PV/スキ/コメント スナップショットを取得し、日付付きJSONに保存。
// 週次品質ループ (note_quality_loop.sh) から呼ばれる。
import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';

const STATE_PATH = process.env.NOTE_STATS_AUTH_STATE || path.join(os.homedir(), '.note-mcp-state.json');
if (!process.argv[2]) throw Error('A local snapshot output directory is required');
const OUT_DIR = path.resolve(process.argv[2]);
fs.mkdirSync(OUT_DIR, { recursive: true });

const storage = JSON.parse(fs.readFileSync(STATE_PATH, 'utf-8'));
const browser = await chromium.launch({ headless: true });
const ctx = await browser.newContext({ storageState: storage });
const page = await ctx.newPage();

const all = [];
let complete = false;
let reportedAggregatedAt = null;
try {
for (let p = 1; p <= 50; p++) {
  const url = `https://note.com/api/v1/stats/pv?filter=all&page=${p}&sort=pv`;
  const r = await page.request.get(url, { timeout: 15000 });
  if (!r.ok()) throw Error(`stats read failed page=${p} status=${r.status()}`);
  const j = await r.json();
  const d = j.data || {};
  if (!Array.isArray(d.note_stats)) throw Error("stats page schema unavailable");
  const items = d.note_stats;
  const stamp = d.aggregated_at ?? d.aggregation_at ?? null;
  if (typeof stamp === "string" && /(?:Z|[+-]\d\d:\d\d)$/.test(stamp) && Number.isFinite(Date.parse(stamp)))
      reportedAggregatedAt = reportedAggregatedAt === null || reportedAggregatedAt === stamp ? stamp : false;
  all.push(...items.map(n => ({
    key: n.key,
    name: n.name,
    status: n.status,
    type: n.type,
    publish_at: n.publish_at,
    read_count: n.read_count,
    like_count: n.like_count,
    comment_count: n.comment_count,
  })));
  if (d.last_page === true) { complete = true; break; }
  if (items.length === 0) throw Error("empty nonterminal stats page");
}
} finally { await browser.close(); }
if (!complete || all.length === 0 || new Set(all.map(n=>n.key)).size !== all.length || all.some(n => !n.key || [n.read_count,n.like_count,n.comment_count].some(x=>!Number.isSafeInteger(x)||x<0))) throw Error('Incomplete or invalid snapshot');

const today = new Date();
const ymd = new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Tokyo'}).format(today);
const outPath = path.join(OUT_DIR, `${ymd}.json`);
const snapshot = {
  captured_at: today.toISOString(),
  aggregation_at: reportedAggregatedAt || null,
  source_series: "note_stats_v1_filter_all",
  metric_types: {read_count:"note_stats_v1_read_count_unverified_pv",like_count:"note_stats_v1_all_like_count",comment_count:"note_stats_v1_all_comment_count"},
  provisional: true,
  total_articles: all.length,
  total_read_count: all.reduce((a, x) => a + x.read_count, 0),
  total_like_count: all.reduce((a, x) => a + x.like_count, 0),
  total_comment_count: all.reduce((a, x) => a + x.comment_count, 0),
  articles: all,
};
fs.writeFileSync(outPath, JSON.stringify(snapshot, null, 2),{ flag: "wx", mode: 0o600 });
console.log(`saved ${outPath}  ${snapshot.total_articles}記事 PV合計=${snapshot.total_read_count} スキ合計=${snapshot.total_like_count}`);
process.exit(0);
