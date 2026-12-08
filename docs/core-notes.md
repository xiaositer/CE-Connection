# T01 核心交付说明

## 最终范围收尾（2026-12-08，优先于历史说明）

用户决定中文输入/剪贴板候选及越界拖动偏移本期延期，原因未最终证实，均未修复验收通过。专项已停止，不再请求用户操作。5个候选产品/测试文件完整备份并核对SHA256至忽略目录tools/downloads/deferred-input-20261208/；恢复说明见RESTORE.txt。

core/__init__.py和tests/test_core.py已精确恢复HEAD 5b47fea437e600d68b6a295470a899874be4c811，git diff为空；新增input_probe.py、text_input.py、test_core_text_input.py已从产品/测试路径移入备份，默认剪贴板策略不再受专项修改。历史18/22项mock结果仅适用于当时候选，不代表恢复基线的QA结论。QA仅核对基线恢复；未修改UI/其他人文件，未提交推送。

## 2026-12-08 输入修复增量

以下更新优先于早期未运行说明：Python3.12.10 已可用，核心18项mock测试通过。MirrorOptions追加keyboard_mode和clipboard_autosync，默认SDK及禁自动同步，保留用户主动Alt+v中文粘贴。精确接口见input-contract-proposal.md，证据和人工步骤见input-investigation.md，缺陷见issue-tracker.md。中文粘贴、UHID拼音、退格及拖动均未功能验收，未修改UI或默认IME。

## 文件与接口

- `src/ce_connection/core/__init__.py`：完整导出 contracts.md v1 接口，标准库实现，无 Qt 依赖。
- `tests/test_core.py`：14 项 unittest/mock 测试，不运行 adb、scrcpy 或接触手机。
- 未修改根入口、依赖或界面文件，无接口变更。

工具定位顺序为显式目录、项目 `tools/scrcpy`、PATH 找到的 scrcpy 所在目录。每个候选目录必须同时有 adb、scrcpy；显式目录不完整即报错，PATH 不跨目录拼接。仅检查文件存在，不验证签名、发行包来源、server 配套版本；总管需提供可信的完整官方包并固定实际测试版本。

设备刷新运行 `adb devices -l`，保留全部设备及状态；只有非空 `usb:` 字段才标记 USB，不从序列号猜测。启动时重新查询，拒绝缺失、非 USB、非 device 状态目标。Windows 后端若不输出 usb 字段会被保守拒绝，需实测后协调接口策略，当前不放宽。

命令固定显式 serial、max-size、max-fps、video-bit-rate；默认 no-audio，保留 scrcpy 默认键鼠控制。参数列表、shell=False；环境变量 ADB 指向所选 adb，cwd 指向 scrcpy 目录。

## 线程与生命周期约束

`start()` 会同步查询 ADB（默认 10 秒超时）及启动进程，界面应放后台执行；`stop()` 最多等待 terminate 2 秒、kill 2 秒、日志线程 0.2 秒，界面也宜放后台。不调用全局 adb kill-server，不遍历或杀死其他进程。Windows terminate 通常为强制终止，手机端服务清理由 scrcpy/连接断开处理，仍需实测。

stdout/stderr 合流，由 daemon 线程读取；drain_logs 使用独立锁复制并清空队列，不等待管道。队列保留最新 2000 条，每次读取最多 8192 字符，满时丢弃旧日志。读线程在 EOF 关闭自身管道；停止仅有限 join，避免子进程继承管道时无限等待。若上次日志线程迟迟未退出，拒绝重启并提示稍后重试。poll 返回退出码；未启动和运行中均返回 None，用 is_running 区分。自然退出由调用者轮询识别，日志可能稍后到达。

## 测试状态

2026-12-07：已编写 14 项 mock 测试，覆盖工具包隔离、USB/网络/异常状态解析、ADB 超时/失败、参数校验、音频开关、环境绑定、重复启动、重启、失败启动、自然退出、terminate 超时后 kill、有界日志及读取阻塞时仍可取日志。

尚未执行：`python`/`python3` 指向 WindowsApps 别名，`C:\WINDOWS\py.exe -0p` 返回 `No installed Pythons found!`；常见安装目录未找到解释器，uv/conda/pypy 命令不可用。未安装任何软件。总管获得 Python 3.11+ 后运行：

```powershell
$env:PYTHONPATH = 'D:\CE-Connection\src'
python -m unittest discover -s tests -p 'test_core*.py' -v
```

以上为未运行的测试，不代表通过。投屏、控制、授权、USB 字段兼容、中文输入、拔插恢复、退出清理、性能及长时间稳定性全部未实机测试。

## 上游官方资料核对

2026-12-07 在线读取官方当前文档；master 是可变分支，未据此宣称特定发行版本已验证。

- [scrcpy video](https://github.com/Genymobile/scrcpy/blob/master/doc/video.md)：确认 `--max-size`、`--max-fps`、`--video-bit-rate`。
- [scrcpy connection](https://github.com/Genymobile/scrcpy/blob/master/doc/connection.md)：确认 `--serial=...` 显式目标设备。
- [scrcpy audio](https://github.com/Genymobile/scrcpy/blob/master/doc/audio.md)：确认 `--no-audio`。
- [scrcpy ADB 源码](https://github.com/Genymobile/scrcpy/blob/master/app/src/adb/adb.c)：`sc_adb_init()` 优先读取 `ADB` 环境变量，已核对绑定路径的上游实现。
- [Android 官方 ADB 文档](https://developer.android.com/tools/adb#devicestatus)：确认 `devices -l`、device/offline 状态及 USB 样例 `usb:1-1`。device 状态不保证系统完全启动。

待总管集成及实测：所选发行版本所有参数、ADB 环境覆盖、server 匹配、Windows USB 字段输出、终止进程后的服务与端口清理。未下载、运行未知二进制，未修改系统驱动或访问真实手机。
