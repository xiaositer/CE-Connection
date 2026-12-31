# 2118 / code 19 · 方案 A 独立 QA

离线验证通过。核心 117 项、UI 83 项、竖屏 10 项、虚拟 USB 9 项，共 219 项。未连接手机，未操作真实鼠标。

- 对照 [Linux v6.1 应用分类](https://github.com/torvalds/linux/blob/v6.1/drivers/hid/hid-multitouch.c#L535-L542)、[接触状态](https://github.com/torvalds/linux/blob/v6.1/drivers/hid/hid-multitouch.c#L960-L1000)及[报告处理](https://github.com/torvalds/linux/blob/v6.1/drivers/hid/hid-multitouch.c#L1128-L1169)。Touch Screen 对应直接输入标记。描述符含 Finger、Tip、Contact ID、绝对 X/Y 与 Contact Count。末帧仍报告一条记录，接触状态归零。
- 另用模拟授权和虚拟 USB，分别运行 MT 与旧单点、正常结束与末次按住时撤权四组，每组 20 轮。逐字节检查 320 份报告。MT 七字节、固定 ID 0、记录数 1，旧单点五字节。撤权在末位置抬起、设备注销，诊断开始与结束的 touch_profile 分别保持 2 或 1。
- 复验相对鼠标、旧端拒绝、诊断不可授权或驱动输入、五点测试与失焦释放。

未验证一加设备内核绑定、Android 输入分类、实际拖动与五点误差。虚拟 USB 通过不能证明手机按直接触控处理。
