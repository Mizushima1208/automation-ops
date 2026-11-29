import datetime as dt,json,os,pathlib,shutil,subprocess,tempfile,unittest
from src.monitoring.application.review import review
from src.monitoring.domain.status import cache_config, is_completed_run, old_route, when
from src.monitoring.infrastructure.mac_runtime import System
from src.monitoring.infrastructure.mac_evidence import MacEvidence, ai_result, instagram_result, note_result, stock_result
P = pathlib.Path
HERE=pathlib.Path(__file__).resolve().parents[1]
N=when(dt.date(2026,11,29),10,0)
class Machine:
    process_known=True
    def params(self,label):return True,0,False
    def old(self,label):return False,'disabled'
    def count(self,token):return 0
    def ai(self):return 'chatgpt'
class T(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup);self.home=P(self.temp.name)
        self.root=self.home/'src/trade-automate-gmo';self.stock=self.home/'src/stock-trade-system'
    def put(self,path,x,at=None):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(x,ensure_ascii=False) if not isinstance(x,str) else x)
        if at:os.utime(path,(at.timestamp(),)*2)
    def test_migrated_not_issue_and_real_reload(self):
        self.assertEqual(old_route(False,'disabled',0)[0],'移管済み')
        self.assertEqual(old_route(True,'disabled',0)[0],'旧経路再有効')
        self.assertEqual(old_route(False,'enabled',0)[0],'旧経路再有効')
        self.assertEqual(old_route(False,'disabled',2)[0],'二重起動')
        self.assertEqual(old_route(None,'disabled',0)[0],'未確認')
    def test_duplicate_process_distinct_trees_only(self):
        s=System.__new__(System)
        s.ps='1 0 /bin/bash /home/test/stock-trade-system/scripts/dispatch.sh\n2 1 /usr/bin/python3 /home/test/stock_dots_entry.py'
        self.assertEqual(s.count('stock'),1)
        s.ps+='\n7 0 /usr/bin/python3 /home/test/stock_dots_entry.py'
        self.assertEqual(s.count('stock'),2)
    def test_cache_fresh_no_run_success_and_stale(self):
        fresh=when(N.date(),6,0); first=when(N.date(),7,0)
        c={'schema':'dots-config-snapshot-v1','checkedAt':fresh.isoformat(),'tasks':{'stock':{'id':'test-stock','enabled':True,'next':first.isoformat(),'lastRun':None}}}
        self.assertEqual(cache_config(c,'stock',fresh,{'stock':'test-stock'})[0],'設定確認')
        self.assertEqual(cache_config(c,'stock',N,{'stock':'test-stock'})[0],'未確認')
        c['tasks']['stock']['next']=when(N.date()+dt.timedelta(days=2),7,0).isoformat()
        self.assertEqual(cache_config(c,'stock',N+dt.timedelta(days=1),{'stock':'test-stock'})[0],'未確認')
        self.assertEqual(cache_config(None,'stock',N)[0],'未確認')
    def test_malformed_cache_keeps_monitor_running(self):
        for tasks in ([], 'invalid', 3, True, {'note': []}):
            data={'schema':'dots-config-snapshot-v1','checkedAt':N.isoformat(),'tasks':tasks}
            self.assertEqual(cache_config(data,'note',N,{'note':'test-note'})[0],'未確認')
            self.assertIsNone(is_completed_run(data,'note',N,N,{'note':'test-note'}))
            self.assertTrue(review(Machine(),MacEvidence(self.home,Machine()),N,data,{'note':'test-note'}))
    def test_run_needs_bound_task_and_consistent_slot(self):
        due=N-dt.timedelta(hours=1)
        run={'state':'failed','scheduledFor':due.isoformat(),'completedAt':N.isoformat()}
        data={'schema':'dots-config-snapshot-v1','checkedAt':N.isoformat(),
              'tasks':{'note':{'id':'test-note','lastRun':run}}}
        bindings={'note':'test-note'}
        self.assertEqual(is_completed_run(data,'note',due,N,bindings)[0],'失敗')
        self.assertIsNone(is_completed_run(data,'note',due,N,{'note':'wrong-id'}))
        self.assertIsNone(is_completed_run(data,'note',due,N))
        self.assertIsNone(is_completed_run(data,'note',N,N,bindings))
        data['checkedAt']=(N-dt.timedelta(minutes=1)).isoformat()
        self.assertIsNone(is_completed_run(data,'note',due,N,bindings))
    def test_nonzero_actual_and_success_not_exit(self):
        due=when(N.date(),21,0); now=due+dt.timedelta(hours=2)
        health=self.root/'reports/note-feedback/health/2026-11-29.json'
        self.put(health,{'schema':'note-daily-health-v1','date':'2026-11-29','state':'image_generation_failed','at':(due+dt.timedelta(minutes=3)).isoformat()})
        self.assertEqual(note_result(self.root,due,now)[0],'失敗')
        rows=review(Machine(),MacEvidence(self.home,Machine()),now,None)
        self.assertEqual(next(r[2] for r in rows if 'note記事投稿' in r[1]),'失敗')
        receipt=self.root/'reports/note-publications/2026-11-29-education.json'
        self.put(receipt,{'status':'published','url':'https://note.com/sandbox/n/nabc123','noteKey':'nabc123','title':'private','checkedAt':(due+dt.timedelta(minutes=4)).isoformat()})
        self.assertEqual(note_result(self.root,due,now)[0],'証跡確認')
        self.put(receipt.with_name('2026-11-29-progress.json'),json.loads(receipt.read_text()))
        self.assertEqual(note_result(self.root,due,now)[0],'二重起動')
    def test_note_prepared_and_older_evidence(self):
        due=when(N.date(),21,0); now=due+dt.timedelta(hours=2)
        prev=self.root/'reports/note-publications/2026-11-28-education.json'
        self.put(prev,{'status':'published','url':'https://note.com/sandbox/n/nabc123','noteKey':'nabc123','checkedAt':'2026-11-28T21:05:00+09:00'})
        self.assertEqual(note_result(self.root,due,now)[0],'期限超過')
        self.put(self.root/'reports/note-articles/2026-11-29-education/article.json',{})
        self.assertEqual(note_result(self.root,due,now)[0],'結果不明')
    def test_stock_slots_and_no_legacy_inflation(self):
        due=when(N.date(),7,0)
        self.assertEqual(stock_result(self.stock,when(dt.date(2026,11,28),7,0),N)[0],'初回待ち')
        self.assertEqual(stock_result(self.stock,due,N,True)[0],'対象外')
        self.assertEqual(stock_result(self.stock,due,N)[0],'期限超過')
        for state,wanted in [('in-flight','結果不明'),('accepted','証跡確認')]:
            self.put(self.stock/'data/.stocks-dots/delivery/2026-11-29-review.json',
                     {'date':'2026-11-29','slot':'review','state':state,'accepted':['privatehash']},due+dt.timedelta(minutes=3))
            self.assertEqual(stock_result(self.stock,due,N)[0],wanted)
    def test_publication_exact_markers_and_no_raw_logs(self):
        ig=self.home/'ig'
        z=ig/'logs/market-story-2026-11-29.log'
        due=when(N.date(),7,30)
        self.put(z,'Traceback (most recent call last):\nprivate-user@example.test')
        self.assertEqual(instagram_result(ig,'ig-market',due,N)[0],'失敗')
        r='[post_story] Reels DONE media_id=123\n'
        self.put(z,r)
        self.assertEqual(instagram_result(ig,'ig-market',due,N)[0],'結果不明')
        self.put(z,r+'[post_story] Story DONE media_id=456\n')
        s=instagram_result(ig,'ig-market',due,N);self.assertEqual(s[0],'証跡確認');self.assertNotIn('123',s[1])
        self.put(z,r+r)
        self.assertEqual(instagram_result(ig,'ig-market',due,N)[0],'二重起動')
    def test_provider_old_green_cannot_prove_current(self):
        f=self.home/'.config/automation-ai/healthcheck-status.txt'
        self.put(f,'GREEN 2026-11-29 06:02:00 provider=claude\n')
        self.assertEqual(ai_result(self.home,Machine(),N)[0],'未確認')
        self.put(f,'GREEN 2026-11-28 06:02:00 provider=chatgpt\n')
        self.assertEqual(ai_result(self.home,Machine(),N)[0],'期限超過')
    def test_preview_never_invokes_sender(self):
        br=self.home/'.local/bin';br.mkdir(parents=True)
        for n in ('automation_state.py','automation_report_email.sh'):
            (br/n).write_bytes((HERE/n).read_bytes())
        shutil.copytree(HERE/'src',br/'src',ignore=shutil.ignore_patterns('__pycache__'))
        f=br/'send_alert_email.sh'
        f.write_text('#!/bin/bash\n/bin/touch "$HOME/SENT"\n');f.chmod(0o700)
        sub=subprocess.run(['/bin/bash',str(br/'automation_report_email.sh')],capture_output=True,text=True,
             env={**os.environ,'HOME':str(self.home),'PREVIEW':'1'},timeout=20)
        self.assertEqual(sub.returncode,0,sub.stderr)
        self.assertIn('件名:',sub.stdout)
        self.assertFalse((self.home/'SENT').exists())
        self.assertNotIn('@example',sub.stdout)
if __name__=='__main__':unittest.main(verbosity=2)
