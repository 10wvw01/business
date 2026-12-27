# business V2.0 详细设计

[详细设计](design.md) · [接口契约](interfaces.md) · [数据结构定义](models.md)

设计基线为 main 的 53e8f46e。本文描述 V2.0 目标行为，现有 V1.0 程序尚未实现。

## 联合部署

business 负责三仓构建、节点部署和验收。每节点运行一个 Pool、Scheduler 和样例 Runtime，共享本地 UDS 目录，节点间只开放 Actor 通信及到同一 MinIO 的访问。每个 Runtime 挂载相同全量 SO。Node 和 Pool 只读同一份 app.json，Node 独有 cluster.json。只有发起节点读取测试批次，其余节点正常注册并执行任务。

1. 固定 common、data-pool、node-scheduler、business 的提交，检查模块实际解析版本。统一工具链、CGO、平台和构建选项编译宿主与 SO。优先验证兼容 Go 1.24.13 的 Proto.Actor 提交。产物和清单一次构建分发至所有节点。
2. 初始化 MinIO 桶和应用前缀，每节点配置同一 endpoint，仅一个 Pool 清理。依次启动 Pool、Scheduler、Runtime，等待订阅、SO 注册、有效资源样本和预期成员集合。自动发现时种子可先启动。
3. 收集各节点配置摘要、SO 摘要、节点启动代次、采样及路由日志。未满足就绪条件前不发压。停机时先停止提交，再排空任务和回调。

## 样例时序

```mermaid
sequenceDiagram
 participant A as A 业务进程
 participant S as A 调度器
 participant B as B 调度器
 participant C as C 调度器
 participant R as C Runtime
 participant P as 本地 Pool 与共享 MinIO
 A->>P: Put SessionDataA
 P->>S: A 本地 Event
 S->>B: Handoff
 B-->>S: TAKEN
 B->>C: Handoff
 C-->>B: TAKEN
 C->>R: TaskA
 R-->>C: 入队
 C-->>S: Accepted
 R->>P: Get 输入并 Put 结果
 P->>C: C 本地 Event
 C->>S: Callback
 S->>A: MESSAGE_DELIVER
 A->>P: 构造器与 Actor 各 Get 一次
 A-->>S: MessageAck
 S-->>C: MessageAck
 R-->>C: 执行结束
 C-->>S: Completed
```

图中 Pool 表示各节点自己的写入入口。回调与任务终态可交错。C 只写本地 Pool，A 通过本地 Pool 读取同一个 MinIO 对象。Source 从 A 传至 C 再返回 A。业务 Actor 和四个调度 Actor 的生命周期互相独立。

## 联合验收矩阵

| 场景 | 控制条件 | 必须观察到 |
|---|---|---|
| 本地优先 | A 有可用进程，B 分数更高 | A 执行，零跨节点接管 |
| 单跳 | A 不足，B 满足 | B 执行，A 收到回调 |
| 多跳 | A 不足，B 节点分最高但本地队列满，C 可执行 | A→B→C，仅 C 执行，A 结算一次 |
| 阈值与负分 | 总量 4000m、4096 MiB，申请 1000m、1024 MiB | CPU 400m 排除，500m/512 MiB 入选且得分 −1 |
| 候选耗尽 | 全部进程不足或达到跳数上限 | 无重复节点，最后节点报告 FAILED |
| 时效与重启 | 阻断报告和直接同步，恢复后注入旧代次 | 3 s 过期、10 s 离线，新握手后旧包无效 |
| ACK 丢失 | 分别丢弃接管确认和事件确认 | 前者查原节点，后者不重写，均无重复执行 |
| 摘要冲突 | 一节点替换 SO 或 app.json | 不兼容节点不进入候选 |
| 对象回收 | 读有效、已过期及已删除对象 | 正常、OBJECT_EXPIRED、OBJECT_NOT_FOUND |

正常单会话应有 2 次 Put、3 次 Get、2 个事件、1 个 TaskA 执行、1 次回调。任务终态成功且结果校验通过才算成功。分开统计本地调度、每跳确认、MinIO 读写、函数执行和端到端耗时。端到端在发起进程内计时，跨机日志按 ID 关联，不直接相减单调时间。
