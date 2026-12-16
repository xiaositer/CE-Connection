# v3 驱动诊断独立 QA · 2026-12-16

## 交测前基线

- 对照提交 00dcc0e，v3/start.ps1 与 v3/tools/launch_v3.py 无差异。本地 PyUSB 1.3.1，v3/.runtime/libusb/libusb-1.0.dll 存在。运行 `v3\.venv\Scripts\python.exe -I -B -m unittest discover -s v3/tools -p test_launch_v3.py`，模拟后端 4/4 通过，含本地路径及缓存复用。未初始化真实后端，未启动应用。
- 14:20 上海时间，通过 metadata._collect() 只读获取 SetupAPI 快照，以 pnputil /enum-devices /connected 交叉核对。在 22d9 与 18d1 范围内仅见 18d1:2d00 根节点，USB(1) / HS01，USBDevice，WinUSB，oem98.inf，问题码 0。未见在线 22d9:2764。包号仅为本次机器快照。
- 将快照中根节点的 VID、PID 与端口链构造成模拟 DeviceInfo，假定 bus 1、非 Hub、eligible。match_hints 返回 android_accessory / pnp_topology / bound，device_entries 有选择器且 trusted=True。未实际枚举 USB，不能据此确定 bus 或 Bulk 可用性。

## 诊断模块与界面

- 诊断模块首轮 test_driver_diagnostics 5/5 通过。另用两种 ID、6 种问题码字段和 3 种 INF 字段共 36 个组合检查固定两行、隐私字段不透出与重复根歧义。
- 发现冲突字段边界。模拟 2d00 问题码 28 同时保留 WinUSB 和非空 INF，初版诊断显示未安装驱动，metadata 为 unknown。已反馈开发和总管。
- 14:20:52 只读调用 collect_driver_summary，返回“22d9:2764 · 未发现在线根设备”和“18d1:2d00 · 已绑定 WinUSB”，与前述快照一致。结果仅覆盖在线节点，未检查离线包或尝试连接。

## 修复后复验

- 在单独的项目 Python 进程中，将 usb.core.find、后端 enumerate_devices 和 open_device 替换为立即失败的模拟函数，仅调用 launch_v3.prepare_usb 并再次取得后端。实际初始化成功，缓存对象一致，加载路径与 v3/.runtime/libusb/libusb-1.0.dll 经 samefile 校验相同。
- 以本地 Python -I -B、Qt offscreen 运行 test_metadata 12 项、test_driver_diagnostics 6 项、ui.offline_checks 23 项和 QA 自编内存用例 1 项，合计 42/42 通过。覆盖工作期间禁用重复点击、会话期间禁止诊断、异常不透出、关闭时忽略迟到结果、纯文本显示及配对状态保持。
- 独立用例仅替换采集函数，确认按钮在后台线程调用一次，显示两行且无虚构隐私字段，刷新后清空。对两种 ID 分别组合有无服务和 INF，共 8 种问题码 28 情形，仅两字段均空时报告未安装，冲突缺陷已关闭。
- 14:21:41 再次实机只读采集，仍为 22d9:2764 未发现在线根设备、18d1:2d00 已绑定 WinUSB。诊断模块与界面离线验证通过，当前配件状态经只读核验。未打开真实窗口、发 USB 请求、修改驱动或触碰活动会话。MTP、缺驱动、多机和采集异常均由模拟覆盖，未进行实机切换。
