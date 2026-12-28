# V2.1 编码前审查与工作清单

Go 1.24.13 linux/amd64。三仓在空目录克隆已有 feature/v2.1-implementation，工作区均干净，HEAD、上游及指定基线一致。K3s 只有 pm150，物理双节点和三节点验收需要外部环境。

| 仓库 | 基线 | 已读设计 |
|---|---|---|
| node-scheduler | 5724fe7403ce3ff89d4214b4632031097c4cbcbe | v2.1 01–09 和 v2.0 interfaces、models、configuration |
| data-pool | dea3422f0eba26cca49e83a077998c5488896e2d | v2.0 README、design、models、interfaces、configuration |
| business | 4216c6098caaaf5b5b06eec8cda911a918c132c7 | v2.0 README、design、models、interfaces、deployment、test-design |

## 冻结协议冲突及决定

§7.8 要求沿接管链核实下游尝试。原 models.md 的 ResolveReply 仅有本次 ack、next 节点和可空 status，无法在中转节点尚无执行状态时证明下一次交接编号。影响多跳乱序终态确认。用户已明确批准追加字段 4 next_attempt_id，保留原字段号。缺失证据时不得推断成功或改派。

## 按依赖顺序实施

| 顺序 | 设计与基线差距 | 开发与验证 |
|---|---|---|
| 1 | common 是嵌套模块，ipc-v1 及 ID、PID、PoolEpoch、Owner 仍在使用 | 先迁移共享类型、UUID、2.0 帧与来源，测编解码和错误，单独固定 common 版本 |
| 2 | Pool Arena 与 SDK 仍用本机 ID，Get 直接解码到 dst | MinIO 唯一键、元数据、分页回收、独占订阅、背压、ACK 和临时解码，验证真实存储、故障与重启 |
| 3 | §1–3 缺 Actor 和成员表 | 固定 Proto.Actor，生成 Protobuf，验证请求、代次、注册、同步及资源过期 |
| 4 | §4 Stage 有 ACK gate，仍续租且假定单生产者 | 移除持有协议，原子批次与接管共用队列，测多匹配 |
| 5 | §5 有预占和策略，探针未提供祖先样本 | 增加组树聚合、报告校验与广播，测试共享上限和乱序 |
| 6 | §6 默认评分为最小比值，候选耗尽直接失败 | 两级统一评分、严格阈值、轮询、跳数和下一跳复核，测负分和队列满 |
| 7 | §7 只有本地查询，十次后转失败 | 接管缓存、未知保留、链式查询、版本与终态幂等，测并发和乱序 |
| 8 | §8–9 有本机加载和回调，缺跨节点来源 | 绑定原身份、校验摘要、去重和状态回传，验证真实 SO |
| 9 | business 使用 ref.ID 和旧单节点部署 | 保留签名，隔离迟到会话，三 Pod 配置、批次与 T01–T18 证据，核对读写次数与独立终态 |
| 10 | 各模块引用旧伪版本 | 四模块 race、vet、集成、故障、分路径性能与原始记录，审查 diff 后顺序发布依赖，禁止提交本地替换 |
