#!/usr/bin/env python3
import os,signal,subprocess,sys
p=subprocess.Popen(sys.argv[2:],start_new_session=True)
def kill_group():
    for sig in (signal.SIGTERM,signal.SIGKILL):
        try: os.killpg(p.pid,sig)
        except ProcessLookupError: pass
        try: p.wait(timeout=3)
        except subprocess.TimeoutExpired: pass
def interrupt(sig,_):
    kill_group();sys.exit(128+sig)
signal.signal(signal.SIGTERM,interrupt);signal.signal(signal.SIGINT,interrupt)
try:
    rc=p.wait(timeout=int(sys.argv[1]));sys.exit(rc if rc>=0 else 128-rc)
except subprocess.TimeoutExpired:
    kill_group();print("note: bounded child timed out",file=sys.stderr);sys.exit(124)
