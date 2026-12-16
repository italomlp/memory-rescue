#!/usr/bin/python3
import sys,os,json,argparse,subprocess
os.environ['PYTHONDONTWRITEBYTECODE']='1'
import client

def main():
 p=argparse.ArgumentParser(prog='memory-rescue');sub=p.add_subparsers(dest='command',required=True)
 sub.add_parser('status');sub.add_parser('recover');sub.add_parser('export-logs');sub.add_parser('uninstall');sub.add_parser('cancel-uninstall');sub.add_parser('show');sub.add_parser('restore-extension')
 mode=sub.add_parser('mode');mode.add_argument('value',choices=['observe','pause','emergency'])
 renderer=sub.add_parser('renderer');renderer.add_argument('value',nargs='?',choices=['auto','cairo'])
 thresholds=sub.add_parser('thresholds');thresholds.add_argument('json')
 action=sub.add_parser('action');action.add_argument('target');action.add_argument('operation',choices=['pause','resume','quit','force-quit','reclaim']);action.add_argument('--override',action='store_true',help='Explicitly bypass resume headroom/force-quit waiting restrictions')
 args=p.parse_args()
 try:
  if args.command=='show':return subprocess.call(['/usr/bin/systemctl','--user','start','memory-rescue-ui.service']) or subprocess.call(['/usr/bin/python3','/usr/lib/memory-rescue/frontend.py','--show'])
  if args.command=='renderer':
   from renderer import load_renderer,save_renderer
   if args.value is None:print(load_renderer())
   else:
    save_renderer(args.value)
    print(f'Renderer preference saved: {args.value}. It applies after the UI service restarts.')
   return 0
  if args.command in ['status','recover']:print(json.dumps(client.status(),indent=2))
  elif args.command=='mode':client.call('SetMode','(s)',(args.value,),120000)
  elif args.command=='thresholds':client.call('SetThresholds','(s)',(args.json,),120000)
  elif args.command=='action':client.call('Action','(ssb)',(args.target,args.operation,args.override))
  elif args.command=='export-logs':print(client.call('ExportEvents'))
  elif args.command=='cancel-uninstall':client.call('CancelUninstall',timeout=120000)
  elif args.command=='restore-extension':
   status=client.status()
   if not status.get('uninstalling') or status.get('upgrading'):raise RuntimeError('Start uninstall preparation first')
   if status.get('paused_count') or status.get('pending'):raise RuntimeError('Resolve paused applications and pending actions first')
   record=status.get('extension_record')
   if record:
    from extension_control import restore
    print(restore(client,record))
   else:print('No extension settings need restoration for this user.')
  elif args.command=='uninstall':return subprocess.call(['/usr/bin/pkexec','/usr/bin/memory-rescue-controller','--uninstall'])
  return 0
 except Exception as e:print(f'Memory Rescue: {e}',file=sys.stderr);return 1
if __name__=='__main__':raise SystemExit(main())
