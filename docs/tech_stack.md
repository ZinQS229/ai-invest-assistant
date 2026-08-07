# 技术栈与选型理由

## 1. 选型目标

技术选型服务于可维护性、低耦合、独立测试和渐进式扩展。第一版避免不必要的分布式组件，但为 Web UI、Agent 和容器部署保留稳定接口。

## 2. 推荐技术栈

| 分类 | 推荐 | 使用阶段 | 理由 |
|---|---|---|---|
| 语言 | Python 3.11+ | V1 | 兼顾现代类型能力、数据分析生态与较广的运行环境支持 |
| 包与虚拟环境 | `uv` | V1 | 依赖解析快，可锁定版本并统一脚本入口 |
| 项目构建 | `pyproject.toml` + Hatchling | V1 | 遵循现代 Python 标准，配置集中 |
| 数据模型/边界校验 | Pydantic v2 | V1 | 适合配置、Provider 响应和 AI 结构化输出校验 |
| 数据获取 | AKShare | V1 | 满足 A 股公开数据获取目标，生态成熟 |
| 表格计算 | Polars | V1 | 类型明确、性能好，适合批量筛选；适配器边界可兼容 pandas |
| 数值计算 | NumPy | V1 | 成熟、稳定，适合收益与风险计算 |
| 数据库 | SQLite → PostgreSQL | V1 → V2 | 本地起步简单；生产阶段获得并发、约束和运维能力 |
| ORM | SQLAlchemy 2.x | V1 | 显式事务和映射能力成熟，可在两种数据库间演进 |
| 数据迁移 | Alembic | V1 | 数据结构变更可审计、可升级 |
| CLI | Typer | V1 | 类型友好，便于逐阶段提供可运行入口 |
| LLM 接入 | 自建薄 Provider + 官方 SDK | V1 | 避免领域逻辑绑定快速变化的 Agent 框架 |
| API | FastAPI | V2 | 与 Pydantic 集成良好，自动生成 OpenAPI |
| Web UI | React/Next.js + TypeScript | V2 | 生态成熟，适合研究面板和交互图表 |
| 异步任务 | Redis + Dramatiq | V2 | 适合数据同步、AI 分析和复盘任务，复杂度低于大型分布式平台 |
| 测试 | pytest | V1 | Fixture、参数化和插件生态成熟 |
| Mock | pytest 内置 monkeypatch + Fake Adapter | V1 | 优先行为可控的 Fake，减少过度 Mock 实现细节 |
| 属性测试 | Hypothesis | V1 | 适合指标、边界值和业务不变量验证 |
| 类型检查 | mypy（strict） | V1 | 降低模块契约漂移，生态兼容度高 |
| Lint/格式化 | Ruff | V1 | 一体化、快速，减少工具组合维护成本 |
| 安全检查 | Bandit、pip-audit | V1 | 检查常见代码风险与依赖漏洞 |
| 日志 | structlog + 标准库 logging | V1 | 结构化上下文适合流水线排障 |
| 可观测性 | OpenTelemetry | V2 | 后续统一 API、任务和外部调用链路 |
| 容器 | Docker + Compose | V3 | 便于自托管和一致环境，避免阻塞 V1 领域开发 |
| CI | GitHub Actions | V1 | 开源生态常见，适合质量门禁和发布 |

## 3. 关键选型说明

### Python 3.11+

项目明确以 Python 为主，最低支持 Python 3.11。代码应启用完整类型标注，公共模块接口不得依赖动态字典约定；在未调整支持策略前，不得使用仅在更高版本可用的语法。

### AKShare 隔离策略

AKShare 只能存在于 `infrastructure/providers/akshare` 适配器中。原因是其接口和上游网页字段可能发生变化。适配器负责：

- 将 DataFrame 转成内部 DTO；
- 中文供应商字段映射为稳定领域字段；
- 超时、限流与有限重试；
- 日期、数值和缺失值校验；
- 记录数据来源、获取时间和适配器版本；
- 通过固定 Fixture 执行契约测试。

筛选器不得直接调用 AKShare，否则无法稳定单元测试，也会使上游变化扩散到业务层。

### Polars 与 pandas

内部批量筛选建议统一使用 Polars，避免项目中同时维护多套 DataFrame 语义。若 AKShare 返回 pandas DataFrame，应在适配器入口立即转换。领域实体和公开端口使用类型化 DTO，而不是暴露任一种 DataFrame。

### SQLite 到 PostgreSQL

V1 的单机 CLI 使用 SQLite 可降低部署门槛，但从第一天使用 SQLAlchemy 和 Alembic，并避免依赖 SQLite 特有行为。进入 Web、多任务并发阶段后迁移到 PostgreSQL。金额和价格使用 `Decimal`/数据库 `NUMERIC`，禁止使用二进制浮点数作为持久化金额。

### LLM Provider

不把 LangChain、AutoGen 等 Agent 框架作为领域核心依赖。第一版定义小而稳定的 `LLMProvider`，使用供应商官方 SDK，并要求 JSON Schema 结构化输出。这样可独立测试研究编排，并为后续模型切换及 Agent 状态机保留空间。

### Dramatiq 而非首版 Celery

V1 先以同步 CLI 和应用服务验证流程，不引入队列。V2 若需要后台任务，Dramatiq 的心智和配置成本较低；任务必须保持幂等。若未来出现复杂工作流、超长任务和人工确认，可基于实际需求评估 Temporal，而非提前引入。

## 4. 依赖规则

允许的依赖方向：

```text
interfaces → application → domain
infrastructure → application/domain ports
bootstrap → 所有模块（仅负责装配）
```

禁止：

- `domain` 导入 `infrastructure`；
- 筛选模块直接导入 AKShare；
- AI 模块直接执行 SQL；
- Web/CLI 在控制器中实现业务规则；
- 跨模块读取对方私有仓储表；
- 使用全局可变单例保存运行状态。

## 5. 质量门禁

每次提交至少执行：

```bash
ruff format --check .
ruff check .
mypy src
pytest
```

CI 还应执行依赖漏洞、迁移和集成测试。核心领域与应用服务的新逻辑必须具备正常路径、边界值和失败路径测试。网络测试不进入默认单元测试套件，AKShare 和 LLM 使用 Fixture/Fake；少量真实连接测试单独标记并定时运行。

## 6. 暂不采用的技术

- **微服务/Kubernetes**：V1 规模不需要，会增加部署和一致性复杂度；
- **专用向量数据库**：第一版证据主要是结构化数据，尚无必要；
- **Kafka**：当前任务规模可由进程内流程及后续 Redis 队列承担；
- **自动交易 SDK**：不符合产品边界；
- **重量级 Agent 框架**：待基本研究流程、工具权限和评测体系稳定后再评估；
- **Notebook 作为生产逻辑**：Notebook 可用于探索，确认后的算法必须进入类型化模块和测试。

## 7. 版本与升级策略

- 运行时和直接依赖锁定版本，自动化工具按计划提出升级；
- Python 和数据库支持版本写入维护策略；
- 数据库只通过迁移脚本变更；
- Prompt、筛选策略、指标算法和 Provider 映射均独立版本化；
- 破坏性端口变更必须有 ADR、迁移说明和弃用周期。

## 8. M2 AKShare 使用限制

运行时依赖新增 `akshare`，用于 A 股证券列表、实时行情快照和历史日线数据获取。AKShare 只允许在 `adapters/akshare` 内部通过 `AkshareClient` 使用；领域层、端口层和未来应用层不得直接导入 AKShare、pandas 或中文供应商字段。

pandas DataFrame 是 AKShare SDK 的内部返回形式，只能在适配器内部转换为领域对象。公共端口统一返回 `Security`、`DailyBar`、`MarketSnapshot`，金融数值使用 `Decimal`。

AKShare 上游接口、字段名和数据质量可能变化。本项目的单元测试不依赖真实网络，只验证固定字段映射、异常转换和边界行为。进入生产研究前必须进行数据完整性、停牌、复权、成交额单位、交易日一致性等质量校验；M2 不承诺商业级实时行情可用性。

M2 未引入 SQLAlchemy、FastAPI、OpenAI SDK、LangChain、Pydantic、缓存、重试框架、调度器或自动交易 SDK。

## 9. TdxQuant 使用限制

TdxQuant 作为可替换行情 Adapter 接入 `MarketDataProvider`，用于在本机已安装并登录通达信客户端、且已下载盘后数据时获取历史 K 线和快照。官方帮助文档说明 `PYPlugins/user/tqcenter.py` 是主要数据支撑文件，策略连接通达信客户端必须调用 `tq.initialize(__file__)`；这些初始化细节只允许存在于 `adapters/tdxquant` 内部，不得泄漏到领域层、端口层或应用层。

CLI 通过 `--market-data-source tdxquant` 切换数据源，通过 `--tdx-install-path` 指定通达信安装根目录；也可以设置 `AI_INVEST_TDX_PATH`。官方帮助文档说明 K 线开高低收单位为元、成交量单位为量的最小单位、成交额单位为万元，当前 CLI 默认按“万元”换算为元，可用 `--tdx-amount-unit yuan` 改为按元解释。TdxQuant 历史日线支持批量拉取，当前 CLI 用 `--tdx-batch-size` 控制每批证券数量，默认 `100`。生产研究前必须校验成交额单位、复权方式、停牌数据、交易日覆盖和盘后数据下载完整性。

单元测试不依赖真实通达信客户端，不启动本地终端，不调用真实 `tqcenter`。本项目仍不接入通达信交易能力，也不实现自动下单。
