# business V2.0 · 业务开发契约

[本仓目录](README.md) · [接口契约](interfaces.md) · [数据结构](models.md)

业务插件实现 `TaskA` 和 `NewResultNotify`。前者负责计算，后者生成回调消息。业务 Actor 负责发起会话和检查返回结果，Runtime 负责在正确的进程中调用它们。

## Runtime 与插件契约

```go
func TaskA(t a.Task, s *a.DataSDK) error
func NewResultNotify(ev a.Event, s *a.DataSDK) (any, error)
```

a 指 node-scheduler/pkg/taskapi。cmd/business-runtime 调用 runtime.Run(ctx, actor)。沿用 business/actor.go 的 Run、Bind、OnMessage、Completed，插件只依赖任务 API，禁止直接访问远程 Actor 或 MinIO 凭据。

| 阶段 | 输入与操作 | 输出和异常 |
|---|---|---|
| Run | 发起进程按批次生成唯一 SessionID，SDK.Put(SessionDataA) | 成功等待回调。NotifyError 保留当前会话等待核查，不直接重写 |
| TaskA | 校验 t.Objs 恰好一个非空引用，Get 解码 SessionDataA，bytes.ToUpper 处理 Payload | Put(ResultDataB) 沿用来源。读失败或确定写失败返回 error。NotifyError 单独记录为通知未确认，禁止重复 Put |
| NewResultNotify | 来源 Runtime 对 ev.Objs[0] 执行 Get，校验 ResultDataB | 返回 *ResultNotify 或构造错误 |
| Bind / OnMessage | 绑定来源本地 SDK，检查消息类型、Code、SessionID、引用数，再读结果并比对预期字节 | 失败记录会话错误，不计成功。重复 MessageID 复用处理结果 |
| Completed | 仅处理当前会话的完成信号 | 记录业务耗时。批次独立核验任务终态和回调计数 |

上述样例按会话串行运行。超时后停止该批次，隔离晚到消息，禁止串到下一会话。成功任务和成功回调分别计数，NotifyError 不得被记成已完成业务。

## 三仓交接

- [调度接口](https://github.com/10wvw01/node-scheduler/blob/feature/v2.0/docs/v2.0/interfaces.md) 中的 HandoffAck 中的 TAKEN 表示接管，Accepted 表示入队，Completed 表示任务终态。业务 Completed 是另一个信号。
- [存储接口](https://github.com/10wvw01/data-pool/blob/feature/v2.0/docs/v2.0/interfaces.md) 的 Put 和 Get 签名保持不变。Runtime 在注册后为发起者生成 SourceContext，执行 Task 时创建绑定原 Source 的 SDK，禁止覆盖为执行节点身份。
- Callback 按 Source.Node、RuntimeID、ProcessID 精确路由。来源实例已变返回 SOURCE_GONE，不得投递到同名新进程。原节点校验配置中的构造器及摘要后下发 MESSAGE_DELIVER，返回同一个 MessageID 的处理结果。

## 业务 Actor 接口与入口

```go
type BusinessActor interface {
    Run(context.Context, func() *api.DataSDK)
    Bind(*api.DataSDK) api.Actor
    OnMessage(api.Message)
    Completed(api.Message, time.Time)
}

func start(ctx context.Context) error {
    return runtime.Run(ctx, business.NewActor())
}
```

调用方为 Runtime。Run 持续到 context 取消，SDK 未就绪时等待。Bind 接收非空 SDK，复制 Actor 并共享完成通道。消息 Msg 必须为 *ResultNotify，Objs 长度为 1。Completed 的时间参数由来源 Runtime 在处理结束时采集。该样例只有一个容量为 1 的完成通道，不同时提交多会话。

```mermaid
sequenceDiagram
participant A as 发起者
participant R as Runtime
participant B as 业务Actor
A->>R: 启动并传入 Actor
R->>B: 调用 Run 并传入获取 SDK 的函数
B->>B: Put 并等待会话
R->>B: Bind 和 OnMessage
R->>B: Completed
B->>B: 核对会话 ID 再提交下一项
```

*当前会话收到匹配的完成信号后，发起者才提交下一项。*

## 错误及重入

沿用发起样例的 5 秒业务等待窗口。超时只结束本轮等待，不能证明任务未执行。重复 MessageID 由 Runtime 合并，业务 OnMessage 不负责全局去重。TaskA 输入为空或类型不符时返回错误，不能重复写结果。构造器错误、panic 与来源失效的处理见 [回调规则](https://github.com/10wvw01/node-scheduler/blob/feature/v2.0/docs/v2.0/07-message.md)。插件函数同步执行，调度器禁止直接加载业务 SO。
