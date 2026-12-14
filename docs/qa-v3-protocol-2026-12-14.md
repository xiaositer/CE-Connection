# v3 桌面端协议超时独立复测（2026-12-14）

使用 v3/.venv 的 Python，PYTHONPATH=v3/desktop。核心 unittest discover -s v3/desktop/ce_connection_v3/aoa/tests -v 通过 27 项（1.310 秒）。界面 QT_QPA_PLATFORM=offscreen，-m ce_connection_v3.ui.offline_checks -v 通过 19 项（0.768 秒）。两组退出码均为 0。

慢 HELLO 正文后完整或分片 AUTH 头不再沿用旧消息的期限，认证总时限仍有效。已覆盖首包头/正文停滞、无视频时心跳维持和真实 Python TLS MemoryBIO 分片 HELLO 及回包。

核对核心在发送终止错误前保留诊断快照，界面白名单已接通 read_stage、rx_messages、tx_messages、rx_plain_bytes 和 rx_polls_expired。模拟 timeout 后的 stopped 和断开没有丢失原始故障点及心跳计数。另覆盖配对后显式请求屏幕共享、抑制重复提交及拒绝非白名单诊断值。

仅通过桌面离线回归。未操作手机、真实产品窗口或 USB，未验证 Android SSLEngine、实机扫码、屏幕授权、视频及反控。不能据此判断原截图的具体超时分支。
