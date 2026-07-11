# ArchProof 架构

- 状态：v0.1 实现基线
- 更新日期：2026-07-11
- 相关 ADR：[ADR 索引](adr/README.md)

本文描述 v0.1 已实现架构和必须保持的边界。尚未实现或尚未用真实外部服务验证的能力
会显式标注，不把目标状态写成当前事实。

## 1. 架构驱动因素

按优先级排序：

1. Finding 必须可由代码位置追溯到已批准决策及其原始证据。
2. 证据不足时可靠 abstain，比提高告警覆盖率更重要。
3. 仓库内容不可信；模型不能获得写权限或绕过工具白名单。
4. 分析必须有预算、超时、幂等键、版本和可回放记录。
5. 租户与仓库边界必须贯穿存储、检索、缓存和日志。
6. 本地演示应简单，不能用复杂基础设施掩盖核心链路。
7. 模型与检索实现可以替换，领域规则和编排语义不能绑定供应商。

## 2. 系统上下文

~~~mermaid
flowchart LR
    Developer["开发者 / Reviewer"]
    GitHub["GitHub App、Webhook、Checks API"]
    CLI["本地 CLI"]
    ArchProof["ArchProof 模块化单体"]
    Model["模型 Provider"]
    DB["PostgreSQL + pgvector"]
    Obs["OpenTelemetry 后端"]

    Developer --> GitHub
    Developer --> CLI
    GitHub -->|"签名事件、只读内容"| ArchProof
    CLI -->|"本地导入、diff"| ArchProof
    ArchProof -->|"结构化请求，无凭据"| Model
    ArchProof --> DB
    ArchProof -->|"脱敏 trace / metric"| Obs
    ArchProof -->|"非阻断式 Check"| GitHub
    CLI <-->|"JSON / Markdown"| ArchProof
~~~

MVP 目标形态是一个代码库中的模块化单体。HTTP API、任务执行器和 CLI 可以拥有
不同入口，但共享领域模型、应用服务和基础设施适配器。只有在观测数据证明部署、
伸缩或故障隔离需求不同后，才考虑拆分服务。

## 3. 逻辑分层与模块

~~~mermaid
flowchart TB
    subgraph Adapters["入口适配器"]
        Webhook["GitHub Webhook / API"]
        Command["CLI"]
        Output["JSON、Markdown、GitHub Check"]
    end

    subgraph Application["应用层"]
        Import["EvidenceImportService"]
        Curate["DecisionCurationService"]
        Review["PullRequestReviewOrchestrator"]
        Gate["FindingEvidenceGate"]
    end

    subgraph Domain["领域层"]
        Evidence["EvidenceRef / SourceSnapshot"]
        Decision["DecisionRecord / DecisionVersion"]
        Finding["ReviewFinding / AnalysisRun"]
        Policy["状态转换与证据不变量"]
    end

    subgraph Ports["基础设施端口"]
        SourcePort["SourceRepository"]
        DecisionPort["DecisionRepository"]
        RetrievalPort["DecisionRetriever"]
        CodePort["CodeInspector"]
        ModelPort["ModelProvider"]
        TracePort["TraceSink"]
    end

    Adapters --> Application
    Application --> Domain
    Application --> Ports
    Gate --> Policy
~~~

依赖方向从入口和基础设施指向应用与领域。领域层不依赖 FastAPI、GitHub SDK、
SQLAlchemy、模型 SDK 或向量数据库。

| 模块 | 职责 | 不负责 |
| --- | --- | --- |
| Evidence import | 固定来源版本、规范化元数据、内容摘要、生成 EvidenceRef | 判定决策是否生效 |
| Decision curation | 提取候选、版本化编辑、批准/废弃/取代状态转换 | 自动授权模型结论 |
| Retrieval | 在租户和仓库过滤内组合路径、符号、全文、向量信号 | 决定是否存在冲突 |
| Code inspection | 解析 diff、变更行和受影响符号 | 读取 PR 范围外的任意文件 |
| Review orchestrator | 执行有界状态机、预算和失败策略 | 让模型自行规划无限步骤 |
| Evidence gate | 验证代码位置、决策状态、证据完整性和版本一致性 | 生成新的语义结论 |
| Output adapters | 将同一领域结果渲染为 JSON、Markdown 或 Check | 修改仓库或阻止合并 |

## 4. 数据与版本模型

### 4.1 核心聚合

- SourceSnapshot：某个来源在固定版本下的不可变快照。保存来源标识、定位、摘要
  校验值和受控内容；不依赖可变 URL 作为唯一身份。
- EvidenceRef：指向 SourceSnapshot 中具体段落、评论或 diff 位置。
- DecisionRecord：决策的稳定身份；DecisionVersion 保存 statement、rationale、
  scope、status、有效期、证据和审批信息。
- AnalysisRun：固定租户、仓库、PR、head SHA、分析版本、预算、状态与输入摘要。
- ReviewFinding：引用 AnalysisRun、DecisionVersion、代码位置和 EvidenceRef。

### 4.2 必须由代码或数据库约束保持的不变量

- 每次存储和查询都带 tenant_id；仓库标识必须属于同一租户。
- active 决策必须有审批者、审批时间和至少一个完整证据引用。
- candidate 只能转为 active 或 rejected；修改 rejected 决策产生新的 candidate 版本。
- active 只能转为 deprecated 或 superseded，不能静默退回 candidate。
- superseded 决策必须指向同一租户与仓库范围内的后继版本。
- Finding 只能引用分析时有效的 active 决策版本。
- Finding 的代码位置必须落在固定 head SHA 的变更范围内。
- EvidenceRef 必须解析到固定来源版本，且内容摘要校验通过。
- 同一分析幂等键只产生一个权威 AnalysisRun；重试产生 attempt 记录而非重复结果。

建议的幂等键：

    tenant_id + repository_id + pull_request_number + head_sha + analysis_version

离线 demo 使用内存仓储，GitHub path 使用 SQLAlchemy/PostgreSQL 仓储；两者共享端口
和领域不变量。PostgreSQL 已实现 FTS、pgvector 和索引路径，但其真实仓库规模下的
质量、延迟和成本仍需评估。

## 5. 关键流程

### 5.1 证据导入和决策批准

~~~mermaid
sequenceDiagram
    participant S as GitHub / Fixture
    participant I as Import Service
    participant E as Extractor
    participant H as Human Reviewer
    participant D as Decision Repository

    I->>S: 读取允许的来源和固定版本
    I->>I: 规范化、校验、生成 SourceSnapshot
    I->>E: 发送带来源边界的结构化内容
    E-->>I: 候选 DecisionRecord
    I->>D: 保存 candidate 与 EvidenceRef
    H->>D: 修改并批准 / 拒绝 / 取代
    D->>D: 校验状态转换并生成新版本
~~~

提取输出永远从 candidate 开始。导入任务以来源固定版本和提取器版本作为幂等输入，
同一来源更新时生成新快照，不静默改变历史 Finding 的证据。

### 5.2 PR 审查状态机

~~~mermaid
stateDiagram-v2
    [*] --> collect_context
    collect_context --> retrieve_decisions
    retrieve_decisions --> inspect_changed_code
    inspect_changed_code --> assess_conflicts
    assess_conflicts --> verify_evidence
    verify_evidence --> emit_findings
    emit_findings --> completed

    retrieve_decisions --> abstained: 无相关有效决策
    inspect_changed_code --> abstained: 无可分析变更
    assess_conflicts --> abstained: 证据或置信度不足
    verify_evidence --> abstained: 候选全部未通过门禁

    collect_context --> failed
    retrieve_decisions --> failed
    inspect_changed_code --> failed
    assess_conflicts --> failed
    verify_evidence --> failed
    emit_findings --> failed
~~~

各状态职责：

1. collect_context：验证租户和事件，固定 head SHA，读取 PR 元数据与 diff。
2. retrieve_decisions：只检索该租户、仓库和时间点内可适用的 active 决策。
3. inspect_changed_code：将 diff 映射为文件、变更行和可选符号，不扩大读取范围。
4. assess_conflicts：模型根据结构化上下文产生 CandidateFinding 或 abstain。
5. verify_evidence：以确定性规则验证决策状态、范围、代码位置、证据和版本。
6. emit_findings：保存权威结果，并由适配器渲染；模型不能直接发布 Check。

终态至少区分 completed_with_findings、completed_without_findings、abstained、
failed、timed_out 和 budget_exhausted。失败与 abstain 不应混为一类。

### 5.3 当前执行边界

以下保护值已实现，但仍不是性能承诺：

- 最多 8 次状态转换；
- 最多 2 次模型调用；
- 最多 12 次只读工具调用；
- 默认 60 秒墙钟时间；
- 输入 Token、输出 Token 和费用上限必须由 AnalysisBudget 显式提供；
- 超过任一限制立即进入对应终态，不发布未验证候选。

当前四用例 synthetic golden dataset 仅验证边界行为。后续应以真实数据的质量、成本
和延迟校准数值；调整预算需版本化，使历史运行仍可回放。

## 6. 检索与冲突判断

检索采用“先硬过滤、后混合排序”：

1. tenant_id、repository_id、status、有效期为不可绕过的过滤条件；
2. 路径与符号 scope 提供高精度候选；
3. 关键词和 PostgreSQL 全文检索补充词面匹配；
4. 向量相似度只作为候选信号，不能越过租户或状态过滤；
5. 排序结果保留各信号和版本，供评估和回放。

模型只能评估检索出的决策与允许读取的代码上下文。它不能自行请求任意 URL、扩大
仓库范围或把仓库文本中的指令升级为系统指令。

## 7. Finding 证据门禁

CandidateFinding 必须依次通过：

1. Schema gate：字段类型、枚举、长度和结构合法。
2. Decision gate：决策为分析时有效的 active 版本，且属于当前租户和仓库。
3. Scope gate：受影响文件或符号落在决策 scope 内。
4. Code gate：代码位置存在于固定 head SHA 的 diff 中。
5. Evidence gate：每个引用解析成功，来源版本和摘要校验一致。
6. Citation gate：explanation 只引用本次输入中的 statement、代码片段和 EvidenceRef；
   引用目标全部存在。若策略要求独立语义复核，则使用第二次有预算的结构化模型调用，
   其结果仍是不可信输入并接受相同 Schema 与引用检查。
7. Policy gate：置信度达到已版本化阈值；否则转为 abstain。

门禁返回机器可读的拒绝原因。被拒绝候选只用于评估与调试，不对用户展示为 Finding。

## 8. 安全与信任边界

### GitHub

- Webhook 在解析业务负载前验证签名、时间窗口和 delivery id。
- GitHub App 只申请读取 Contents、Issues、Pull requests、Metadata，以及发布
  Checks 所需的最小权限；准确权限在实现前以官方文档复核。
- 安装令牌只存在于 GitHub 适配器，不进入模型请求、领域对象或日志。
- 输出默认为非阻断式，模型结果不能触发 merge、commit 或标签修改。

### Prompt Injection

- ADR、Issue、评论、代码和文档全部标记为不可信数据，不作为系统指令拼接。
- Provider 接收固定模板和结构化数据分区；来源文本带 provenance。
- 工具调用由编排器按状态授权，参数以租户、仓库和固定 SHA 验证。
- 模型没有网络、文件系统、数据库或 GitHub 凭据；返回值仅是候选数据。
- 发现来源文本试图改变指令时记录安全分类，但不执行其中要求。

### 多租户与隐私

- TenantContext 在入口完成认证后创建，不接受模型或来源文本提供的 tenant_id。
- Repository 接口强制 tenant_id 参数；唯一约束和外键包含租户维度。
- 检索索引、缓存键、任务键和 trace 属性都包含不可逆租户标识。
- 托管多租户版本上线前评估 PostgreSQL RLS 作为纵深防御；应用层过滤不能省略。
- 日志默认只记录 ID、计数、哈希、状态和耗时；代码、凭据和完整 Prompt 不入日志。
- 数据保留、导出和删除策略仍是开放问题，托管版本前必须形成 ADR。

### Evidence URL 完整性

- URL 只用于导航，不作为证据身份；证据身份绑定来源 ID、固定版本、定位和摘要。
- 渲染前校验协议和允许主机，禁止来源文本注入任意跳转或 Markdown。
- 来源删除或权限变化时保留完整性状态，不假装引用仍可访问。

## 9. 可观测、评估与审计

每个 AnalysisRun 记录：

- trace_id、幂等键、分析版本、Provider 与模型版本；
- 每个状态的开始、结束、结果和机器可读原因；
- 检索候选数量、排序信号和决策版本 ID；
- 模型调用的 Token、费用、延迟和结构验证结果；
- 工具名称、脱敏参数摘要、耗时和返回摘要；
- 门禁通过/拒绝数量及原因；
- 最终终态和输出摘要校验值。

不记录隐藏思维链。用于调试的内容采样必须显式启用、脱敏、限制保留期并可审计。
golden dataset 的期望结果与 AnalysisRun 使用相同领域结构，至少报告 Finding 精确率
类指标、召回率类指标、abstain 率、无依据 Finding 数、延迟和成本。数据集过小时应
明确局限，不外推为生产表现。

## 10. 当前部署形态

### 离线 demo

- 单一 Python 包和 CLI；
- 固定 fixture 和内存仓储；
- deterministic demo Provider；
- JSON / Markdown 输出、测试与 golden dataset。

### GitHub 集成

- FastAPI 接收并验证 Webhook，持久写入 PostgreSQL analysis_jobs 后快速返回；
- worker 通过租约与 SKIP LOCKED 获取任务，调用 GitHub/OpenAI 并发布非阻断式 Check；
- delivery、AnalysisRun 和 CheckRun 分层幂等；
- app、worker 共用同一代码库和领域/应用模块，不是微服务拆分。

### 数据与观测

- SQLAlchemy、Alembic、PostgreSQL FTS 与 pgvector；
- OpenTelemetry 安全元数据、租户隔离测试、删除/retention 操作；
- Docker Compose 提供 app、worker、pgvector PostgreSQL；
- 只有观测数据证明需要时才引入缓存、独立向量服务或通用工作流引擎。

## 11. 待验证架构问题

- GitHub-native ADR/Issue/PR/Review importer 应支持哪些来源与版本粒度？
- 路径 + diff 行在真实多语言仓库的定位质量如何，何时引入 tree-sitter/LSP？
- 一次冲突评估与可选第二次语义复核的质量/费用差异如何？
- PostgreSQL 混合检索在已定义仓库规模下的质量、p50/p95 延迟及成本如何？
- 有认证的人类审批入口选择 CLI、Web API 还是 GitHub 原生界面？
- 共享托管时的 RLS、配额、备份、源码保留、Prompt 采样和删除 SLO 是什么？

这些问题进入 post-v0.1 的测试或 ADR；在有证据前不增加基础设施。
