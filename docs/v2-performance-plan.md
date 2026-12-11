# v2性能目标与网络采样合同（2026-12-10）

用户实际测试确认断流已修复、延迟降低；该结论来源是用户实测，不是新自动QA。经理确认新目标最长边1920、动态稳定60fps优先低延迟，初始8Mbps；保留1280/30/4M稳定回退。经理处理Git；开发不提交推送。

## 边界与已有版本

本地e6146df是QA记录提交，其祖先a3052de包含已通过的IDR计时和UI解耦修复；本轮不回退它。request_start允许max_size整数256..1920、max_fps整数1..60、bit_rate整数100000..20000000，因此1920/60/8000000已支持，无wire增量。参数是请求，不承诺实际编码分辨率/帧率；设备尺寸/对齐/编码能力仍以VIDEO_CONFIG/真实输出为准。

VideoConfig编码宽高<=4096、显示宽高<=8192、Annex-B/PTS非递减与IDR标志校验、单包4MiB、3AU/8MiB队列仍适用1920目标；数值可容纳不代表性能已测。60fps下3AU仅约50ms生产量，消费者停顿更易触发恢复；不扩大队列/取消门禁换取漂亮FPS。网络帧不是显示帧，合法PTS不是跨端同步时钟。

## 最小API增量（经理已授权实现，供UI同合同接入）

`from ce_connection.network import NetworkMetrics`

`NetworkSession.metrics_snapshot() -> NetworkMetrics`：只读、thread-safe、短锁快照，frozen dataclass，仅以下固定字段，全部精确非负int；不含peer/config/session UUID/token/pin/路径/帧正文。不产生事件、不写日志、不启动采样线程。

| 字段 | 定义 |
|---|---|
| sampled_at_ns | PC time.monotonic_ns()采样时刻；只计算同进程时间差 |
| epoch | 每次新连接尝试/计数重置递增；跨epoch不得作delta，初始也有有效epoch |
| generation | 当前视频代际，未配置0 |
| frames_received | 完整AU进入状态校验的累计数量；末尾非法包也可能计入，不代表合法/可解码 |
| frames_accepted | 累计入网络有界队列的AU；之后可能因背压被清，不是实际显示帧 |
| video_bytes_received | 通过NAL/PTS/状态校验的AU正文累计字节，排除9字节视频前缀、24字节头、JSON及TLS/TCP/IP开销 |
| backpressure_events | PC网络队列触发溢出/清GOP次数；不含Android或Decoder队列 |
| idr_requests | 实际成功发送REQUEST_KEYFRAME累计次数，含startup/retry；受限频尚未发不计 |
| idr_received | 通过校验的IDR AU累计数 |
| queued_au / queued_bytes | 快照时网络队列AU数/正文总字节；不是socket/TLS/Decoder积压 |
| waiting_idr | 0或1；PC网络等待IDR标志，不代表Android编码器状态 |

UI每秒调用一次，保存上一快照：同epoch且dt>0时以累计差值/dt计算接收fps、接纳fps、AU Mbps=`delta(video_bytes_received)*8/dt/1e6`，并显示每秒背压/IDR请求变化。计数下降、epoch变化或首样本清基线，不补0fps冒充已测；停止时由会话状态决定冻结/清空展示。Decoder/显示fps由UI工程师单独定义，不从accepted伪造；不比较手机PTS与PCmonotonic推算端到端延迟。

采样不是实时原子跨端观测，不测物理USB带宽。累积接纳减当前队列不等于已显示；队满清理的已接纳AU仍留在累计值中。UI/Android文件由各自开发持有。

## 验证与验收

开发用真实loopback TLS固定测试AU核累计、epoch、只读/无secret、背压/IDR真实发送及清理；并发采样只允许快照一致边界，不持锁做解码/网络I/O。网络全套安全/恢复回归不得放宽。

独立QA先验证schema及参数边界，再实机同一非敏感动态操作比较稳定档和1920/60/8M。最长边/实际尺寸、接收/接纳/解码/显示帧率分别记录；窗口静止屏不产60fps不直接判故障。实机性能时长与持续60fps容差由经理事先指定，单帧/短时峰值不验收。若背压或IDR恢复上升，先找消费/编码/链路瓶颈，不改安全期限或叠加无界缓存。

## 开发实施交付

合同现已落实：NetworkMetrics由network公开导出；metrics_snapshot只在短RLock内构造不可变整数快照，队列求和最多3项，无I/O/事件/日志。真实收包、合法AU、网络背压及实际IDR请求发送处累计计数；初始化/新连接尝试增加epoch并清计数。重置与计数更新使用同一锁；不含跨端同步时钟或secret，不改变已验收IDR响应窗口。

新增真实TLS回归核：请求1920/60/8000000沿现有START发送，越界/bool拒绝；背压后的received5/accepted4/AU bytes30/背压1/实际请求2/IDR1，恢复后计数与队列字节一致；重连epoch上升且清零。3个并发采样线程共1500快照，只有有界整数、不产生事件；frozen对象不能修改、不泄露token/pin。transport24项全部通过、0跳过、32.791秒；最终网络全套44项全部通过、0跳过、44.924秒、exit0，含既有身份ACL/JSON有限值/TLS关闭/IDR恢复回归。命令：`PYTHONPATH=src .venv/Scripts/python.exe -m unittest discover -s tests -p 'test_network*.py' -v`（PowerShell先设置$env:PYTHONPATH）。本机loopback合成数据，不是1920/60实机性能测试。

候选产品/测试SHA256：

- session.py：`8E6B68C9CC02848FA212295782CA39A0B7EF3A2E44D7B82202DA57CF6615E96B`
- network/__init__.py：`1FA5DBD1D4272BC94E467D87D6E24C8027B9D8FE320258394CA1A29107964E6F`
- test_network_transport.py：`D5A3D71F73E27EDE552B709575366C83845614639DF7A4F70AA2E4374DA71507`

开发不修改UI/Android，不安装/重启手机或触共享ADB，不自动开放防火墙，不提交推送。源码待独立QA/经理评审；用户已确认的是前轮断流/延迟改善，不是1920/60性能已验收。
