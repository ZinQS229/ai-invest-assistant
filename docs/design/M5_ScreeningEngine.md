# M5 Screening Engine 设计说明

M5 建立统一、可组合、可审计的股票筛选框架。筛选器输入领域对象和指标结果，输出候选证券是否通过、总分和每条规则的命中原因。

```text
Security + DailyBar + IndicatorResult
                ↓
          ScreeningRule
                ↓
          ScreeningEngine
                ↓
          ScreeningResult
```

本阶段不实现 AI 分析、自动交易、Web、Agent、回测或实时调度。

## 边界

Screening Engine 位于 `src/ai_invest_assistant/screening/`，只依赖 Domain 和 Indicator Engine 的公开对象：

- `Security`
- `DailyBar`
- `IndicatorResult`

它不访问数据库或网络，不依赖 AKShare、SQLite Repository，也不修改输入对象。

## Context

`ScreeningContext` 是不可变对象，包含：

- `security`
- `bars`
- `indicators`

上下文校验：

- `bars` 必须是非空 tuple；
- 所有 `bars.security_id` 必须与 `security.security_id` 一致；
- 所有 `IndicatorResult.security_id` 必须与 `security.security_id` 一致；
- `indicators` 会冻结为只读映射。

## Result

`RuleResult` 保留单条规则的审计信息：

- `rule_name`
- `passed`
- `score`
- `reason`

本阶段计分策略固定为通过 `100`，未通过 `0`。`ScreeningResult.total_score` 为全部规则分数的算术平均值，不实现权重、动态加分、AI 评分或市场环境评分。

## 内置规则

`minimum_turnover`：使用最近一个交易日 `turnover`，大于等于阈值时通过。

`close_above_sma`：使用最近一个交易日收盘价与指定 SMA 指标的最新值比较。指标缺失会抛出 `ScreeningError`，最新值为 `None` 时返回失败并保留原因。

`sma_alignment`：支持多个 SMA 指标，例如 `SMA5, SMA20, SMA60`。最新值满足严格递减关系时通过；任一指标缺失或为 `None` 时失败或抛出可审计错误。

`distance_from_recent_high`：计算最新收盘价距离近 N 日最高收盘价的百分比，距离不超过阈值时通过。N 必须大于 0，计算全程使用 `Decimal`。

## 异常

筛选层使用 `ScreeningError(ValueError)` 表示输入不一致、规则配置非法、缺失必要指标、重复规则名或非法阈值，不使用 `DomainError`。
