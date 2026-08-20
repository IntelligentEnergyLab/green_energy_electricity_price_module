# 模块6：绿证与绿电合同主数据管理 Demo

本地全栈演示覆盖新能源项目、绿证事件台账、合同、交付结算、核销声明、证据哈希、审计导出和46字段研究说明。

## 启动

要求 Node.js 22.13 或更高版本。在本目录执行：

```powershell
npm.cmd install
npm.cmd run dev
```

然后访问终端显示的本地地址（通常为 `http://localhost:3000/`）。首次访问会自动建立本地 D1/SQLite 数据库和确定性演示数据。数据会保存在本项目的本地运行状态目录中。

## 验证

```powershell
npm.cmd test
npm.cmd run build
```

重新生成报告图：

```powershell
& ([ScriptBlock]::Create([IO.File]::ReadAllText('scripts\generate_report_charts.ps1', [Text.UTF8Encoding]::new($false))))
```

详细数据来源、仿真公式、图表、结果分析和结论见 [研究报告.md](研究报告.md)。所有 `SIM-*` 记录均为演示数据，不代表国家绿证系统法定登记或真实企业交易。
