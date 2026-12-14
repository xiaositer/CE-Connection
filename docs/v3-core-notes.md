# v3 Windows 核心交付记录

## 2026-12-14 冻结候选，待独立 QA 复测

针对两次冷启动超时，改用同一 Python 环境的子进程，通过原生 SetupAPI 一次取得当前在场设备信息集，只读筛选 USB/WPD 节点及指定属性。最多枚举 4096 个节点，保留 1024 条记录，输出上限 2 MiB。单个后台任务，子进程限 6 秒，缓存 30 秒。默认枚举不等待，UI 后台使用 `enumerate_devices(wait_for_metadata=True)` 最多等待 8 秒，失败降级为未知。

开发只读 PnP 采样用时 0.125 秒，共 14 条记录。用快照提供的端口链 (13,) 构造描述符后匹配到 OnePlus 10 Pro，WPD 仅标为 `portable_candidate`。旧端口链 (1,) 未匹配。本次没有通过 libusb 核实当前总线和端口，未打开 USB、发送设备请求或更改驱动。实际 UI 候选显示和连接仍待 QA 核实。

离线自测 15 项通过，0 跳过，耗时 0.012 秒。新增覆盖单次有界子进程、端口变化和 pythonw 同环境解释器选择。以下保留 12 月 11 日各阶段记录。

## 2026-12-11 冷启动衔接

最终冷启动衔接候选：UI后台`enumerate_devices(wait_for_metadata=True)`最多8秒等待同一个metadata任务（子进程限6秒），默认调用仍不等；metadata_status为纯内存pending/ready/unavailable，不触发USB或PnP。UI需识别中→完成一次刷新，不靠用户第二次猜，也不无限重枚举。WPD现在portable_candidate，不是已证Android；phone_candidate仅明确Android命名候选，Accessory为描述符确认。精确枚举/字段以后附合同最后增量为准。最终离线**12通过、0跳过、0.010s、exit0**，包含fake完成等待、不重新枚举及之前安全回归；未运行真实PnP/USB/产品，未改驱动或提交。下文10/11项为中间批次。

## 历史：友好设备元数据候选（离线11项通过，待QA）

新增aoa/metadata.py：present-only PnP固定脚本后台收集名称/类型/HardwareIds/LocationPaths/父子关系，一次最多1024项/2MiB输出、8秒超时、30秒缓存、同一进程最多一个worker。仅在用户刷新枚举时触发，不在导入时读系统；初次未就绪即unknown，失败降级，不阻塞libusb枚举。开发本轮未实际执行该脚本，Windows实际映射待QA验证。

DeviceInfo追加display_name/device_kind/identification_confidence，默认未知。签名VID/PID+USB端口链在两边都必须唯一；同签名多bus/host controller或多PnP根节点拒绝匹配。USBROOT/PCI路径只用于PnP辨别，未把libusb bus号硬等同Windows控制器。子设备经最多8层parent链匹配，WPD仅标portable_candidate，无WPD且有明确Android命名证据时可标phone_candidate，型号照系统值显示，不按VID推营销型号；18d1:2d00/1独立标AndroidAccessory。所有名称去Unicode控制/格式字符、合并空白、限80字符，只用于纯文本，不能作命令/连接选择器。

DeviceSelector四字段及Hub过滤/51前硬拒保留，未知设备仍是高级候选，不让所有非Hub默认叫Android。metadata无USB open/vendor请求/USB字符串读取、无ADB、无全局修改，UI应显式选设备，不按名称自动绑定。

离线测试aoa/tests/test_metadata.py与test_preflight.py共**10通过、0跳过、0.011s、exit0**：虚构VID的WPD型号、跨控制器/多bus歧义、非手机/无匹配、Accessory描述符、字符清理、无PnP子进程，以及前轮5项安全回归。USB库、真实PnP读取与USB worker均未执行；不是实际NE2210识别/驱动/配对成功。核心只改自有文件，UI负责友好列表与分组，经理协调统一载入，不提交。

QA阶段更新已读固定文件：当前18d1:2d01同拓扑，MI00 Android Accessory Interface的ProblemCode28、INF/Service空，MI01 ADB正常不证明bulk可用。metadata额外只读这三项，只对唯一根设备MI00判driver_status=missing/bound/unknown，优先真实配件名，绝不沿用旧OEM的NE2210。UI据missing禁盲连/提示精确数据接口驱动未准备；核心不操作驱动或发新请求。新增离线MI00缺驱动/ADB正常对照，首轮fake接口ID位置写错导致1失败，已修fixture为真实USB实例ID形状；最终**11通过、0跳过、0.012s、exit0**。上述10项是中间批次，最终11项含前轮回归；真实PnP刷新仍待QA。已AOA识别只用descriptor/PnP，不为命名再探51/52/53。

## 最新：首次运行故障候选（开发离线5项通过，待独立QA）

已读qa-v3-runtime-2026-12-11.md：真实手机22d9:2765 bus1/ports1仍OEM模式，释放本项目ADB占用后51返回0200（QA证据）；经理转交所选05e3:0626 bus2/ports2为“通用SuperSpeed USB集线器”，不是手机。没有对Hub运行新请求。截图空QR/tls不足证明二维码算法或真实握手失败；窗口失活会清QR亦须由UI区分。

发现并修正核心缺口：枚举原未区分Hub且open无前置类别拒绝；现在DeviceInfo带class/eligible/reason，class9标不可选，open独立在任何51前拒绝。其他设备仍须用户明确选手机，再合法GET_PROTOCOL确认，不按OnePlus白名单猜测。start身份/context细分固定预检码；worker未知异常不再把USB阶段一律标tls，附固定operation。未降低ACL/证书或TLS校验，没有改手机/驱动、UI或既有成功配置。

新增`protocol/identity.py`与`aoa/tests/test_preflight.py`；测试完全mock USB库/设备/worker，不读取真实身份或产生密钥。4项0.005s/exit0：Hub零vendor调用、非白名单枚举eligibility、预检异常不启worker、DummyContext下仅生成/解析QR输入JSON（未生成QR图/未建TLS）。执行隔离v3/.venv unittest discover该单目录，不运行实机/模拟传输。此为本轮新授权离线开发自测，下面原交付“未测试”是历史状态；仍不称独立QA或实机成功。真实产品已由QA运行，核心开发未探测/重启它。

最终收束增量：enumerate显式过滤class9；DeviceSelector四字段不变，非hub仍仅protocol_probe_required。增加fake USB open未知异常用例，确认usb_internal/operation=usb_open而非tls，且异常正文不泄露。最终同一离线目录**5项通过、0跳过、0.010s、exit0**，替代前述4项批次；未改变QR算法。QA独立dummy二维码292×292非空是经理转交证据，与核心仅JSON用例分开，不冒称本次实际扫码成功或已捕获原异常栈。

交UI固定新错误码：`usb_hub,usb_internal,identity_files,identity_permissions,identity_id,identity_certificate,tls_context`；新operation字段仅`usb_open,awaiting_app,tls_handshake,protocol`。不回显任意异常；首次身份生成ensure_identity若自身失败仍沿UI固定internal处理，本文没有声称已覆盖或复现该现场错误。

UI协调增量以合同为准：白名单新错误码/operation，明确禁选Hub、不默认首选设备、失活清码与生成失败分别文案。核心不代改UI；经理统一交QA加载候选，旧运行进程不会热更新。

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
