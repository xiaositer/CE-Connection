# 输入调查与复测交接（2026-12-08）

## 最终收尾：用户取消本期专项，以下调查与步骤仅作历史存档

中文直接输入、剪贴板相关候选、窗口越界拖动偏移均按用户决定本期延期，原因未最终证实，不能标记修复通过。**下文任何“下一步”“请求输入框”“运行/复测”均已撤销，不应再执行或向用户请求。** 当前不需要用户操作。

非破坏隔离已完成：

- `src/ce_connection/core/__init__.py`、`tests/test_core.py`的完整候选版本及相对HEAD二进制补丁已备份，然后恢复到HEAD `5b47fea437e600d68b6a295470a899874be4c811`；两文件git diff为空，默认运行行为不再受专项影响。
- `core/input_probe.py`、`core/text_input.py`、`tests/test_core_text_input.py`已校验备份并移出产品/测试路径。
- 备份位于 `tools/downloads/deferred-input-20261208/files/`，5文件SHA256见manifest.json，3281字节差异见tracked-input-changes.patch，恢复注意事项见RESTORE.txt。需新授权并审查新代码后才能恢复，不覆盖后续修改。
- 本期应排除：MirrorOptions键盘/剪贴板增量、主动Unicode粘贴入口、诊断启动模块及相应新增测试、原生追踪补丁和原生构建产物。调查/提案作为延期记录保留，均非已实现承诺。

下载及运行工具：官方v5.0.1源码归档、MSYS2便携基础包、124个签名依赖包已准备在忽略目录tools/downloads/scrcpy-input-fix/；运行了项目本地bash/pacman、gcc/ninja/meson构建命令。没有全局安装系统组件；未替换官方tools/scrcpy。原生构建结束状态未完成验收，已有源码、日志、缓存和部分产物全部保留，不继续构建/测试。

取消时现场核对可执行路径与命令行，仅停止本项目隔离目录内的bash/ninja/编译器专项进程。再次枚举未发现该目录内遗留进程。官方目录投屏进程观察PID2984仍保留，不按旧PID关闭；本收尾没有手机或剪贴板操作。若后续PID变化应重新核实，不能照抄。

未提交清单（本人范围）：docs/core-notes.md修改；docs/input-contract-proposal.md、input-investigation.md、issue-tracker.md、native-build.md、patches/scrcpy-5.0.1-input-capture.patch新增。其他可见QA文档、tests/qa和总管设备记录均非本人隔离对象，未触碰。未提交、未推送，等待总管评审及QA只读核对基线恢复。

## 最新阶段状态（优先于下文候选方案）

### 可执行文本入口与当前必要人工操作

新增 `core/text_input.py`，版本text-input-20261208-r1，明确文本入口绕开用户必须自行准备剪贴板/记住快捷键的操作。输入文字通过交互stdin提供，避免进入进程命令行；实现不调用GetClipboardData，只写CF_UNICODETEXT。严格核实自有窗口PID/标题/程序路径及焦点，先写指定文本再发Alt+v，不发Enter。注意会覆盖电脑剪贴板、不读取也不恢复已有内容。发送后没有手机ACK，功能仍需观察。直接中文IME合成缺陷不因此关闭。

Python3.12.10：22项核心mock自测通过，0.020s；WindowsPaste真实绑定初始化成功（未触碰剪贴板）。新增测试覆盖Unicode文本、身份校验失败不写剪贴板、剪贴板占用不注入按键、非法文本拒绝。尚未执行真实粘贴，因为不能在未知焦点处注入文本。

已经用ADB ACTION_SETTINGS将手机系统设置带到前台，未读取页面内容。请总管仅向用户请求一步：**在手机系统设置里点搜索框，保持空白输入框获得焦点，然后告知已就绪。** 不需要切输入法、不打开聊天或发送应用。收到就绪后开发重新核实自有窗口身份，用固定无敏感文本“中文测试你好123”执行入口；不读取已有剪贴板或用户正文。若允许只检查该专用测试搜索框结果，可核对固定样例；否则由用户确认逐字结果。当前手机实测阻塞仅为安全输入框焦点未确认，不是安装依赖阻塞。

```powershell
$env:PYTHONPATH='D:\CE-Connection\src'
# PID和标题必须重新核对，以下为当前观察值，不能照抄历史PID
python -m ce_connection.core.text_input --pid 2984 --title CE-Connection-OnePlus10Pro-UHID-Test --executable D:\CE-Connection\tools\scrcpy\scrcpy.exe
# 交互提示输入固定样例；输入终端回车不会传给手机
```

原生拖动修复新范围申请（待总管确认后才创建）：`tools/downloads/scrcpy-input-fix/` 下仅存固定v5.0.1源码归档、解压源码、隔离构建工具及产物（该目录已忽略）；受审查补丁只新增 `patches/scrcpy-5.0.1-input-capture.patch` 和 `docs/native-build.md`。不将整个第三方仓库提交。先补事件追踪而非猜测修复，重放按住出窗再进入、外释放、失焦三条路径，证明具体丢失点再改。建议本地MSYS2 portable在忽略目录安装SDL3/FFmpeg/libusb/GCC/Meson，只编译client并绑定现有官方5.0.1 server；没有编译成功及事件复现前不替换tools/scrcpy。当前尚未下载或安装此构建链，等待文件范围确认。

用户新增确认中文及剪贴板仍失败，按下的是Ctrl+v还是Alt+v未知，不归为误操作。两项缺陷保持开放。用户可稳定复现拖动：窗口内按住快速拖动→保持按住移出窗口→快速移回窗口→桌面偏移/卡住，再拖恢复。最后松开鼠标是在窗口外还是内尚未确认。本轮未主动操纵用户手机正文/剪贴板，因此尚未自行完成上述人工路径。

新增可运行**诊断版** `src/ce_connection/core/input_probe.py`，版本 `input-probe-20261208-r1`，不是修复版。明确窗口标题 `CE-input-probe-20261208-r1-uhid` 或 `-sdk`，打印版本及实际命令，使用当前核心构建参数，关闭自动同步。运行前由开发核实并关闭原官方测试窗口，避免并行会话混淆；该模块自身只管理自己启动的进程，不杀已有窗口。当前仍运行旧标题 UHID-Test 窗口，**并未运行此诊断版，不得当新代码复测证据**。

```powershell
$env:PYTHONPATH='D:\CE-Connection\src'
python -m ce_connection.core.input_probe --serial 6723adef --keyboard uhid --dry-run
# 正式诊断去掉 --dry-run；仅切换 --keyboard sdk 作对照
```

直接中文输入对照：固定空白框，SDK+PC中文IME，UHID+PC英文键盘+手机拼音IME，分别记录合成、候选、提交、退格。两者与粘贴分别计结果。显式粘贴使用非敏感固定样例，记录Alt+v是否成功，再记录Ctrl+v；禁自动同步时Ctrl+v仅粘贴手机已有内容，不能据此判定PC到手机传输成功。若Alt+v也失败，需控制消息发送/服务端setClipboard/目标控件粘贴三个层级的诊断，不能只改参数。

上游源码核对：v5.0.1 `app/src/input_manager.c` 中 MOD+v 调用set_device_clipboard(paste=true)，Ctrl+v的同步分支受clipboard_autosync控制。该证据解释两条路径差异，不否定用户失败反馈。

拖动下一步优先原生SDL事件证据：记录BUTTON_DOWN、MOTION、WINDOW_MOUSE_LEAVE/ENTER、FOCUS_LOST、BUTTON_UP及对应Android DOWN/MOVE/UP/CANCEL，仅记坐标/状态不记用户文本。分开执行“始终按住跨出再进入后在内释放”“在外释放再移入”“按住出窗时切走焦点”各10次。核对Windows捕获归属、事件button状态与内部mouse_buttons_state。缺UP、出窗时坐标越界、失焦未取消均为假设，需trace确定；不能仅在宿主Qt窗口补UP影响另一个scrcpy进程。

原生修复涉及官方仓库 `app/src/input_manager.c`、`app/src/screen.c` 及SDL Windows捕获层。未有事件轨迹前不提交猜测补丁。当前没有MSYS2目录，PATH未发现gcc/clang/meson/ninja/cmake；仅存在Windows bash别名，不能视为可用Linux构建环境。官方Windows构建支持Linux MinGW交叉编译（推荐）或MSYS2+SDL3/FFmpeg/libusb+Meson/GCC，可用同版本预编译server只编译client。尚未建立此工具链，未产出修改版scrcpy.exe。需要先确定原生修复方案和隔离构建位置；本轮未安装系统工具链。

官方来源：[input_manager.c](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/input_manager.c)、[screen.c](https://github.com/Genymobile/scrcpy/blob/v5.0.1/app/src/screen.c)、[Windows构建说明](https://github.com/Genymobile/scrcpy/blob/v5.0.1/doc/build.md#windows)。

基线 Git c687725，开发工作区增量以本文件、input-contract-proposal.md 与 core/test_core.py 为准；未提交。设备 OnePlus NE2210 Android 13，官方 scrcpy 5.0.1。

## 已获取证据

- 用户：SDK 鼠标可用；快速拖动卡顿并发生桌面偏移，再次拖动可恢复。SDK 日志你/好字符注入失败。
- 用户：UHID 英文数字成功，中文输入法仍失败，退格尚未确认。此前 dumpsys input 发现 UHID KEYBOARD，并不证明中文 IME 成功。
- 本轮只读 `settings get secure default_input_method`：`com.sohu.inputmethod.sogouoem/.SogouIME`。
- `settings get secure enabled_input_methods`：OEM 搜狗及 `com.sohu.inputmethod.sogou/.SogouIME` 已启用；不能据组件名推断版本和物理键盘能力。
- `settings get secure show_ime_with_hard_keyboard`：0，仅表明硬键盘存在时软键盘显示关闭，不能证明 IME 不运行。
- `ime list -s` 被手机拒绝 WRITE_SECURE_SETTINGS；未提升权限或改设置，未运行 dumpsys input_method（避免带出编辑器信息）。

## 原因区分及实现

SDK 的 Unicode 按键注入有字符范围限制，已有中文错误与此一致。UHID 传物理键码，Windows IME 已转换的汉字不等于手机端 IME 合成；英文数字成功只支持基础按键链路可用。手机 IME 对硬键盘的支持、当前模式及布局尚未证明，不能断言更换输入法必然解决。

实现 MirrorOptions 尾部 keyboard_mode(sdk/uhid)、clipboard_autosync(bool)，精确增量见 input-contract-proposal.md。默认保留 SDK，自动剪贴板同步默认关闭；可配置 UHID。中文方案为 scrcpy 原生主动粘贴：用户在 PC 准备中文、主动复制，聚焦手机允许粘贴的文本框，在 scrcpy 按 Alt+v。它通过设置手机剪贴板再 PASTE，绕过 Unicode 键事件和物理键盘拼音合成。禁止 legacy-paste 和 Alt+Shift+v，它们回到按键注入。该方案尚待设备功能验证，不能标记修复验收通过。

无自动读取任何用户剪贴板、正文，无 APK、驱动或默认 IME 修改。用户主动复制后粘贴会写入手机剪贴板，复测仅使用无敏感内容的固定样例。

## 当前测试窗口

重新核对可执行路径、命令行、窗口标题后停止旧测试窗口；第一次调用不存在的 Process.Stop() 失败并短暂产生双窗口，随后按相同身份核对停止旧进程，最终只保留新进程。不是按历史 PID 盲杀。

观察时 PID 2984（后续必须重新核实），标题 `CE-Connection-OnePlus10Pro-UHID-Test`，完整参数：

```text
--serial=6723adef --max-size=1920 --max-fps=30 --video-bit-rate=8M --no-audio --keyboard=uhid --no-clipboard-autosync --window-title=CE-Connection-OnePlus10Pro-UHID-Test
```

日志 logs/input-manual-paste.stdout.log、stderr.log 确认 Android13、USB、Direct3D11/D3D11VA、864x1920，仅证明启动。不读取现有剪贴板，不发送输入，不自动打开正文应用。

## 总管汇总给用户的功能复测

1. 用户自行打开空白、非密码、允许粘贴的文本框。在 PC 复制固定样例 `中文测试你好123`，聚焦手机文本框，在 scrcpy 按 Alt+v；报告是否逐字一致。不要 Alt+Shift+v。
2. 同框尝试 abc123 和退格，单独记录。粘贴成功而拼音失败可定位为 IME/物理键盘路径问题；粘贴也失败则需区分目标控件禁止粘贴和设备剪贴板设置问题，不能反复要求切 IME。
3. 若要继续定位手机拼音，仅由用户手动查看物理键盘布局、当前输入法模式和软键盘显示选项；一次只改一项并记录恢复方式，不自动切默认 IME。手机屏幕键盘输入同样例可作输入框对照。

QA 本轮不操作手机，不重启窗口。只独立运行 mock、审查差异和核实命令。开发自测命令：`$env:PYTHONPATH='D:\CE-Connection\src'; python -m unittest discover -s tests -p 'test_core*.py' -v`；Python3.12.10，18 tests / 0.024s / OK。UI 集成及中文粘贴人工效果仍待确认。

## 拖动复现与单变量对照

当前不调默认视频/鼠标参数，不归因 GPU 或带宽。基线 SDK 鼠标、UHID 键盘、1920/30/8M、同一方向及窗口大小。由用户在不涉及删除/移动图标的页面空白处，松开 Ctrl/Shift/Alt，慢速水平滑动5次、快速滑动5次；每次完整按下、移动、释放，记录卡顿次数、偏移位置、抬手是否停止、再次点击是否复位。记录窗口边缘外释放与始终在窗口内释放的差异，各5次，排查丢失抬起或焦点变化。

先在手机本体同页面同手势作对照；再由开发统一重启，仅把 max-size 改1280，其他固定，重复。之后恢复1920，仅将 max-fps 改60，重复；最后恢复基线。每组记录观察时间、10次失败数、是否仅画面卡顿或手机本体也停顿。需要画面证据时由用户提供不含隐私的录屏；QA不得自行录制用户正文。没有这些结果前不改变鼠标模式或宣称偏移修复。

## 固定版本官方依据

- [keyboard.md v5.0.1](https://github.com/Genymobile/scrcpy/blob/v5.0.1/doc/keyboard.md)：SDK字符限制、UHID物理键盘与布局。
- [control.md v5.0.1](https://github.com/Genymobile/scrcpy/blob/v5.0.1/doc/control.md)：MOD+v 设置剪贴板后粘贴；Shift变体/legacy-paste按键注入不适合非ASCII；no-clipboard-autosync禁用自动同步。默认MOD为Alt或Super。
