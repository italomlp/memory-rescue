"""Synthetic recovery data, never installed with the application."""

def recovery_preview():
    apps=[]
    for n,label,memory in [(1,'Example build',6<<30),(2,'Example editor',4<<30),(3,'Example browser',2<<30)]:
        apps.append({'id':f'preview:{n}','label':label,'unit':f'app-preview-{n}.scope','memory':memory,'anon':memory,'swap':512<<20 if n<3 else 0,'eligible':True,'owned':n<3,'frozen':n<3,'reason':''})
    return {'version':'preview','mode':'pause','severity':'pressure','sample':{'total':16<<30,'available':300<<20,'at':0},'memory_full_fraction':0.08,'applications':apps,'paused_count':2,'can_close':False,'dialog_required':True,'capability_errors':[],'events':[],'pending':[],'quit_at':{},'active_session':True,'uninstalling':False}

def preview_action(status,ident,action,now):
    app=next(a for a in status['applications'] if a['id']==ident)
    if action=='pause':app['owned']=app['frozen']=True
    elif action=='resume':
        reserve=max(1<<30,status['sample']['total']*.1)+app.get('swap',0)
        if status['sample']['available']<=reserve or status.get('memory_full_fraction',0)>=.01:
            raise ValueError('Insufficient headroom to resume. Force Quit a simulated application first.')
        app['owned']=app['frozen']=False
    elif action=='force-quit':
        status['applications'].remove(app)
        status['sample']['available']+=app['memory']
    elif action=='quit':status['quit_at'][ident]=now
    status['paused_count']=sum(a['owned'] for a in status['applications'])
    status['stable_since']=now
    preview_tick(status,now)

def preview_tick(status,now):
    status['sample']['at']=now
    healthy=status['sample']['available']>max(1<<30,status['sample']['total']*.1)
    stable=healthy and status['paused_count']==0
    status['memory_full_fraction']=0 if healthy else .08
    status['can_close']=stable and now-status.get('stable_since',now)>=10
    status['severity']='normal' if stable else 'pressure'
    return status
