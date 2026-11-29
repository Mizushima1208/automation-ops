"""CLI composition root and Japanese status report formatter."""
import argparse
import datetime as dt
from pathlib import Path

from ..application.review import review
from ..domain.status import ISSUE, JST, OK, display
from ..infrastructure.mac_evidence import MacEvidence, doc
from ..infrastructure.mac_runtime import System

def render(rows,now):
    issues=sum(x[2] in ISSUE for x in rows)
    pending=sum(x[2] not in ISSUE|OK|{'設定確認'} for x in rows)
    summary=f'要確認 {issues}件・未確認/待ち {pending}件'
    if not issues and not pending:summary='確認範囲の証跡あり'
    lines=[f'自動処理の状態（{now.strftime("%Y-%m-%d %H:%M")} JST）',summary,
           'ローカルの許可された証跡とDots設定スナップショットの範囲。exit 0・設定済みだけでは下流成功としません。',
           'Dots設定の表示時刻＝取得時刻。表示外のDots/Codex/AWS実行・受信・注文は未照会。']
    # Group rows without depending on their original insertion order.
    for group in dict.fromkeys(x[0] for x in rows):
        lines+=['','【'+group+'】']
        for g,n,state,detail,t in rows:
            if g==group: lines.append(f'  {n}｜{state}｜{detail}｜基準時刻 {display(t)}')
    return f'PC自動実行 {now.strftime("%m/%d")} — {summary}','\n'.join(lines)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--header', action='store_true')
    args = parser.parse_args()
    home = Path.home()
    system = System(home)
    now = dt.datetime.now(JST)
    config = home / '.config/automation-ai'
    rows = review(system, MacEvidence(home, system), now, doc(config / 'dots-config-snapshot.json'), doc(config / 'dots-task-bindings.json'))
    subject, body = render(rows, now)
    if args.header:
        print('件名: ' + subject)
    print(body)
