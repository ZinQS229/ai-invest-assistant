# M3 SQLite Repository 设计说明

M3 建立领域对象与 SQLite 之间唯一的数据持久化边界。应用层依赖 `DailyBarRepository` 端口，SQLite 细节由 `SqliteDailyBarRepository` 适配器封装。

```text
Application
    ↓
DailyBarRepository Protocol
    ↓
SqliteDailyBarRepository
    ↓
SQLite
```

Repository 只负责 `DailyBar` 的保存、区间查询和最新交易日查询，不承担数据库生命周期、指标、筛选、AI、缓存、调度、自动交易或复杂事务优化。所有数据通过领域对象进出，不暴露 SQL、Row、dict 或 SQLite 连接细节。

`SqliteDailyBarRepository` 接收外部注入的 `sqlite3.Connection`，不自行创建连接。Schema 初始化由 `SqliteSchemaInitializer` 负责，便于后续替换为迁移工具或其他数据库实现，Repository 永远只负责持久化 SQL。

## Schema

`daily_bars` 使用联合主键 `(market, code, trade_date, adjustment)`：

| 字段 | 说明 |
|---|---|
| `market` | 市场 |
| `code` | 股票代码 |
| `trade_date` | 交易日 |
| `open/high/low/close` | OHLC |
| `previous_close` | 昨收，可为空 |
| `volume` | 成交量 |
| `turnover` | 成交额 |
| `adjustment` | 复权 |
| `source` | 数据源 |
| `observed_at` | UTC ISO8601 采集时间 |

金融数值以 `TEXT` 存储，读取时恢复为 `Decimal`。`observed_at` 写入前转换为 UTC ISO8601 字符串，读取后恢复为带 UTC 时区的 `datetime`。

## 可替换性

`DailyBarRepository` 是端口，当前 SQLite 实现可在后续替换为 DuckDB 或 PostgreSQL。替换应保持端口不变，应用层不感知具体数据库。
