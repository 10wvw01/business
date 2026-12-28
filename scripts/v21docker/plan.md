# Docker 单机三逻辑节点实施清单

依据 Node Scheduler V2.1 第 1–9 章，配套 Pool 和 Business 的 docs/v2.0 契约、部署及测试设计，复核 scripts/v21、build.sh、pack-images.py、TestMinIO 与 Runtime 验收屏障。三个仓库中只有 Node Scheduler 提供 docs/v2.1。

1. 核对固定 SHA，使用 git archive 提取三个提交，用临时 GOWORK 和 Go 1.24.13 一次构建。Scheduler 和 Pool 使用普通构建，Runtime 仅多跳阶段使用仓库已有 acceptance 构建。SO 和 app.json 全程各用同一份。
2. 先启动 Compose bridge 上独立 MinIO，预建桶。逐节点启动 Pool、Scheduler、Runtime。每节点独立 IPC 卷，Scheduler 监听 0.0.0.0:8090，公布 node1:8090 等 DNS 名，仅 node1 清理。
3. 单节点走本地。双节点降低 node1 CPU 限额使其低于 TaskA 500m，验证 node2 执行。三节点先恢复 node1 本地额度，再降低并用 node2 的真实队列屏障触发两跳，最后释放屏障。
4. T01 查九个组件健康、网络命名空间、IP、挂载、配置和 SO。T02 检查当前 Epoch 全互联。T03 验证六个方向的有效递增报告。T04 对照 cgroup v2 的 cpu.max、memory.max、进程样本、队列槽位和广播可用量。
5. T05–T07 经 /tmp/run 提交真实会话，串联对象键、TaskID、AttemptID、Runtime、ProcessID、MessageID，检查每跳 T05/T06 与 TAKEN、目标入队、唯一函数执行、回调 ACK、释放及来源成功终态。T08 核对 node1 写、node3 读及反向结果链，在共享 MinIO 独立读取并验证业务字节。
6. T09 停 node2 全组三容器，超过 10 秒后核对报告停止、重连及 node1 直达 node3。T10 重新启动 node2，验证新 Epoch、双向广播和重新参与执行。成员表无查询 API，离线状态由日志、真实调度与单元测试交叉验证。
7. 执行四模块常规、Race、vet 和真实 MinIO 集成测试。仅在 Business 的 test-results/v2.1-docker 归档脱敏配置、日志和结论。隔离工程名，保留失败现场记录，不改动正式代码。
