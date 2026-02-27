# baidu-ai-backend

升级后的智能投研系统（原型）已支持：

- **真实多源金融数据接入**：Yahoo + Stooq 行情双源采集与核验，Reuters + CNBC 新闻源采集。  
- **证据链存储**：将行情证据、新闻证据、推荐记录、每日净值全部写入 SQLite（`data/evidence.db`）。
- **组合推荐与风险控制**：最多 5 个标的，支持激进/正常/稳健，含单一标的权重上限控制。
- **可配置回测**：基于 Stooq 历史日线回测，输出年化收益、波动率、最大回撤、Sharpe。
- **Web 仪表盘**：查看每日净值、推荐理由、新闻证据，并可点击触发新一轮策略运行。

> 免责声明：仅用于研究与工程演示，不构成投资建议。

## 1) 命令行生成报告

```bash
python3 src/investment_platform.py
```

会自动执行：数据采集 -> 双源核验 -> 评分 -> 权重分配 -> 模拟收益 -> 回测 -> 证据落库。

## 2) 作为 Python 模块调用

```python
from src.investment_platform import generate_report

print(generate_report(profile="balanced", principal=200000, max_assets=5))
```

参数：
- `profile`: `aggressive` / `balanced` / `conservative`
- `principal`: 模拟本金
- `max_assets`: 最大持仓标的数量（建议 <= 5）

## 3) 启动 Web 仪表盘

```bash
python3 src/web_dashboard.py --host 0.0.0.0 --port 8080
```

打开浏览器访问：
- `http://localhost:8080/`

页面功能：
- 推荐记录（含评分、仓位、理由）
- 新闻证据链（来源、标题、链接、发布时间）
- 每日净值（本金、PnL、总资产）
- 一键触发新策略运行（激进/正常/稳健）

## 4) 数据库结构

SQLite 路径：`data/evidence.db`

表：
- `quote_evidence`: 行情证据
- `news_evidence`: 新闻证据
- `recommendations`: 推荐与理由、仓位
- `nav_history`: 每日净值轨迹

## 5) 测试

```bash
python3 -m pytest -q
```

覆盖：
- 风控权重上限与归一化
- 证据链数据库写入/读取
