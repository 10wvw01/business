# business V2.0 接口契约

[详细设计](design.md) · [接口契约](interfaces.md) · [数据结构定义](models.md)

设计基线为 main 的 53e8f46e。本文描述 V2.0 目标行为，现有 V1.0 程序尚未实现。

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

- [调度接口](https://github.com/10wvw01/node-scheduler/blob/feature/v2.0/docs/v2.0/interfaces.md) 中的 HandoffAck 表示接管，Accepted 表示入队，Completed 表示任务终态。业务 Completed 是另一个信号。
- [存储接口](https://github.com/10wvw01/data-pool/blob/feature/v2.0/docs/v2.0/interfaces.md) 的 Put 和 Get 签名保持不变。Runtime 在注册后为发起者生成 SourceContext，执行 Task 时创建绑定原 Source 的 SDK，禁止覆盖为执行节点身份。
- Callback 按 Source.Node、RuntimeID、ProcessID 精确路由。来源实例已变返回 SOURCE_GONE，不得投递到同名新进程。原节点校验配置中的构造器及摘要后下发 MESSAGE_DELIVER，返回同一个 MessageID 的处理结果。
