# V2.1 三节点独立部署及验收

在 business 根目录执行。每台 K3s 节点均为 Linux amd64、cgroup v2，主机时钟同步。测试网络允许调度器之间直接访问各自的 TCP 18101、18102、18103，Pool 可连接同一 MinIO。请使用专用测试命名空间和独占对象前缀，先预建桶。构建机安装 Go 1.24.13、gcc、glibc、静态 busybox、Python 3、Git，配置对三仓的读取权限。

## 构建与分发

以下地址、SSH 目标与节点名按实际环境填写。控制机使用有权限的 kubectl。每次验收只构建一次。验收镜像含队列屏障与故障开关，普通部署用 make images。SO 仅在 Runtime 挂载。

```bash
export GOWORK=off GOTOOLCHAIN=local GOPRIVATE=github.com/10wvw01
export KUBECTL='sudo k3s kubectl' NAMESPACE=yunhe-v21
export NODES='worker-a@10.10.1.11,worker-b@10.10.1.12,worker-c@10.10.1.13'
export TEST_MINIO='minio.example.internal:9000' TLS=true BUCKET=yunhe-test PREFIX=smf-demo/
export OUT="$PWD/build/accept-$(date +%s)"
make acceptance-images
mkdir -p "$OUT/env"
cp build/{app.json,SHA256SUMS,modules.json,business.sha} "$OUT/env/"
for host in worker-a worker-b worker-c; do
  ssh "$host" 'mkdir -p ~/yunhe-v21/build'
  scp build/{yunhe-v21.tar,libvoicetask.so} "$host:yunhe-v21/build/"
  scp scripts/v21/install.sh "$host:yunhe-v21/"
  ssh "$host" 'cd ~/yunhe-v21 && bash install.sh'
done
$KUBECTL create namespace "$NAMESPACE"
$KUBECTL -n "$NAMESPACE" create secret generic storage --from-env-file=/secure/minio.env
$KUBECTL get nodes -o wide
```

本地的 /secure/minio.env 仅包含 MINIO_ACCESS_KEY 和 MINIO_SECRET_KEY 两行键值对，禁止进仓。TLS 使用系统信任链。每台机器的 /run 目录在系统重启后须重新创建。不同节点的 IPC 路径不能使用共享文件系统。

## 联合验证

```bash
python3 scripts/v21/run.py local single-hop multi-hop
python3 scripts/v21/analyze.py
python3 scripts/v21/faults.py delay drop
```

run.py 按场景选择前 1、2、3 台主机，创建独立的 Pool、Scheduler 和 Runtime Pod。它等待就绪和资源报告，以 50+500 次为一轮，每条路径独立执行三轮。node1 在远端路径限制为 400m，node2 为 2000m、896Mi，node3 为 1100m、512Mi。多跳时屏障填满 node2 实际队列，finally 释放。每个场景结束后保留压缩日志、配置与 Pod 列表并删除本轮 Pod。使用新的 OUT 目录保留每次运行。若中途失败，仍运行 analyze.py 复核已有场景，可传单个场景名。

points.csv 为原始打点，samples.csv 逐会话关联对象、任务、接管、回调与释放，summary.csv 输出每轮和合并的微秒统计。按同一 Pod 内同一进程的时间差计时，跨机只关联 ID。分位数使用最近秩。缺失记录归入 UNKNOWN。每次重跑前检查 Pod 无重启，使用完整日志。故障脚本检查 T18 先于 T06，丢弃回复后必须查询原目标。仅在三组 Pod 同属本地 K3s 时可设 LOCAL_K3S_FAULTS=1 额外中断测试容器进程。

## 常驻调试

```bash
MODE=local make deploy
make smoke
$KUBECTL -n "$NAMESPACE" get pods -o wide
$KUBECTL -n "$NAMESPACE" logs node-node1
```

此方式保留 Pod，可检查 node1 本地优先且 node2 得分更高。运行自动验收前清理该组 Pod。业务样例仅向 runtime-node1 写 /tmp/run。批次名唯一，每批 1 至 10000 个串行会话。v100.yaml 和 tests/e2e 的历史 V1 脚本不用于本次验收。
