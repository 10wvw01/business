"""Rebuild session evidence and per-process intervals from the original logs."""
import csv,gzip,math,os,re,statistics,sys
from collections import defaultdict
from pathlib import Path

def write(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)),lineterminator='\n')
        w.writeheader()
        w.writerows(rows)

def analyze(mode,hops):
    root=Path(os.getenv('OUT','test-results/v2.1'))/'performance'/mode
    batch=(root/'batch').read_text().strip()
    idx=defaultdict(list)
    points=[]
    for path in sorted(root.glob('*.log.gz')):
        pod=path.name.split('.')[0]
        with gzip.open(path,'rt') as f:
            for line in f:
                d=dict(re.findall(r'\b(\w+)=([^\s]*)',line))
                kind=d.get('point') or d.get('metric')
                if not kind:
                    kind=next((k for k in ('released','taken','callback','ack','committed') if k in d),None)
                if not kind:
                    continue
                d['pod']=pod
                if 'point' in d:
                    points.append(d)
                for key in ('session','input','output','message','task','key','released','taken','callback','attempt'):
                    if d.get(key):
                        idx[kind,key,d[key]].append(d)
    write(root/'points.csv',points)
    rows=[]
    for rnd in range(1,4):
        for phase,num in [('warm',50),('round',500)]:
            for i in range(num):
                sid=f'{batch}-{phase}{rnd}-{i}'
                row=dict(session=sid,phase=phase,round=rnd,state='UNKNOWN')
                rows.append(row)
                def one(kind,key,val):
                    group=idx[kind,key,val]
                    if len(group)!=1:
                        raise ValueError(f'{kind} x{len(group)}')
                    return group[0]
                try:
                    a=one('T11','session',sid)['input']
                    b=one('T13','session',sid)['output']
                    task=one('T03','input',a)['task']
                    msg=one('T15','output',b)['message']
                    row.update(input=a,output=b,task=task,message=msg,executions=len(idx['T09','task',task]),callbacks=len(idx['T17','session',sid]))
                    times={}
                    for j in [1,2,3,*range(7,19)]:
                        kind=f'T{j:02}'
                        key,val=('session',sid) if j in (1,11,12,13,17) else ('key',a) if j==2 else ('input',a) if j==10 else ('message',msg) if j in (15,16) else ('task',task)
                        point=one(kind,key,val)
                        times[j]=point
                        row[kind]=point['ns']
                    def interval(first,last):
                        x,y=times[first],times[last]
                        if x['pod']!=y['pod']:
                            raise ValueError('clock domains')
                        return (int(y['ns'])-int(x['ns']))/1000
                    row.update(e2e_us=interval(1,17),trigger_us=interval(2,3),local_dispatch_us=interval(7,8),
                               function_us=interval(9,14),get_us=interval(10,11),put_us=interval(12,13),callback_us=interval(16,17))
                    if times[18]['state']!='SUCCEEDED':
                        row['state']='FAILED'
                        raise ValueError(times[18]['state'])
                    if times[9]['pod']!='runtime-node'+str(hops+1) or times[18]['executor']!='node'+str(hops+1) or times[17]['pod']!='runtime-node1':
                        raise ValueError('executor or callback')
                    if one('ack','message',msg)['ack']!='true' or one('callback','callback',msg)['result']!='<nil>' or one('released','released',task)['state']!='SUCCEEDED':
                        raise ValueError('missing completion')
                    for obj in [a,b]:
                        if one('committed','key',obj)['notified']!='true' or one('minio_put','key',obj)['ok']!='true':
                            raise ValueError('write')
                        one('T02','key',obj)
                    gets=idx['minio_get','key',b]
                    if len(gets)!=2:
                        raise ValueError('result reads')
                    row.update(minio_input_put_us=int(one('minio_put','key',a)['ns'])/1000,
                               minio_output_put_us=int(one('minio_put','key',b)['ns'])/1000,
                               minio_input_get_us=int(one('minio_get','key',a)['ns'])/1000,
                               minio_result_reads_us=sum(int(g['ns']) for g in gets)/1000)
                    transfers=idx['T05','task',task]
                    if len(transfers)!=hops or len(idx['taken','taken',task])!=hops:
                        raise ValueError('handoff count')
                    path=['node1']
                    for hop,req in enumerate(transfers,1):
                        attempt=req['attempt']
                        for j in [4,5,6]:
                            point=one(f'T{j:02}','attempt',attempt)
                            times[j]=point
                            row[f'T{j:02}_hop{hop}']=point['ns']
                        if req['pod']!='node-node'+str(hop) or req['node']!='node'+str(hop+1) or one('taken','attempt',attempt)['pod']!='node-'+req['node']:
                            raise ValueError('wrong route')
                        path.append(req['node'])
                        row[f'attempt{hop}']=attempt
                        row[f'hop{hop}_us']=interval(5,6)
                        if hop==1:
                            row['selection_us']=interval(3,4)
                    if hops and times[18]['attempt']!=attempt:
                        raise ValueError('terminal attempt')
                    row.update(path='>'.join(path),state='SUCCEEDED')
                except (KeyError,ValueError) as e:
                    row['error']=str(e)
    write(root/'samples.csv',rows)
    summary=[]
    for rnd in (1,2,3,'all'):
        subset=[r for r in rows if r['phase']=='round' and rnd in ('all',r['round'])]
        ok=[r for r in subset if r['state']=='SUCCEEDED']
        failed=sum(r['state']=='FAILED' for r in subset)
        for metric in sorted({k for r in rows for k in r if k.endswith('_us')}|{'e2e_us'}):
            vals=sorted(r[metric] for r in ok if metric in r)
            stats=dict(round=rnd,metric=metric,n=len(subset),success=len(ok),failed=failed,unknown=len(subset)-failed-len(ok))
            if vals:
                stats['Mean']=round(statistics.mean(vals),3)
                for p in [50,90,95,99]:
                    stats[f'P{p}']=vals[math.ceil(p*len(vals)/100)-1]
            summary.append(stats)
            if metric=='e2e_us':
                print(mode,stats)
    write(root/'summary.csv',summary)
    return sum(r['state']!='SUCCEEDED' for r in rows)

if __name__=='__main__':
    modes=['local','single-hop','multi-hop']
    sys.exit(int(sum(analyze(mode,modes.index(mode)) for mode in (sys.argv[1:] or modes))>0))
