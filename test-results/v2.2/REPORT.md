# 池化调度 V2.2 Kafka 三节点验收

实验日期为 2026-12-30（上海时间），容器日志使用 UTC。验收范围为同机 Docker Compose 功能和时延。未给定 SLA，不对生产吞吐、跨机网络或高可用作推断。

## 基线、整改与构建

三个 feature/v2.2-kafka-actor 分支的拉取基线见 config/revisions.json。构建发生在本地工作树，随后提交，构建产物校验值见 config/SHA256SUMS，镜像摘要和工具版本见 environment.log。各仓文件级变更见 changes.log。

- Node Scheduler 1c0339d 将运行时注册的能力清单与路由置于同一个临界区，防止积压事件观察到清单却取不到插件摘要。启动时拒绝任何无法原子容纳一组触发器的暂存容量，避免持续重试。增加共享时钟、拒绝原因和边界测试。保留任务 ABI 的兼容版本标识。
- Data Pool 62a50dc 把首写入口改为包函数，避免扩展 DataSDK 的方法集。使用 sync.Once 合并取消与主流程并发触发的关闭，记录 MinIO 成功和 Kafka 确认时间。
- Business d9ddcee 在 Fetch 阶段对可恢复网络及临时 Broker 错误重试。对写入状态不明的请求仍停止处理。补充测试、生产者、独立分区读取、日志分析及 Compose 工程。三仓通过相对 replace 选用同级本地代码，单独检出一个仓库无法复现。
- 原始 SDK 回归见 abi-before.log。Race 运行曾在资源报告发出但 Ready 尚未置位时触发 STALE，详见 race-before.log。修正测试同步后，manager-repeat.log 记录连续 20 次 Race 测试。四模块最终命令及退出状态见 *-mod.log、*-test.log、*-race.log、*-vet.log。live-minio.log 另外覆盖真实对象存储、跨实例读取、过期与清理。
- 初次指定 MinIO 源返回 401，见 pullm。改用固定摘要的 Chainguard MinIO。Kafka 3.9.1 单 Broker 兼任 KRaft controller。增加初始化服务解决卷权限错误，宿主机监听仅绑定回环。启动失败和修复记录见 kafka-start.log、kafka-volume.log、deploy.log 与 production.log。

## 部署与场景

config/compose.json 已将密码和工作目录替换为变量。运行配置保存在本机 build/v22kafka，重建步骤见 scripts/v22kafka/README.md。三个独立 IPC 卷，每个节点使用各自的 DNS 名、Runtime ID 与独立进程。每个 Scheduler 和 Pool 限 0.7 核、256 MiB，三个 Runtime 分别限 0.4、1.2、1.2 核和 512 MiB。容器限制见 config/containers.log。宿主机只有 2 vCPU，存在竞争。

|场景|观测与判定|证据|
|---|---|---|
|Kafka 首写与结果|Ingress Actor 首写 SessionDataA，存储成功后发布，TaskA 在 node2 执行，回调 node1。独立 GET 输入与大写结果均匹配|smoke/result.json、objects.log 及各服务日志|
|统一 Actor|scheduler-actor 接收本地 Event，远程 Discovery 建立成员，Resource 传递可用量，Task 交接并返回回调。可按 T02、T03、T05、T06、T18、registered peer、report node 追踪|smoke/node*.log、bench/node*.log、node-scheduler-race.log|
|突发 24 条|22 条回调，node2、node3 各 11 条成功，各 1 条资源不足。全量完成目标未达到|baseline、scenarios.csv|
|节点退出|停止 node3 三个服务，等待超时，node1 经 node2 完成 survivor 请求|faults.log、pressure/node1.log|
|无可用资源|再停 node2，node1 的 0.4 核无法满足 0.5 核，请求以 NO_RESOURCE 终止，无回调|scenarios.csv 中 starved|
|队列满|验收构建使用已有 barrier 占满真实容量为 1 的队列。slots=0 时本地 EXHAUSTED，转交后终态 NO_RESOURCE，释放后本地成功。未观察到直接返回 QUEUE_FULL|pressure/runtime2.log、pressure/node2.log、queue.json|
|Kafka 中断|首次三个 Runtime 都退出，手工重启后恢复。修复后停服期间发送被拒绝，三个 Runtime 全程存活，重启 Broker 后三个入口均完成回调。首条恢复消息从发出至回调约 25.94 秒，包含消费组再平衡|outage、manual-restart.log、recovery、automatic.log、automatic/kafka.log|

节点退出、队列和突发实验使用验收构建，时间早于最终 Fetch 重试、注册同步和暂存容量整改。自动恢复与计时使用常规构建。队列填充仅用于制造压力，测试输入、存储、事件、调度与回调均运行真实组件。

常规构建另执行 10 组双生产者并发，node2、node3 同时发送，20/20 收到回调，10 组从入口到回调的时间区间均重叠。见 concurrent.log、waves/。此项在分区快照后执行。

## 性能测量

每条路径独立 3 轮，每轮新建生产者、预热 50 次、正式采样 500 次。两条路径轮流执行，每次收到回调后发送下一条。端到端从宿主 Go 生产者调用同步 WriteMessages 前计至源 Runtime 的 Completed 时间戳。单位为毫秒，使用单机 Unix 纳秒时钟。分位数取升序第 ceil(N×p) 项，汇总直接合并正式样本。每轮共享同一套持续运行的服务，无冷启动重置。

|路径|轮次|N|Mean|P50|P95|P99|Max|
|---|---:|---:|---:|---:|---:|---:|---:|
|跨节点|1|500|49.124|34.876|137.879|157.621|251.543|
|跨节点|all|1500|39.660|32.378|118.487|149.694|251.543|
|跨节点|2|500|35.289|31.418|50.066|138.628|158.335|
|跨节点|3|500|34.568|31.081|48.545|122.475|155.215|
|本地|1|500|33.719|30.083|46.580|131.621|183.800|
|本地|all|1500|33.586|30.555|47.774|120.734|183.800|
|本地|2|500|36.188|32.749|53.369|127.835|170.398|
|本地|3|500|30.850|28.722|43.136|58.397|146.692|

正式跨节点任务中 node2 执行 735 条，node3 执行 765 条。本地 1,500 条都在 node2 执行。3,300 次请求含预热均有成功终态和唯一回调。verify.log 对照 records.jsonl 核验 3,300 条输入与 6,600 条事件，另独立抽读每轮第一个正式样本的两个 MinIO 对象，共 12 个。六组消费滞后均为 0，见 offsets.log。records.jsonl 还包含前序功能与故障测试，快照共 10,001 条。

### 分段与尾时延

完整五项统计见 summary.csv，逐次时延与关联键见 samples.csv，发送、确认、回调原始时间见 b*.jsonl，原始服务日志见 bench/。以下各段依次相连。

|字段|区间|跨节点均值|本地均值|
|---|---|---:|---:|
|ingress|发送至入口 Fetch 返回|4.762|3.264|
|input_store|入口至首对象存储成功|7.699|7.897|
|task_event|首写成功至任务事件 T02|3.168|1.726|
|stage|任务事件至 T03 构造完成|0.186|0.202|
|dispatch|T03 至执行节点 T08 派发|1.289|0.310|
|execute|派发至 T09 执行|0.853|0.784|
|read|执行至 T11 输入读取完成|4.912|4.729|
|output_store|输入读取至结果存储成功|7.176|7.515|
|result_event|结果存储至结果事件 T02|3.849|2.111|
|deliver|结果事件至源 Runtime T16|1.523|1.025|
|callback|T16 至回调完成|4.243|4.021|

producer_ack、input_publish、output_publish、handoff_ack 为重叠观测，分别对应生产者确认、两次存储后发布确认、跨节点交接确认，不能再与主路径相加。

跨节点均值高 6.075 ms。两次包含 MinIO 写入的区间合计均值约 14.88 ms，本地约 15.41 ms。跨节点交接确认 P99 为 4.59 ms。跨节点超过 100 ms 的 86 条正式样本中，最长区间分别为入口等待 32 条、首对象事件等待 25 条、结果事件等待 29 条。本地超过 100 ms 的 21 条也集中在这三个区间。各区间含客户端等待和调度开销，当前证据无法将长尾完全归因于 Broker。跨节点首轮 P95 为 137.88 ms，后两轮均低于 51 ms，应保留轮间波动。两个入口 CPU 配额不同，均值差包含资源限制影响。

## 验收结论与边界

**有条件通过单机功能与性能验证。** 常规负载、远程回调、故障隔离与恢复路径有真实记录。24 条突发存在 2 条资源拒绝，不能承诺突发全成功。单 Broker 停服期间无法写入，再平衡有显著等待。MinIO 提交与 Kafka 发布、消费位点与内存暂存均未形成原子事务，不能保证故障时恰好一次。节点退出覆盖有序停止后的新请求，未覆盖执行中硬断电。没有开展跨物理机、长期稳定性或生产容量认证。

