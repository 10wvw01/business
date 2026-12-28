"""Generate a Kubernetes List. Each entry in NODES is hostname@advertised-ip."""
import os,json,sys
from pathlib import Path
mode=sys.argv[1]
nodes=[v.split('@') for v in os.environ["NODES"].split(",")]
ns=os.getenv('NAMESPACE','yunhe-v21')
base='/opt/pheromone'
items=[]
def add(kind,name,**kw):
    items.append(dict(apiVersion="v1",kind=kind,metadata=dict(name=name,namespace=ns),**kw))
add("ConfigMap","application",data={"app.json":Path("build/app.json").read_text()})
for i,(host,ip) in enumerate(nodes,1):
    name=f'node{i}'
    addr=f'{ip}:{18100+i}'
    cfg=dict(node_id=name,actor=dict(provider='protoactor',listen=addr,advertise_addr=addr),
             discovery=dict(mode='auto',seed_nodes=[nodes[0][1]+':18101']),
             resource={},scheduling=dict(max_hops=0))
    pool=dict(endpoint=os.environ['TEST_MINIO'],use_tls=os.getenv('TLS')=='true',
              bucket=os.getenv("BUCKET","yunhe-test"),prefix=os.getenv('PREFIX','smf-demo/'),
              ttl_seconds=3600,cleanup_enabled=i==1,scan_interval_seconds=60,delete_grace_seconds=30,event_ack_timeout_ms=500)
    for role,cmd in [('pool','data-pool'),('node','node-scheduler'),('runtime','business-runtime')]:
        volumes=[]
        mounts=[]
        def mount(key,target,read=True,**volume):
            volumes.append(dict(name=key,**volume))
            mounts.append(dict(name=key,mountPath=target,readOnly=read))
        mount('ipc','/run/pheromone/ipc',False,hostPath=dict(path=f'/run/yunhe-v21/{name}',type='Directory'))
        env=[]
        cpu,mem=1000,512
        if role!='runtime':
            mount('app',base+'/config',configMap=dict(name='application'))
            key='cluster' if role=='node' else 'pool'
            add('ConfigMap',key+'-'+name,data={key+'.json':json.dumps(cfg if role=='node' else pool)})
            mount(key,base+'/settings',configMap=dict(name=key+'-'+name))
            env.append(dict(name='CLUSTER_CONFIG_PATH' if role=='node' else 'DATA_POOL_CONFIG_PATH',value=f'{base}/settings/{key}.json'))
        if role=='node' and i==2 and os.getenv('TEST_HANDOFF_ACK'):
            env.append(dict(name='TEST_HANDOFF_ACK',value=os.environ['TEST_HANDOFF_ACK']))
        if role=='pool':
            for key in ['MINIO_ACCESS_KEY','MINIO_SECRET_KEY']:
                env.append(dict(name=key,valueFrom=dict(secretKeyRef=dict(name='storage',key=key))))
        if role=='runtime':
            mount('plugins',base+'/so',hostPath=dict(path='/srv/yunhe-v21/so',type='Directory'))
            cpu,mem=[(1200 if mode=='local' else 400,512),(2000,896),(1100,512)][i-1]
            if mode=='multi-hop' and i==2:
                env.append(dict(name='QUEUE_BARRIER',value='1'))
        container=dict(name=role,image='yunhe-v21:implementation',imagePullPolicy='Never',command=[base+'/'+cmd],env=env,
          resources=dict(limits=dict(cpu=f'{cpu}m',memory=f'{mem}Mi'),requests=dict(cpu='50m',memory='64Mi')),
          securityContext=dict(allowPrivilegeEscalation=False,capabilities=dict(drop=['ALL'])),
          readinessProbe={'exec':dict(command=['/bin/busybox','test','-f','/tmp/ready']),'periodSeconds':2},
          volumeMounts=mounts)
        add('Pod',role+'-'+name,spec=dict(nodeName=host,hostNetwork=True,automountServiceAccountToken=False,
          securityContext=dict(runAsUser=15000,runAsGroup=15000,runAsNonRoot=True),volumes=volumes,containers=[container]))
print(json.dumps(dict(apiVersion='v1',kind='List',items=items),indent=2))
