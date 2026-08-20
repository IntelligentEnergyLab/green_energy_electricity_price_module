# 模块8：绿电与碳约束评估

本目录包含三套互相独立的全栈 Web Demo，以及开放数据子集、可复现结果、计算图和详细研究报告。

## 直接演示

双击 `start_all.cmd` 同时启动三套，或进入任一目录双击自己的 `start_demo.cmd`：

| 场景 | 目录 | Web | API 文档 |
|---|---|---|---|
| 上海数据中心 | `web_demo_shanghai_datacenter` | http://127.0.0.1:5180 | http://127.0.0.1:8008/docs |
| 工业园区 | `web_demo_industrial_park` | http://127.0.0.1:5190 | http://127.0.0.1:8018/docs |
| 欧洲开放数据 | `web_demo_europe_open_data` | http://127.0.0.1:5200 | http://127.0.0.1:8028/docs |

首次启动需要网络安装 Python 和 npm 依赖。之后计算和界面均可本地运行；字体、图表和业务数据没有运行时 CDN 依赖。

## 交付索引

- `研究报告.md`：完整研究、字段、数据、公式、结果、分析、结论。
- `研究报告.html`：浏览器可读、Ctrl+P 可打印的报告。
- `results/`：三套默认结果 JSON、逐场景 CSV 和汇总 CSV。
- `figures/`：调度、Pareto、敏感性共9张结果图。
- `scripts/fetch_open_data.ps1`：OPSD 与 SimBench 官方源下载脚本。
- `scripts/generate_artifacts.py`：从求解器重算结果与图。

## 技术栈与验证

后端为 FastAPI + SQLite + SciPy/HiGHS + pymoo NSGA-II，前端为 React + Vite。三个后端测试均为 `4 passed`，三个前端生产构建均成功，npm audit 为0个已知漏洞。

## 代码结构

三套 Demo 保持场景数据和端口独立，但共享同一套清晰的模块边界：

- `backend/engine.py`：数据读取、15分钟调度、情景、Pareto、CVaR和敏感性。
- `backend/database.py`：SQLite schema、目标版本、运行快照和审批事件。
- `backend/app.py`：只负责 API 路由、参数覆盖、错误映射和导出。
- `frontend/src/App.jsx`：页面编排；图表、目标、情景、Pareto、工作流、字典和来源按功能分区。
- `frontend/src/styles.css`：已格式化的响应式和打印样式；不依赖运行时外部字体或 CDN。

三套场景的同名源码保持一致，差异只放在 `scenario.json`、`scenario.js`、开放数据 CSV 和来源清单中，方便后续单点修改后同步验证。

测试命令（进入任一 Demo）：

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
npm.cmd --prefix frontend run build
```

演示审批状态机只写本地 SQLite，不会执行真实合同、绿证交易、核销或外部消息发送。
