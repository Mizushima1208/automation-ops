"""Read macOS launchd, process and provider state without starting jobs."""
import os
from pathlib import Path as P
import re
import shlex
import subprocess


def run_binary(*args,timeout=6):
    try:
        p=subprocess.run(args,capture_output=True,text=True,timeout=timeout)
        return p.returncode,p.stdout
    except (OSError,subprocess.TimeoutExpired):return -1,''
class System:
    def __init__(self,home):
        self.home=home
        self.uid=os.getuid()
        rc,out=run_binary('/bin/launchctl','print-disabled',f'gui/{self.uid}')
        self.disable_known=rc==0
        self.disabled=dict(re.findall(r'"([^"]+)"\s*=>\s*(disabled|enabled)\b',out))
        rc,self.ps=run_binary('/bin/ps','-axo','pid=,ppid=,command=')
        self.process_known=rc==0
        self._params={}
    def old(self,label):
        loaded,_,_=self.params(label)
        return loaded,self.disabled.get(label) if self.disable_known else None
    def params(self,label):
        if label in self._params:return self._params[label]
        try:
            proc=subprocess.run(['/bin/launchctl','print',f'gui/{self.uid}/{label}'],text=True,capture_output=True,timeout=6)
        except (OSError,subprocess.TimeoutExpired):
            return (None,None,False)
        if proc.returncode!=0:
            found_not=(f'Could not find service "{label}" in domain' in proc.stderr)
            v=(False if found_not else None,None,False)
        else:
            m=re.search(r'(?m)^\s*last exit code = (-?\d+)\s*$',proc.stdout)
            n=re.search(r'(?m)^\s*state = (\S+).*$',proc.stdout)
            v=(True,int(m[1]) if m else None,bool(n and n[1]=='running'))
        self._params[label]=v
        return v
    def count(self,token):
        # Collapse parent/child wrappers that share the same command path.
        parents={}; matching=set()
        for l in self.ps.splitlines():
            cells=l.strip().split(maxsplit=2)
            if len(cells)!=3 or not cells[0].isdigit() or not cells[1].isdigit():continue
            pid,ppid=int(cells[0]),int(cells[1]);parents[pid]=ppid
            try:
                args=shlex.split(cells[2])
            except ValueError:
                continue
            exe=P(args[0]).name if args else ''
            # Only an executed shell / interpreter / script counts, never
            # strings in the editor, tooling commands, or this status process.
            eligible=args and (re.fullmatch(r'(ba|z|da)?sh|python(?:3(?:\.\d+)?)?',exe) or args[0].endswith(token))
            if not eligible:continue
            if token=='stock':
                match=any((i.endswith('/scripts/dispatch.sh') and 'stock-trade-system/' in i) or i.endswith('stock_dots_entry.py') for i in args[:5])
            else:
                match=any(i==token or i.endswith('/'+token) for i in args[:5])
            if match:matching.add(pid)
        def nested(pid):
            seen=set()
            while pid in parents and pid not in seen:
                seen.add(pid);pid=parents[pid]
                if pid in matching:return True
            return False
        return sum(not nested(pid) for pid in matching)
    def ai(self):
        rc,v=run_binary(str(self.home/'.local/bin/automation-ai'),'--provider')
        return v.strip() if rc==0 and v.strip() in ('claude','chatgpt') else None
