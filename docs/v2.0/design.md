# business V2.0 · 业务详细设计

[本仓目录](README.md) · [接口契约](interfaces.md) · [数据结构](models.md)

样例用一次大小写转换验证跨节点执行。A 的业务 Actor 写入 `pheromone`，某个 Runtime 执行 `TaskA`，最后由 A 的原进程取回并核对 `PHEROMONE`。函数运行位置可以变，接收结果的进程保持不变。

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

## 2–3. 业务进程里的三个角色

业务 Actor 发起请求并核对结果。worker 调用 `TaskA` 做转换。`NewResultNotify` 从结果中取出会话 ID，生成发给原 Actor 的通知。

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

## 6. TaskA 怎样处理输入

`TaskA` 从任务参数中取得一个输入引用，读出原始字节，转成大写，再把结果和原会话 ID 一起写入数据池。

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

## 7. 为什么回调时要读两次结果

样例把生成通知和核对实际内容分开。只有会话 ID、状态码和结果字节都符合预期，发起者才把该会话记为成功。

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

每台节点都要能执行相同函数，所以同一次构建产出的全部 SO 只读挂载到各业务 Pod。调度器只核对插件清单和文件摘要。见 [全量分发与 K3s 部署](deployment.md)。

## 9. 本地会话

```mermaid
sequenceDiagram
participant A as 业务Actor
participant P as 本机Pool
participant N as 调度器
participant W as 本机 Runtime
A->>P: Put 输入
P->>N: task 事件
N->>W: TaskA
W->>P: Get 输入与 Put 结果
P->>N: actor 事件
N->>W: 通知原 Runtime 处理结果
W->>A: 调用构造函数后投递消息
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
A->>B: 本机无合适进程，请 B 接手调度
B-->>A: TAKEN 已接手调度
B->>W: 下发 TaskA
W->>W: 经 B 的 Pool 读取输入 写结果
B->>A: Task.Callback
A->>R: 通知原进程构造消息并回调
B-->>A: Task.Completed
```

*A 负责接收回调，B 负责执行函数。两端通过对象引用共享输入和结果。*

## 11. 三节点会话

A 的进程没有足够资源。B 的 CPU 和内存得分最高，但它的业务队列已满。B 接手调度后选择 C。以下只画任务和回调消息，数据池的独立读写过程见[跨节点读写](https://github.com/10wvw01/data-pool/blob/feature/v2.0/docs/v2.0/design.md)。

```mermaid
sequenceDiagram
participant A as A 的业务进程
participant S as A 的调度器
participant B as B 的调度器
participant C as C 的调度器
participant R as C 的业务进程
A->>S: 写入输入，由 A 的数据池通知
S->>B: 请 B 接管
B-->>S: 已接管
B->>C: B 的队列已满，请 C 接管
C-->>B: 已接管
C->>R: 下发 TaskA 和输入引用
R-->>C: 已入队
C-->>S: Task.Accepted
R->>R: 通过 C 的数据池读取输入并写出结果
R->>C: 由 C 的数据池通知结果已就绪
C->>S: Task.Callback 传回结果引用
S->>A: MESSAGE_DELIVER
A->>A: 通过 A 的数据池读取并核对结果
A-->>S: MessageAck
S-->>C: MessageAck
R-->>C: 函数执行结束
C-->>S: Task.Completed
```

*B 只中转，不执行函数。C 将任务状态和回调请求分开发给 A，两条消息的到达顺序不影响验收。*

业务来源 `Source` 始终指向 A 的原进程。函数完成后看 `Task.Completed`，回调完成后还要看 `MessageAck` 和 A 的业务校验记录。

## 12–15. 部署、验证与性能

节点参数及批次入口见 [部署设计](deployment.md)。场景、打点、指标及证据要求见 [测试设计](test-design.md) 和 [数据结构](models.md)。
