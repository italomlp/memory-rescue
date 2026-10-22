#!/usr/bin/python3
"""Manual integration only: acts exclusively on a new disposable 16 MiB test scope."""
import os,sys,time,subprocess,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'frontend'))
import client
unit=f'app-memory-rescue-test-{os.getpid()}.scope'
proc=subprocess.Popen(['/usr/bin/systemd-run','--user','--scope','--quiet','--collect',f'--unit={unit}','--slice=app.slice','--','/usr/bin/python3','-c','import time; data=bytearray(16*1024*1024); time.sleep(180)'],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
def until(fn,seconds=8):
 end=time.monotonic()+seconds
 while time.monotonic()<end:
  result=fn()
  if result:return result
  time.sleep(.1)
 raise RuntimeError('Timed out waiting for dedicated test scope state')
def application():return next((a for a in client.status()['applications'] if a['unit']==unit),None)
try:
 app=until(application);assert app['eligible'],app['reason'];ident=app['id']
 client.call('Action','(ssb)',(ident,'pause',False))
 until(lambda:(a:=application()) and a['frozen'] and a['owned'])
 status=client.status();assert status['paused_count']>=1 and not status['can_close']
 client.call('Action','(ssb)',(ident,'resume',False))
 until(lambda:(a:=application()) and not a['frozen'] and not a['owned'])
 client.call('Action','(ssb)',(ident,'pause',False))
 until(lambda:(a:=application()) and a['frozen'] and a['owned'])
 client.call('Action','(ssb)',(ident,'force-quit',False))
 until(lambda:application() is None)
 print('Live integration passed: isolated test scope pause, confirmation, resume, paused force-quit and ownership cleanup.')
finally:
 subprocess.run(['/usr/bin/systemctl','--user','thaw',unit],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 subprocess.run(['/usr/bin/systemctl','--user','kill','--signal=SIGKILL',unit],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
 try:proc.wait(timeout=5)
 except subprocess.TimeoutExpired:proc.kill();proc.wait()
