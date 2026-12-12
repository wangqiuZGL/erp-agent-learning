# 第七课：参数来源如何绑定

AI先提出引用真实结果的计划；程序取得库存30后才填入计算参数，取得缺口70后才请求报价。

```mermaid
sequenceDiagram
    participant User as 用户
    participant Program as 客户端 / LangGraph
    participant AI as AI 规划器
    participant MCP as MCP Server
    User->>Program: 采购建议；型号BP-001，需求100，交期7天
    Program->>AI: 目标 + 已确认参数 + 工具目录 + 规则
    AI-->>Program: JSON计划：stock、gap、quotes<br/>参数引用此前步骤的结果
    Note over Program: 校验计划，拒绝猜测数值或向前引用
    Program->>MCP: query_inventory(BP-001)
    MCP-->>Program: stock.available_stock = 30
    Note over Program: 解析 result.stock.available_stock，绑定为30
    Program->>MCP: calculate_shortage(100, 30)
    MCP-->>Program: gap.purchase_quantity = 70
    Note over Program: 解析 result.gap.purchase_quantity，绑定为70
    Program->>MCP: query_suppliers(BP-001, 70, 7)
    MCP-->>Program: 模拟供应商列表与报价
    Note over Program: 程序检查结果，按既定规则整理建议
    Program-->>User: 展示库存、缺口、推荐与执行轨迹
```
