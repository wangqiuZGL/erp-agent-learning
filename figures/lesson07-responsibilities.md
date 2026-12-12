# 第七课：AI规划与程序控制边界

紫色为AI提出计划，蓝色为程序控制。四阶段固定，工具步骤来自经过校验的计划。

```mermaid
flowchart LR
    input["用户目标<br/>已确认参数"] --> planner
    subgraph planning["Planning 规划"]
        direction TB
        planner["AI 提出 JSON 计划<br/>选择步骤和来源引用"] --> validate["程序检查计划<br/>格式 / 来源 / 依赖 / 预算"]
        validate --> gate{"通过检查？"}
    end
    subgraph executing["Executing 执行"]
        direction TB
        execute["程序绑定真实参数<br/>MCP 执行工具"] --> more{"状态正常<br/>且还有步骤？"}
        more -->|"是"| execute
    end
    gate -->|"否"| review
    gate -->|"是"| execute
    more -->|"否"| review
    review["Review 程序审查<br/>检查状态和结果"] --> result["Result 程序展示<br/>保留成功或失败状态"]
    classDef ai fill:#eee8fa,stroke:#7656a6,color:#262231;
    classDef code fill:#e7f0f4,stroke:#456b83,color:#20313c;
    class planner ai;
    class validate,execute,review,result code;
```
