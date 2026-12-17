"""Run from any working directory. Uses Python 3.11+, with optional installed MEGUMI."""
import sys, subprocess
from pathlib import Path
if __name__=='__main__':
    folder=Path(__file__).resolve().parent
    with (folder/'verification.log').open('wb') as out:
        for name in ('reproduce.py','audit.py'):
            args=[sys.executable,'-B',name]
            if '--engine' in sys.argv and name=='reproduce.py':args.append('--engine')
            result=subprocess.run(args,cwd=folder,check=True,stdout=subprocess.PIPE)
            out.write(result.stdout.replace(b'\r\n',b'\n'))
            print(result.stdout.decode().strip())
