# business V2.0 · 业务详细设计

[本仓目录](README.md) · [接口契约](interfaces.md) · [数据结构](models.md)

## 1. 目标业务用例

```mermaid
flowchart TD
U[测试发起者] --> A([提交一批会话])
A --> B([按对象事件触发 TaskA])
B --> D([本地或远端转大写])
D --> E([原进程验证结果])
O[验收人员] --> V([关联任务与回调记录])
E --> V
```

*测试发起者提交输入，验收人员用同一会话核对函数执行和结果回调。*

单会话输入为 pheromone，预期输出 PHEROMONE。目标是在不改变业务函数调用方式的条件下，让不同节点执行同一份 SO，并把结果交回发起进程。

## 2–3. 业务进程和对象关系

```mermaid
flowchart TD
M[cmd/business-runtime] --> R[runtime.Run]
R --> A[业务 Actor]
R --> W[Worker Pool]
W --> T[TaskA]
A --> S[DataSDK]
T --> S
R --> B[NewResultNotify]
B --> S
B -->|ResultNotify| A
```

*Worker 执行 TaskA，业务 Actor 接收结果，两者通过 DataSDK 访问对象。*

```mermaid
classDiagram
Actor --> SessionDataA : Put
TaskA --> SessionDataA : Get
TaskA --> ResultDataB : Put
NewResultNotify --> ResultDataB : Get
NewResultNotify --> ResultNotify : 构建
Actor --> ResultNotify : 接收
Actor --> ResultDataB : 校验
```

*TaskA 把输入转换为结果对象，构造器提取会话标识，原 Actor 再读取结果校验内容。*

## 4–5. 业务开发契约与完整配置

[导出函数和 Actor 签名](interfaces.md) 由插件与宿主共同遵守。下列示例取自 [配置原件](https://github.com/10wvw01/node-scheduler/blob/feature/v2.0/config/app.json)，用于说明映射。部署直接取原件，禁止从 Markdown 重新生成。

```json
{
  "app_name": "smf-demo",
  "objects": [
    {
      "type": "SessionDataA",
      "event": {
        "category": "task",
        "type": "data-a-ready"
      }
    },
    {
      "type": "ResultDataB",
      "event": {
        "category": "actor",
        "type": "data-b-ready"
      }
    }
  ],
  "functions": [
    {
      "so_name": "libvoicetask.so",
      "func_name": "TaskA",
      "resource": {
        "cpu_cores": 0.5,
        "memory_mb": 64
      },
      "trigger_events": [
        {
          "category": "task",
          "type": "data-a-ready"
        }
      ]
    }
  ],
  "messages": [
    {
      "so_name": "libvoicetask.so",
      "func_name": "NewResultNotify",
      "attach_objs": true,
      "trigger_events": [
        {
          "category": "actor",
          "type": "data-b-ready"
        }
      ]
    }
  ]
}
```

| 字段 | 样例含义 |
|---|---|
| app_name | smf-demo 的配置、对象及注册作用域 |
| objects.type / event | Go 具名对象到类别、语义事件名 |
| functions.so_name / func_name | Runtime 在 libvoicetask.so 查找 TaskA |
| resource | 0.5 核和 64 MiB，经换算为 500m、67108864 字节 |
| trigger_events | 按 category 与 type 同时匹配 |
| messages | 构造器和回调规则，不创建第二个计算 Task |
| attach_objs | 为真时业务消息保留引用，样例必须为真 |

```mermaid
flowchart TD
A[SessionDataA] --> B[task / data-a-ready]
B --> T[TaskA]
T --> R[ResultDataB]
R --> M[actor / data-b-ready]
M --> N[NewResultNotify]
N --> C[来源 Actor]
```

*输入事件触发 TaskA，结果事件触发 NewResultNotify，整个会话只创建一个计算任务。*

## 6. TaskA

```mermaid
flowchart TD
A[校验输入引用] --> B[Get SessionDataA]
B --> C[bytes.ToUpper]
C --> D[保留 SessionID 并 Put ResultDataB]
D --> E{写入结果}
E -->|成功| K[返回 nil]
E -->|通知不明| U[记录待核查引用并返回 nil]
E -->|明确失败| F[返回 error]
```

*TaskA 把输入转成大写并保留会话标识。即使函数返回成功，也要单独核查结果通知。*

读取失败直接退出。plugin/main.go 与 business/actor.go 中旧 ref.ID 日志改用 Bucket 和 ObjectKey，避免丢失跨节点关联。

## 7. 结果通知

```mermaid
sequenceDiagram
participant R as 来源Runtime
participant B as 构造器
participant A as 业务Actor
participant P as 本地Pool
R->>B: NewResultNotify
B->>P: Get 结果
B-->>R: ResultNotify
R->>A: Bind 后 OnMessage
A->>P: Get 并校验大写内容
R->>A: Completed
A-->>R: 会话完成信号
```

*构造器第一次读结果以提取会话标识，业务 Actor 第二次读取并核对实际内容。*

## 8. SO 分发

一次构建的插件在各节点只读挂载。见 [全量分发与 K3s 部署](deployment.md)。

## 9. 本地会话

```mermaid
sequenceDiagram
participant A as 业务Actor
participant P as 本机Pool
participant N as 调度器
participant W as 本机Worker
A->>P: Put 输入
P->>N: task 事件
N->>W: TaskA
W->>P: Get 输入与 Put 结果
P->>N: actor 事件
N->>A: 构造通知并投递
A->>P: 读结果并完成
```

*本地场景中，两次对象写入都通知同一个调度器，回调在原进程完成。*

## 10. 双节点会话

```mermaid
sequenceDiagram
participant R as 业务进程A
participant A as 调度器A
participant B as 调度器B
participant W as 业务进程B
R->>A: 由 Pool 触发
A->>B: 本地资源不足后 Handoff
B-->>A: TAKEN
B->>W: 下发 TaskA
W->>W: 经 B 的 Pool 读取输入 写结果
B->>A: Task.Callback
A->>R: 构造并回调
B-->>A: Task.Completed
```

*A 负责接收回调，B 负责执行函数。两端通过对象引用共享输入和结果。*

## 11. 三节点会话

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

*B 接管后继续转发给 C，C 把回调和任务终态分别送回 A。*

图中 Pool 表示各节点自己的写入入口。回调与任务终态可交错。C 只写本地 Pool，A 通过本地 Pool 读取同一个 MinIO 对象。Source 从 A 传至 C 再返回 A。业务 Actor 和四个调度 Actor 的生命周期互相独立。

## 12–15. 部署、验证与性能

节点参数及批次入口见 [部署设计](deployment.md)。场景、打点、指标及证据要求见 [测试设计](test-design.md) 和 [数据结构](models.md)。
