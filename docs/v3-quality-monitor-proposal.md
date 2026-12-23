# v3 桌面画质与流畅度监控 2.1

segment、stopped 额外保留整轮 video_bytes_received、frames_received、frames_accepted、backpressure_events、idr_requests、idr_received、presented、overwritten_images，连续两条边界记录的累计差为该段增量。首次分段前从零开始。分位数仅由原始间隔入桶合并，不能直接相加。

切换标记时输出 segment 行到两份日志，scene_ 前缀为刚结束的连续分段，stopped 含最后一段。各段独立直方图，跨段首个间隔不计入任何分布；按呈现时所属段归属处理耗时。切段重置采样窗口和速率基线，保留 run_ 分布。run_ms 从桌面连接任务完成起算，scene_ms 从最近一次标记或本轮开始起算。无新视频的静置不算持续停顿，恢复后才产生闭合间隔。

不改手机、线协议、编解码参数或绘制路径。桌面增加本地数值白名单，沿用每秒左右一次的 sample。quality_build 为本轮桌面监控实现的固定版本号 2101，不是 Git 哈希。scene 为用户手选标记，0 未标记、1 预热、2 静止、3 滚动、4 快速切换、5 持续运动，表示采样时的选择。切换场景不清空整轮统计。

- request_max_size / request_fps / request_bps 为所选目标。source_w/h 来自手机 VIDEO_CONFIG 的 display_width/height，指应用上报的采集源，并非物理面板测量。config_w/h 是编码配置，decoded_w/h 是解码器输出，content_w/h 是裁切后的图像。rx_video_bps 取相邻同代快照的有效 H.264 帧字节差 × 8 / 桌面单调时钟秒差，不含协议头，不跨重置估算。
- window_w/h 为 Qt 投屏客户区逻辑尺寸，dpr_milli 为窗口设备倍率乘千，physical_w/h 为估算物理尺寸。draw_w/h 为当前居中 pixmap 与内容区相交后的可见物理尺寸，去除窗口黑边，未识别图像内部黑边。scale_x_milli / scale_y_milli 为完整 pixmap 物理尺寸相对裁切图像的比例乘千，裁剪不算缩放。窗口变化或跨屏在下次采样反映；未重新绘制时按现存 pixmap，不假设自动重缩放。
- EncodedVideo 增加可选本机 received_ns，取完整帧进入校验时的 perf_counter_ns。PyAV 本机解码输入包用该数作 PTS 标签，仅由对应输出帧带回，不写回视频或协议。Decoder 增加 take_timed，原 take 保持不变。不能归属的帧不估算耗时。process 为完整收帧至 Qt 呈现调用返回的桌面耗时，含排队、解码、转换、缩放及 UI 调度；gap 为相邻呈现调用完成间隔，包含静止期间的间隔，未完成间隔不计。均不能代表屏幕实显或端到端延迟。
- 每窗口和整轮 run_ 分别记录 gap/process 的 count、p95_ms、p99_ms、max_us。固定直方图按毫秒向上取整、最近秩百分位，超过 2000 ms 落入 2001 溢出桶，最大值独立记录。stalls 为严格超过 100 ms 的间隔数。overwritten_images 是解码输出等候 UI 取走时被更新的累计次数。无观测时省略分位数。所有累计由 UI 线程维护，每轮重置。stopped 合并整轮汇总和最近有效几何；同目录 quality.jsonl 单独保留带质量字段的停止行，限 256 KiB 加一份备份，使用后台线程。强杀进程或磁盘不可用时可能缺记录。
