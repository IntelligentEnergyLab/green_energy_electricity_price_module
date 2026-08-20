# 模块7：碳因子与权益台账

本目录包含一个可离线演示的范围二双轨核算与绿色权益审计原型。

- 演示系统：[web_demo](web_demo)
- 研究报告：[研究报告.md](研究报告.md)
- 计算结果图：[研究报告_assets](研究报告_assets)

系统以生态环境部公开电力排放因子为正式因子数据，以明确标注的仿真计量、合同和绿证记录构造上海数据中心案例。演示结果不构成第三方审验结论。

## 快速启动

在 PowerShell 中进入 `web_demo` 后执行：

```powershell
.\start_demo.ps1
```

浏览器访问 `http://127.0.0.1:5177`。结束演示时执行：

```powershell
.\stop_demo.ps1
```

详细环境准备、接口和演示步骤见 [web_demo/README.md](web_demo/README.md)。
