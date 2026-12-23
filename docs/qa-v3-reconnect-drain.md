# v3 同窗口重连前清理独立 QA

基线 main b928f7b。按 [提案](v3-reconnect-drain-proposal.md) 使用模拟 USB、合成协议消息、内存 TLS 和离屏窗口，不接触手机或真实日志。

## 基线复现

1. 复用 test_stop_monitor 的模拟会话。握手认证后只投递序号 2、类型 8、正文长度 4841 的 24 字节头。在下一次 recv 等待时由另一线程调用 close。实测仅发送 2 和 4，未发送 12，终态 local_stop、read_stage=body、pending_bytes=4841、buffered_bytes=0、peer_resources_released=false，仍签发重连资格。
2. 另起模拟会话，把 4863 字节合成应用数据记录作为首批 USB 数据交给 Python 标准库服务端 MemoryBIO，握手立即失败，终态 tls_handshake / tls。上述两次注入彼此独立，不能证明实机收到的是前一条消息，也不能单凭长度推断真实内容。
3. 基线断开后清空候选，不触发刷新。设备候选特殊处理仅覆盖 22d9:2764，未识别的 2765 不默认可见。

## 复验设计

以同步事件控制 STOP、ACK 和超时。以模拟时钟重放残留、间隔和连续输入，测静默重置、字节及时间边界、令牌撤销、凭据误配、首批新握手字节完整性。离屏模拟断开后刷新、保留首错、候选提示、2765 单台和重复选择，确认不自动连接。

## 独立复验

离线通过。运行 aoa.tests 下 test_preflight、test_duplex、test_stop_monitor、test_protocol_timeout、test_stream_recovery 及 ui 下 offline_checks、monitor_checks、hid_checks、test_connection_guide，共 84/84，含清理容量、超时、取消和 2765 候选选择。

- 重放同一视频头，在 STOP 后合并投递余下 4841 字节和序号 3 的释放确认。实际发送 2、4、12，终态 peer_resources_released=true、pending_bytes=0、first_error=none。
- 独立模拟 USB 队列输入 4863 字节，清理期间循环尝试发码均被拒绝。本次 drain_ms=234、drain_quiet=1，进入 awaiting_app 后才领取新码。临时身份和 Python 标准库 MemoryBIO 客户端与产品 BioTLS 完成 TLS 1.3 握手，已进入 hello。未使用现有证书。
- Qt 离屏连续调用断开两次，分别注入自动枚举成功和失败，两次场景均仅枚举一次，保留原 usb_timeout，未自动连接。另在发码工作已启动、结果尚未消费时断开，最终会话为空，二维码与手动材料均未显示。

静默时间仅反映观测窗口。更晚到达的旧数据仍可能使新握手失败。离线验证不代表实机回收时序或重连成功率。

## 设备名称与断开清理复验

基线 964b943。Qt offscreen 运行 ui.offline_checks、monitor_checks、hid_checks、test_connection_guide。初测重连扫码提示与断言不符，开发恢复“重新扫码并授权”后 44/44 通过。

- 独立注入同名 22d9:2765，重复设备均禁选。单台显示合成拓扑名称 NE2210，需手选，USB 标识和端口可从提示查看。两个配件仅原端口标为待核验，另一个无法借用资格。
- 阻塞模拟 close，确认列表、缓存和驱动摘要已清空。放行后只枚举一次，旧配对材料为空，未自动连接。手选另一端口手机 B 时未传入 A 的资格，两次模拟配对各请求一次投屏。B 无重连资格时断开，单独出现的新手机未被预选。
- 本轮仅桌面模拟，未接触真实设备或会话。换机实测和手机端 USB 模式变化不在验证范围内。
