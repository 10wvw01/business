# business V2.0 · 业务数据与验收记录

[本仓目录](README.md) · [接口契约](interfaces.md) · [数据结构](models.md)

共享类型 [ObjRef、SourceContext、EventDTO](https://github.com/10wvw01/node-scheduler/blob/feature/v2.0/docs/v2.0/models.md) 由 node-scheduler/common 发布。以下只列本仓拥有的类型和使用约束。

输入、结果和通知都带有同一个 `SessionID`。测试程序用它把任务路径、实际执行次数和回调结果对应到同一次业务请求。

## 业务类型

```go
type SessionDataA struct {
    SessionID string
    Payload []byte
}
type ResultDataB struct {
    SessionID string
    Result []byte
}
type ResultNotify struct {
    SessionID string
    Code int
}
```

保留 business/types.go 的 Go 默认 JSON 字段名。共享线协议使用 snake_case，业务对象的序列化内容独立。SessionID 对应一次业务会话，ResultNotify.Code=0 表示成功。

| 对象 | 语义事件 | app.json 目标 |
|---|---|---|
| SessionDataA | task / data-a-ready | libvoicetask.so 的 TaskA，500m CPU、64 MiB |
| ResultDataB | actor / data-b-ready | libvoicetask.so 的 NewResultNotify，attach_objs=true |

配置原件由 node-scheduler 管理。两个节点间传递的输入和结果均为 ObjRef。ResultNotify 由来源 Runtime 在进程内创建。

## 部署清单与证据

```go
type Artifact struct {
    SoName, FuncName, SHA256 string
    Builder bool
}
type Deployment struct {
    NodeID, ActorAddress, ConfigDigest, ManifestDigest string
    Artifacts []Artifact
    Initiator bool
}
type SessionEvidence struct {
    SessionID, TaskID, MessageID string
    Input, Output ObjRef
    Origin, Executor NodeRef
    Path []string
    TaskState, CallbackState string
    ExecutionCount, CallbackCount int
    E2EUs int64
}
```

每会话聚合一条验收证据，路径按接管顺序记录 NodeID。子日志保存每次 AttemptID、前后节点、得分和拒绝码。构建归档记录完整提交 SHA、Go 版本及二进制哈希。配置摘要取 app.json 原字节 SHA-256，能力摘要按[调度仓配置](https://github.com/10wvw01/node-scheduler/blob/feature/v2.0/docs/v2.0/configuration.md)定义。验收缺任一关键关联字段时标记证据不足。

```mermaid
classDiagram
SessionEvidence --> ObjRef : 输入和输出
SessionEvidence --> NodeRef : 发起与执行
Deployment --> Artifact
SessionDataA --> ResultDataB : 同一会话
ResultNotify --> ResultDataB : SessionID
```

*一条会话记录关联输入、输出、执行节点和任务路径，部署清单用于核对插件版本。*

## 业务 JSON 示例

```json
{
  "SessionID": "v20-local-0",
  "Payload": "cGhlcm9tb25l"
}
```

```json
{
  "SessionID": "v20-local-0",
  "Result": "UEhFUk9NT05F"
}
```

Go JSON 编码器将 []byte 转为 Base64。样例先后表示 pheromone 和 PHEROMONE。ResultNotify 只在原业务进程中构造。

| 字段 | 生成方 / 单位 | 约束与生命周期 |
|---|---|---|
| SessionID | 发起 Actor，批次名加序号 | 非空，发起至校验保持一致 |
| Payload / Result | 发起 Actor / TaskA，字节 | 读写由 Pool TTL 限制 |
| Code | 构造器，整数 | 0 成功，非零拒绝 |
| SHA256 / Builder | 构建脚本，摘要和布尔 | 每次发布重新生成 |
| Path / ExecutionCount / CallbackCount | 离线校验器，节点列表与次数 | 只计实际接管和实际执行，不把重发 ACK 算作新任务 |
| E2EUs | 来源 Runtime，微秒 | 无完整起止点时归档缺失标志，不填零 |
