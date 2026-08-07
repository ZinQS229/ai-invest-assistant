# M5.5 Market Screening Runner 设计说明

M5.5 建立全市场筛选执行器：从行情端口获取 A 股证券和日线，写入 Repository，读取完整区间后计算固定指标，执行 M5 筛选规则，并输出候选股票 CSV。

```text
AKShare
   ↓
MarketDataProvider
   ↓
DailyBarRepository
   ↓
Indicator Engine
   ↓
Screening Engine
   ↓
MarketScreeningResult
   ↓
CSV / 控制台
```

行情端口默认使用 AKShare Adapter。安装并启动支持 TdxQuant 的通达信客户端，且已下载盘后数据时，CLI 可以切换为 TdxQuant Adapter 获取历史日线：

```bash
ai-invest-screen --market-data-source tdxquant --tdx-install-path D:\new_tdx64 --limit 100 --top-n 50 --minimum-score 0 --workers 4 --tdx-batch-size 100 --output output/screening_tdx.csv
```

TdxQuant Adapter 仍只暴露 `MarketDataProvider`，不会把 `tqcenter`、原始 DataFrame、字段字典或通达信 DLL 细节泄漏到应用层。全市场模式下证券列表仍由现有列表端口提供；指定 `--symbols` 时直接使用用户给定证券清单。官方文档说明 `tq.initialize(__file__)` 是连接通达信客户端的初始化步骤，`get_market_data` 返回 `dict[field, DataFrame]`，K 线开高低收单位为元，成交额单位为万元；Adapter 默认据此将 `Amount` 乘以 10000 映射为领域对象的元口径成交额。

TdxQuant 历史日线支持批量拉取。CLI 的 `--tdx-batch-size` 默认值为 `100`，即每批向 `get_market_data` 传入最多 100 只证券，减少全市场扫描时的本地接口调用次数。AKShare 路径仍保持逐只请求。

本阶段默认串行处理，并支持通过 `workers` 开启有限线程并发。并发只用于批量证券处理，不引入多进程、异步框架或缓存系统。SQLite Repository 的写入和读取由 Runner 串行保护，避免同一连接跨线程交叉访问。

本阶段不实现 AI 分析、自动交易、Web、Agent、回测、定时任务、多进程、缓存框架或数据流。

## 固定配置

默认指标：

- `SMA5`
- `SMA20`
- `SMA60`
- `EMA12`
- `EMA26`

默认规则：

- `MinimumTurnoverRule`
- `CloseAboveSmaRule("SMA20")`
- `SmaAlignmentRule(("SMA5", "SMA20", "SMA60"))`
- `DistanceFromRecentHighRule`

默认参数集中定义在 `application.market_screening`：

- `minimum_turnover = 500000000`
- `recent_high_window = 20`
- `maximum_distance_percent = 5`
- `pass_score = 75`

## 错误处理

证券列表等全局初始化失败会立即抛出异常，不生成不完整结果。单只证券处理失败不会终止全市场任务，而是记录证券、阶段和错误信息，继续处理下一只证券。

当单只证券在请求区间内没有日线数据时，Runner 将其计为跳过而不是失败，并记录证券、阶段和原因。该情况常见于停牌、新股、退市证券、当日行情尚未落盘或 AKShare 对该证券返回空结果。

## CSV

CSV 字段：

- `排名`
- `市场`
- `代码`
- `名称`
- `综合分`
- `最新收盘价`
- `最新交易日`
- `通过规则`
- `未通过规则`

CSV 使用 UTF-8 with BOM，输出目录不存在时自动创建，金融数值以字符串输出。规则名称面向中文使用者输出，例如“最低成交额”“收盘价高于均线”“均线多头排列”“接近近期高点”。

## 手工验证限制

`MarketScreeningConfig.security_limit` 默认为 `None`，表示全量处理数据源返回的证券列表。CLI 提供 `--limit N` 便于开发者手工验证时只扫描前 N 只证券；该参数不改变排序、指标或规则口径，也不影响默认全量扫描行为。

CLI 还提供 `--symbols 600519.SH,000001.SZ` 用于手工验证指定股票。该模式只覆盖 `list_securities()` 返回值，日线仍通过 `MarketDataProvider.get_daily_bars()` 获取，因此可以在全市场列表接口不可用时测试后续流程。

CLI 提供 `--workers N` 开启有限线程并发，默认值为 `1`。建议手工验证从 `--workers 4` 开始，避免对 AKShare 上游接口造成过高压力。若只是确认链路可用，可使用：

```bash
ai-invest-screen --limit 100 --top-n 50 --minimum-score 0 --workers 4 --output output/screening_100.csv
```

如果未显式提供 `--start-date`，CLI 会使用 `--end-date` 和 `--history-days` 自动计算回看开始日期，避免只请求当天日线导致大面积空结果。
