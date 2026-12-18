import json,statistics,os
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
def read(k):return json.loads(Path(k+'.json').read_bytes())
def tokens(k):return read(k+'.api')['usage']['total_tokens']
for op in ('transpose','softmax'):
 data=read(op+'_timing')
 ms={k:statistics.median(v) for k,v in data.items()}
 init=ms[op+'0']
 print(op,'initial',init)
 for arm in ('fixed','dynamic'):
  names=[op+'_shared1']+[op+'_'+arm+str(i) for i in range(2,6)]
  costs=sum(map(tokens,names))+ (sum(tokens(op+'_prof'+str(i)) for i in range(1,5)) if arm=='fixed' else 0)
  best=min(ms[k] for k in names if k in ms)
  print(arm,'ms',best,'speedup',init/best,'tokens',costs,'valid',sum(k in ms for k in names))
  for k in names:
   obj,r=read(k)
   print(k,'block',obj['block'],'online',r.get('ms',r.get('failed')),'retest',ms.get(k),'reg/smem/spill',r['reg'],r['smem'],r['spill'])
print('billed tokens',sum(json.loads(p.read_bytes())['usage']['total_tokens'] for p in Path('.').glob('*.api.json')))
