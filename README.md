# Business V2.1

[三节点构建、部署、故障与性能验收](scripts/v21/README.md) · [本次验收记录](test-results/v2.1/summary.md)

# business V2.0 设计

[V2.0 文档目录](docs/v2.0/README.md) · [详细设计](docs/v2.0/design.md) · [接口契约](docs/v2.0/interfaces.md) · [数据结构定义](docs/v2.0/models.md)

[node-scheduler V2.0](https://github.com/10wvw01/node-scheduler/tree/feature/v2.0/docs/v2.0) · [data-pool V2.0](https://github.com/10wvw01/data-pool/tree/feature/v2.0/docs/v2.0)

本分支当前仅提交设计文档。以下构建和运行说明对应 V1.0。

---

# business V1.0

[概要设计](docs/overview.md) · [详细设计](docs/design.md) · [使用说明](docs/usage.md)

基线为 [Pheromone-mini V1.5.0](https://github.com/10wvw01/Pheromone-mini/tree/e5f662eb99742148158d8026b299b164f43853a9)。本仓提供示例 Actor、对象、TaskA、NewResultNotify、业务进程入口和联合验收。使用 Linux amd64、Go 1.24.13、CGO、gcc、Python 3。

## 独立构建

- make build 编译业务进程和插件并检查两种函数签名。make vet 和 make test 执行静态检查、普通测试与竞态测试。
- make build-all 使用 go.mod 锁定的模块，构建三个程序及一个业务插件，从 node-scheduler/config/app.json 提取唯一配置。在 build 下记录模块、业务提交和产物摘要。默认无需克隆其他仓库。
- 联合开发时在三个同级仓库的父目录执行 go work init ./business ./data-pool ./node-scheduler ./node-scheduler/common。发布验证时设置 GOWORK=off。
- scripts/smoke.sh 在具有 CPU 和内存配额、独立 /tmp 的临时 Linux 环境运行 100 次三进程闭环，需要 UDS、memfd 和 cgroup v2。先执行 make build-all。

## 单节点 K3s

使用专用测试节点、静态 /usr/bin/busybox、glibc、sudo 和 cgroup v2。make deploy 会替换 pheromone-v100 命名空间中本样机的部署，清空原内存数据。Node 和 Pool 只读同一配置，仅 source 挂载 SO。主机部署目录 /srv/pheromone-mini/v1.0.0，IPC 目录 /run/pheromone-mini/v1.0.0/ipc。只允许可信程序接入。

make e2e 执行三轮首请求、50 次预热及 500 次正式采样。插件已在注册时预加载，cold 仅表示首请求。结果在 build/v100-results。额外验收脚本位于 tests/e2e，faults.py、resolve.py 和 queue_full.py 会暂停或重启样机进程，仅限专用测试环境。soak.py 验证 2400 次会话。verify.py 用于完整归档核验。

## 开发契约

业务类型和 Actor 位于 business，导出函数位于 plugin。TaskA 读取 SessionDataA，转大写后写入 ResultDataB。Runtime 依据 Node 路由请求在进程内调用 NewResultNotify 并通知 Actor。更新业务函数时同步更新 [Node 配置](https://github.com/10wvw01/node-scheduler/blob/main/config/app.json)，升级模块依赖后重新构建部署。

在全新专用节点执行 bash scripts/accept.sh 可生成 build/ack-e2e 完整归档并离线核验。GitHub Actions 的 Single node acceptance 工作流使用临时节点，支持手动复跑。
