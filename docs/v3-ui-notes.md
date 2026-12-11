# AOA v3 UI 开发说明

本任务仅写v3/desktop/ce_connection_v3/ui、v3模块入口、v3/start.ps1及本文；v2源码只读受控复制decoder/performance/内存QR渲染，不修改原文件。用户本轮明确不运行测试：不执行产品导入、单元测试、模拟/合成流、GUI、USB枚举/切换、手机操作或依赖安装。允许源码语法检查及Android工程师assembleDebug产包；本UI交付仅执行AST源码解析和PowerShell语法解析，没有执行Android构建。静态/语法结果不等于运行或QA通过，也不能将v2测试结果当v3结果。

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
