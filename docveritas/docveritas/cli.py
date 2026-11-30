import argparse
import json
import sys
from pathlib import Path
from . import __version__
from .core import LocalConnector, check, snapshot, drift, retrieval_eval

def load(path): return json.loads(Path(path).read_text(encoding='utf-8'))

def main(argv=None):
    p=argparse.ArgumentParser(prog='docveritas'); p.add_argument('--version',action='version',version=__version__)
    sub=p.add_subparsers(dest='command',required=True)
    for name in ('check','snapshot','drift','retrieve'):
        s=sub.add_parser(name); s.add_argument('root',type=Path); s.add_argument('--output',type=Path)
        if name=='check': s.add_argument('--evidence')
        if name=='drift': s.add_argument('--baseline',required=True)
        if name=='retrieve': s.add_argument('--dataset',required=True); s.add_argument('-k',type=int,default=3)
    a=p.parse_args(argv)
    try:
        c=LocalConnector(a.root); rc=0
        if a.command=='check':
            result=check(a.root,c,load(a.evidence) if a.evidence else None); rc={'pass':0,'fail':1,'no_checks':2,'incomplete':2}[result['status']]
        elif a.command=='snapshot': result=snapshot(c)
        elif a.command=='drift':
            result=drift(load(a.baseline),snapshot(c)); rc=int(any(result.values()))
        else: result=retrieval_eval(c,load(a.dataset),a.k)
        data=json.dumps(result,indent=2,ensure_ascii=False)+'\n'
        if a.output: a.output.write_text(data,encoding='utf-8')
        else: print(data,end='')
        return rc
    except (OSError, ValueError, TypeError, KeyError) as e:
        print(f'docveritas: {e}',file=sys.stderr); return 2

if __name__=='__main__': raise SystemExit(main())
