# ArchProof 产品说明

- 文档状态：v0.1 产品基线
- 更新日期：2026-07-11
- 英文定位：Evidence-backed architecture checks for every pull request.
- 中文定位：基于工程决策证据链的架构一致性审查平台。

## 1. 问题

企业的重要架构决策通常散落在 ADR、Issue、历史 PR、Review 评论和技术文档中。
这些内容难以检索，也很少与新改动的文件和符号自动关联。结果是：

- 开发者不知道当前改动受到哪些历史约束；
- Reviewer 依赖个人记忆，审查结果不一致；
- 决策被误读、过期或互相取代后，缺少明确的有效性记录；
- 只给出“违反架构”的模型结论无法审核，也不能建立信任。

ArchProof 不把原始文本直接当作规则。它先形成带证据的候选 DecisionRecord，
经人类确认后，再用于 PR 分析。

## 2. 目标用户与任务

### 主要用户

- Staff / Principal Engineer：维护跨团队架构决策，并确认哪些决策仍有效。
- Tech Lead / Reviewer：快速判断 PR 是否触碰已有约束并核对证据。
- 开发者：在修改合并前发现可能违反架构意图的地方。
- 平台工程团队：将一致、可审计的检查接入 GitHub 工作流。

### 核心任务

当 PR 发生变化时，用户需要看到少量、高质量、可核验的 Finding；每条 Finding
应说明受影响代码、可能冲突的有效决策、原始证据、置信度和建议动作。若证据不足，
系统应明确不下结论。

## 3. 产品原则

1. **证据优先**：没有可解析的原始引用，就没有正式 DecisionRecord 或 Finding。
2. **人类授权**：模型可以生成候选决策，不能自行把候选升级为约束。
3. **宁缺毋滥**：abstain 是正常且可度量的结果，不以告警数量衡量价值。
4. **有界执行**：每次分析都有固定状态、预算、只读工具和终止条件。
5. **可追溯**：输入版本、检索结果、模型与工具调用、验证结果和输出版本可回放。
6. **最小权限**：MVP 只读取所需 GitHub 内容并发布非阻断式结果。
7. **诚实表达**：不虚构 benchmark，不把计划中的能力写成已交付能力。

## 4. MVP 用户流程

### 4.1 决策导入与审核

1. 用户安装 GitHub App，或在本地 CLI 指向一个演示仓库。
2. 系统读取选定范围内的 ADR、Issue、PR、Review 和文档。
3. 来源内容被保存为不可变版本，并记录稳定的 EvidenceRef。
4. 提取器生成 candidate 状态的 DecisionRecord。
5. 人类可批准、修改、拒绝、废弃或将决策标记为被另一决策取代。
6. 只有 active 决策进入正式审查检索集合。

### 4.2 PR 审查

1. PR 创建或更新触发一次幂等分析。
2. 系统固定 commit SHA，读取 diff，并识别受影响路径和符号。
3. 检索器组合路径、符号、关键词、全文和向量信号，返回候选决策及证据。
4. 有界 Agent Loop 检查代码与决策是否存在潜在冲突。
5. 确定性证据门禁删除无法定位代码、决策或原始证据的结论。
6. 系统输出 Finding、明确的 abstain，或可重试的失败状态。
7. MVP 支持 JSON 和 Markdown；GitHub 集成阶段增加非阻断式 Check。

## 5. 领域模型与不变量

### DecisionRecord

最小字段：

- id、tenant_id、repository_id；
- title、statement、rationale；
- status：candidate、active、rejected、deprecated、superseded；
- scope：仓库、路径、模块或代码符号；
- evidence：一个或多个 EvidenceRef；
- supersedes、superseded_by；
- confidence、valid_from、valid_to；
- approved_by、created_at、updated_at、version。

关键不变量：

- active 必须有 approved_by 和至少一个可解析 EvidenceRef；
- rejected 保留审核人与原因，不进入审查检索；修改后以新 candidate 版本重新审核；
- superseded 必须指向后继决策；
- 审查发生时间不在有效期内的决策不能作为约束；
- 修改已批准决策产生新版本，不静默覆盖审查时使用的版本。

### ReviewFinding

最小字段：

- finding_id、analysis_id、decision_id、decision_version；
- severity、confidence；
- summary、explanation；
- affected_files、code_locations；
- evidence_refs、suggested_action；
- analysis_version。

关键不变量：

- code_locations、decision_id 和 evidence_refs 缺少任一项时不能发布 Finding；
- Finding 引用固定的 commit SHA、决策版本和证据版本；
- explanation 仅保存简洁、可审核的理由，不保存模型隐藏思维链；
- 模型输出始终是不可信候选，必须通过结构验证和证据门禁。

### EvidenceRef

至少包含来源类型、仓库、稳定来源标识、固定版本或提交、URL、定位信息、内容摘要
校验值和采集时间。URL 用于用户导航，固定标识与校验值用于完整性核验。

## 6. MVP 功能范围

### 包含

- 一个 GitHub 仓库的可复现演示；
- ADR 与选定历史 PR 的导入；
- 候选决策提取及模拟人类批准；
- 针对固定 PR diff 的相关决策检索和冲突评估；
- 包含代码位置与证据引用的 Finding；
- 对证据不足样例的 abstain；
- JSON 与 Markdown 输出；
- 自动化测试和小型 golden evaluation dataset；
- 一条命令启动、约十分钟内可完成的本地演示。

### 暂不包含

- 通用代码质量审查或业务代码生成；
- 自动阻止 PR 合并；
- 模型触发的写操作；
- 无限自主运行或多 Agent 社交式协作；
- IDE 插件和复杂管理后台；
- GitHub 之外的 Git 托管平台；
- Kubernetes、微服务及未经需求证明的 Redis、Kafka、Celery 或 Temporal。

## 7. MVP 验收

MVP 完成需同时满足：

1. 示例 ADR 和历史 PR 可被确定性导入。
2. 系统生成带 EvidenceRef 的候选 DecisionRecord。
3. 人类批准动作可重放，批准后决策成为 active。
4. 已知违规 diff 产生带代码位置和证据引用的 Finding。
5. 证据不足 diff 不产生 Finding，并记录 abstain 原因类别。
6. 同一输入和分析版本可生成语义一致的 JSON 与 Markdown。
7. 核心流程有自动化测试。
8. golden dataset 同时覆盖命中、无冲突、证据不足和过期决策。
9. README 中的本地演示可在约十分钟内从干净环境运行。
10. 评估报告披露数据集、版本、准确率类指标、abstain 率、延迟和成本；
    未测量的数据不得宣称。

## 8. 非功能要求

- **安全**：验证 Webhook 签名；GitHub App 采用最小权限；仓库文本按不可信数据处理；
  工具只读且白名单化；Secret 与敏感代码不进入日志。
- **隔离**：所有持久化和检索操作显式携带 tenant_id 与 repository_id。
- **可靠性**：Webhook 和分析任务幂等；固定输入版本；失败可重试；结果可重放。
- **可观测性**：记录状态耗时、Token、费用、工具调用元数据、检索数量、门禁拒绝原因，
  但不记录隐藏思维链或未经脱敏的仓库内容。
- **可演进性**：模型通过 Provider 接口隔离；核心编排由项目控制；基础设施按证据引入。

## 9. 已验证基线与待验证假设

- 单仓库固定样例、deterministic Provider、违规 Finding 和证据不足 abstain 已实现并
  进入 golden dataset。
- OpenAI Provider 的结构化 API/错误路径已通过受控 HTTP 测试；真实模型质量尚未验证。
- 授权、状态转换、预算和证据门禁已由应用代码控制。
- 模块化单体与 PostgreSQL job/FTS/pgvector 路径已实现；真实规模表现尚未测量。
- 首个样例由路径和 diff 行完成定位；是否引入 tree-sitter 仍取决于真实多语言评估。

不要把 API mock、合成数据或 SQLite 测试外推为真实 GitHub/OpenAI/PostgreSQL 运行
质量；尚未验证的部分记录在 PROJECT_CONTEXT 和 EVALUATION。
