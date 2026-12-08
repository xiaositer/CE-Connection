# GUI 启动环境与入口基础建设：独立 QA（2026-12-08）

## 阶段结论

以下五个交付文件可作为“GUI启动环境与入口基础建设”阶段单独提交，独立检查未发现阻止该范围提交的问题。结论仅适用于表内哈希；总管提交前应复核哈希并按文件暂存，避免带入核心在研改动。.venv/.runtime 不属提交文件。QA不提交、不推送、不修产品。

这不代表中文、粘贴、拖动、实机 GUI 或完整产品验收通过。核心仍开发中，本轮不运行核心测试，不将其当前快照认定为最终版本。

## 可单独提交文件与 SHA256

| 文件 | SHA256 | 独立证据 |
| --- | --- | --- |
| requirements.txt | BAEE79D7D4C2911C66A7C4D69D1112BF294F952C26B6BD821F27C0736572EDC8 | 固定 PySide6-Essentials 6.12.1；安装环境依赖一致性及实际导入通过 |
| start.ps1 | 5716E48AA1613A4E3180D85746081F728AE926813B7DEB7D414AA8616AB8F827 | PowerShell Parser零错误；静态核对解释器/源码路径、原环境恢复及退出码传递 |
| src/ce_connection/__main__.py | 4571CA59D482E8A1B389EEBA1AAB843E0652119729A118812DAA46FCEC41DE9D | 独立运行既有模块入口测试：run_app调用一次，返回17被SystemExit原样传递 |
| tests/test_ui_window.py | 3D420815B01FA6E4C17CB00F4FE2C2BBB4A2906BFF830B8C6E0D54AC78553B38 | 5项独立复测全部通过、零skip；随后仅EOF空白修正，独立字节重构校验通过，无需重跑 |
| docs/ui-notes.md | EA0CB55EBB34BACCD792D6122F7AAFCB9DCFCFDC5EC0D48A8D121D1E23575D12 | 审阅启动/测试命令、历史环境说明被新段替代、开发自测与实机未测边界；与本轮环境相符 |

读取前后两次 Get-FileHash 结果完全一致。报告、qa-plan.md、qa-report.md 为 QA 文档，可由总管另外审阅纳入文档提交，不混作上述五个开发交付文件。

### 提交门禁 EOF 修正复核

UI工程师已删除测试文件末尾两个多余空行。git diff 仅显示末尾两条空行删除；git diff --check -- tests/test_ui_window.py 退出0，无空白错误（仅提示Git将CRLF规范化为LF）。字节复核确认当前最后有效行以CRLF结束；将末尾换行去除，再附加原来的 LF + CRLF + CRLF，即精确重构先前已测文件 SHA256 32D99BC247E71B30C6CDBC65F6E15CA535B8E01DBCB51175F93985D6C0CC97E1。故只有EOF空白/换行格式变化，可执行内容完全不变，不重跑测试，沿用前述5项通过证据。

表内测试文件已更新为修正后的SHA256；其余四文件哈希重新核对均未改变。阶段提交结论不变。QA仅更新本报告，未改产品、开发测试或Git索引。

## UI mock 独立执行

工作目录 D:\CE-Connection；PYTHONDONTWRITEBYTECODE=1，PYTHONPATH=D:\CE-Connection\src，QT_QPA_PLATFORM=offscreen。

执行 `.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_ui*.py' -v`，进程退出0：

```text
test_log_is_bounded ... ok
test_missing_tools_keeps_window_open ... ok
test_module_entry_launches_ui ... ok
test_refresh_is_async_and_close_waits ... ok
test_usb_selection_and_defaults ... ok
Ran 5 tests in 2.062s
OK
```

5通过、0失败、0错误、0跳过。使用假后端，不调用 ADB/手机/scrcpy。覆盖默认值与USB筛选、缺工具错误可见、异步刷新关闭等待、日志上限和模块返回码。此测试不证明真实核心、设备、进程清理或显示器渲染。

另以标准输入临时脚本独立验证：导入 ce_connection.ui 后 QtWidgets 尚未加载；真实 run_app 与真实 MainWindow 使用注入假后端（无设备），150ms 定时请求关闭，3秒设失败看门狗；退出码0、worker为空、窗口已关闭。额外将真实 core.list_devices patch为抛错并断言未调用，结果通过。未落地或修改任何产品/开发测试文件。

## 环境独立检查

- `.venv\Scripts\python.exe -m pip check`：No broken requirements found，退出0。
- Python 3.12.10，64bit AMD64；sys.executable 为 D:\CE-Connection\.venv\Scripts\python.exe。
- PySide6 与 shiboken6 均6.12.1，导入来源分别为 .venv\Lib\site-packages\PySide6 和 shiboken6；QtCore、QtGui、QtWidgets 实际导入成功。
- pyvenv.cfg：include-system-site-packages=false；基础解释器位于用户 Python312。未安装、更改或清理任何依赖。
- start.ps1 的 PowerShell AST Parser：PASS，0 errors。

旧 .runtime 的 shiboken6 失败不再阻塞当前 .venv 的测试；不表示旧目录修复，也未从零重新安装验证。

## 入口、路径与安全退出评审

start.ps1 用 PSScriptRoot 定位项目和 .venv 解释器，源码 PYTHONPATH 设为项目 src，不附加旧 .runtime；变量引用为参数调用，可容纳路径空格；没有自动安装或全局工具修改。缺解释器有明确错误；try/finally 恢复原 PYTHONPATH 与 QT_QPA_PLATFORM，传递应用退出码。模块入口带 __main__ 保护，ui包延迟导入，无导入即启动事件循环。

静态读取 MainWindow：刷新/启停在工作线程串行运行；关闭时等待后台任务、异步停止自有会话，失败时保留错误和重试机会，无全局 adb kill-server。真实有界退出仍依赖核心操作返回，mock测试不能证明卡住的真实子进程安全清理。run_app 的常规退出已在 offscreen 假后端验证；强制停止/超时路径仍未测。

start.ps1 整条真实启动命令未执行，因为会进入真实核心设备发现；“任意工作目录/含空格路径启动”、物理桌面可见性、缺解释器分支和环境恢复的动态集成验证仍未测，现仅有静态路径/语法证据。阶段提交可接受，完整GUI验收必须补齐。文档中的 py -3.12 首次创建指令也未在干净机复现，不以当前已存在 .venv 代替。

## 失败及未测保留

原官方 UHID-Test 窗口中文输入失败、剪贴板不能用（具体快捷键待确认）：P1开放；按住快速拖动→按住移出→快速移回稳定复现桌面偏移：P2开放。未来修复版输入/拖动尚未测。退格、手机IME拼音、旋转缩放、断线恢复、长时稳定性、真实项目GUI端到端均未测。

默认执行沙箱仍存在helper初始化故障，本轮使用已批准的命令权限完成检查；这是QA执行环境限制，不作为产品缺陷。本轮未操作手机、切换输入法、修改剪贴板或启停scrcpy，未安装依赖，未修改开发文件。
