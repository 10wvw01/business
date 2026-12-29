# Business V2.2 Kafka/Actor 开发分支

正式框架由 business/ 和 cmd/business-runtime/ 维护：运行 Runtime SDK、加载用户 SO、消费 Kafka 首数据、通过 DataSDK 写入 Data Pool，通用接收执行结果。用户仅提供业务 SO/app.json 及 Kafka 输入，不实现首数据接入 Actor。

- example/types.go、example/plugin/：模拟业务类型、TaskA、消息构造函数。
- Kafka 输入 JSON：`{"object_type":"SessionDataA","data":{"SessionID":"demo","Payload":"cGhlcm9tb25l"}}`（Go []byte 使用 base64）。
- 配置 KAFKA_BROKERS、KAFKA_INPUT_TOPIC、KAFKA_INPUT_GROUP。每个运行时的 SourceContext 由 Runtime SDK 自动填充。
- [单 Kafka broker 实验](scripts/v22kafka/README.md)
- 旧 scripts/v21、scripts/v21docker 和历史报告是 V2.1 基线，不可直接用作本分支验收。
- Offset 在 Put 和 Kafka broker ACK 后提交；非 exactly-once，提交失败/存储与通知不一致时保留日志和引用，禁止盲目重试。
