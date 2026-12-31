# 2117 触控诊断提案

本轮只增加脱敏统计，不修改输入模式、描述符、队列策略、发送间隔或授权条件。

手动专页开始时发 16 enabled=true、reason=user、同 control_id、touch_v=1、touch_diag_start=1。桌面仅在已授权触控连接中接受一次开始标记，该标记不能申请、启用、延长授权或驱动输入。开始及结束分别产出独立 touch_diag_start、touch_diag 事件，均包含当时的电脑累计计数快照。可对计数与累计耗时取差，最大值仍为整场指标，不能相减。

手机专页可在 16 禁用消息顶层附加 touch_v=1 和 touch_diag，后者包含 v=1、manual（0 自动或 1 手动）、max_bp（-1 未测或 0..10000）以及 0..65535 的整数 screen、mouse、other、down、move、up、cancel、external、virtual、devices、hover、button、drag、hold、lag_ms、span_x、span_y、source_error。仅接收白名单字段完整且数值合法的诊断，不影响原有授权及结果校验。手动结束不要求 hid_test。日志以独立 touch_diag 记录，不包含原始坐标、标识符或输入内容。

普通触控按 down、move、up 统计 touch_{阶段}_queued、sent、wait_total_us、wait_max_us、send_total_us、send_max_us，另记 touch_move_merged。排队耗时从首份入队至取出，发送耗时为成功 USB 调用的耗时。设备接收情况必须另看手机专页，不可据 USB 成功推断手机识别。

touch_diag_pair=1 表示同一次授权下已收到手动开始标记。只比较同一窗口的累计差值。移动入队数包含合并事件，实际排队报告数应减去合并数。窗口边界可能有在途报告，撤权清队列、清理抬起和 Android 系统合并也会造成差异。普通触控计数不包含专页自动点击和清理释放。失焦或取消后若同一授权的诊断回执仍到达，可保留一次；重授权后忽略旧诊断。断线、旧端或未收到回执时，缺少诊断不能视为零事件。
