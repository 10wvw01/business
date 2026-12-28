# 单机三逻辑节点 Docker 验证

在 Business 根目录执行，三个仓库须放在同一个父目录。脚本始终从 build.sh 指定的三个固定提交导出源码。Business 允许在基线之上仅变更 scripts/v21docker 和 test-results/v2.1-docker，另两个仓库的 HEAD 必须与基线一致。工作区内的正式代码改动不会参与镜像构建。测试命令会重建本项目的组件容器，不能与其他本项目测试并行。

| 操作 | 命令 |
|---|---|
| 构建并启动三个节点 | `python3 scripts/v21docker/lab.py up` |
| 独立执行完整测试并恢复三个正常节点 | `python3 scripts/v21docker/lab.py test` |
| 停止并移除本项目容器和网桥，保留卷 | `python3 scripts/v21docker/lab.py down` |
| 查看容器 | `sudo docker ps --filter label=com.docker.compose.project=yunhe-v21-docker` |

## 运行条件

- 使用本地 Linux amd64 Docker Engine、Compose v2、cgroup v2、GNU coreutils、Git、Python 3.10+、tcpdump、Go 1.24.13、GCC 和 /usr/bin/busybox。主机需可访问 Docker 网桥 IP。当前环境使用 Ubuntu 24.04 系统 glibc 路径。Docker 需要用户权限或 sudo -n，测试网络取证使用 sudo -n 执行 timeout 和 tcpdump。
- Go 依赖需已缓存或网络可下载。构建使用现有 scripts/build.sh、pack-images.py 及临时 Go workspace。可用 MINIO_BIN 指向本地 MinIO 可执行文件。默认依次使用 PATH、build/v21docker/minio 缓存和源代码版本 0d7408fc9969。全新编译 MinIO 需要额外时间、磁盘和内存。
- 参数在 cluster.env、compose.yaml 和 lab.py 生成的独立 JSON 中。集群配置写入 build/v21docker，两个权限为 0600 的 env 文件保存随机测试凭据，请勿提交或在保留存储卷时丢弃。MinIO 只用于此隔离测试。未发布宿主机端口。
- 业务经已有 Actor 的 /tmp/run 入口发起，测试脚本不调用调度内部接口。node1 切换 1200m 和 400m。仅 T07 使用原有 acceptance 标签构建的 node2 Runtime 占满真实队列，任务结束后释放并恢复普通 Runtime。T09 正常停止 node2 整组，等待两个剩余节点均重新探测。
- T06、T07 各在本项目专用网桥上采集约 4 秒 Actor TCP 流量，只匹配调度器 IP 和端口。原始流量只经内存管道传递。wire.go.in 在临时源码树内引用原始生成的 Protobuf 类型，提取连续完整的 Envelope，不重组跨 TCP 段的消息。缺少所需应答会判定验证失败，需区分采集不完整与业务失败。
- test 以退出码和 runs/时间戳/results.json 标明结果。T02 目录同时保存 T03 的双向资源广播。T07 目录同时保存 T08 的对象校验。每阶段日志为当前容器自启动以来的累计快照，按 task.json 中的 ID 或 chain.log 定位单次请求，避免跨目录重复计数。EVIDENCE 可指定新的绝对输出目录。构建凭据和可执行缓存不进入报告。

已有归档可用 `python3 scripts/v21docker/audit.py test-results/v2.1-docker/runs/20261228-111128` 离线复核资源总量、消息代次、MessageAck 与 ResolveReply。此附加审计要求该轮实际观察到 Resolve 链。
