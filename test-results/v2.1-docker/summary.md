# V2.1 Docker 单机三逻辑节点功能验证报告

2026-12-28，主验收轮 [20261228-111128](runs/20261228-111128/results.json)。**T01～T10 全部通过**。单节点、双节点独立拓扑各通过一次，三节点环境五次业务请求全部成功。T07 只有 node3 执行 TaskA 一次，node1 收到一次回调。四个 Go 模块常规测试、Race 和 vet 全部通过。结论限于同一服务器上的独立 Docker 容器。

## 部署和版本

~~~mermaid
flowchart TB
  subgraph B["单机 Docker internal bridge · 10 个独立网络命名空间"]
    subgraph G1["node1 · ipc1"]
      R1[Runtime 1] --- V1[(ipc1)]
      P1[Pool 1 · 清理] --- V1
      S1[Scheduler 1 · Seed] --- V1
    end
    subgraph G2["node2 · ipc2"]
      R2[Runtime 2] --- V2[(ipc2)]
      P2[Pool 2] --- V2
      S2[Scheduler 2] --- V2
    end
    subgraph G3["node3 · ipc3"]
      R3[Runtime 3] --- V3[(ipc3)]
      P3[Pool 3] --- V3
      S3[Scheduler 3] --- V3
    end
    S1 <-->|TCP 8090| S2
    S2 <-->|TCP 8090| S3
    S1 <-->|TCP 8090| S3
    P1 & P2 & P3 -->|S3 API 9000| M[(共享 MinIO)]
  end
~~~

- 主机 Ubuntu 24.04，2 vCPU，约 3.57 GiB RAM，cgroup v2，Go 1.24.13，Docker 29.1.3，Compose 2.40.3。三个调度器监听 0.0.0.0:8090，公布 node1:8090、node2:8090、node3:8090，自动发现仅配置 node1 种子。每组通过独立命名卷中的 UDS 通信，未使用 host 网络。
- 固定源码为 node-scheduler `91dc48992038cefa1a8e9d9b60f0acc71fcb47c3`、data-pool `6385b1219db01516939e5bb2d212bf41c21603c8`、business `0b3b1b1e4311ccebb8e261498eb6e89f999713ca`。三个仓库均为 feature/v2.1-implementation。程序日志的 commit=dev 是原构建脚本默认值。实际来源见 [Git 导出与构建记录](runs/20261228-111128/build.log)。
- Proto.Actor bf7e35c78401ab30a2cb9fc3b2bf899a8966f673。共享 MinIO 使用本机已有源码构建，版本输出为 DEVELOPMENT.GOGET，二进制 SHA-256 为 407bfb5a8eef2d46294438a141e362250befc0c5aa5a0af53c8f887f12053707。三个 Pool 共用 yunhe-docker 桶和 smf-demo/ 前缀，仅 pool1 清理。
- 本轮 app.json 摘要为 5f1ee228dd2859c2827ad36d0f76a5f0f15566a80acd619ade143625ef20e5f0。唯一业务 SO libvoicetask.so 的摘要为 d957834d66e41ecb6f2d04bf4b77f4823fc6cc9e89552a6120f336d497d8547e。每个 Runtime 均加载同一文件。三个 Scheduler 清单摘要均为 16d4607463a4a30f3a7160068a4f2c8839659bfc718692ccdad3bf8a4fab4107。每轮单独构建，二进制摘要以对应轮次的 SHA256SUMS 为准。

## 设计与实测对照

证据路径相对于 [主验收目录](runs/20261228-111128/)。Scheduler 以 docs/v2.1 为准，Pool 和 Business 在指定版本中提供 docs/v2.0 配套契约。

|项目|设计要求与实际观察|结论|证据|
|---|---|---|---|
|T01|九个组件及 MinIO 健康，十个独立 IP 和 SandboxKey，三个 IPC 卷隔离，应用和 SO 摘要一致|通过|T01/state.json、bridge.json、各容器日志|
|T02|当前 Epoch 下每个节点均已接收另两个节点的有效报告，握手及成员登记生效|通过|T02/discovery.json、node*.log|
|T03|六个方向均收到序号递增的 CPU、MEM 报告。网桥消息中可核对总量和可用量|通过|T02/discovery.json、T06/actor.jsonl|
|T04|cgroup 和样本相符，三个 Runtime 分别为 1200m/512 MiB、2000m/896 MiB、1000m/640 MiB。正常各 32 槽，节点报告仅含 CPU/MEM。限制阶段 node1 改为 400m|通过|T04/resources.json、*.tcp、audit.txt|
|T05|node2 资源更多，node1 可满足需求时仍在本机执行，无 Handoff|通过|T05/chain.log|
|T06|node1 额度低于 500m，返回 EXHAUSTED。node2 接管、入队、执行，回调与终态回到 node1|通过|T06/chain.log、actor.jsonl|
|T07|node2 得分 0.826754，实际队列已满，接管后转交得分 0.659722 的 node3。两跳均返回 TAKEN，最后只执行一次|通过|T07/resources.json、release.log、actor.jsonl、chain.log|
|T08|pool1 写入、pool3 读取同一输入键。pool3 写回、pool1 读取结果。独立 SDK 复读两对象，校验类型、请求号、会话、长度和内容 pheromone → PHEROMONE|通过|T07/chain.log、minio.txt|
|T09|停止 node2 三容器后约 12.41 秒，另外两节点均重新探测 node2，停止接收其报告。新请求直接从 node1 交给 node3|通过|T09/offline.json、state.json、task.json|
|T10|node2 Epoch 从 9aa3bec7-de1a-4e9a-96d7-4928703171a4 更新为 84e635d6-c0ce-40a3-9a46-67f00428040e。另两节点代次未变，六向广播恢复，node2 再次执行成功|通过|T10/discovery.json、chain.log|

## 多跳证据

[调度与执行日志](runs/20261228-111128/T07/chain.log) 和 [网桥 Protobuf 解码记录](runs/20261228-111128/T07/actor.jsonl) 使用同一个 TaskID `fcf423cf-3d14-4243-9db0-a3c704656fa7`。两跳 AttemptID 分别为 `2ec86d5d-da3d-44c9-a0ad-dfb17fba739c` 和 `85f75abd-5eba-4c73-87ec-666fb385680a`。

|协议交换|请求关联 ID|核验结果|
|---|---|---|
|node1 → node2 Handoff|99357753-806a-4b2e-9045-7ad86ded19a4|HandoffAck TAKEN|
|node2 → node3 Handoff|736044ef-cab3-4abe-9242-c9ba9ec6e2c5|HandoffAck TAKEN|
|node1 → node2 Resolve|bde3897f-3889-47ef-abe0-33f40e7506fe|ResolveReply 的 next 指向 node3，next_attempt_id 与第二跳一致|
|node3 → node1 Accepted|1f22391f-b868-45f7-918f-1e8aabd8c017|StatusAck 修订号 1|
|node3 → node1 Completed|f57488a9-f9e8-4ebf-a0e0-15692c861246|SUCCEEDED，StatusAck 修订号 2|
|node3 → node1 Callback|7f91a107-0a1d-4cb1-af83-37ea1c9ec4de|MessageAck OK|

执行进程 runtime-node3 / 3a137958-4cc7-42d8-bc4f-023283d59527，发起进程 runtime-node1 / 9dd93ea5-e050-4f89-a9e0-f7da3505d883。MessageID 为 7e8cbddc-677b-48f2-b9c3-3f18b0a9649d。输入 61 字节，结果 60 字节，[两条内容校验](runs/20261228-111128/T07/minio.txt) 均为 true。一次业务端到端耗时 37.479 ms，在发起进程内测量。此功能样本不用于性能或分位数结论。

## 回归和限制

- [四模块测试](runs/20261228-111128/checks/results.txt) 的 45 个顶层用例全部通过，common 4、Scheduler 35、Pool 3、Business 3。包括真实 TestMinIO 和 TestBuiltPlugin。各模块均执行 go test -race -count=1 ./... 和 go vet ./...。独立单、双节点及三节点五次请求的 TaskID 和耗时见 [审计记录](runs/20261228-111128/audit.txt)。
- 本轮无未通过用例。首次配置预检时 sudo 清除了 Compose 插值变量，已通过显式 --env-file 修复。保留 110206 启动错误、110444 启动记录、probe 预检及 110802 首轮完整测试。T09 的 dead letter 和 timeout 出现在主动停机窗口内，恢复后已重新接管。未发现需要修改正式代码的兼容性问题。
- 正式服务未提供成员表快照接口。T02 和 T09 依据握手、仅在线且 Epoch 匹配才接受的报告、离线后的重新注册探测和调度行为判断，TestEpoch 补充检查 3 秒过期和 10 秒离线边界。建议后续增加只读成员状态指标。T09 覆盖正常停机后的新任务，未注入在途断电或网络分区。
- 多跳沿用固定版本的 acceptance 构建，仅 node2 Runtime 使用已有屏障占满实际队列并暂缓消费。其余组件及业务 SO 保持原实现。采集只覆盖 T06、T07 的测试网桥调度端口，保存解码记录，未保存完整网络包。解码器不重组 TCP 分段。本轮各所需请求与应答均完整匹配。观察到了 Resolve 核验，未强制制造 Completed 早于 HandoffAck 的时序。
- 单机共享内核、CPU 和存储，未验证物理机间链路、独立主机故障、MinIO 高可用或大规模并发。建议生产上线前在三台独立机器补验网络分区和故障域隔离。

## 文件和复现

在 Business 根目录运行 `python3 scripts/v21docker/lab.py up` 启动，或直接运行 `python3 scripts/v21docker/lab.py test` 重建测试组件并执行全部功能测试和回归。测试完成恢复普通三节点。运行 `python3 scripts/v21docker/lab.py down` 清理容器与网桥并保留卷。

|新增文件|用途|
|---|---|
|scripts/v21docker/README.md、plan.md|依赖、命令和实施清单|
|cluster.env、compose.yaml|测试参数、容器、配额、卷、网桥和依赖关系|
|build.sh、lab.py|源码固版、临时构建、生成配置、控制环境|
|verify.py、objects.go|拓扑切换、业务请求、日志断言、MinIO 独立校验|
|wire.py、wire.go.in、audit.py|网桥采集与协议关联、原协议解码、归档离线复核|
|checks.sh|四模块普通测试、Race 和 vet|
|test-results/v2.1-docker/|本报告、预检、轮次配置、镜像摘要、容器状态、完整日志及校验清单|

构建缓存与随机凭据留在已忽略的 build/v21docker。正式文件及 Git 历史均未修改，未推送。
