# 候选文本入口独立 QA（2026-12-08）

## 收尾范围变更

用户决定中文本期不修复、拖动偏移暂不修复。候选输入审核及实机专项测试已停止，不再要求用户操作。下文“暂不进入人工注入”、阻断、测试与哈希保留为历史证据，不要求本期继续修复或复测，不将已知失败改记为修复通过。输入法根因仍未证实。GUI基础阶段验收与本专项未验收代码范围分开，详见qa-report.md；下文下一步安排本期不再执行。

## 结论：暂不进入人工注入

当前 text-input-20261208-r1 **不通过人工注入门禁**，即使只用固定无敏感样例也应先处理焦点/身份最终校验缺口，再安排空白搜索框实测。总管将阻断交回核心开发，QA不改产品。不把本报告视为中文修复通过；原官方 UHID-Test 的中文/剪贴板失败及拖动 P2继续开放。

审核范围：text_input.py、input_probe.py、test_core_text_input.py、核心 MirrorOptions/命令增量及接口提案；仅隔离mock，无真实WindowsPaste初始化、窗口操作、剪贴板读写、ADB、手机或scrcpy启停。新增 tests/qa/test_input_review.py 为QA自有独立验证。

## 阻断与风险

| ID | 等级 | 证据与影响 | 交开发要求 |
| --- | --- | --- | --- |
| I01 | P1，阻断 | WindowsPaste.paste 只检查一次 GetForegroundWindow，之后分四次全局 keybd_event。独立重现：第一次 Alt down 后模拟焦点从42转7，V down仍发往7，且无异常；违反失焦后取消注入要求 | 缩小全局注入竞态、在发送边界重新验证前台和身份；考虑批次发送及其返回数检查、修饰键清理，明确剩余Windows全局输入竞态限制；加失焦时不继续发送V的回归测试 |
| I02 | P2，阻断于本次严格身份门禁 | target只在写剪贴板前检查title/PID/路径，paste只持有HWND。独立重现中paste不查询PID，身份核验后进程退出/句柄复用等变化不能被最终边界识别；当前不是已实机复现攻击 | 最终写入/注入边界重新验证完整身份，确保仍是同一目标；不只用CE-前缀或历史PID作为拥有证明 |
| I03 | P2，待澄清 | text_input无显式操作截止时间；input()允许无限等用户，Win32调用无包装期限；input_probe正常process.wait无期限，Ctrl+C后的terminate/kill各2秒。长期等待诊断会话本身合理，不能称整个工具有界 | 区分交互等待、会话寿命与一次注入超时；定义超时后不再注入与清理行为，给mock证据；不要以2秒清理声称所有调用都有超时 |

I01测试成功复现缺口，因此相应用例为“复现通过、产品行为失败”；不因测试套件OK关闭缺陷。无需承诺消除Windows所有竞态，但必须降低已明确存在的四次分开发键窗口并准确说明保证范围。现有修饰键(Ctrl/Shift/Alt已按下)未检测、keybd_event无可核验投递结果，也需开发说明避免组合键变化的策略。不得自动发送Enter。

## 已满足的边界

- target使用完整标题FindWindowW并核对PID、QueryFullProcessImageNameW完整解析路径；OpenProcess句柄finally关闭；目标不符或聚焦失败会抛CoreError。不能验证手机编辑框焦点，仍需用户后续明确确认空白搜索框。
- CLI在交互提示中明确“将覆盖电脑剪贴板，不发送回车”；正文来自stdin，不进入命令行。API提案明确要求调用者告知覆盖，不恢复旧内容；若未来GUI接入需落实提示。
- 仅写CF_UNICODETEXT；静态未见GetClipboardData等旧剪贴板读取。mock核对UTF-16LE及NUL结尾。OpenClipboard失败立即返回错误、不重试注入；写入内存未转交时释放，打开剪贴板后finally关闭。EmptyClipboard成功但SetClipboardData失败时旧内容已丢失，符合不可恢复的覆盖语义，不能称失败完全无副作用。
- paste_text身份失败不写剪贴板，写入失败不调用paste；paste开始时已失焦则零按键。正常序列仅Alt/V down/up，无Enter，释放在finally；返回只表示请求发出，无手机ACK。
- input_probe是诊断器，标题有版本和模式；默认UHID，来源工具按既有定位解析；干运行不发现/启动，真实分支要求精确serial、device状态、USB。Popen shell=False、指定工具cwd/ADB；只清理自有进程、不杀其他窗口。
- 接口尾部追加keyboard_mode/sdk默认、clipboard_autosync=False，保留既有四项位置参数；命令默认--keyboard=sdk与--no-clipboard-autosync。旧UI依赖默认值可继续调用；但默认关闭自动同步是行为变化，contracts.md目前仍为v1旧四字段，正式集成前需总管确认提案并同步契约及用户引导。

## 隔离测试证据

环境：D:\CE-Connection\.venv\Scripts\python.exe，既有Python3.12.10；PYTHONPATH=D:\CE-Connection\src，PYTHONDONTWRITEBYTECODE=1。未安装依赖。

1. `python -m unittest discover -s tests -p 'test_core_text_input.py' -v`：4项通过，0失败/错误/跳过，0.001s。覆盖参数/Unicode顺序、身份失败不写、写失败不注入。
2. `python -m unittest discover -s tests/qa -p 'test_input_review.py' -v`：11项通过，0失败/错误/跳过，0.022s。含低层PID/路径/前台拒绝、写入编码/清理、零旧内容读取、仅Alt+V/无Enter、两个缺口复现、probe干运行/非USB拒绝/Ctrl+C超时清理。

QA初次运行10项时，QA假QueryFullProcessImageNameW函数误少一个flags参数，产生3条错误；已只修QA文件签名并追加失焦复现，最终11项通过。此为QA夹具错误，非产品失败，保留过程避免掩盖初次结果。命令外层最后执行哈希会使整体退出0，测试结果以各段unittest明细为准。

所有WindowsPaste实例由object.__new__创建，user/kernel为Mock，ctypes.memmove也被patch；从未绑定或读写真实剪贴板。probe的resolve_tools/list_devices/Popen全部patch；固定示例serial仅为test。核心全套、UI与真实Win32行为本轮未扩大执行。

## 审核快照 SHA256

下表为本轮读取及测试时快照，开发仍进行中；不是最终提交许可。修改后必须重新核验，尤其调查文档可能继续变动。

| 文件 | SHA256 |
| --- | --- |
| src/ce_connection/core/text_input.py | 060C8D10EE513DF62F1924A00CD7EE4417654C4DC492292B900AF808FD3B15F3 |
| src/ce_connection/core/input_probe.py | 21757ABE59A22E36EC1C65679F8B759A9B671C52FE8D1B5D7DE6E4A1B25A16F1 |
| tests/test_core_text_input.py | 055608B4A66DB428913529F1F58721687C0D82CCBA5A802171F1C9D26718ECAC |
| src/ce_connection/core/__init__.py | 750B8CD91038183A6B11A632A94BA08C36C595DB7521EFA0812B5248D72AEE69 |
| tests/test_core.py | B81FC6E06189C7FD6994AFF85F2F561A41B5CE73AA63A2F0744F0235F38ECE49 |
| docs/input-contract-proposal.md | 1F7BAADE17C94B6F2033A6BED98CCE12D57859FEC119F1F64E68FB2E5AD8F5AE |
| docs/input-investigation.md | 325B193E1F8979920E75FD460BBADDBADB66A934BD33089843FA1CF9A527D907 |
| tests/qa/test_input_review.py | 34AC6E986C639FAC9778133834FE9D57EC7AA5A2167FA05286EA862629949362 |

下一步仅由总管交回开发处理阻断；修复后独立复核，再由总管安排用户确认系统设置空白搜索框。固定样例“中文测试你好123”在未来明确许可时才注入，结果由用户逐字确认。当前未执行该操作，中文/粘贴实机结论仍失败/待复测，不以mock替代。
