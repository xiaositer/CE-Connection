# v3 静态审查（2026-12-11，五项修复复核）

## 最终复核状态（优先于下文历史快照）

本次仍纯静态阅读，未执行构建或测试。经理已允许开发方纯语法编译与Android assemble，其构建证据由开发方记录；不能解释为功能或QA通过。

原五项均为 **修复已见，未测试**，没有遗留的原五项源码阻断：

| 原发现 | 本次已见修复 |
|---|---|
| 控制关闭反馈环 | session.release_inputs无active/queued时返回，_disable_control仅变更/失败产生事件，_control_tick仅实际需要时发送disable。UI增加notify_core，远端control/status/error/stopped分支传false；VideoDisplay.release_all不发release_requested，无隐式递归回发链。 |
| STOPPED释放确认 | PC接收kind13要求已有stop_deadline、state stopping、resources_released精确true；最终事件peer_resources_released与本机resources_released分开。 |
| Android主动心跳不可达 | AoaClient认证后定时器PING分支已恢复可达，maintainSync由独立100ms维护器负责。 |
| 手动配对格式不匹配 | window.show_pairing以同一build_pairing_payload生成QR和高级框文本，提供完整六字段JSON；继续沿用clear_pairing清理。 |
| CaptureService重复变量声明 | onOutputBufferAvailable仅保留一处var failed声明。源码阅读不替代编译。 |

直接接口引用复核：AOA公开导出、SessionOptions/DeviceSelector构造、PairingInfo与build_pairing_payload、VideoConfig/EncodedVideo与Decoder source、StreamSettings与request_start参数静态匹配；模块入口指向ui.run_app，启动脚本只配置v3/desktop源码路径。默认请求1920/60/8M、显式稳定回退1280/30/4M已一致。

文档边界：contract/core notes/Android notes/Android README及UI notes均已明确允许语法检查与Android assemble且不测试。最终重新读取UI notes第3行与第7行，已分别澄清开发构建授权和独立v3/.venv，原两项文档待办已消除。

经理补充的授权后焦点问题：**修复已见，未测试**。`ui/window.py:295–306`只在真实control.enabled=true、PC勾选、session streaming、应用active且视频窗口visible时启用输入，并依次raise_/activateWindow/setFocus；普通视频帧路径不执行这些焦点请求。该调用链与仅在display.hasFocus时发送keepalive的门禁相接，静态上已补足授权后主动请求视频焦点的步骤。操作系统是否实际授予焦点、250ms心跳与2秒租约运行效果均未验证，不能宣称已实测解决。

本次限定复核的未解决源码或文档项：无。Android重产包与hash证据由Android开发持有，非本审查执行或功能验证。

下文为修复前阶段依据，五项描述和旧文档状态已经本节替代。源码hash由开发交付方提供；本轮未运行任何测试、编译、构建或设备操作，未新增功能要求。

---

独立审查仅阅读源码、协议文档和 git 状态。未运行测试、模拟、产品 import、入口、语法编译、构建、依赖安装、GUI、USB、手机或驱动操作。开发方构建结果属于独立证据，不等于此报告的 QA 或最终验收。源码仍由开发对话修改，以下位置须在冻结后复核；本报告不修改产品代码。

## 已交经理处理的源码发现

1. **高：控制关闭反馈环。** `aoa/session.py` 的 `_control_tick` 对 `_input_release` 无条件执行 `_disable_control` 并发送 CONTROL_SET(false)；`_disable_control` 无条件产生 control(false)事件。`ui/window.py:198` 的 `disable_control` 会调用 `release_inputs`，`handle_event` 收到 control(false) 和 STATUS.user_control_enabled=false 又调用它。Android `AoaClient.control(false)` 回复 CONTROL_STATE(false)+STATUS。静态调用链形成重复关闭/回复循环，即使原来未启用控制也可发生，可能占用消息队列、覆盖用户启用操作。建议关闭转变幂等、接收远端关闭事件仅清理本地 UI。

2. **中：PC 未验证手机 STOPPED 释放声明。** `aoa/session.py:575` 的 kind 12/13 合并分支只验证 reason，kind13 不验证 resources_released 必须为 true，也不要求已有停止请求。最终 stopped.resources_released 仅根据本机清理设置，手机省略/否认释放仍走正常停止。应独立验证 ACK 状态和释放确认，避免把未确认描述为释放成功。

3. **中：Android 主动心跳分支不可达。** `AoaClient.kt:114–115` 的 if(authenticated && !stopping) 调用 maintainSync，后续 else if 使用同一条件发送 PING，永远不执行。PC 发 PING、Android 回 PONG仍可提供完整入站保活；此发现是合同不符，未声称必然断连。

4. **中：高级手动配对输入不匹配。** `ui/window.py` 的 show_pairing 高级框显示通道/指纹/码三行文字；Android `MainActivity.manual` 要求严格六字段 JSON，并由 Pairing.parse 解析。桌面已经构造正确 payload，但未向用户提供该 JSON；手机拒绝相机后的手动兜底因而缺少可获取的输入。应提供当前 JSON，保持到期/后台/停止清理。

5. **开发中临时阻断：** 阅读快照的 `CaptureService.kt:154–155` 连续两次声明 `var failed = false`。已交经理提醒开发冻结前清除。此项可能是未完成编辑，不能将它外推为最终构建状态。

## 已观察到的实现证据

- PC AOA51 little-endian版本、52 NUL字符串、53切换、同bus/ports重枚举、接口0/alt0/bulk端点检查均有显式代码；未见自动安装驱动、detach或修改配置。
- 已见经理先前要求的三项修正：首TLS字节之前使用120秒配对窗口；未知已有accessory拒绝并要求重插，已知会话重用channel；USB写超时未知partial进度直接失败，不重放密文。
- PC MemoryBIO server 和 Android SSLEngine client 角色一致；手机在ready前验证证书完整DER SHA256与有效期，再发送HELLO/AUTH。TLS和应用缓冲有界，Android pump独占SSLEngine，USB通过非阻塞poll推进。
- CEV3 24字节网络序头、消息编号、HELLO/AUTH字段、session/channel校验可在两端追踪。QR为严格六字段JSON；token由16随机字节生成Base32，PC monotonic期限、单次消费、刷新失效有实现。
- PC HID默认关闭，并要求配对、有效共享、streaming、PC请求、手机许可及协商cap。失焦释放、250ms keepalive、2秒超时和清理零报告/注销有相应调用链；反馈环问题仍须解决。
- 网络AU队列三帧/8MiB，丢GOP等待IDR；PC实际发送REQUEST_KEYFRAME后才启动恢复期限，重试不延长；手机实际setParameters返回后回报syncRequested。编码回调和桌面持续source解码线程独立于UI呈现。
- 桌面默认请求1920/60/8M，并提供1280/30/4M手动稳定回退；实际编码能力与表现未验证。合同仍存在旧默认值和“不构建”描述，需开发方按最新授权统一。

## 未验证与结论边界

尚未验证两端编译、真实TLS provider交互、USB驱动/拓扑与partial I/O、手机系统fd行为、编码能力与实际fps、HID绝对坐标/IME/释放效果、端到端停止期限及跨端黄金报文。静态存在实现不代表运行可用。当前报告为开发中阶段审查，不能作为 QA 通过或最终验收证明。
