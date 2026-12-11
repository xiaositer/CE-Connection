# v3 Windows核心交付记录（2026-12-11）

## 实际状态

按用户“先完成开发暂不测试”交付源码，经理后续批准纯AST/语法编译及Android assemble。核心没有运行单元测试、真实/模拟TLS、USB探测、产品导入/入口、性能测试、驱动操作或依赖安装；Android构建由Android工程师负责，本文不替其宣称结果。AST解析只确认语法，不等导入/链接/跨端互通/设备成功/QA通过。v2已保存b2b324d（稳定e6146df），未覆盖其源码；版本分支/提交由经理持有。

跨端以[v3-contract.md](v3-contract.md)为准。默认1920/60/8M只是用户指定请求，稳定档1280/30/4M保留，不保证实际帧率或AOA更快。无音频/剪贴板/文件/任意中文文本注入。

## 源码manifest与实现范围

- `v3/desktop/ce_connection_v3/aoa/usb.py`：lazy PyUSB、显式唯一bus/ports/VID/PID选择、51/52/53、同物理路径重枚举、interface0/alt0唯一bulk IN/OUT检查；无驱动安装/配置切换/内核detach。读100ms轮询，写2秒截止、短写推进、超时未知进度即失败。未知旧accessory报usb_replug_required；同一实例已知lease保留channel，不能拿USB iSerial充当配件serial。
- `aoa/tls.py`：标准ssl.MemoryBIO/SSLObject server，TLS密文bulk pump、bounded buffers、短写；收到首数据后才5秒握手，用户等待阶段由QR120秒及取消限制。TLS需与Android SSLEngine互通，尚未验证，不是自制密码。
- `aoa/hid.py`：完整keyboard/mouse描述符、54/56/57/55、boot keyboard8字节、绝对鼠标6字节；验证参数、零报告释放/注销逐项尝试。绝对指针Android兼容性未测，不称绝对点击可用。
- `aoa/session.py`：从保存v2受控复制并改为AOA单worker，无TCP监听；独立模型/事件/指标、握手/认证/STATUS/视频/STOP/HID命令，3AU/8MiB与实际请求后IDR2秒修复保留；UI只有有界命令/指标访问，USB/TLS/HID由worker拥有。控制默认关闭，手机本次明确同意且有效共享/streaming/AOA2能力才启用；失焦/停止/撤销/keepalive失效释放。取消后仍尽力零报告/注销，清理失败不伪报resources_released=true。
- `protocol/wire.py/security.py/certificates.py`：隔离复制v2 framing/有限JSON/secret生命周期/ACL身份逻辑；CEV3 major3、无旧runtime导入，token repr隐藏。身份安全目录运行时才创建，本轮无密钥/证书生成。
- `protocol/pairing.py`：严格六字段v3 JSON QR，无IP/port/scheme、完整pin/26字符token/channel/过期提示。无图像/secret落盘；UI生成二维码，不能调用网络服务。
- 两个子包`__init__.py`、根`ce_connection_v3/__init__.py`、`v3/desktop/requirements.txt`与`pyproject.toml`：独立导出及依赖声明。UI/__main__.py/start.ps1为UI工程师所有，未改。依赖未下载/安装/哈希校验，不能声称本机运行环境已齐备。

## 官方API依据与分发限制

Python [MemoryBIO/SSLObject](https://docs.python.org/3.12/library/ssl.html#memory-bio-support)支持把TLS状态机与网络IO分离，本实现以USB传字节而非socket。PyUSB API依据上游[core.py](https://github.com/pyusb/pyusb/blob/1.3.1/usb/core.py)（ctrl_transfer/read/write、bus/port_numbers）、[util.py](https://github.com/pyusb/pyusb/blob/1.3.1/usb/util.py)（claim/release/dispose）；固定1.3.1为明确声明，不宣称已在本机安装验证。浏览器读取PyUSB文档入口失败，未为此扩大下载或运行任何第三方代码，待后续依赖准备核包与API互通。

USB协议/HID依据[AOSP AOA1](https://source.android.com/docs/core/interaction/accessories/aoa)、[AOA2](https://source.android.com/docs/core/interaction/accessories/aoa2)。Windows驱动须预先可访问初始接口和重枚举后接口；PyUSB不自带可用驱动。后续独立审定libusb二进制来源/版本/许可证、精确WinUSB绑定及恢复，不能为运行静默换驱动。未支持的拓扑宁可拒绝，不自动选择其他手机。运行无需网络共享/ADB/Root，但仍需USB配件与MediaProjection用户授权；关闭调试的真实运行尚未测试。

## 后续未执行项（需经理另行安排）

1. 独立静态review与Android/UI合同核对、各端构建/依赖和本地libusb准备；当前AST不替代这些。
2. 明确授权后再做黄金报文/TLS pin负例/USB流片段/超时取消/限频IDR恢复/HID释放及secret不落盘测试；本轮均未执行。
3. 驱动前后绑定/回滚及真实NE2210无Root/调试关闭下的AOA、用户授权、画面、HID、拔线/锁屏/退出验证；本轮无设备操作。

约束/风险如实保留：PyUSB同步调用的操作系统/后端若违背100ms超时，close会给close_timeout，不强杀线程/服务；未知旧accessory可能必须用户重插。TLS overUSB、absolute HID、SSLEngine、持键释放、吞吐都没有实测；不能称当前v3可稳定运行或性能已优于v2。没有承诺跨OEM兼容或任意Unicode输入。

## 独立静态审查反馈已落实（不等功能验证）

- USB写超时未知partial transferred即失败，不重放片段；明确返回n才推进。未知旧accessory给usb_replug_required，同实例已知lease复用channel，刷新不换channel；不自动reset/改驱动。
- awaiting_app等待许可/扫码受QR120秒权威限制；首密文后awaiting_tls才起5秒，用户等待不消耗握手窗口。
- 控制关闭幂等、真实状态转换才发disable/事件；等待grant时普通STATUS false不回环取消；真实release/撤销/失焦/watchdog仍清报告并注销。UI需同步纯本地清理，本文不代改其文件。
- STOPPED必须PC已发STOP且stopping，resources_released必须精确true。peer_resources_released与PC resources_released分开记录；错误/断连不推测手机已清理。清理各项继续尝试，失败标记保留，不能覆盖首错误码。

最终核心清单为11个Python文件（根init、aoa5、protocol5），另requirements/pyproject和两份合同/说明；UI文件不在核心冻结所有权内。后附AST结果及manifest只证明磁盘候选/语法，不是测试通过。

最终自有11个Python文件AST语法解析完成（不导入产品、不产测试fixture、不探测USB）。工作目录差异检查未显示旧src/ce_connection或tests修改。源manifest由核心冻结时生成在`v3/desktop/core-manifest.sha256`，不包含UI/Android并行文件或secret。
