"""Time verified binaries back-to-back; no CPU input generation between candidates."""
from bench import *
import random
for op,(n,m) in shapes.items():
 valid=read(op+'_retest.json')
 a=cp.asarray(np.random.default_rng(24).normal(0,4,(n,m)).astype('f'));b=cp.empty_like(a)
 funcs={}
 for k,v in valid.items():
  if any('failed' in r for r in v):continue
  obj=initial(op) if k==op+'0' else read(k+'.json')[0]
  fn=cp.RawModule(path=k+'.bin').get_function('run')
  funcs[k]=lambda f=fn,o=obj:f(tuple(o['grid']),tuple(o['block']),(a,b,np.int32(n),np.int32(m)))
 samples={k:[] for k in funcs}
 rng=random.Random(24)
 s,t=cp.cuda.Event(),cp.cuda.Event()
 for i in range(36):
  keys=list(funcs);rng.shuffle(keys)
  for k in keys:
   go=funcs[k]
   for _ in range(4):go()
   s.record()
   for _ in range(20):go()
   t.record();t.synchronize()
   if i>=5:samples[k].append(cp.cuda.get_elapsed_time(s,t)/20)
 save(op+'_timing.json',samples)
