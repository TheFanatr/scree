"""Acceptance reader for a future disposable Windows focus trace; no input injection."""
import json, sys

def verify(events):
    def check(ok, reason):
        if not ok: raise ValueError(reason)

    prefix = ['pointer_enter', 'activate', 'controller_focus', 'dom_focus', 'key_down',
              'deactivate', 'key_up', 'controller_replaced', 'alt_tab_enter',
              'activate', 'stale_focus', 'ordinary_focus_request', 'controller_focus',
              'dom_focus', 'explicit_arm', 'escape', 'caption_click']
    check([e['event'] for e in events if e['event']!='sink']==prefix, 'incomplete or reordered host observations')
    check(all(e['seq']==i for i,e in enumerate(events,1)), 'sequence gap')
    host=[e for e in events if e['event']!='sink']
    by_event={e['event']:e for e in host}
    before=by_event['key_down']
    release=by_event['key_up']
    cut=by_event['controller_replaced']['seq']
    current=by_event['controller_replaced']['generation']
    original=before['generation']
    check(original!=current, 'generation not replaced')
    check(all(e['generation']==(original if e['seq']<cut or e['event']=='stale_focus' else current) for e in host), 'wrong callback generation')
    check([e['target'] for e in host if e['event']=='dom_focus']==['viewer','viewer'], 'DOM focus did not reach viewer')
    check(all(e['strong'] is False for e in host if by_event['deactivate']['seq']<=e['seq']<by_event['explicit_arm']['seq']), 'implicit capture')
    check(by_event['explicit_arm']['strong'] is True and by_event['escape']['strong'] is False and by_event['caption_click']['strong'] is False, 'local capture toggle failed')
    sink=[e for e in events if e['event']=='sink']
    check([(e['source'],e['generation'],e['key'],e['phase']) for e in sink]==[(before['seq'],original,'Alt','down'),(release['seq'],original,'Alt','up')], 'unexpected forwarding or missing release')
    check(before['seq']<sink[0]['seq']<by_event['deactivate']['seq'] and release['seq']<sink[1]['seq']<cut, 'sink did not receive in the correct interval')

if __name__=='__main__':
    with open(sys.argv[1]) as f: verify([json.loads(line) for line in f if line.strip()])
    print('pass')
