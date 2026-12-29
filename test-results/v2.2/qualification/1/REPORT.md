# 阶段一封版回归

2026-12-30 上海时间。使用独立检出目录、空 Go 编译缓存和新 Compose 项目 yunhe-qualification，沿用已下载的依赖模块与 Kafka、MinIO 镜像。冻结业务 4cd77d2、调度器 1c0339d、数据池 62a50dc。未改动三仓应用源码。

四个模块的 go mod tidy -diff、go mod verify、go test -count=1 ./...、go vet ./...、go test -race -count=1 ./... 全部退出成功，逐模块命令及原始输出在本目录。含外部条件的 Go 测试以各包实际启用范围为准。应用镜像在 acceptance 和 regular 各自留存镜像 ID 和构建校验值，常规产物 sha256sum -c 全部通过。

|场景|验收开关构建|常规构建|
|---|---|---|
|跨节点首写、调度、回调、独立读回 MinIO|通过|通过|
|24 条突发|19 成功，5 个 NO_RESOURCE|22 成功，2 个 NO_RESOURCE|
|有序停止 node3 后由 node2 执行|成功|成功|
|只剩 node1|NO_RESOURCE|NO_RESOURCE|
|容量 1 的实际队列占满|slots=0，终态 NO_RESOURCE，释放后回调成功|无此测试开关|
|停启 Kafka|恢复后完成回调|三个入口均恢复，容器 ID 不变|
|双生产者|未重复|20/20 回调，9/10 对时间重叠|

独立读取六个单分区主题得到 82 条输入与 154 条事件，含 82 个首对象和 72 个结果，与 7 条突发拒绝、2 条资源不足和 1 条队列压力失败相符。快照中六组 Lag 均为零。停机期间未获 Kafka 确认的发送单列于 faults.log、recover.log。逻辑终态见 scenarios.csv 和 ordinary/summary.csv。两种构建各一次突发无法解释为构建间性能差异。

结论为冻结版本符合本轮功能预期，允许进入容量试验。资源拒绝需单独计数，不承诺突发全部成功。单机 Docker 不能证明跨物理主机容灾。
