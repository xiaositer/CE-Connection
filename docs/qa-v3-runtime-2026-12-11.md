# AOA v3 独立实机 QA（2026-12-11）

用户授权开始测试；本报告只记录已执行证据，不修改产品。源码基线 3aa0a99，v2 与驱动未修改。日志目录 `logs/v3-qa-20261211-runtime/`。

## 阶段一：环境与设备

- 只读确认手机 serial 6723adef，product/model NE2210 / OnePlus 10 Pro。当前 OEM USB VID22D9/PID2765，bus1/ports(1,)，尚未切换 AOA。
- MI00 为 WPD/MTP：WUDFWpdMtp、wpdmtp.inf；MI01 为 ADB：WINUSB、winusb.inf；Composite 为 usbccgp、usb.inf。Microsoft 驱动版本均 10.0.26100.9818。详细硬件 ID/位置路径已存 drivers-before.json。
- 最终 APK SHA256 匹配 93a5f49d3e61f5feb08b3cf77f79f349d8ed3823b5d6b57460baed1d94863e8b。
- 创建独立 v3/.venv；首次 pip 意外继承用户清华镜像配置，成功后显式指定官方 https://pypi.org/simple、force-reinstall/no-cache 重装一次，最终 exit0，pip check 无损坏依赖。完整记录 pip-install.txt 与 pip-official.txt，不声称从未使用镜像。
- libusb DLL 取自既有官方 scrcpy5.0.1 v1 包（来源 archive digest 见 device-test-2026-12-08），仅复制到忽略 v3/.runtime/libusb。DLL SHA256 0c82e969c046d816507a2fe1e57253a334cb203bd6ea223194ad17c007154f32；只设置当前进程 PATH，不改全局环境。
- 实际导入 core/UI 成功，PyUSB libusb backend 可用，目标设备枚举成功，exit0。未开始产品会话。

## 两项前置阻塞

1. 仅对指定手机 `adb install -r` 最终 APK，132秒仍无输出；独立有界 dumpsys package 确认 com.ceconnection.aoa 尚未安装。仅停止精确匹配的本次 install 客户端 PID19704，未停止共享 ADB server 或重推。安装日志为空、install客户端结束 -1，不认作成功。经理正请用户查看手机 USB 安装许可；未自动接受任何系统授权。
2. 只读 GET_PROTOCOL vendor IN51 尝试在 libusb_open 阶段即报 Errno13 Access denied；没有实际发送51，更没有发送52/53切模式或HID请求。故未测得AOA协议版本，不能认定手机不支持。ADB server/WinUSB占用或权限绑定仍是待区分条件，未经经理协调不停止共享server或改驱动。

当前没有TLS配对、屏幕共享、真实画面、1920/60fps或HID通过结论；未读取其他App内容、保存手机画面/剪贴板/token，也未更改Root、开发者选项、USB配置或驱动。

## 追加授权：释放本项目 ADB 占用后的 AOA 读取

经理授权在确认服务器属于本项目且无其他设备/客户端时，定向释放后仅复核一次51。保存5037 owner和进程元数据：唯一ADB PID32668、exe `D:\CE-Connection\v1\scrcpy\adb.exe`、11:03:06启动；设备列表仅6723adef，安装客户端已结束，无其他ADB任务。

仅停止经再次核实的PID32668，不按名称全杀。随后同VID/PID/bus1/ports(1,) GET_PROTOCOL51成功exit0，返回little-endian `0200`，版本 **AOA2**。这证明本机原USB模式下可达性在释放ADB占用后恢复，手机支持AOA2；不等于模式切换、bulk、App/TLS或投屏已成功。本轮仍未发52/53/HID、未改驱动。ADB保持停止，以免立即重新占用；后续需要安装时可用同exe start-server恢复，由经理协调。

## 桌面就绪与当前下一步

真实项目隔离入口 `pythonw -m ce_connection_v3` 已启动，launcher2420/实际32388；主窗标题`CE-Connection · AOA v3（开发版，未测试）`，Responding=true、stderr为空。仅启动主窗，没有生成二维码或开始会话。新进程环境中指定局部libusb路径，未改全局PATH。初次进程基线查询无符合的旧CE进程，未关闭其他程序。

当前仅APK安装前置问题未解决：经理已请用户检查手机安装许可。等待该信息后再安排侧载及AOA切换；不反复推送、不将安装等待当AOA失败。后续屏幕共享/配件许可/控制许可均由用户明确操作。

## 用户操作后：误选 USB hub 与二维码现场

经理转交用户截图：选择项为VID05e3/PID0626、bus2/ports2，二维码区显示等待文字，底部tls错误。该截图是用户来源，不冒充QA直接读取当前窗口内容。

只读PnP确认该设备为“通用 SuperSpeed USB 集线器”，服务USBHUB3、CompatibleId `USB\USB30_HUB`，不是OnePlus。手机仍是22d9/2765、OEM复合模式。原实际PID32388/launcher2420未变且响应，stdout/stderr均0字节；证据pnp-user-selection.json、hub-class.json、process-user-selection.json。未向hub发送51/52/53/HID请求，也未重启/切换USB模式或ADB。

按computer-use技能使用官方@oai/sky，node_repl初始化因windows sandbox setup refresh错误退出。未绕过注入或内存读取，故不能恢复当前进程session.state、错误栈或高级日志；界面tls文本只能依据用户截图记录。只读代码显示error/stopped处理会clear_pairing，说明失败后二维码被清有实现路径，但不足单独判定这轮异常细节。

仅固定假数据离线二维码检查：260字节六字段JSON经真实build/parse/qr_image路径，exit0、解析往返一致、QImage非空292×292且黑白像素存在。未保存真实token/QR或手机画面，未进行独立扫码解码；该结果只证明此固定输入下渲染路径能产生图像，不是当前进程的二维码/配对成功。

经理已将设备筛选与错误/配对状态问题交原开发。QA未修改产品，暂不对正在变化候选正式回归；等待最终冻结。手机安装许可信息仍未返回，不能假定APK已安装，不再安装/推文件或切AOA。

## 新截图后的当前 AOA 重枚举与命名证据

用户新增反馈列表全是VID/PID、无法识别手机；经理转交新截图选择22d9/2765、bus1/ports1并出现usb_disconnected。随后本QA只读PnP核查发现状态已变化：**当前手机为18d1/2d01 AOA composite，serial6723adef**；本QA没有发51/52/53或操作用户GUI，模式变化具体触发操作不在本QA直接证据内。

当前父节点服务usbccgp、OK，位置 `PCIROOT(0)#PCI(1400)#USBROOT(0)#USB(1)`；MI01 ADB Interface仍WINUSB/OK。MI00真实名称为Android Accessory Interface，Class/Service为空、Status Error。额外只读属性确认 **ProblemCode=28、DriverInfPath=null**，硬件ID `USB\VID_18D1&PID_2D01&MI_00`（REV0510），兼容class_ff/subclass_ff/prot00。因此AOA重枚举已成立，而数据接口缺驱动是可定位的后续阻塞；未证明bulk/TLS可用。

fixture保存 `pnp-identification.json`，含本机相关节点FriendlyName/Class/Service/InstanceId/Parent/LocationPaths；hub对应PCI0D00/USB2，服务USBHUB3，不应作为可连接手机。`accessory-interface-problem.json`保存问题码/硬件与兼容ID。当前OEM MTP节点已不在，不能把旧MTP友好名当成新配件节点原生名称，或未经匹配伪造营销型号。

当前ADB没有运行，本轮未为包查询重启ADB；用户尚未回答安装许可，因此此刻com.ceconnection.aoa是否已安装仍未知，先前“未安装”只是当时有界查询的历史事实。未改驱动、重装APK、再发USB请求或重启窗口。开发正在修友好候选识别及失败状态，QA仅保存新证据，等待冻结后独立验证；不执行正在变化代码的正式回归。
