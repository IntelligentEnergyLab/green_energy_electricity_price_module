# 上海数据中心 Demo

## 功能

评估高负荷数据中心的绿电比例、Scope 2 排放、碳预算、24/7 CFE 和采购策略。输入为 15 分钟负荷、区域电力因子、电价、绿电/绿证采购边界、目标权重和风险参数；输出为成本、排放、绿电比例、CFE、CVaR、Pareto 候选方案和推荐方案。

## 启动

双击 `start_demo.cmd`。兼容工作台地址为 `http://127.0.0.1:5280`，API 文档为 `http://127.0.0.1:8008/docs`；统一门户入口为 `http://127.0.0.1:5180/case/shanghai`。后端采用 FastAPI + SQLite，优化使用 HiGHS 和 NSGA-II。

## 运行结果

结果 JSON、逐时 CSV 位于模块8 `results/`，图表位于 `figures/`。`/api/health` 返回 `status=ok` 表示服务正常；页面可查看最新优化、推荐方案、Pareto、敏感性并导出 CSV/JSON。后端测试预期 `4 passed`。
