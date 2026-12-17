# P0 Windows 驱动向导提案

v3/driver-wizard.ps1 默认检查，-Mode install -ZadigPath 指定官方 Zadig 2.9，-Mode restore 交互进入设备管理器，-Mode verify 核对 MTP。调用 v3/tools/driver_wizard.py，读取 metadata._collect 的在线快照。限定本次核实机型的序号指纹、原 USB(1) 完整拓扑及 22D9:2764 或 18D1:2D00 的唯一根实例，拒绝多个目标、复合接口及未知状态。安装前将驱动状态与包名写入本地忽略目录 v3/.runtime/driver-wizard，按身份保留首份基线，历史缺失不得算恢复通过。仅允许原生 MTP 或未安装驱动的配件进入安装流程。

启动工具前用户明确确认，重读快照并验证文件 SHA256、Authenticode 状态和 Akeo Consulting 签名者。只打开工具，由用户再次核实 ID 和选项。恢复时说明原生 MTP 及配件的独立处置和后续复核，禁止使用历史编号直接删除驱动。无自动安装、卸载、切换、重启、USB 请求或系统配置修改。仅模拟测试。

补充恢复分支：已确认同机原端口的 22D9:2764 若为正常状态的 libusbK 且使用 oem 数字 INF，仅允许检查和手动恢复。不得作为原始基线，也不得经向导进入安装或通过恢复验证。
