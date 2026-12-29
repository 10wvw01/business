# V2.2 单 Broker Kafka 三逻辑节点实验

三仓均切换到 feature/v2.2-kafka-actor。Linux amd64、Go 1.24.13、Docker Compose v2、cgroup v2、Python 3、静态 busybox、glibc。将三个仓库放在同一个父目录。需要拉取 apache/kafka:3.9.1 和 MinIO 镜像，或预先导入同名镜像。

```bash
cd business
python3 scripts/v22kafka/lab.py test
python3 scripts/v22kafka/lab.py down
```

实验会在 build/v22kafka/ 生成独立配置、构建产物、Docker Compose JSON 和证据日志。业务首数据只写 Kafka，不使用 /tmp/run 文件。每节点分别订阅 pool-events-nodeN 和 business-input-nodeN，单 partition、replication-factor=1，所有 topic 由同一个 KRaft broker 管理。节点之间任务、资源和发现仍走 Proto.Actor Remote。样例由 Kafka 输入触发 TaskA，结果回调原始 business runtime；校验 MinIO 中原始对象和结果对象、调度日志、回调日志。

Kafka 原生为 consumer 主动 Fetch，不是 broker 主动推送。此处由 consumer adapter 向 Actor mailbox 投递。
单 broker 不提供高可用。MinIO 与 Kafka 写入不原子，Kafka offset 与内存任务 staging 不原子；故障恢复不能宣称 exactly-once。现有 V2.1 Docker 故障验收脚本保留作历史参考，需要针对新语义重新设计，不应直接执行。

实验通过 Kafka key 关联首对象写入日志；仅实验设置 KAFKA_EXPERIMENT_TRACE=1 输出完整回调 JSON。可用 KAFKA_IMAGE / MINIO_IMAGE 覆盖镜像，RUN_RACE=1 启用 race 测试。首次运行会下载新增模块并在本地生成校验和；提交的 go.sum 尚需在可联网 Go 1.24.13 环境执行 go mod tidy 验证。
