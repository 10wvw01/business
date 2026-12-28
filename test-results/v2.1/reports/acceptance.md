# 设计、实现与证据对照

| 设计位置 | 代码入口 | 本次证据与边界 |
|---|---|---|
| Node §1–2 | internal/actor/transport.go、protoactor、pb/cluster.proto、internal/node/node.go | 一个调度器进程一个 ActorSystem，四个命名 Actor。TestRemote 用两个 OS 进程验证 TCP、错误恢复、超时和响应关联，TestCodecPID 验证编解码与代次缓存 |
| §3 | internal/node/discovery/table.go、cluster.go | auto 在 K3s 上实测。TestStaticPeers、TestEpoch 核对静态授权、严格阈值、3 秒、10 秒及旧代次。integration/drop 有调度器重启前后的不同 Epoch |
| §4 | common/app、internal/node/stage.go | TestStaging 核对同一事件多函数、整批容量与不同任务编号。订阅在 ACK 写返回后打开 gate，移除 Owner 调用 |
| §5 | internal/platform/resourceprobe、noderesource/ledger.go、aggregate.go | cgroup v2 inode 和祖先链，100 ms 采样，1 秒广播。TestParent 核对共享父组，TestConcurrentReservation 与 TestFreshnessDrainAndOffline 核对预占和时效。共享父组数值场景使用测试样本 |
| §6 | internal/node/scheduler、forward.go | TestNegative、TestEpoch、TestConcurrentCursor、TestUnknownCursor。单跳和多跳按真实 cgroup CPU 限制筛选，多跳额外开启实际队列屏障。节点报告只有 CPU 和 MEM |
| §7 | lifecycle.go、forward.go、taskstate | TestHandoffOnce、TestTimeoutNotFound、TestResolveBeforeTaken。重复尝试返回缓存，未知只查原实例，终态按报告者和 revision 合并。ResolveReply 字段 4 为已批准变更 |
| §8–9 | internal/runtime、pkg/runtime、platform/pluginloader | TestActor、TestAttachAfterBuild、TestRealPluginDispatchAndResolve。Runtime 校验签名，调度器只核对清单。跨节点回调和终态独立取证 |
| Pool design、interfaces、models、configuration | pkg/datapool/store.go、server.go、pkg/datasdk、cmd/data-pool | TestMinIO 使用真实服务、两个 UDS 端点、重建读取实例、禁止覆盖、ACK 丢失、背压、短 TTL、删除与不可用端点。TestRef 检查范围与类型。TestFailedDecodeAndCorrelation 检查解码失败保留目标值 |
| Business design、interfaces | plugin/main.go、business/actor.go | 原始 app.json、TaskA、NewResultNotify、Bind、OnMessage、Completed 及 SDK 签名保留。TestBuiltPlugin 加载真实 SO，回调核对 PHEROMONE |
| deployment、test-design | scripts/v21、scripts/build.sh、scripts/pack-images.py | 每组独立三个 K3s Pod，全部 Runtime 只读同一 SO，每个 Pool 共享 MinIO，只有 node1 扫描。实际宿主只有 pm150 |

## 故障与乱序

- integration/delay 令 node2 已入队后延迟 350 ms 发送 TAKEN。integration/drop 丢弃同一回复。两个场景的 node-node1.log 均先有 resolve，再出现 T18，最后才有 T06。丢失场景 T06 为查询得到的接管确认时间。测试镜像仅注入通信故障和实际队列占位，业务转换仍由 SO 完成。
- 在 drop 用例中，TaskID 为 e5d3add2-9da0-4b23-a709-d4a59ee4d891。node1 向 node2 查询 32ba0965-a4d3-4a48-8cda-78ad356a8ae1，确认 node3 的 d1221654-52d3-43a6-a2e7-4959e18e5d73。T18 仅出现一次。之后依次向 node3 的 Runtime、Scheduler 测试容器发送 SIGKILL。重启日志分别见 runtime-before.log、runtime-node3.log、scheduler-before.log 和 node-node3.log。该故障发生在会话完成后，未验证函数执行中崩溃的恢复。
- integration/priority 记录了更高分远端存在时本地优先，以及仅改变 app.json 尾部换行后的 INCOMPATIBLE。SO 摘要冲突、过期报告、重复回调、循环及零跳数使用 Go 测试。真实 MinIO 不可用用例访问未监听的端点，正常服务运行中断流没有单独注入。
- integration/fault-driver-first.log 记录第一次从容器内终止 PID 1 未生效。保留 drop-initial 证据。后改用本机 K3s 精确选择测试容器并核实重启计数，最终复测通过。
- race/diagnostic-two-systems-one-process.log 为额外实验失败。指定 Proto.Actor 的 Remote.Start 在同一进程启动第二个远程服务时写入全局 gRPC 日志器，与首个服务读日志发生竞争。未修改上游。部署和最终 TestRemote 均分别启动独立进程。不可将结果外推至同进程多 Remote。

## 数据与限制

性能配置与各 Pod 完整日志在 performance 各子目录。samples.csv 含预热和正式会话，points.csv 含各进程原始纳秒打点。相同编号跨 Pod 没有共同零点。使用发送方的 T06−T05、执行 Runtime 的 T14−T09、来源 Runtime 的 T17−T01。只统计通过完整证据核验的时延，缺失不补零，失败和未知单列。计数核查包括两次写入、三次读取、两个事件、一次执行、一次回调、成功终态、释放记录、实际路径和 AttemptID。触发、函数、SDK 和 MinIO 区间存在嵌套，不能相加作为总耗时。

e2e 下是初次小批次联调，部分 Pod 复用，因此之前批次的日志也在文件中。以 smoke-v21、hop-test、multihop-test 区分。当次 SO 摘要可从各 Runtime 日志读取。initial 保留第一轮性能与故障实验，不纳入最终统计。env 下 performance.sha256 与 fault.sha256 对应初次采样和故障构建，最终构建以 SHA256SUMS、business.sha、modules.json 为准。

样机限制包括内存接管记录不跨重启持久化、10 分钟回调缓存和 10000 项容量、未知任务不自动改派。防重复依赖单一创建者和遵守接管协议的节点，不提供持久化的全局去重服务。Actor Remote 使用可信测试网络。跨物理机时需要独立校时与地址可达性检查。无物理多机性能结论。
