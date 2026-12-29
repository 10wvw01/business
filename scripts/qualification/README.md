# V2.2 封版、容量、故障和对比复验

在三个并列仓库、Linux amd64、cgroup v2、Go 1.24.13、带 Compose 的 Docker、Python 3.10+、GCC、静态 busybox 环境运行。用户需有 Docker 和 sudo -n ls /proc/<PID>/fd 权限。该工程会杀停和重建 yunhe-qualification 实验容器、断开其网卡、改动其额度。使用隔离宿主机，预留回环端口 19000、19092。重跑请用新的检出目录和空的实验项目，不要覆盖归档。

冻结提交见 qualification/1/frozen.log，按 business、node-scheduler、data-pool 顺序。固定提交来自本地仓库。使用 git clone --local 将三仓再检出到 W 下同名目录，切换至相应冻结提交，确保编译缓存 W/cache 为空。工作目录在 business/build/qualification，凭据只存在生成的工作目录，不应归档原始 compose.json。

```bash
source business/scripts/qualification/env.sh
mkdir -p "$D"/{1,2,3,4} "$W"
# 完成上面的冻结检出后
bash "$H/check.sh" >"$D/1/check.log" 2>&1 &&
(cd "$W/business" && go build -o "$W/drive" "$H/load/main.go" && go build -o "$W/replay" "$H/replay/main.go") &&
bash "$H/release.sh" >"$D/1/release.log" 2>&1 &&
bash "$H/continue.sh" >"$D/pipeline.log" 2>&1
```

- check.sh 按模块检查依赖差异、模块校验、单测、Vet 和 Race。release.sh 复用冻结版本 lab.py，两次构建分别验证验收开关和普通二进制。normal.py 补做普通镜像的突发、退网和资源不足。
- capacity.py 单入口并发窗口在成功回调或失败终态时释放，固定速率每档投递 5 秒并等候排空。报告的是该批有效完成量除以首条发送至最后终态或回调的历时。负载大小是 Base64 前的原始字节数。large.py 单独调整专用主题的消息上限。
- 单项测试超过 300 秒即跳过。1、8、24 小时长测全部跳过，soak.py 仅用于分析历史数据。每个独立故障场景与每版本基准均由 timeout 设置上限。
- resilience.py 只操作本项目中的服务。每次故障后用新请求做存活检查，需分开分析受扰请求本身的最终结果。重复事件直接从实验 Kafka 复制，保留原 key、value。
- build21.sh 使用历史工程指定的固定 SHA 生成独立目录。compare.py 使用相同配置、应用声明、CPU/MEM 和 9 字节载荷，每条路径每轮预热 50、正式 500，交替跑三轮。V2.1 启动指令不计入时延，采用应用记录的 Put 至 Completed。V2.2 采用写 Kafka 至 Completed 并另计消费后的路径。两版本回调逻辑和读对象次数存在差异。

本轮阶段三的最后三项在中断后独立续跑。gap 首次探针超时后另行读取 Kafka，并手动启动 runtime1。recover_ingress.py 对应此次补采，须保留原窗口。阶段四在 v22 分析完成后运行 switch.sh，独立读取 Kafka 记录，按样本筛选并用 verify.py 比对，再切换 V2.1。comparison.py 校验 V2.1 的 T03、T11、T17、T18 并汇总。restore.py 恢复普通 V2.2 镜像并做两条真实输入的冒烟。复跑须使用新输出目录和独立工程，避免混入已有样本。
