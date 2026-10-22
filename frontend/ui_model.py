def format_bytes(value):
    value=float(value or 0)
    for unit in ('B','KiB','MiB','GiB','TiB'):
        if value<1024 or unit=='TiB':return f'{value:.1f} {unit}'
        value/=1024

def actions_for(app,status):
    if not app.get('eligible'):return []
    if app.get('owned'):return ['resume','force-quit']
    if app.get('frozen'):return []
    result=['pause','quit']
    since=status.get('quit_at',{}).get(app['id'])
    if since is not None and (status.get('sample') or {}).get('at',0)-since>=8:result.append('force-quit')
    return result

def may_dismiss(status):
    return status.get('paused_count',0)==0 and status.get('can_close') is True

def may_quit(status):
    return status.get('paused_count') == 0 and status.get('pending') == []

def tray_summary(status,connected):
    if not connected:return 'Memory Rescue — controller unavailable'
    mode={'observe':'Observation','pause':'Automatic pause','emergency':'Emergency enabled'}.get(status.get('mode'),'Connecting')
    return f"Memory Rescue — {mode} · {status.get('paused_count',0)} paused"
