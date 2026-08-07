# 项目目录结构

## 1. 推荐目录

```text
ai-invest-assistant/
├── src/
│   └── ai_invest_assistant/
│       ├── domain/                     # 纯领域模型与规则
│       │   ├── market_data/
│       │   ├── screening/
│       │   ├── analytics/
│       │   ├── research/
│       │   ├── planning/
│       │   ├── recommendations/
│       │   └── review/
│       ├── application/                # 用例与流程编排
│       │   ├── commands/
│       │   ├── queries/
│       │   ├── dto/
│       │   └── services/
│       ├── ports/                      # 外部能力抽象
│       │   ├── market_data.py
│       │   ├── llm.py
│       │   ├── repositories.py
│       │   └── system.py
│       ├── infrastructure/             # 端口实现
│       │   ├── providers/
│       │   │   ├── akshare/
│       │   │   └── llm/
│       │   ├── persistence/
│       │   │   ├── sqlalchemy/
│       │   │   └── migrations/
│       │   ├── observability/
│       │   └── settings.py
│       ├── interfaces/                 # 驱动适配器
│       │   ├── cli/
│       │   └── api/                    # V2 启用
│       ├── bootstrap/                  # 依赖装配与应用启动
│       └── shared/                     # 无业务语义的少量公共基础类型
├── tests/
│   ├── unit/
│   │   ├── domain/
│   │   └── application/
│   ├── contract/
│   │   ├── akshare/
│   │   │   └── fixtures/
│   │   └── llm/
│   ├── integration/
│   ├── end_to_end/
│   └── fakes/
├── prompts/
│   ├── stock_research/
│   ├── trade_plan/
│   └── schemas/
├── strategies/
│   ├── examples/
│   └── schemas/
├── evals/
│   ├── datasets/
│   └── evaluators/
├── docs/
│   ├── architecture.md
│   ├── roadmap.md
│   ├── tech_stack.md
│   ├── project_structure.md
│   └── adr/
├── scripts/
├── deploy/                             # V3 启用
│   ├── docker/
│   └── compose/
├── .github/
│   └── workflows/
├── pyproject.toml
├── uv.lock
├── README.md
├── CONTRIBUTING.md
├── SECURITY.md
├── LICENSE
└── .env.example
```

## 2. 领域模块内部结构

### M1 已实现结构

Milestone M1 以少量按职责划分的文件建立领域层，不提前创建领域服务、仓储或端口：

```text
src/ai_invest_assistant/domain/
├── __init__.py          # 稳定公开领域 API
├── common.py            # 枚举、精确数值与时间等通用校验
├── errors.py            # 统一领域异常
├── security.py          # 证券标识与证券主数据
├── market_data.py       # 日线与市场快照
└── research.py          # 证据、分析结论与条件式研究计划

tests/domain/
├── test_common.py
├── test_security.py
├── test_market_data.py
└── test_research.py
```

这些领域对象仅使用 Python 标准库，核心金融数值使用 `Decimal`，并通过冻结、带 slots 的
dataclass 及构造时不变量校验提供稳定边界。适配器、持久化、指标、筛选和 AI 编排仍属于
后续里程碑。

每个领域模块按实际复杂度选择以下结构，不要求机械创建空目录：

```text
screening/
├── entities.py          # 候选、筛选结果
├── value_objects.py     # 分数、阈值、规则结果
├── rules.py             # 可组合筛选规则
├── services.py          # 跨实体领域逻辑
├── events.py            # 领域事件（有需要时）
└── errors.py            # 领域错误
```

规则：

- 文件名表达业务能力，不使用含义模糊的 `helpers.py`；
- 模块公开 API 在 `__init__.py` 显式导出；
- 模块外部不得依赖其私有实现；
- 值对象尽量不可变；
- 领域对象不包含 ORM、网络或文件系统代码。

## 3. 应用层结构

应用层以业务用例命名，而非以技术组件命名。例如：

```text
application/
├── commands/
│   ├── sync_market_data.py
│   ├── screen_candidates.py
│   ├── analyze_candidate.py
│   ├── create_recommendation.py
│   └── review_recommendation.py
├── queries/
│   ├── get_recommendation.py
│   └── list_candidates.py
├── dto/
└── services/
    └── research_pipeline.py
```

一个用例应拥有清晰输入、输出和错误类型。用例通过构造函数接收端口，不读取全局依赖，也不直接创建数据库连接或外部客户端。

## 4. 基础设施结构

### AKShare 适配器

```text
infrastructure/providers/akshare/
├── client.py            # 对 AKShare 调用的薄封装
├── provider.py          # 实现 MarketDataProvider
├── mappers.py           # 供应商字段到内部 DTO
├── validators.py        # 响应质量校验
├── retry.py             # 网络失败策略
└── errors.py            # 外部错误归一化
```

供应商中文列名不得泄漏到该目录以外。AKShare 返回结构发生变化时，主要修改范围应限制在适配器和契约 Fixture。

### 持久化

```text
infrastructure/persistence/sqlalchemy/
├── models.py            # ORM 映射
├── repositories/        # 端口实现
├── session.py           # 事务与连接
└── unit_of_work.py
```

ORM 模型与领域实体分离。Repository 完成两者映射，使领域模型不依赖持久化框架。

## 5. 测试目录映射

测试结构与生产结构保持可识别映射：

- `tests/unit/domain/screening/`：规则、评分和排序；
- `tests/unit/domain/analytics/`：指标公式和边界值；
- `tests/unit/domain/planning/`：价格关系、止损和失效条件；
- `tests/unit/domain/review/`：复盘窗口和收益；
- `tests/unit/application/`：Fake 端口下的用例编排；
- `tests/contract/akshare/`：固定供应商响应与字段映射；
- `tests/integration/`：真实数据库和迁移；
- `tests/end_to_end/`：从 CLI 到推荐落库的完整流程。

单元测试必须离线、快速且可重复。真实 AKShare 或 LLM 调用不得混入默认 `pytest`；在线检查使用明确 marker 和独立 CI 任务。

## 6. 配置与密钥

配置按优先级从环境变量和配置文件加载，由 Pydantic Settings 校验。建议分组：

```text
APP_*
DATABASE_*
AKSHARE_*
LLM_*
LOGGING_*
```

`.env.example` 仅包含键名和安全示例。真实 API Key、数据库密码、研究结果和本地数据库文件不得提交到 Git。

策略配置存放在 `strategies/` 并通过 schema 校验；Prompt 存放在 `prompts/`，具有显式版本。运行记录只引用不可变版本或保存完整快照，避免后续文件修改导致历史不可复现。

## 7. 依赖装配

`bootstrap/` 是唯一知道具体实现组合的区域，例如：

```text
Settings
  → SQLAlchemy repositories
  → AkShareMarketDataProvider
  → ConfiguredLLMProvider
  → Application use cases
  → CLI commands / API routes
```

测试可以将上述实现替换为内存仓储、固定时钟、Fake Market Data Provider 和 Fake LLM，无需 Patch 领域内部实现。

## 8. 未来扩展位置

- Web UI 独立为 `web/` 或 Monorepo 的 `apps/web/`，通过 OpenAPI 与 Python API 通信；
- Agent 作为新的接口/应用编排层，复用现有端口与用例，不复制数据访问逻辑；
- Docker 文件放入 `deploy/`，不把部署逻辑散落在业务包；
- 新数据源在 `infrastructure/providers/<provider>/` 实现同一端口；
- 新筛选规则加入领域模块，通过注册表和配置启用；
- 若将来需要拆服务，优先沿 `market_data`、`research`、`review` 等现有模块边界拆分。

## 9. 命名和提交约定

- Python 包、模块和函数使用 `snake_case`，类使用 `PascalCase`；
- 领域命名使用统一英文词汇，并在文档维护术语表；
- 公共 API 需类型标注和简明 Docstring；
- 提交应保持单一目的，同时包含相应测试与文档；
- 架构边界或技术方向变更通过 `docs/adr/` 记录决策、替代方案和影响。

## 10. M2 市场数据端口与 AKShare 适配器

Milestone M2 在现有 `src` layout 下新增最小端口与适配器结构：

```text
src/ai_invest_assistant/
├── ports/
│   ├── __init__.py
│   └── market_data.py
└── adapters/
    ├── __init__.py
    └── akshare/
        ├── __init__.py
        ├── client.py
        ├── errors.py
        ├── mapper.py
        └── provider.py

tests/
├── ports/
│   └── test_market_data.py
└── adapters/
    └── akshare/
        ├── test_mapper.py
        └── test_provider.py
```

`ports.market_data.MarketDataProvider` 是应用层与未来服务唯一依赖的行情能力边界，返回 `Security`、`DailyBar`、`MarketSnapshot` 等领域对象，不返回 DataFrame、中文字段名或原始字典。`adapters.akshare` 是当前 AKShare 实现，AKShare DataFrame 只允许存在于该适配器内部和离线测试 Fake 中。

M2 不包含数据库、Repository、技术指标、筛选策略、AI 分析、Web、Agent、调度、缓存、回测或自动交易。

TdxQuant Adapter 位于同一 `adapters` 边界下：

```text
src/ai_invest_assistant/adapters/tdxquant/
├── __init__.py
├── client.py
├── errors.py
├── mapper.py
└── provider.py

tests/adapters/tdxquant/
├── test_tdxquant_mapper.py
└── test_tdxquant_provider.py
```

该目录只负责封装本机通达信 `tqcenter` 调用和字段映射；应用层仍只依赖 `MarketDataProvider`。
