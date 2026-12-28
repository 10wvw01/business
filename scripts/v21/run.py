"""Run from business/. Use a dedicated namespace and a pre-created Secret."""
import gzip,json,os,re,shlex,subprocess,sys,time
from pathlib import Path

k=shlex.split(os.getenv('KUBECTL','sudo k3s kubectl'))+['-n',os.getenv('NAMESPACE','yunhe-v21')]
out=Path(os.getenv('OUT','test-results/v2.1'))
hosts=os.environ['NODES'].split(',')
def kub(*args,**kw):
    return subprocess.check_output(k+list(args),text=True,**kw)
def logs(pod,tail=200):
    return kub('logs',pod,'--tail='+str(tail))
def batch(label,count):
    print(label,count,flush=True)
    kub('exec','runtime-node1','--','/bin/busybox','sh','-c',f'echo {label} {count} > /tmp/job && /bin/busybox mv /tmp/job /tmp/run')
    deadline=time.monotonic()+180
    while time.monotonic()<deadline:
        time.sleep(1)
        text=logs('runtime-node1',60)
        if 'end_round='+label in text:
            if 'session='+label+'-'+str(count-1)+' ' not in text:
                raise RuntimeError(text[-1000:])
            return
    raise TimeoutError(label)
def run(mode,count):
    env=dict(os.environ,NODES=','.join(hosts[:count]))
    manifest=subprocess.check_output(['python3','scripts/v21/deploy.py',mode],env=env,text=True)
    root=out/'performance'/mode
    root.mkdir(parents=True,exist_ok=True)
    (root/'deployment.json').write_text(manifest)
    pods=[x['metadata']['name'] for x in json.loads(manifest)['items'] if x['kind']=='Pod']
    label=f'v21-{mode}-{time.time_ns()}'
    (root/'batch').write_text(label)
    try:
        kub('apply','-f','-',input=manifest)
        kub('wait','--for=condition=Ready','pod','--all','--timeout=90s')
        (root/'pods.txt').write_text(kub('get','pods','-o','wide'))
        for _ in range(30):
            snapshots=[logs('node-node'+str(i+1)) for i in range(count)]
            if all(len(set(re.findall(r'report node=(node\d+)',s)))==count-1 and 'sample=' in s for s in snapshots):
                break
            time.sleep(1)
        else:
            raise RuntimeError('missing resource reports')
        if mode=='multi-hop':
            assert 'queue_barrier=full' in logs('runtime-node2') and 'slots=0' in snapshots[1]
            def available(node):
                return tuple(map(int,re.findall(r'report node='+node+r' .*cpu_m:(\d+)\s+memory_bytes:(\d+)',snapshots[0])[-1]))
            assert all(x>y for x,y in zip(available('node2'),available('node3')))
        for i in range(1,4):
            batch(label+f'-warm{i}',50)
            batch(label+f'-round{i}',500)
        time.sleep(1)
    finally:
        if mode=='multi-hop':
            subprocess.run(k+['exec','runtime-node2','--','/bin/busybox','touch','/tmp/release'])
            time.sleep(.3)
        for pod in pods:
            with gzip.open(root/(pod+'.log.gz'),'wt') as f:
                f.write(logs(pod,-1))
        kub('delete','pod',*pods,'--timeout=90s')

if __name__=="__main__":
    for mode in sys.argv[1:] or ['local','single-hop','multi-hop']:
        count={'local':1,'single-hop':2,'multi-hop':3}[mode]
        if len(hosts)<count:
            raise ValueError("insufficient NODES")
        run(mode,count)
