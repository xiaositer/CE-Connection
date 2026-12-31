# 2123 MT 滚轮和修饰键提案

扫码连接后自动使用 MT 单触点。仅在聚焦、有画面、手动输入且没有按键或拖动冲突时，把纵向整步转换成单指滑动。沿用现有 USB 报告和手机端接口。

滚轮向下时手指上推，反向时手指下拉。保持单步首段立即移动和末段减速。每次以滚轮采样坐标为起点，活动手势不追随指针。以画面短边 8% 为漂移半径，下限 24、上限 56 个逻辑像素。进入不安全边缘或超出半径即释放，离开、黑边、失焦、缩放、停止、按钮或按键抢占也清空余量。反向先释放并清空旧方向。最多保留两步，按最新滚轮位置重新检查边缘，超过 240 ms 的排队步不补发。

每个投屏会话累计以下 UI 计数，均不代表手机已响应。

- wheel_started、wheel_completed、wheel_cancelled 和 wheel_edge_skip 分别记录手势开始、完成、中断及边缘拒绝。
- wheel_cancel_reverse、wheel_cancel_pointer、wheel_cancel_input、wheel_cancel_release 分别记录变向、画面内指针越界、输入冲突和统一释放（含失焦、移出、缩放）。四项之和等于 wheel_cancelled。
- wheel_steps_requested 记录符合输入条件后累计出的整步绝对数。wheel_steps_limited 记录超过容量直接丢弃的步数。wheel_steps_discarded 记录其他未启动的整步，包括中断清队、超时和边缘拒绝。静止时请求步数等于已启动、限流和其他丢弃之和。

Windows 区分左右 Ctrl、Shift、Alt 和 Meta 的 HID 位，长按忽略宿主自动重复，保留真实抬键和失焦清空。实机待验证列表方向、惯性、小区域、边缘和组合键。
