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

def tray_summary(status,connected,_=lambda text, **kw: text.format(**kw)):
    if not connected:return _('Memory Rescue — controller unavailable')
    mode=_( {'observe':'Observation','pause':'Automatic pause','emergency':'Emergency enabled'}.get(status.get('mode'),'Connecting'))
    if status.get('suspended'):mode=_('Suspended (saved: {mode})', mode=status.get('configured_mode','observe'))
    return _('Memory Rescue — {mode} · {count} paused', mode=mode, count=status.get('paused_count',0))


def format_required(value):
    """Round upward so a displayed target never understates the requirement."""
    import math
    return format_bytes(math.ceil((value or 0)/(1<<30)*10)/10*(1<<30)) if (value or 0)>=(1<<30) else format_bytes(math.ceil((value or 0)/(1<<20))*(1<<20))

def application_groups(apps,status):
    ordered=sorted(apps,key=lambda a:(not a.get('owned',False),-a.get('memory',0),a['id']))
    return ([a for a in ordered if a.get('owned') or actions_for(a,status)],
            [a for a in ordered if not a.get('owned') and not actions_for(a,status)])

def recovery_text(status,connected,_=lambda text, **kw: text.format(**kw)):
    import math
    if not connected:return _('Controller unavailable. Recovery cannot be confirmed; existing pauses may still need attention.'),0.
    r=status.get('recovery')
    if not r:return _('Waiting for recovery measurements from the controller.'),0.
    lines=[]
    if r.get('available_bytes') is not None and r.get('required_available_bytes') is not None:
        lines.append(_('Available: {available}  ·  Memory needed: {required}', available=format_bytes(r['available_bytes']), required=format_required(r['required_available_bytes'])))
    blockers=r.get('blockers',[])
    if 'measurement' in blockers:lines.append(_('Waiting for current memory and pressure measurements.'))
    if 'headroom' in blockers:lines.append(_('More available memory is needed: {amount} more.', amount=format_required(r.get('additional_available_bytes'))))
    if 'paused' in blockers:lines.append(_('{count} application paused. Resume or force-quit it.' if r.get('paused_count',0)==1 else '{count} applications paused. Resume or force-quit each one.', count=r.get('paused_count',0)))
    if 'pending' in blockers:lines.append(_('{count} actions pending. Waiting for them to finish.', count=r.get('pending_count',0)))
    if 'stalls' in blockers:lines.append(_('Memory stalls are still too high. The system is waiting too often for memory; waiting for recovery.'))
    if 'stability' in blockers:
        lines.append(_('Memory recovered. Checking stability: {count} seconds remaining.', count=math.ceil(r.get('stable_remaining_seconds') or 0)))
    elif r.get('can_hide'):lines.append(_('Ready to hide. Monitoring continues in the tray.'))
    elif 'measurement' not in blockers:lines.append(_('After these conditions clear, memory must remain stable for 10 seconds.'))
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

def home_status(status,_=lambda text: text):
    if status.get('suspended'):
        return _('Automatic intervention is suspended until Memory Rescue is reopened.')
    return _({'observe': 'Monitoring only. Memory Rescue will not act automatically.',
            'pause': 'Automatic pause is enabled.',
            'emergency': 'Automatic pause and emergency force-quit are enabled.'}.get(status.get('mode'), 'Waiting for monitoring status.'))

def status_warning(status, connected, _=lambda text: text):
    if not connected:
        return _('Controller unavailable. Existing pauses may still need recovery.')
    warnings=[]
    if status.get('upgrading'):
        warnings.append(_('Preparing for upgrade. Automatic intervention is disabled. Resolve paused applications and retry the upgrade, or cancel with memory-rescue cancel-uninstall.'))
    elif status.get('uninstalling'):
        warnings.append(_('Preparing for uninstall. Automatic intervention is disabled. Resolve paused applications and retry uninstall, or cancel with memory-rescue cancel-uninstall.'))
    if status.get('capability_errors'):
        errors=[]
        diagnostics=status.get('capability_diagnostics',[])
        for index,error in enumerate(status['capability_errors']):
            diagnostic=diagnostics[index] if index<len(diagnostics) and isinstance(diagnostics[index],dict) else {}
            code=diagnostic.get('code');params=diagnostic.get('params') or {}
            if code=='unsupported_os':error=_('MVP supports Ubuntu 24.04 or later')
            elif code=='missing_interface' and isinstance(params.get('path'),str):error=_('Required interface missing: {path}').format(path=params['path'])
            errors.append(error)
        warnings.append(_('Automatic intervention is not available: ') + '; '.join(errors))
    return '\n'.join(warnings)

class TranslatableNotice:
    """Retain a message key and its raw parameters for later language changes."""
    def __init__(self): self.key=None; self.params={}
    def set(self,key,**params): self.key=key; self.params=params
    def clear(self): self.key=None; self.params={}
    def render(self,translate):
        return translate(self.key,**self.params) if self.key is not None else None


def action_reasons(app, status, connected):
    """Advisory blockers for controls. The controller revalidates on use."""
    actions = ('pause', 'resume', 'quit', 'force-quit')
    if not connected:
        return dict.fromkeys(actions, 'Controller unavailable.')
    if status.get('active_session') is False:
        return dict.fromkeys(actions, 'An active local graphical session is required.')
    if app['id'] in status.get('pending', ()):
        return dict.fromkeys(actions, 'An action is already pending for this scope.')
    if not app.get('eligible') and not app.get('owned'):
        return dict.fromkeys(actions, 'No verified application scope for this action.')
    if app.get('frozen') and not app.get('owned'):
        return dict.fromkeys(actions, 'This scope is frozen outside Memory Rescue.')
    reasons = {}
    if app.get('owned'):
        reasons['pause'] = 'Memory Rescue already owns this pause.'
        reasons['quit'] = 'Resume this scope before requesting Quit.'
    else:
        reasons['resume'] = 'Memory Rescue does not own a pause for this scope.'
        if 'force-quit' not in actions_for(app,status):
            reasons['force-quit'] = 'Request Quit first, then wait eight seconds.'
        since = status.get('quit_at', {}).get(app['id'])
        if since is not None and (status.get('sample') or {}).get('at', 0)-since < 8:
            reasons['quit'] = 'A Quit request was made less than eight seconds ago.'
    if status.get('capability_errors'):
        reasons.update(dict.fromkeys(('pause','quit'), 'Intervention unavailable on this platform.'))
    elif status.get('uninstalling') or status.get('dialog_required') and status.get('can_close') is not True:
        reasons['pause'] = 'New pauses are unavailable during recovery or removal.'
    return reasons
