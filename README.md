# AI Investment Assistant

AI Investment Assistant（AI 投资研究助手）是一个面向 A 股研究的长期维护型 Python
开源项目。它计划将市场数据、确定性筛选、可审计的 AI 分析、条件式交易计划以及历史
复盘串成完整研究闭环，帮助使用者提高研究效率。

## 项目目标

- 获取并维护带来源和时间戳的 A 股市场数据；
- 使用可解释、可复现的确定性规则筛选候选股票；
- 基于结构化证据分析基本面、技术面、行业、公告、新闻和风险；
- 生成包含入场、止损、止盈、仓位与失效条件的**条件式**研究计划；
- 保存生成时的推荐快照，并用后续数据进行独立复盘和评估；
- 通过稳定端口逐步扩展 ETF、其他市场、Web UI 与受控 Agent 工作流。

## 项目边界

本项目是研究辅助系统，不是自动交易机器人。项目当前及 MVP 均：

- 不连接券商，不创建或执行订单；
- 不承诺收益，不输出脱离证据的确定性买卖指令；
- 不让 AI 代替行情校验、指标计算、规则筛选或风险约束；
- 不接入数据库、外部 API、Web UI 或多 Agent；
- 不包含真实选股策略。

详细范围见 [MVP 范围](docs/mvp-scope.md)，架构边界见
[总体架构](docs/architecture.md)。

## 开发阶段

| 阶段 | 目标 |
|---|---|
| 当前初始化 | 建立文档、Python `src` layout 与基础质量工具 |
| MVP | 完成可离线测试的“数据—筛选—AI 分析—计划—保存—复盘”闭环 |
| V1 | 提升 A 股数据质量、研究能力和可观测性 |
| V2 | 扩展 ETF、港股/美股、Web UI 和受控 Agent 工作流 |
| V3 | 完善部署、插件、协作与高级评估能力 |

完整里程碑见 [路线图](docs/roadmap.md)。

## 本地开发

项目要求 Python 3.11 或更高版本。当前没有运行时业务依赖；开发工具通过 `dev` extra
安装：

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
ruff format --check .
ruff check .
mypy src tests
pytest
```

## 最小筛选运行

安装项目后可以运行全市场筛选 CLI。该命令会访问 AKShare，并将候选结果写入 CSV：

```bash
ai-invest-screen --top-n 20 --output output/screening.csv
```

也可以指定日期范围：

```bash
ai-invest-screen \
  --start-date 2026-01-01 \
  --end-date 2026-08-06 \
  --top-n 20 \
  --output output/screening_2026-08-06.csv
```

输出 CSV 使用 UTF-8 with BOM，便于 Windows Excel 打开。该工具仅用于研究筛选，不包含 AI 分析、回测或自动交易。

手工验证时可以先限制扫描数量，避免直接全量请求：

```bash
ai-invest-screen --limit 5 --top-n 5 --output output/screening_sample.csv
```

若要测试链路并强制输出候选行，可降低最低分数阈值；若网络较慢，可使用有限并发：

```bash
ai-invest-screen --limit 100 --top-n 50 --minimum-score 0 --workers 4 --output output/screening_100.csv
```

已安装通达信 TdxQuant 并下载盘后数据时，可以切换到 TdxQuant 获取历史日线。`--tdx-install-path` 指向通达信安装根目录，成交额默认按“万元”换算为元：

```bash
ai-invest-screen --market-data-source tdxquant --tdx-install-path D:\new_tdx64 --limit 100 --top-n 50 --minimum-score 0 --workers 4 --tdx-batch-size 100 --output output/screening_tdx.csv
```

未指定 `--start-date` 时，CLI 会按 `--end-date` 和 `--history-days` 自动回看历史区间。单只证券没有日线数据时会被跳过并打印跳过明细，不会计为任务失败。

如果证券列表接口不可用，也可以跳过全市场列表，直接指定少量股票测试历史日线和筛选流程：

```bash
ai-invest-screen --symbols 600519.SH,000001.SZ --top-n 2 --minimum-score 0 --output output/screening_symbols.csv
```

## 免责声明

本项目及其未来生成的任何报告、评分或交易计划仅用于学习与投资研究，不构成投资建议、
要约、收益承诺或代客理财服务。市场有风险，历史表现不代表未来结果。使用者应独立判断、
核验数据，并自行承担决策与损失。项目维护者不对数据源的完整性、及时性或使用结果作保证。

## 许可证

本项目采用 [Apache License 2.0](LICENSE) 许可证。
