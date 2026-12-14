# AOA v3 UI 开发说明

本任务仅写v3/desktop/ce_connection_v3/ui、v3模块入口、v3/start.ps1及本文；v2源码只读受控复制decoder/performance/内存QR渲染，不修改原文件。初始开发阶段用户明确不运行测试（2026-12-11实机测试阶段已撤销此限制，下文旧阶段记录仅为历史）：不执行产品导入、单元测试、模拟/合成流、GUI、USB枚举/切换、手机操作或依赖安装。允许源码语法检查及Android工程师assembleDebug产包；本UI交付仅执行AST源码解析和PowerShell语法解析，没有执行Android构建。静态/语法结果不等于运行或QA通过，也不能将v2测试结果当v3结果。

目标：AOA v3设备选择/刷新/连接/断开，真实驱动缺失提示但不安装，二维码完整pin+一次token（无IP/端口），请求手机屏幕授权，1920/60/8M与显式1280/30/4M回退，独立后台AU消费/合并最新图像/周期FPS，AOA2 HID默认关闭。HID只承诺最终合同的绝对游标语义（精度未验证），焦点丢失/断开释放本软件持有按键，不假装绝对触摸定位。不做音频/剪贴板/文件/中文专项。

依赖声明（本轮不安装/下载）：Python3.12、PySide6-Essentials6.12.1、av19.0.2、segno1.6.6，以及核心v3合同列出的USB/加密依赖。启动脚本仅使用独立v3/.venv，缺失时提示准备命令后退出，不回退或修改根v2 .venv；仅设置v3/desktop为源码路径，不引入v2模块、不自动安装。本轮不修改根依赖，依赖汇总由经理/核心持有人负责。

早期输入意图（已被后续最终绝对HID合同取代，不是当前实现）：仅发标准键盘usage意图（6键+修饰键）、相对鼠标buttons/dx/dy/wheel，编码与AOA请求由core持有。窗口内相对位移[-127,127]，不做绝对屏幕坐标映射/系统级捕获，不声称精确触摸或跨窗口拖动。默认off，支持能力不足禁用；焦点丢失、移出画面、关闭/断开清本地按键集合并请求全释放。输入队列拥塞或释放失败必须禁用并报告，不在GUI做阻塞USB I/O。此模块只定义Qt采集和信号，不自定义M3报文/HID描述符。

## 最终合同对齐与环境隔离

经理已统一默认START为1920/60/8000000，保留1280/30/4000000；AOA session实际request_start默认亦已核对。纯USB/TLS路径无IP/端口选择；start返回PairingInfo后二维码走protocol.build_pairing_payload六字段合同，刷新只在未认证时调用renew_pairing，保持accessory serial对应channel_id，只更新一次token/expiry。120秒由核心为权威；awaiting_app与awaiting_tls分别显示等待手机许可/扫码和安全握手，不把显示QR当已配对成功。

启动器现仅使用 **v3/.venv/Scripts/python.exe**，不存在则打印独立准备方式后失败；不回退根v2 .venv、不自动安装。源码只加v3/desktop路径，无ce_connection v2运行时import。根v2环境本轮未改变。

请核心持有者统一加入v3/desktop/requirements.txt的UI精确声明：

```text
PySide6-Essentials==6.12.1
av==19.0.2
segno==1.6.6
```

与核心PyUSB==1.3.1、cryptography==51.0.1合并；libusb DLL版本/许可/接口驱动另由核心声明。本UI不修改核心拥有的requirements，不进行任何安装或依赖可用性验证。

HID最终合同已明确 **绝对** x/y0..32767、6字节mouse报告，取代早期相对意图。当前UI排除实际显示pixmap黑边，按已朝向的有效图像归一化，不重复应用rotation，不提供或伪造relative接口。仅左/右/中三键及垂直轮，boot键盘基本英文/数字/导航/部分标点、六键上限；未支持Unicode/IME或精确触摸。默认off，cap空或AOA1不可用明确禁用；只在手机control enabled事件、PC勾选、核心streaming共同成立后UI收输入，最终授权由核心再次校验。焦点丢失/离开画面向core.release_inputs发独立释放请求，不依赖本地按键集合；应用失活同时禁控制并清可见QR/token。每250ms按焦点和许可发送keepalive，USB端发送/注册/注销归核心worker。

API静态对照：aoa.__init__现导出AoaSession/SessionOptions/DeviceSelector/enumerate_devices，DeviceInfo为vid/pid/bus/ports；UI拒绝无拓扑项连接，不按设备名称猜选或选全局首设备。身份沿protocol.certificates.ensure_identity的隔离严格ACL实现，后台专属v3/.runtime/aoa-v3-identity；UI不绕过安全检查，不覆盖旧身份。protocol导出的build_pairing_payload已静态核对，PairingInfo字段channel_id/pin/token/expiry，不含host/port。状态事件/metrics与session方法均按实际源码同名接线。HID能力缺失禁用，driver错误固定提示、不安装。

## 实现/未执行项目

实现文件：ui/__init__.py、decoder.py、performance.py、qr_image.py、video_display.py、window.py；ce_connection_v3/__main__.py；v3/start.ps1。本轮只有本UI范围新文件及本文；原v2源码与根requirements/start脚本未修改。解码器/统计为受控源码副本，不从v2模块import；AOA源唯一后台take_video消费者，生产不混push、不任意丢P帧；合并latest通知携带UI会话token，迟到同代config不reset，关闭先禁输入/清配对/suspend，后台close网络与0.5秒join decoder，失败保留窗口可重试。正常退出受控关闭独立画面，不以Qt强制quit掩盖线程。

根据经理后续明确允许语法检查，已对本UI六模块及__main__共7个Python文件执行 **ast.parse源码解析**，只解析不import/exec产品；PowerShell Parser静态解析start.ps1无语法错误。不能将其称编译运行或QA测试通过。未执行unittest/模拟/合成视频/产品导入/GUI/USB枚举或AOA切换/TLS握手/HID/手机/Android构建/依赖安装/性能测试。AOA初始与重枚举驱动可达性、libusb DLL发现、Qt运行时API、坐标/IME/释放可靠性、权限/旋转/停止及1920/60性能全部未验证。

后续由经理决定何时准备独立环境与执行QA；未来启动命令为 `powershell -NoProfile -ExecutionPolicy Bypass -File D:\CE-Connection\v3\start.ps1`，本轮未执行。私钥/证书运行时只存专属忽略目录，QR只内存无PNG/截图/日志/持久剪贴板，不含真实配对材料入库。未提交推送或跨聊天派发任务。

## 控制关闭反馈闭环静态修正

独立静态审查指出：远端CONTROL_STATE(false)/STATUS(false)若调用release_inputs，会触发本地CONTROL_SET(false)，手机再回false状态，形成反馈。已将disable_control分为notify_core=True（默认用户主动关闭、真实失焦、离开画面、停止/关闭/本地错误）与False（远端已关闭/错误/停止/能力撤销通知）。先清control_allowed，再清本地按键集合/关闭输入，抑制本地清理产生的keyboard/mouse信号；notify_core=False完全不调用release_inputs或set_control_enabled。用户取消勾选和应用失活只保留一次release，不再叠加set_control_enabled(False)。core幂等修复由核心工程师持有，本UI未修改core。

修正后再次仅AST解析本UI六模块和入口，共7文件语法成功。没有执行模拟或单元回归来声称闭环已实测消失；仍待将来独立运行QA。最终哈希以本修正后交付为准。

## 高级手动配对兼容性静态修正

高级默认隐藏的只读内存框已改显示与当前二维码完全相同的build_pairing_payload六字段JSON，替代不能被Android strict parser接受的三行展示。允许用户显式选择文本；无自动复制/系统剪贴板/保存/日志代码。clear_pairing统一在到期、刷新开始、配对成功、停止、失活与错误清空QR和该JSON。Android保持严格六字段，不另造三段解析。此为高级兜底，日常主流程仍扫码。修正后仅7文件AST语法解析，未运行跨端或模拟验证。

## 授权后焦点与keepalive衔接静态修正

经理指出手机授权返回后视频窗可能未获焦点，导致UI不发keepalive、核心按既有2秒期限关闭。已将control enabled true事件的本地启用限定为：本次PC勾选仍有效、手机明确grant、核心streaming、QApplication当前active、视频窗已显示。只有这条路径enable_input后raise_/activateWindow/setFocus；没有在paired、status、显示普通新帧或未授权事件抢焦点。应用不active或画面未显示则保持failclosed，不补发许可、不提高2秒期限。激活是请求而非保证OS一定给焦点，若OS拒绝仍无keepalive并按原期限关闭。

真实失焦/移出窗口仍沿release_requested执行一次主动release，远端false仅本地清理不回发，前轮静态闭环修正保留。此次只对修改的window.py执行AST源码语法解析，未运行GUI/模拟/导入/设备或测试。最终哈希以本次焦点修正后的window与本文为准，其余交付文件未修改。


## 2026-12-11 设备选择与二维码状态修复交付

本轮用户已授权测试；UI开发只使用现有独立v3/.venv运行离屏假后端回归，无产品入口、真实窗口显示、USB枚举/请求、手机、驱动/网络设置操作，无依赖安装。开发自测不等于独立QA或实机验收。原v2、core、Android、requirements及启动入口不修改。

证据边界：QA识别05e3:0626为USB集线器，后来同一手机物理路径已重枚举为Android配件；重枚举原因未证，不能归因本轮QA操作。当前MI00 ProblemCode28、空INF/service是数据接口驱动缺失证据，MI01 ADB驱动不替代MI00。离线固定假资料走真实build/parse/segno/QImage可产生非空黑白图，不保存QR/PNG、不输出token，未做独立扫码解码；这不恢复原进程异常栈，也不证明当时QR生成失败。原error/stopped及应用失活都会清QR，旧状态文案/按钮没有准确说明，已修正。

正常页使用核心DeviceInfo友好名与明确类型：Android配件、手机候选、便携设备候选；WPD仅便携候选（也可能相机），不据VID或NE2210字符串推造Android能力/营销名。仅唯一明确手机/配件候选预选，始终不自动连接；多台同型号以序号区分并要求显式选择，物理四字段选择器保持不变。WPD便携候选不预选；未知设备只在高级“显示其他USB设备”中显示，hub不可连接。VID/PID/拓扑移至tooltip。名称过滤控制/格式字符，限长并转义尖括号，不作为HTML、命令或身份。当前AOA用真实Android Accessory Interface名，不沿用旧OEM名称；核心driver_status=missing时明确“AOA数据接口驱动未准备”，连接禁用，不安装/替换驱动。

冷启动按最终合同仅在现有后台worker调用enumerate_devices(wait_for_metadata=True)，核心最多等8秒一次识别任务；GUI显示“正在识别手机/配件”，完成自动填列表，无要求用户第二次刷新、无USB轮询或无限等待。无识别结果明确引导高级候选；失败退出识别中状态并显示固定错误，不自动重试。PnP与USB快照不是原子，名称不代替核心连接前物理选择核验和扫码授权。

二维码生成分payload与render固定错误；只在真实非空QImage/QPixmap成功后显示等待扫码。未配对/失活隐藏/到期/刷新中/已配对消费/停止/失败各有对应文案，QR与高级六字段JSON同清。失败或stopped使旧会话token失效、暂停图像消费者并禁止renew，须明确断开重新选择，不用过期token继续显示。TLS、USB、身份/上下文预检按核心新固定code分开，event.operation只接受usb_open/awaiting_app/tls_handshake/protocol四枚举；无任意异常正文、秘密或元数据dump。

复现开发自测命令（项目根PowerShell）：

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:PYTHONPATH=Join-Path $PWD 'v3/desktop'
.\v3\.venv\Scripts\python.exe -m ce_connection_v3.ui.offline_checks -v
```

最终结果：15项开发离线回归通过（实际运行摘要见交付），包含唯一手机+hub/NIC/BT、多台同型号、无元数据与恶意名称、WPD仅便携候选、MI00缺驱动阻断、后台等待一次且GUI可处理事件、识别失败退出中间态、真实二维码像素和禁止序列化、mock连接/刷新正确六字段payload、失活/到期/错误清理、停止后禁止刷新、固定错误/阶段及秘密不回显。没有真实扫码、USB打开、驱动可达性、TLS、视频/HID、退出实机或性能验收；最终由独立QA复测。

## 2026-12-14 扫码后协议超时诊断

旧界面只显示 code 和 operation，无法从历史 timeout operation=protocol 与零帧反推超时分支。现按核心 _diagnostics 的有限枚举和有界整数读取 error、stopped。主界面保留原始错误的 failure_point、phase、可用的 origin、最后消息类型、配置和收帧计数、待收与缓存字节、四项心跳计数、最后完整消息距今毫秒。高级日志分别记录两个事件，最多 200 行。未提供字段不猜值，不输出附加字典、异常正文或配对资料。

扫码配对成功仅开启“请求手机屏幕授权”。点击后后台 request_start 成功返回记 ui_start_queued，等待手机确认期间禁用重复提交。此标记只说明本地命令已入队，不能证明对端收到了 START 或同意授权。paired 后未请求、awaiting_projection、已配置却未接收帧可结合日志区分。未修改协议和超时。

沿用上文离屏命令，19 项开发自测通过，新增模拟 error → status → stopped → disconnect 保留原始错误、非法元数据过滤、手动授权与重复请求保护。未操作真实窗口或手机，实机原因待独立 QA 取得新事件。
