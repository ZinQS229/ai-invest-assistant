# M4 Indicator Engine 设计说明

M4 建立统一的技术指标计算框架。后续筛选器、AI 分析、回测和报告应共享同一套指标结果，避免重复计算逻辑和口径漂移。

```text
DailyBar
    ↓
Indicator Engine
    ↓
IndicatorResult
```

本阶段只实现 SMA 和 EMA，不实现 MACD、RSI、KDJ、BOLL、ATR、VOL、筛选器、AI、回测、Web 或 Agent。

## 边界

Indicator Engine 只依赖领域对象 `DailyBar`，输入为 `tuple[DailyBar, ...]`，输出为 `IndicatorResult`。它不依赖 SQLite、Repository、AKShare、pandas、NumPy 或 ta-lib。

指标代码位于：

```text
src/ai_invest_assistant/indicators/
├── __init__.py
├── base.py
├── common.py
├── moving_average.py
└── result.py
```

## Result

`IndicatorResult` 是 frozen dataclass，包含：

- `name`
- `security_id`
- `values`
- `parameters`

`values` 始终是 tuple，长度与输入 bars 相同。值为 `Decimal | None`，不足窗口的位置输出 `None`。

## 输入校验

所有指标统一拒绝：

- 空 bars
- 非 tuple bars
- 未按 `trade_date` 升序排列
- 重复交易日
- `security_id` 不一致

## 计算口径

SMA 使用收盘价滚动平均。窗口必须是 `int` 且不能是 `bool`，并且必须大于 0。引擎允许任意正整数窗口，例如 `1, 9, 12, 26, 50`；`5, 10, 20, 30, 60, 120, 250` 仅作为常用预设，不用于拒绝其他合法窗口。

EMA 使用标准公式，第一天可用值使用同窗口 SMA 初始化，之后使用 `2 / (window + 1)` 作为平滑系数。

所有计算使用 `Decimal`，禁止 `float` 和 `math`，避免精度漂移。
