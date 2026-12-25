# business V1.0 · 使用说明

[仓库首页](../README.md) · [概要设计](overview.md) · [详细设计](design.md) · [使用说明](usage.md)

## 1. 从干净检出开始

在 Linux amd64 主机准备 Git、Go 1.24.13、gcc、make 和 Python 3。以下命令在 business 根目录执行。首次获取依赖需要网络或已有模块缓存。

```bash
export GOWORK=off CGO_ENABLED=1
go mod verify
make build-all
make vet
make test
sha256sum -c build/SHA256SUMS
```

make build 只生成业务程序和插件。make build-all 另外获取锁定版本的调度器、数据池及 app.json。校验清单应有 5 项 OK。用 `go list -m all` 查看实际依赖，避免把其他仓库 main 的内容误当作本次构建输入。

## 2. 运行方式

| 目标 | 命令 | 条件与影响 |
|---|---|---|
| 三进程快速验证 | `make smoke` | 需要 sudo、systemd、cgroup v2 和 UDS。创建三个临时服务，检查 100 次会话后停止 |
| 部署三 Pod | `make deploy` | 专用单节点 K3s，替换当前样机部署，池内对象会丢失 |
| 已部署环境性能验证 | `make e2e` | 重启 source，执行 3 轮，每轮 1 次首请求、50 次预热、500 次正式采样 |
| 全量回归 | `bash scripts/accept.sh` | 自带部署，包含故障注入、进程暂停与重启、队列满和 2400 次稳定性验证 |

**只在专用测试节点执行部署和故障注入。** K3s 需要可用的 containerd、静态 /usr/bin/busybox、glibc、sudo 和 cgroup v2。先确认只有预期节点。不要同时运行两套验收脚本。

```bash
sudo k3s kubectl get nodes -o wide
make deploy
sudo k3s kubectl -n pheromone-v100 get pods -o wide
sudo k3s kubectl -n pheromone-v100 logs deploy/source --tail=20
```

三个 Pod 应在同一节点且均为 Ready。检查 source 是否打印 registered identity。宿主机配置和 SO 位于 `/srv/pheromone-mini/v1.0.0`，IPC 位于 `/run/pheromone-mini/v1.0.0/ipc`。部署脚本使用 UID/GID 15000。不要给 Node 添加 SO 挂载。

## 3. 手工触发一轮

确认没有其他批次运行。下面的命令通过原子重命名向 Actor 提交批次名 demo 和数量 1。

```bash
sudo k3s kubectl -n pheromone-v100 exec deploy/source -- /bin/busybox sh -c 'echo "demo 1" > /tmp/in && /bin/busybox mv /tmp/in /tmp/run'
sleep 2
sudo k3s kubectl -n pheromone-v100 logs deploy/source --tail=30
sudo k3s kubectl -n pheromone-v100 logs deploy/node --tail=20
sudo k3s kubectl -n pheromone-v100 logs deploy/pool --tail=10
```

source 中应出现 `session=demo-0` 的 metric=e2e 和 end_round=demo，Node 中有 SUCCEEDED 和消息 result=<nil>。若超时，先查 source 的 put error、Node 的 decision，再查 Pool 的 pressure、notify_errors、owners。重复试验请更换批次名。

make e2e 默认输出 `build/v100-results/latency.csv`，单位为微秒。cold 指注册完成后的首请求。全量验收输出 `build/ack-e2e/`，成功标志为 `offline checks passed`。完整验收前请归档既有结果，避免旧目录影响复跑。工作流见 [Linux 集成](../.github/workflows/verify.yml) 和 [K3s 验收](../.github/workflows/accept.yml)。

## 4. 三仓联合开发

在同一父目录检出 business、node-scheduler、data-pool。下列初始化命令只在还没有 go.work 的父目录执行一次。已有工作区用 go work use 添加缺失模块。

```bash
unset GOWORK
go work init ./business ./node-scheduler ./node-scheduler/common ./data-pool
cd business
go env GOWORK
make build-all
cmp build/app.json ../node-scheduler/config/app.json
```

新增函数时，先修改 [业务类型](../business/types.go) 与 [插件](../plugin/main.go)，再同步更新调度仓 config/app.json，核对对象名、事件类别、函数名和签名。同步调整 [插件测试](../tests/integration/load_test.go) 和依赖特定业务逻辑的 E2E 断言。联合验证通过后固定新依赖版本，关闭工作区再构建一次。不要直接改 build 下的配置副本。

## 5. 停止测试部署

下列命令会停止三个样机进程，清空内存对象，保留命名空间、宿主机配置和本地测试记录。仅在确认要停止该样机时运行。

```bash
sudo k3s kubectl -n pheromone-v100 delete deployment node pool source
```
