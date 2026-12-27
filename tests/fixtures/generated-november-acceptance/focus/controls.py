import copy, json
from verify import verify

names='pointer_enter activate controller_focus dom_focus key_down sink deactivate key_up sink controller_replaced alt_tab_enter activate stale_focus ordinary_focus_request controller_focus dom_focus explicit_arm escape caption_click'.split()
events=[]
for i,name in enumerate(names,1):
    events.append(dict(seq=i,event=name,generation='A' if i<10 or i==13 else 'B',strong=i in (5,6,17),target='viewer'))
events[5].update(source=5,key='Alt',phase='down')
events[8].update(source=8,key='Alt',phase='up')
verify(events)
with open('generated-positive.jsonl','w') as f:
    for e in events: f.write(json.dumps(e,sort_keys=True)+'\n')
def check(mutate,wanted):
    data=copy.deepcopy(events); mutate(data)
    try: verify(data)
    except ValueError as exc: assert str(exc)==wanted
    else: raise AssertionError('bad trace accepted')
check(lambda e:e[12].update(strong=True),'implicit capture')
check(lambda e:e[15].update(target='caption'),'DOM focus did not reach viewer')
check(lambda e:e[12].update(generation='B'),'wrong callback generation')
check(lambda e:e[8].update(key='Tab'),'unexpected forwarding or missing release')
check(lambda e:e[8].update(source=18),'unexpected forwarding or missing release')
check(lambda e:e[17].update(strong=True),'local capture toggle failed')
check(lambda e:e[3].update(seq=0),'sequence gap')
check(lambda e:e.pop(10),'incomplete or reordered host observations')
print('1 positive and 8 negatives passed; generated traces only')
