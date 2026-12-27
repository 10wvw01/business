# business V2.0 数据结构定义

[详细设计](design.md) · [接口契约](interfaces.md) · [数据结构定义](models.md)

设计基线为 main 的 53e8f46e。本文描述 V2.0 目标行为，现有 V1.0 程序尚未实现。

## 三仓共享定义

以 node-scheduler/common/model 和 common/ipc 为共享类型发布位置。下列为 V2.0 目标类型。字段按表中顺序对应 snake_case 线名，标识符为非空字符串。

```go
type ObjRef struct {
    Bucket string    // bucket
    ObjectKey string // object_key
    Type string      // type，登记的 Go 类型名
}
type NodeRef struct {
    NodeID string // node_id
    Epoch string  // epoch，Scheduler 启动 UUID
}
type SourceContext struct {
    Node NodeRef     // node
    RuntimeID string // runtime_id
    ProcessID string // process_id，注册身份，非 Linux PID
}
type EventDTO struct {
    AppName string       // app_name
    Category string      // category
    Type string          // type，语义事件名
    Objs []ObjRef        // objs
    Source SourceContext // source
}
```

- Source 始终指向最初发起业务请求的 Runtime。每次 Put 生成一个对象，对应事件的 objs 长度为 1。由同一事件派生的任务共享引用，各自有唯一 TaskID。
- ObjRef 的三元组在各节点含义相同。移除旧 ID 寻址和 EventDTO.pool_epoch 校验。禁止把节点 Epoch 拼进对象键。Source 替代旧线协议的单独来源 PID，业务 API 兼容字段由 Runtime 映射。
- 示例引用为 `{"bucket":"smf-demo","object_key":"smf-demo/SessionDataA/550e8400-e29b-41d4-a716-446655440000","type":"SessionDataA"}`。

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

每会话聚合一条验收证据，路径按接管顺序记录 NodeID。子日志保存每次 AttemptID、前后节点、得分和拒绝码。构建归档记录完整提交 SHA、Go 版本及二进制哈希。配置摘要取 app.json 原字节 SHA-256，能力摘要按调度仓定义。验收缺任一关键关联字段时标记证据不足。
