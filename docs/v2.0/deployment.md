# business V2.0 · 多节点部署

[本仓目录](README.md) · [接口契约](interfaces.md) · [数据结构](models.md)

部署目标是让 A、B、C 都能独立收事件、调度任务和执行业务函数。三台机器共享 MinIO，每台机器上的调度器、数据池和业务进程各自运行在独立 Pod 中。

## Kubernetes / K3s 拓扑

```mermaid
flowchart TD
subgraph A[节点 A 发起]
NA[调度 Pod] <-->|UDS| RA[业务 Pod]
RA --> PA[Pool Pod]
PA --> NA
end
subgraph B[节点 B 中转]
NB[调度 Pod] <-->|UDS| RB[业务 Pod]
RB --> PB[Pool Pod]
PB --> NB
end
subgraph C[节点 C 执行]
NC[调度 Pod] <-->|UDS| RC[业务 Pod]
RC --> PC[Pool Pod]
PC --> NC
end
NA <-->|接管| NB
NB <-->|接管| NC
NC -->|终态与回调| NA
PA --> M[(MinIO)]
PB --> M
PC --> M
```

*A 发起、B 中转、C 执行。三个节点各有本地调度器和数据池，共用 MinIO。*

图中角色对应多跳用例，每个调度器均具备全部能力。三个 Pod 可使用按节点标签选择的三组 DaemonSet，保证每个目标节点各一份。节点本地 hostPath 挂载同一个 IPC 目录，跨节点不共享该目录。远端公布地址必须稳定且可达，不能用会随机分流到多个节点的服务地址表示 NodeID。

## 联合部署

business 负责三仓构建、节点部署和验收。每节点运行一个 Pool、Scheduler 和样例 Runtime，共享本地 UDS 目录，节点间只开放 Actor 通信及到同一 MinIO 的访问。每个 Runtime 挂载相同全量 SO。Node 和 Pool 只读同一份 app.json，Node 独有 cluster.json。只有发起节点读取测试批次，其余节点正常注册并执行任务。

1. 固定 common、data-pool、node-scheduler、business 的提交，检查模块实际解析版本。统一工具链、CGO、平台和构建选项编译宿主与 SO。优先验证兼容 Go 1.24.13 的 Proto.Actor 提交。产物和清单一次构建分发至所有节点。
2. 初始化 MinIO 桶和应用前缀，每节点配置同一 endpoint，仅一个 Pool 清理。依次启动 Pool、Scheduler、Runtime，等待订阅、SO 注册、有效资源样本和预期成员集合。自动发现时种子可先启动。
3. 收集各节点配置摘要、SO 摘要、节点启动代次、采样及路由日志。未满足就绪条件前不发压。停机时先停止提交，再排空任务和回调。

## 全量插件和配置

```mermaid
flowchart TD
A[锁定模块 工具链与构建参数] --> B[编译 Runtime 和全量 SO]
B --> C[验证导出签名并生成摘要]
C --> D[同一制品发到所有 Runtime]
E[原始 app.json] --> N[所有 Scheduler 和 Pool]
D --> G[登记清单]
N --> G
G --> H[握手比较配置和清单摘要]
```

*各 Runtime 接收同一套 SO，调度器注册时核对制品摘要和应用配置。*

| 挂载 | 可访问进程 | 作用 |
|---|---|---|
| app.json | Scheduler、Pool | 只读同一字节副本 |
| cluster.json | Scheduler | 每节点唯一 node_id 和公布地址 |
| SO 目录 | Runtime | 全量只读 |
| IPC_DIR | 本机三个进程 | Unix Socket，禁止异节点复用 |
| 存储凭据与 CA | Pool | 同一 MinIO endpoint 与应用前缀 |

## 联调顺序

先检查 [调度参数](https://github.com/10wvw01/node-scheduler/blob/feature/v2.0/docs/v2.0/configuration.md) 与 [存储参数](https://github.com/10wvw01/data-pool/blob/feature/v2.0/docs/v2.0/configuration.md)，再按握手就绪信号启动测试。仅 A 的 Runtime 接收 /tmp/run 批次文件，示例内容为 `v20-local 50`。B、C 只接收任务。批次名全局唯一，单批次数 1 到 10000。统计时丢弃预热批次。现有单节点脚本仅作迁移参考，不直接用于 V2.0 验收。

失败时停止新批次、导出各节点日志和版本清单，按会话隔离未决任务。回滚要整组恢复配套协议和应用配置，保留测试前缀内未过期对象。
