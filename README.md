# CE-Connection

> **当前状态（2026-12-10）：v2 本机、构建及协议模拟限定阶段已通过总管验收，手机端到端尚未验收。** Android APK **0.2.0-M1** 已编译、验签；协议 **v2.0-M1** 已批准为实现基线。独立 QA 网络 **26项**、UI **9项**通过且零跳过，W01–W03门禁解除；生产Kotlin网络代码的新身份JVM `badpin/normal`模拟通过。详见[当前交接](docs/handoff-2026-12-10.md)及[QA快照](docs/qa-v2-local-manifest-2026-12-10.md)。

目标是面向 Windows 的 Android USB 投屏管理工具。v2采用自有手机APK，经USB网络共享形成的局域网连接Windows端，设计不依赖Root或ADB；**安装、真实屏幕/USB视频及关闭USB调试后的独立运行仍待实测**。M1仅投屏，无音频、无无障碍反控实现；当前旋转/尺寸改变会停止会话，需重新配对及采集授权，尚有5项lint警告。

用户已接受自有APK与屏幕共享授权，并告知USB网络共享已开启；由总管协调QA首次安装和实机验证，不自动更改防火墙、路由或手机设置。保留[原v1入口](v1/README.md)备用：换回原线后两轮成功，用户已确认恢复及数据线原因；未采用的native/stream/过期repair候选不属于备用成功方案。旧中文、剪贴板候选及越界拖动继续延期。12-08“无APK/协议待冻结”为[历史快照](docs/handoff-2026-12-08.md)，不代表当前状态；Git提交不等于实机通过。

## 旧ADB路径需求与历史范围

- 当前测试手机：一加 10 Pro（NE2210），ADB 读取 Android 13；替换原计划的一加 Ace 6T。
- 接受开启 USB 调试及首次手机授权；个人或团队内部使用。
- 第一版：单设备投屏、键鼠反控、设备状态、配置、停止会话、日志。
- 投屏使用独立窗口；声音默认关闭；不开发手机常驻 App。
- Windows 版本、实际设备兼容性、中文输入效果待验证。

## 项目组织

本总管对话负责接口、范围、集成和验收；开发子对话分别负责核心与界面。所有对话使用同一目录，不使用独立工作树，因此必须遵守文件所有权。

详见 [开发方案](docs/development-plan.md) 和 [模块接口](docs/contracts.md)。

## 开源参考

- https://github.com/Genymobile/scrcpy — 首选运行核心；已阅读开发文档和 server/controller/decoder 部分源码，未实机验证。
- https://github.com/barry-ran/QtScrcpy — Qt 客户端结构参考。
- https://github.com/viarotel-org/escrcpy — 图形化设备管理参考。
- https://github.com/DeviceFarmer/minicap 与 minitouch — 补充研究。

运行依赖及使用说明由总管在集成验收后补齐；当前不表示软件已可用。
