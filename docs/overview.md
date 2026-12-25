# business V1.0 · 概要设计

[仓库首页](../README.md) · [概要设计](overview.md) · [详细设计](design.md) · [使用说明](usage.md)

## 1. 工程定位

本仓既是业务开发样例，也是三仓集成入口。目标是让开发者只编写业务数据、Actor、计算函数和消息构造器，就能在一个业务进程中完成数据驱动的请求和回调。

| 交付物 | 来源 | 谁使用 |
|---|---|---|
| business-runtime | [进程入口](../cmd/business-runtime/main.go)、Actor、Runtime SDK | source Pod |
| libvoicetask.so | [插件源码](../plugin/main.go) | 仅 source Pod 在注册时加载 |
| node-scheduler、app.json | [调度仓](https://github.com/10wvw01/node-scheduler) | Node 执行调度，Node 和 Pool 共同读配置 |
| data-pool、DataSDK | [数据池仓](https://github.com/10wvw01/data-pool) | Pool 运行服务，业务进程链接客户端 |

## 2. 单节点三 Pod

```mermaid
flowchart TD
  C["Node 仓的 app.json"] --> N["Node Pod"]
  C --> P["Pool Pod"]
  subgraph B["source Pod · 单个业务进程"]
    A["SMC Actor"] --> D["DataSDK"]
    W["Runtime Worker"] --> F["TaskA"]
    F --> D
    M["NewResultNotify"] --> D
    M -->|本地回调| A
  end
  D <-->|UDS 读写| P
  P -->|事件与引用| N
  N -->|Task| W
  N -->|构造请求| M
```

Actor 直接编入业务程序，TaskA 和 NewResultNotify 位于同一 SO。运行时没有独立的 Actor Pod 或 Worker Pod。Node 不挂载插件。跨 Pod 通过共享目录中的 UDS 通信，数据池的内存映射仅由 Pool 维护。

## 3. 一次业务请求

1. Actor 写入 SessionDataA，内容为 `pheromone`，附带会话标识。
2. Pool 发布 data-a-ready，Node 创建 TaskA 并将其投递给就绪的 Runtime。
3. Worker 调用 TaskA，把载荷转成 `PHEROMONE`，以同一会话标识写入 ResultDataB。
4. Pool 发布 data-b-ready，Node 按来源进程路由消息构造请求。
5. Runtime 调用 NewResultNotify，Actor 根据附带引用再次读取结果，校验会话和内容后记录完成时间。

## 4. 验收范围

构建测试检查两种插件签名。三进程测试检查真实 UDS、资源配额和 100 次闭环。K3s 验收增加配置挂载、同节点部署、重启、队列满、ACK 丢失和 TTL 回收。测试规模为单业务进程，不能据此推断跨节点或多租户行为。

业务接口见 [详细设计](design.md)，首次运行见 [使用说明](usage.md)。
