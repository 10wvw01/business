#!/bin/bash
set -euo pipefail
python3 - <<'PY'
from scripts.v21.run import batch,logs,time,re
label=f"smoke-{time.time_ns()}"
batch(label,1)
time.sleep(1)
runtime=logs('runtime-node1')
node=logs('node-node1')
key=re.search('metric=e2e .*session='+label+'-0 ref=[^/]+/(.*)',runtime)[1]
task=re.search('point=T03 .*task=(\\S+) input='+re.escape(key),node)[1]
assert node.count('task='+task+' state=SUCCEEDED code=')==1
print('terminal and callback verified',task)
PY
