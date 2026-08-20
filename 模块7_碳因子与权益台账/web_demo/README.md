# 模块7 Web Demo

## 1. 组成

- `frontend/`：React 19 + TypeScript + Vite 的单页工作台。
- `backend/`：FastAPI 核算服务、SQLite 追加式账本和测试。
- `backend/data/emission_factors.csv`：官方、派生与仿真因子版本快照。
- `backend/data/default_result.json`：报告使用的默认可复算结果。
- `backend/data/source_manifest.json`：数据来源、获取方式和边界。
- `scripts/generate_report_assets.py`：从同一计算引擎重新生成报告图和数据快照。

## 2. 环境准备

要求 Node.js 22+、npm 和 Python 3.11+。首次使用：

```powershell
cd frontend
npm.cmd install --no-audit --no-fund
cd ..\backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

当前交付目录已经生成 `package-lock.json`；如保留了 `.venv` 和 `node_modules`，可直接启动。

## 3. 启动与停止

在 `web_demo` 目录：

```powershell
.\start_demo.ps1
```

脚本会先确认后端健康，再启动前端；两端均可用后自动打开浏览器。启动失败时请查看 `.demo-logs/`。自动化测试或不希望打开浏览器时可运行 `./start_demo.ps1 -NoBrowser`。

- 前端：`http://127.0.0.1:5177`
- 后端健康检查：`http://127.0.0.1:8007/api/health`
- OpenAPI：`http://127.0.0.1:8007/docs`

停止：

```powershell
.\stop_demo.ps1
```

## 4. 建议演示路径

1. 在“核算总览”查看默认位置法/市场法结果，调整活动量倍率和申请绿电量后重算。
2. 依次选择“重复核销”“跨年证书”“超额声明”，观察计算被权益闸门阻断。
3. 在“边界管理”追加一个边界版本，确认历史版本仍保留。
4. 在“因子版本库”追加供应商因子，确认同一编号/版本不能覆盖。
5. 在“碳账与审计”查看输入哈希、证据包和分录；点击“冲销”会新增反向分录。
6. 下载 CSV 和审计 JSON，复核批次、公式版本、因子与来源。

## 5. 测试与重新生成报告图

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q --basetemp .\tests\.tmp -p no:cacheprovider
cd ..\frontend
npm.cmd run build
cd ..
.\backend\.venv\Scripts\python.exe .\scripts\generate_report_assets.py
```

## 6. 数据边界

官方因子保持原发布值和来源链接。组织、场址、租户、计量活动量、合同和绿证核销记录均为确定性仿真，不连接国家绿证核发交易系统，也不代表任何真实企业。
