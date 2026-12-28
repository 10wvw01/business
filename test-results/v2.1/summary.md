# 池化调度系统 V2.1 验收报告

**结论为单机环境可执行项通过，物理双节点和三节点验收待完成。** 本次仅有一台 K3s 主机 pm150，2 vCPU。三条路径使用真实 MinIO、业务 SO、独立 Pod、UDS 和 Proto.Actor Remote TCP。多实例之间走 127.0.0.1 不同端口，不能推断跨主机网络表现。

## 交付范围

| 仓库 | 实现 | 新增 / 修改 / 删除 | 新增行 / 删除行 |
|---|---|---:|---:|
| [node-scheduler](https://github.com/10wvw01/node-scheduler/tree/feature/v2.1-implementation) | common、四 Actor、成员与两级资源、生命周期、Runtime 和回调 | 20 / 26 / 0 | 4283 / 387 |
| [data-pool](https://github.com/10wvw01/data-pool/tree/feature/v2.1-implementation) | MinIO、UDS、SDK、通知和 TTL | 3 / 8 / 4 | 679 / 885 |
| [business](https://github.com/10wvw01/business/tree/feature/v2.1-implementation) | SO、业务 Actor、构建、部署、打点和验收脚本 | 6 / 13 / 0 | 650 / 138 |

按指定基线至实现和版本说明提交进行 Git 统计，含生成的 Protobuf 和文档，不计测试结果归档。分仓完整清单见 [Node](reports/node-scheduler.files.tsv)、[Pool](reports/data-pool.files.tsv)、[Business](reports/business.files.tsv)，逐文件行数见同目录的 *.lines.tsv。归档单独提交。对应 [编码前审查及开发清单](reports/design-review.md)、[实现与验证对照及故障记录](reports/acceptance.md)、[三节点部署命令](../../scripts/v21/README.md)。

## 版本与复核

- 运行环境为 Go 1.24.13、Ubuntu 24.04、K3s v1.32.5+k3s1。Proto.Actor 固定 bf7e35c78401ab30a2cb9fc3b2bf899a8966f673。MinIO 使用 RELEASE.2025-04-22T22-12-26Z 源码 0d7408fc9969caf07de6a8c3a84f9fbb10a6739e 构建，服务二进制自报 DEVELOPMENT.GOGET。见 [环境](env/machine.txt)。
- 最终受测构建源为 common 069afaae12c7c4d8111feb6609ef3777cf1d6408，node-scheduler 270552003356738128ed2c0e48906b02102ffbef，data-pool 9344ecbb2a46b1cc19ba16d6c5b538e4ce9a66dc，business 34fc5f611040a2971a0044cee0eed6e4ddec50c7。后续只更新版本说明和归档。见 [提交记录](env/commits.txt)、[实际模块](env/modules.json)、[制品和配置 SHA-256](env/SHA256SUMS)。
- GOWORK=off 执行 go test -count=1 -v ./...、go test -race -count=1 ./...、go vet ./...、go mod verify。四模块均通过，共 45 个顶层 Go 测试，包括真实集成用例。common 4，调度器 35，Pool 3，业务 3。详见 [测试与 vet](unit/)、[Race](race/) 和 [集成](integration/)。另有同进程双 Remote 的上游全局日志竞争诊断，详见故障记录。
- 原协议只给出下一跳 NodeRef，已按用户批准追加 ResolveReply 字段 4 next_attempt_id。任务创建默认采用样例 5 秒会话预算。保留原业务签名和 app.json 字节。

## 功能验收

| 场景 | 结果与证据 |
|---|---|
| [单节点](e2e/single-node/verified.md) | node1 选本机、预占、入队、加载 SO、结果回调。另测 node2 得分更高时本地优先 |
| [同机两组 Pod](e2e/two-node/verified.md) | node1 CPU 限制 400m，node2 接手并执行，node1 回调与结算 |
| [同机三组 Pod](e2e/three-node-multihop/verified.md) | node2 高分但队列满，node3 唯一执行，node1 收到结果和终态 |
| 故障 | 事件 ACK 超时、接管延迟和丢失、Resolve、乱序、重启与摘要不一致等见 [故障说明](reports/acceptance.md)。延迟和丢弃用例均验证 T18 早于 T06 |

## 最终性能复测

每条路径每轮先预热 50 次再正式 500 次，独立批次 3 轮。每路径正式 1500 成功、0 失败、0 未知，另有 150 个成功预热。按同一发起 Runtime 的 T17 减 T01 计算，单位毫秒，最近秩分位数。原始 CSV 保留微秒耗时和纳秒时间点。样例串行，未制定性能门限。

| 路径 | Mean | P50 | P90 | P95 | P99 |
|---|---:|---:|---:|---:|---:|
| [本地](performance/local/summary.csv) | 21.870 | 19.629 | 30.355 | 35.186 | 48.625 |
| [同机单跳](performance/single-hop/summary.csv) | 25.441 | 22.390 | 35.598 | 40.832 | 53.732 |
| [同机多跳](performance/multi-hop/summary.csv) | 29.024 | 25.151 | 41.846 | 48.088 | 61.171 |

上述链接含每轮及合并的各阶段统计。同目录 points.csv 和 samples.csv 保存 T01～T18 与每会话关联记录，多跳按 AttemptID 重复记录 T04～T06，本地无接管不填这三项。每个 Pod 的 .log.gz 保存原始日志。初次构建的结果单列在 initial/，未与最终数据混合。

本地两次 MinIO 写入平均分别为 4.88 和 4.84 ms，三次读取合计约 6.65 ms。多跳两次接管往返均值分别为 1.34 和 1.27 ms。多跳比本地平均增加约 7.15 ms，函数和回调也变慢。建议优先跟踪存储 I/O、SDK 调用和同机 CPU 竞争，无法仅凭本次样本把差异归因于网络。若优化读取，应先测量 StatObject 和 GetObject 各自占比，保留完整性、类型和 TTL 校验。

## 未完成及使用限制

真实双机和三机的注册、转发、故障及性能验收尚未完成。执行环境只有单台主机，尚未验证物理网络抖动、跨机时钟偏差和多台独立机器上的 cgroup 拓扑。部分异常仅做单元或组件测试，未进行执行中崩溃、MinIO 运行中断流等完整故障演练。不得把这些项目列为已验收。复现时使用独立 OUT 目录并保留新证据。
