# business V1.0 · 详细设计

[仓库首页](../README.md) · [概要设计](overview.md) · [详细设计](design.md) · [使用说明](usage.md)

## 1. 进程组装

[main](../cmd/business-runtime/main.go) 创建响应 SIGTERM 和 SIGINT 的 context，以 NewActor 的返回值调用 runtime.Run。[Actor](../business/actor.go) 实现以下约定。

| 方法 | 调用时机 | 样例行为 |
|---|---|---|
| Run | Runtime 启动后 | 循环获取可用 SDK，未就绪时等待，读取批次命令 |
| Bind | 向来源进程的 Actor 投递前 | 为 Actor 副本绑定 SDK，共用完成通道 |
| OnMessage | 构造器返回有效消息后 | 校验类型、状态码、引用数量、SessionID 和结果 |
| Completed | OnMessage 正常返回后 | 将会话和完成时间写入容量为 1 的通道 |

样例逐个会话提交，等待上一个完成才发下一个。完成通道不能直接用于多会话并发复用。若扩展并发，需要按会话关联结果，并处理超时、清理和晚到消息。

## 2. 数据与接口

[业务类型定义](../business/types.go) 供可执行程序和插件共同引用。DataSDK 读写具名结构体，对象名必须与 [配置](https://github.com/10wvw01/node-scheduler/blob/main/config/app.json) 一致。

| 数据 | 字段 | 传递方式 |
|---|---|---|
| SessionDataA | SessionID string、Payload []byte | Actor Put，TaskA Get |
| ResultDataB | SessionID string、Result []byte | TaskA Put，构造器和 Actor 各 Get 一次 |
| ResultNotify | SessionID string、Code int | 构造器返回指针，进程内传给 Actor，默认 Code 为 0 |

[插件](../plugin/main.go) 采用以下两个签名，a 表示 node-scheduler/pkg/taskapi。

```go
func TaskA(t a.Task, s *a.DataSDK) error
func NewResultNotify(ev a.Event, s *a.DataSDK) (any, error)
```

TaskA 读取 t.Objs[0]，执行 bytes.ToUpper 后写回数据池。构造器读取 ev.Objs[0] 并提取会话标识。当前 OnMessage 要求恰好一个引用，因此 messages.attach_objs 必须为 true。若改为 false，需要同步修改 Actor 获取结果的方式。

## 3. 一次会话的证据链

```mermaid
sequenceDiagram
  participant A as Actor
  participant P as Pool
  participant N as Node
  participant R as Runtime
  A->>P: Put 输入
  P->>N: task 事件与输入引用
  N->>R: TaskA
  R->>P: Get 输入并 Put 结果
  P->>N: actor 事件与结果引用
  N->>R: MESSAGE_DELIVER
  R->>P: 构造器 Get 结果
  R->>A: OnMessage
  A->>P: Get 结果并校验
  A->>A: Completed
```

单次成功且无重试时，预期出现 2 次 Put、3 次 Get、2 个事件、1 个计算任务和 1 次消息回调。SessionID 关联业务结果，ObjRef 关联数据，TaskID 关联下发和终态，MessageID 关联消息投递与 ACK。三种 ID 不可互换。

Actor 在首次 Put 前取起点，在 Completed 接收时间戳处结束计时。metric=e2e 覆盖读写、调度和回调，未包含进程启动及插件注册，也不等待异步资源结算。metric=execution 只覆盖 Worker 执行区间，两个数值不能直接相加。

## 4. 异常语义

- 输入 Put 遇到 NotifyError 时保留等待，其他写入错误终止当前批次。结果 Put 遇到 NotifyError 时 TaskA 记录引用并返回 nil，任务成功仍可能没有回调。
- Actor 单次等待 5 秒超时后结束该批次。只看到 end_round 不代表全部完成，必须核对 session 数量、顺序和 terminal。
- 注册时插件缺失或签名不匹配，Runtime 不能完成就绪。SO 与宿主进程应使用相同工具链、公共包版本及构建选项。
- 资源不足或队列满时检查 Node 的 decision 和 Runtime 的拒绝原因。ACK 丢失后用 TaskID 查询状态；手工再次写入会生成新的引用。

## 5. 构建和验证入口

[build.sh](../scripts/build.sh) 编译程序和插件，调用 [TestBuiltPlugin](../tests/integration/load_test.go) 验证函数类型。all 模式通过 go list -m 获取实际模块目录，提取 app.json，记录 modules.json、business.sha 和 SHA256SUMS。[部署清单](../deploy/kubernetes/v100.yaml) 将程序固定到同一节点。[离线校验](../tests/e2e/verify.py) 重算分位数，并关联会话、任务、引用、消息和回收统计。
