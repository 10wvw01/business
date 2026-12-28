"""Acceptance-only image. Require three registered schedulers and real queued work."""
import json,os,time,re,subprocess
from run import kub,logs,out,k
import sys

def interrupt(pod):
    # Local K3s only. Select exactly the container owned by the test Pod.
    cid=kub("get","pod",pod,"-o","jsonpath={.status.containerStatuses[0].containerID}").removeprefix("containerd://")
    assert re.fullmatch("[a-f0-9]{64}",cid)
    subprocess.run(["sudo","k3s","ctr","-n","k8s.io","tasks","kill","--signal","SIGKILL",cid],check=True)
    for _ in range(45):
        time.sleep(1)
        if int(kub("get","pod",pod,"-o","jsonpath={.status.containerStatuses[0].restartCount}"))>0:
            return
    raise TimeoutError(pod)

def fault(kind):
    root=out/'integration'/kind
    root.mkdir(parents=True,exist_ok=True)
    env=dict(os.environ,TEST_HANDOFF_ACK=kind)
    manifest=subprocess.check_output(['python3','scripts/v21/deploy.py','multi-hop'],env=env,text=True)
    (root/'deployment.json').write_text(manifest)
    pods=[i['metadata']['name'] for i in json.loads(manifest)['items'] if i['kind']=='Pod']
    try:
        kub('apply','-f','-',input=manifest)
        kub('wait','--for=condition=Ready','pod','--all','--timeout=90s')
        time.sleep(12)
        assert 'queue_barrier=full' in logs('runtime-node2')
        assert all('report node='+name in logs('node-node1') for name in ['node2','node3'])
        label=f'{kind}-{time.time_ns()}'
        kub('exec','runtime-node1','--','/bin/busybox','sh','-c',f'echo {label} 1 > /tmp/run')
        time.sleep(2)
        a=logs('node-node1')
        assert a.count('point=T18')==1 and 'state=SUCCEEDED' in a and 'executor=node3' in a
        assert a.index('resolve=')<a.index('point=T18')<a.index('point=T06')
        assert 'metric=e2e' in logs('runtime-node1') and 'handoff_ack=' in logs('node-node2')
        assert sum(logs('runtime-node'+str(i)).count('point=T09') for i in range(1,4))==1
        if kind=='drop' and os.getenv('LOCAL_K3S_FAULTS')=='1':
            assert a.count('resolve=')>=2
            interrupt('runtime-node3')
            time.sleep(5)
            (root/'runtime-before.log').write_text(kub('logs','runtime-node3','--previous'))
            assert 'registered identity' in logs('runtime-node3')
            assert 'point=T09' not in logs('runtime-node3')
            old=logs('node-node3')
            (root/'scheduler-before.log').write_text(old)
            interrupt('node-node3')
            time.sleep(22)
            epoch=lambda text:re.search(r'node=node3 epoch=(\S+)',text)[1]
            new=epoch(logs('node-node3'))
            assert epoch(old)!=new and 'report node=node3 epoch='+new in logs('node-node1')
        print(kind,'PASS',flush=True)
    finally:
        subprocess.run(k+['exec','runtime-node2','--','/bin/busybox','touch','/tmp/release'])
        time.sleep(.3)
        for pod in pods:
            (root/(pod+'.log')).write_text(logs(pod,-1))
        kub('delete','pod',*pods,'--timeout=90s')

for name in sys.argv[1:] or ['delay','drop']:
    fault(name)
