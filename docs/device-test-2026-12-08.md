# 一加 10 Pro USB 测试记录

## 环境

- 用户指定测试机：一加 10 Pro；ADB 返回型号 NE2210、Android 13。
- Windows 报告 build 26200（Get-ComputerInfo 的 WindowsProductName 为 Windows 10 Pro for Workstations，营销名称暂不据此确定）。
- Python 3.12.10 已可用。
- scrcpy 官方 v5.0.1 Windows x64 包，SHA256 与官方 release asset digest 对比通过：b12a2c4ee8be317422451fc7dcf8ee20a71b5ea7ef9ad73ddd825a25316227a5。
- 来源：https://github.com/Genymobile/scrcpy/releases/tag/v5.0.1

## 已观察结果

- Windows 枚举 OnePlus 10 Pro 与 ADB Interface，均为 OK。
- ADB 为 device 状态，手机已授权；USB 专用选择 adb -d get-serialno 成功。
- Windows 的 devices -l 没有 usb: 字段，get-devpath 返回 unknown；已修正核心识别逻辑并新增回归测试。
- 核心 16 项模拟测试通过。
- 修复后的项目 list_devices 实机返回 device 且 is_usb=True。
- 完整测试发现 UI 模块因本地 --target 安装的 shiboken6 加载错误被跳过；仅核心通过，UI 未通过验证。后续改用标准虚拟环境安装处理。
- 独立 scrcpy 窗口已启动，响应正常；日志识别 USB 设备和 Android 13。
- 1920 长边、30 FPS 上限、8M 码率、关闭声音；日志显示 Direct3D11 渲染、D3D11VA 解码、864×1920 纹理。

## 待人工确认

画面实际可见、鼠标点击和拖动、英文与中文输入、旋转、拔插恢复、两小时稳定性及真实延迟均不能仅从启动日志判定。已请求用户验证画面和反控，收到反馈前保持待验收。

本轮独立窗口验证直接运行官方 scrcpy；尚未据此宣称本项目图形界面端到端验收通过。

## 用户反馈与键盘排查

- 用户确认画面可见、鼠标可用；快速拖动有明显卡顿并出现桌面偏移，再次拖动可恢复，原因未定位。
- 用户反馈键盘无法输入。SDK 默认模式 stderr 多次出现 `Could not inject char u+4f60`、`u+597d`（你、好）；证明所测中文字符注入失败，不代表英文键事件也已证实失败。
- 已关闭原测试窗口，保持 1920/30FPS/8M 和 SDK 鼠标不变，只增加 `--keyboard=uhid` 重新开启独立窗口。
- 手机 dumpsys input 确认出现名为 scrcpy 的 KEYBOARD / ALPHAKEY 设备，UHID 启动日志暂无权限错误。
- 已请求用户分别验证 abc123、退格、手机输入法中文拼音；等待反馈，尚未将 UHID 写为项目默认配置。
- UHID 应由手机端输入法处理拼音；不能假定 Windows 输入法已转换的中文会直接传入手机。
- 拖动问题后续独立对照测试画面分辨率、帧率及输入路径，避免同时改变多项参数后误判因果。目前没有性能测量，不归因为带宽或 GPU。

依据：https://github.com/Genymobile/scrcpy/blob/master/doc/keyboard.md
