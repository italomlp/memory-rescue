def format_bytes(value):
    value=float(value or 0)
    for unit in ('B','KiB','MiB','GiB','TiB'):
        if value<1024 or unit=='TiB':return f'{value:.1f} {unit}'
        value/=1024

def actions_for(app,status):
    if app.get('owned'):return ['resume','force-quit']
    if not app.get('eligible'):return []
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
    if status.get('suspended'):mode='Suspended (saved: '+status.get('configured_mode','observe')+')'
    return f"Memory Rescue — {mode} · {status.get('paused_count',0)} paused"


def format_required(value):
    """Round upward so a displayed target never understates the requirement."""
    import math
    return format_bytes(math.ceil((value or 0)/(1<<30)*10)/10*(1<<30)) if (value or 0)>=(1<<30) else format_bytes(math.ceil((value or 0)/(1<<20))*(1<<20))

def application_groups(apps,status):
    ordered=sorted(apps,key=lambda a:(not a.get('owned',False),-a.get('memory',0),a['id']))
    return ([a for a in ordered if a.get('owned') or actions_for(a,status)],
            [a for a in ordered if not a.get('owned') and not actions_for(a,status)])

def recovery_text(status,connected):
    import math
    if not connected:return 'Controller unavailable. Recovery cannot be confirmed; existing pauses may still need attention.',0.
    r=status.get('recovery')
    if not r:return 'Waiting for recovery measurements from the controller.',0.
    lines=[]
    if r.get('available_bytes') is not None and r.get('required_available_bytes') is not None:
        lines.append(f"Available: {format_bytes(r['available_bytes'])}  ·  Memory needed: {format_required(r['required_available_bytes'])}")
    blockers=r.get('blockers',[])
    if 'measurement' in blockers:lines.append('Waiting for current memory and pressure measurements.')
    if 'headroom' in blockers:lines.append(f"More available memory is needed: {format_required(r.get('additional_available_bytes'))} more.")
    if 'paused' in blockers:lines.append(f"{r.get('paused_count',0)} {'application' if r.get('paused_count',0)==1 else 'applications'} paused. Resume or force-quit each one.")
    if 'pending' in blockers:lines.append(f"{r.get('pending_count',0)} actions pending. Waiting for them to finish.")
    if 'stalls' in blockers:lines.append('Memory stalls are still too high. The system is waiting too often for memory; waiting for recovery.')
    if 'stability' in blockers:
        lines.append(f"Memory recovered. Checking stability: {math.ceil(r.get('stable_remaining_seconds') or 0)} seconds remaining.")
    elif r.get('can_hide'):lines.append('Ready to hide. Monitoring continues in the tray.')
    elif 'measurement' not in blockers:lines.append('After these conditions clear, memory must remain stable for 10 seconds.')
    return '\n'.join(lines),min(1.,max(0.,r.get('stable_for_seconds',0)/10))

class SettingsDraft:
    def __init__(self):self.configured=None;self.mode=None
    @property
    def dirty(self):return self.mode is not None and self.mode!=self.configured
    def receive(self,mode):
        dirty=self.dirty
        self.configured=mode
        if not dirty:self.mode=mode
    def edit(self,mode):self.mode=mode
    def saved(self,mode):self.configured=self.mode=mode

def home_status(status):
    if status.get('suspended'):
        return 'Automatic intervention is suspended until Memory Rescue is reopened.'
    return {'observe': 'Monitoring only. Memory Rescue will not act automatically.',
            'pause': 'Automatic pause is enabled.',
            'emergency': 'Automatic pause and emergency force-quit are enabled.'}.get(status.get('mode'), 'Waiting for monitoring status.')

def status_warning(status, connected):
    if not connected:
        return 'Controller unavailable. Existing pauses may still need recovery.'
    warnings=[]
    if status.get('upgrading'):
        warnings.append('Preparing for upgrade. Automatic intervention is disabled. Resolve paused applications and retry the upgrade, or cancel with memory-rescue cancel-uninstall.')
    elif status.get('uninstalling'):
        warnings.append('Preparing for uninstall. Automatic intervention is disabled. Resolve paused applications and retry uninstall, or cancel with memory-rescue cancel-uninstall.')
    if status.get('capability_errors'):
        warnings.append('Automatic intervention is not available: ' + '; '.join(status['capability_errors']))
    return '\n'.join(warnings)
