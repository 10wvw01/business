# V2.2 单 Broker 三节点实验

将三个 feature/v2.2-kafka-actor 仓库放在同一父目录，使用本地提交配套的相对 replace。Linux amd64、Go 1.24.13、Docker Compose v2、cgroup v2、Python 3.10+、静态 busybox、glibc 和 gcc。下列命令从 business 运行。需要 Docker 权限，127.0.0.1 的 19000 和 19092 端口应空闲。默认使用 apache/kafka:3.9.1 和固定摘要的 Chainguard MinIO，可用 KAFKA_IMAGE 和 MINIO_IMAGE 覆盖。每个逻辑节点独立使用一组容器、IPC 卷和两个单分区主题。

仅在隔离实验栈中执行。faults.py 和 recover.py 会中断服务。实验密码随机生成并保存在 build/v22kafka 下，不能提交。复跑时使用新的结果目录，避免覆盖证据。先执行带验收开关的故障测试，再恢复常规构建进行恢复和性能测试。

```bash
set -e
export V22_RESULTS="$PWD/test-results/v2.2/run-$(date +%s)"
mkdir -p "$V22_RESULTS"
d=scripts/v22kafka
RUN_RACE=1 RUNTIME_TAGS=acceptance python3 "$d/lab.py" test
python3 "$d/faults.py" >"$V22_RESULTS/faults.log" 2>&1
python3 "$d/lab.py" test
python3 "$d/recover.py" >"$V22_RESULTS/automatic.log" 2>&1
python3 "$d/scenarios.py"
python3 "$d/bench.py" >"$V22_RESULTS/benchmark.log" 2>&1
python3 "$d/analyze.py"
go run "./$d/audit" >"$V22_RESULTS/records.jsonl"
python3 "$d/verify.py"
python3 "$d/waves.py" >"$V22_RESULTS/concurrent.log" 2>&1
# 需要关闭时执行 python3 "$d/lab.py" down
```

启动入口会检查四模块、构建插件与镜像，生成 Compose 文件，建桶建主题并做跨节点对象校验。smoke 证据在 build/v22kafka 下。验收开关仅供队列压力实验，QUEUE_BARRIER 只在临时覆盖配置中启用。正式样本按入口 1、2 交替重复三轮，每轮独立生产者、50 次预热和 500 次正式请求。脚本使用同机时钟并按标识符连接日志。审核程序只读分区 0，不加入业务消费组。请在一小时 TTL 内完成对象核验，归档原始 Kafka 内容前检查测试数据是否包含敏感信息。

单 Broker 无高可用。MinIO 与 Kafka 写入、Kafka 提交与内存暂存分别存在非原子窗口，不能保证 exactly-once。V2.1 的历史脚本及数据独立保留。
