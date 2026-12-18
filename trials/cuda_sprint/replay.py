"""Offline GPU rerun. Recompile archived code, rotate launch order, validate fresh inputs."""
from bench import *
import random
def check(op):
 names=[op+'0',op+'_shared1']+[f'{op}_{arm}{i}' for i in range(2,6) for arm in ('fixed','dynamic')]
 obj={n:read(n+'.json')[0] if n!=names[0] else initial(op) for n in names}
 samples={n:[] for n in names}
 for n in names:
  if n!=names[0]:
   assert obj[n]==json.loads(read(n+'.api.json')['reply'])
   assert obj[n]['code']==Path(n+'.cu').read_text(encoding='utf8')
  subprocess.run(['wsl.exe','-e','/usr/local/cuda/bin/nvcc','-arch=sm_89','--ptxas-options=-v','-cubin',n+'.cu','-o',n+'.bin'],check=True,capture_output=True)
 for seed in range(25,28):
  order=names.copy(); random.Random(seed).shuffle(order)
  for n in order:
   samples[n].append(measure(n+'.bin',obj[n]['grid'],obj[n]['block'],op,seed))
 save(op+'_retest.json',samples)
 return {n:statistics.median([r.get('ms',float('inf')) for r in v]) if all('ms' in r for r in v) else None for n,v in samples.items()}
if __name__=='__main__':
 for op in shapes:print(op,check(op),flush=True)
