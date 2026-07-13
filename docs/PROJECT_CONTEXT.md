# ArchProof 项目上下文

本文件是跨会话的权威项目记忆。事实以当前工作区、测试和命令输出为准；聊天记录不是
完成证据。重要技术取舍写入 ADR。

- 最后更新：2026-07-13
- 当前阶段：Phase 0–4 的 v0.1 MVP 基线已实现
- 仓库成熟度：可执行、可测试的开源 MVP
- 当前版本：0.1.0（尚未创建 GitHub Release 或 tag）

## 1. 产品定义

ArchProof 是基于工程决策证据链的架构一致性审查平台：

- 从 ADR、历史 PR/Review 等来源生成带不可变 EvidenceRef 的候选决策；
- 候选决策必须经人类批准，active 后才能约束审查；
- 新 PR 按租户、仓库、状态、时间、路径和检索信号匹配决策；
- 模型只能生成 CandidateFinding；
- 确定性门禁校验代码位置、决策版本、scope、置信度和证据；
- 证据不足、状态不适用、预算耗尽或失败时不发布 Finding；
- GitHub Check 在 MVP 中始终不阻断合并。

它不是通用代码质量机器人、代码生成器、无限自主 Agent 或简单 RAG Demo。

## 2. 已确认技术决策

| 决策 | 状态 | 证据 |
| --- | --- | --- |
| GitHub 是当前唯一托管平台 | Confirmed | 产品范围与适配层 |
| 只读分析，Check 非阻断 | Confirmed | GitHubClient 与测试 |
| 人类批准后才成为正式约束 | Confirmed | DecisionCurationService 与领域校验 |
| 无代码位置、决策版本或 EvidenceRef 则无 Finding | Confirmed | FindingEvidenceGate 与负向测试 |
| 证据不足时 abstain | Confirmed | demo 与 golden dataset |
| 模块化单体 | Confirmed for MVP | 目录依赖与架构文档 |
| 确定性流程 + 有界自研 Agent Loop | Accepted | ADR 0001 |
| PostgreSQL 承载事务、FTS、pgvector 和短任务 | Accepted | ADR 0002 |
| OpenAI Responses Structured Outputs 为首个真实 Provider | Accepted | ADR 0003 |
| 不保存隐藏思维链 | Confirmed | 数据模型、renderer、trace 设计 |
| 模型没有工具或外部凭据 | Confirmed | OpenAIProvider 请求与测试 |

## 3. 当前实现

### 领域与应用

- Pydantic 领域模型：SourceSnapshot、EvidenceRef、DecisionRecord、ReviewFinding、
  AnalysisRun、预算、状态事件和 GitHub job；
- candidate、active、rejected、deprecated、superseded 生命周期及不变量；
- ADR/历史 PR 示例导入、同 statement 合并证据、模拟人类批准；
- unified diff 安全解析和精确 added-line 定位；
- tenant/repository/status/validity/path 过滤及内存混合排序；
- 六步有界审查：

      collect_context
      → retrieve_decisions
      → inspect_changed_code
      → assess_conflicts
      → verify_evidence
      → emit_findings

- 明确终态：completed_with_findings、completed_without_findings、abstained、failed、
  timed_out、budget_exhausted；
- 默认边界：8 次状态转换、2 次模型调用、12 次工具调用、Token/费用/60 秒上限；
- JSON 和 Markdown renderer，Finding 包含 GitHub 证据链接。

### Provider

- DemoModelProvider：离线、零费用、只识别演示边界规则；不宣称通用能力；
- OpenAIProvider：
  - POST /v1/responses；
  - Pydantic-derived strict JSON Schema；
  - store=false、无 tools、固定 instructions 与不可信 JSON 数据分区；
  - refusal/非 completed/无输出/畸形 JSON/HTTP 错误均不发布；
  - POST /v1/embeddings，可配置 text-embedding 模型与 1024 维；
  - 真实调用必须配置当前 Token 单价，否则费用未知导致预算耗尽；
  - 默认模型 alias 为 gpt-5.6，但可配置且必须通过评估调整。

### GitHub

- X-Hub-Signature-256 HMAC-SHA256，JSON 解析前验证；
- delivery ID 格式和 2 MiB body 上限；
- RS256 App JWT：iat 回退 60 秒、exp 9 分钟、client ID 作为 iss；
- repository-scoped installation token，不依赖固定长度；
- 最小运行权限：Pull requests read、Checks write；
- durable analysis_jobs：唯一 delivery、queued/running/completed/failed、租约、重试；
- PostgreSQL claim 使用 FOR UPDATE SKIP LOCKED；
- worker 拉取 PR diff、执行 review、发布 success 或 neutral Check；
- delivery、AnalysisRun 和 CheckRun 三层幂等。

### 持久化与检索

- SQLAlchemy + Alembic；
- PostgreSQL + pgvector 目标，SQLite 用于本地迁移/仓储测试；
- SourceSnapshot、DecisionRecord、AnalysisRun、WebhookDelivery、AnalysisJob、
  GitHubCheckRun 表；
- 所有租户数据的仓储 API 显式要求 tenant_id/repository_id；
- PostgreSQL 先做租户/仓库/active/有效期过滤，再做 FTS 和可选 cosine 排序；
- GIN FTS 与 HNSW vector 索引；
- repository 删除和 tenant analysis retention 操作；
- OpenTelemetry span 只包含哈希、ID、计数、状态、耗时、Token 和费用。

### 交付与开源

- Python 3.12 pyproject、editable install、CLI、Makefile、Dockerfile、Docker Compose；
- FastAPI /healthz、数据库 /readyz、签名 Webhook；
- app + worker + PostgreSQL 进程拓扑；
- README、产品、架构、GitHub App、运维、数据生命周期、威胁模型、评估和 ADR；
- Apache-2.0、Contributing、Conduct、Security、Changelog、Roadmap、AGENTS；
- Issue/PR 模板、Dependabot、GitHub Actions CI；
- 从实际 demo report 生成的 docs/assets/demo.gif。

## 4. Phase 完成状态

### Phase 0 — 设计基线

- [x] 产品说明与边界；
- [x] PROJECT_CONTEXT；
- [x] 初始架构；
- [x] Agent Loop ADR。

### Phase 1 — 本地垂直链路

- [x] 导入示例 ADR 和历史 PR；
- [x] 候选决策与模拟人工批准；
- [x] 违规 diff 产生精确行号 + 两份证据的 Finding；
- [x] 证据不足 diff abstain；
- [x] JSON/Markdown；
- [x] 自动化测试和四用例 golden dataset；
- [x] 一条命令 demo。

### Phase 2 — GitHub 工作流

- [x] GitHub App 鉴权和最小权限；
- [x] Webhook 签名/大小/Schema；
- [x] 持久幂等 job ingress；
- [x] PR diff；
- [x] worker 和有界 retry；
- [x] 非阻断 Check；
- [x] 受控 HTTP/API 测试。

### Phase 3 — 持久化、检索、租户与可观测

- [x] SQLAlchemy/Alembic；
- [x] PostgreSQL FTS + pgvector 查询与索引；
- [x] 租户隔离测试；
- [x] 数据保留/删除操作；
- [x] OpenTelemetry 安全元数据；
- [x] Docker Compose。

### Phase 4 — 评估和开源准备

- [x] 评估方法、机器可读结果和诚实限制；
- [x] 威胁模型和运维文档；
- [x] README、架构图和 demo GIF；
- [x] License、贡献、行为、安全、Roadmap、Changelog；
- [x] CI、依赖更新和 Issue/PR 模板。

## 5. 当前验证证据

2026-07-11 本地验证：

- Ruff check：通过；
- Ruff format --check：通过；
- mypy strict：40 个 source files 通过；
- pytest + coverage（含真实 PostgreSQL/pgvector）：51 passed、0 skipped；
- 覆盖率：88.19%，门槛 85%；
- Alembic SQLite upgrade → downgrade → upgrade：自动化测试通过；
- demo：违规 1 Finding；证据不足 abstained；
- golden dataset：4/4；case precision/recall/accuracy 均为 1.0，但只有一个 positive；
  unsupported Findings 0；
- Markdown Finding：src/payments/http.py:2，ADR + 历史 PR 两份 URL；
- demo GIF：生成并进行首帧视觉检查；
- 临时 PostgreSQL 18 + pgvector：真实 Alembic migration、FTS/vector query、HNSW/GIN
  index 和错误租户过滤通过；临时服务随后停止；
- GitHub Actions：初始提交 `71777b8` 的
  [CI run 29156855031](https://github.com/Coratch/ArchProof/actions/runs/29156855031) 成功，远端
  PostgreSQL 16 migration、lint、mypy、测试、demo 和 golden evaluation 全部通过。

远端仓库为 [Coratch/ArchProof](https://github.com/Coratch/ArchProof)，默认且受保护分支为
`master`；原 `main` 已删除。PostgreSQL CI job 使用 pgvector/pgvector:pg16 服务，运行
migration 和标记为 postgres 的 FTS/vector/tenant/index 测试；同一路径也已在本机真实
PostgreSQL 18 + pgvector 上执行。

## 6. 关键文件

- README.md：入口、quickstart、能力和限制；
- src/archproof/domain：领域对象和不变量；
- src/archproof/application：导入、生命周期、检索、预算、gate、orchestrator；
- src/archproof/providers：deterministic 和 OpenAI Provider；
- src/archproof/github：签名、鉴权、client、dispatcher、queue、worker；
- src/archproof/persistence：SQLAlchemy、PostgreSQL retrieval、lifecycle；
- alembic/versions/0001_initial_schema.py：初始 Schema；
- examples/demo：证据和 diff；
- tests/fixtures/golden：评估契约；
- docs/evaluation-results.json：当前机器可读基线；
- .github/workflows/ci.yml：完整质量门槛。

## 7. 已知限制

- 尚未创建 tag/release，也没有发布包或部署托管服务。
- PostgreSQL 已通过本机 pg18 和远端 pg16 功能验证，但没有负载测试或更广版本矩阵。
- GitHub 和 OpenAI 使用受控 MockTransport 验证；没有真实凭据或 staging run。
- golden dataset 只有四个合成用例，不能证明真实模型准确率、召回率或泛化。
- demo Provider 只识别一个固定规则。
- GitHub-native 历史 ADR/Issue/PR/Review 全量导入尚未实现；当前演示/seed 读取本地
  固定来源。
- 人类批准通过应用服务/seed 模拟，没有认证后的管理 UI/API。
- 路径和 diff 行定位不覆盖复杂 rename、binary、submodule 或语言符号。
- 托管层尚无认证授权、PostgreSQL RLS、组织配额、rate limit、备份或删除 SLO。
- worker 无 per-tenant concurrency、dead-letter 操作界面和 queue-age exporter。
- OpenTelemetry 当前 bootstrap 使用 console exporter；托管 OTLP 尚未配置。
- 没有生产 SLO、负载测试或真实费用数据。
- Check 不阻断合并，这是产品边界而不是缺陷。

## 8. 下一步（不属于 v0.1 Phase 0–4 完成条件）

1. 创建远端并观察首个 CI/PostgreSQL run。
2. 使用测试 GitHub App 做 staging delivery → queue → worker → Check。
3. 使用脱敏、多仓库 adjudicated dataset 评估真实 OpenAI Provider。
4. 实现 GitHub-native 历史 evidence importer 和有认证的 decision approval。
5. 增加 Prompt Injection、rename/多语言和租户并发用例。
6. 在共享托管前增加 RLS、配额、OTLP、保留/删除 SLO 和备份恢复测试。

不要因为下一步存在就把未做能力写成当前功能，也不要提前引入微服务或 Kubernetes。

## 9. 维护规则

- 每次重要变更更新日期、验证证据、限制和下一步；
- 事实、计划和推断分开；
- 技术取舍写 ADR；
- review 行为变更必须更新 golden dataset；
- trust boundary 变更必须增加负向安全测试和威胁模型；
- 不记录 Secret、完整私有代码、完整 Prompt/response 或隐藏思维链；
- 不写无法由代码、测试、评估或外部运行支持的性能/生产/采用声明。
