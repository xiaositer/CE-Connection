# v3 手机识别与启动预检 · 独立 QA

两组离线验证通过。首轮发现的目标 ID 误预选和名称泄露问题已修复并独立复验。

仅使用离线数据、模拟依赖与静态检查。Qt 仅允许 offscreen 模拟，不启动实际应用、不枚举设备、不操作 USB、不修改系统和产品。

| 验证组 | 计划覆盖 | 结果 |
| --- | --- | --- |
| 手机识别 | 唯一候选、同型号多实例、端口变化、元数据缺失、WPD 与临时驱动状态、配件状态及 Hub 排除 | 修复后元数据与界面模拟 33/33，额外独立矩阵 1/1 通过 |
| 配件驱动 | 18d1:2d00 无 MI_00 时验证根节点问题码 28 且无 INF 与服务的缺驱动提示，以及正常绑定状态。2d01 仍按 MI_00 判断，根节点或 MI_01 不可替代 | 模拟通过 |
| 启动预检 | 本地环境和依赖、失败提示、异常退出、禁止隐式安装与回退、成功路径不实际启动应用 | 4/4 通过，另测模拟成功分支通过 |

## 首轮证据

- PowerShell Parser 解析 v3/start.ps1 无错误。静态检查确认仅调用本地解释器并传递退出码。运行 `v3\.venv\Scripts\python.exe -I -B -m unittest discover -s v3/tools -p test_launch_v3.py`，覆盖缺 DLL、缺 PyUSB、后端失败及缓存复用。额外模拟 prepare_usb 和 run_module，核对根目录、desktop 搜索路径、清除进程内 QT_QPA_PLATFORM、模块入口和模拟退出码 42 传播。未加载实际 libusb 后端。
- 以内存脚本加载 test_metadata，独立调用 match_hints 和 device_entries。2d00 根缺驱动时标签提示且选择器为空，正常 WinUSB 可选。2d01 单根状态 unknown。目标 ID 无元数据和 Hub 默认隐藏，唯一 unknown 拓扑候选不预选，不展示原始名称。
- 缺陷复现使用 test_metadata.rows 的前两行，根为虚构 USB\\VID_22D9&PID_2764\\FAKE，子节点名 Android _SN:FAKE01。match_hints 返回 phone_candidate，列表单台 trusted=True，window.py 唯一可信项逻辑会预选，标签含 FAKE01。模拟两台同 ID 时均禁用但标签仍含序号。已交开发。

## 修复后独立复验

以 v3 本地 Python 的 -I -B 模式运行内存脚本，添加 v3/desktop 搜索路径，强制 QT_QPA_PLATFORM=offscreen，验证 Qt 实际平台为 offscreen。unittest 加载 ce_connection_v3.aoa.tests.test_metadata 和 ce_connection_v3.ui.offline_checks，再执行独立矩阵，共 34/34 通过。

- 使用同一组虚构序号，按 phone_candidate、portable_candidate、unknown 三种识别结果，分别验证一台与两台、默认与高级列表共 12 种组合。核查初次及刷新后均不预选，标签、工具提示及窗口提示不含 FAKE01，单台手选后可连接，双台均无法连接。
- 另核验直连 2d00 的两种窗口状态。根节点问题码 28、无服务及 INF 时提示驱动并禁用连接，正常 WinUSB 绑定时可连接。未点击实际连接。

实机启动、设备枚举、实际投屏与最终验收不在本次离线结果内。
