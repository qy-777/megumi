"""python -m studio.benchmark validate|run|resume|report|verify PLAN [--output DIR]"""
import argparse
from .runner import compile_plan, run

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('command', choices=['validate','run','resume','report','verify'])
    cli.add_argument('plan')
    cli.add_argument('--output',default='benchmark_run')
    args = cli.parse_args()
    if args.command=='validate':
        _,m = compile_plan(args.plan)
        print('valid',m['count'],m['digest'])
    else:
        print('completed',run(args.plan,args.output,mode=args.command))

if __name__=='__main__':
    main()
