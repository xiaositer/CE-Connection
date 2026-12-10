# 配对QR v1 — 最小跨端输入封装合同（2026-12-10）

本合同按总管选型交付Android/UI同一实现目标。**仅改变配对信息输入方式，不改变已冻结v2.0-M1 TLS wire、完整证书pin或128位一次性token。** 无音频/反控增量，v1备用冻结。此前手动配对的手机端到端尚未通过，扫码也尚未手机验证，不能将合同/黄金样例当实测成功。

## 主流程与用户文案

电脑用户选择手机USB网卡地址并开始接收，后端成功监听并发出当前PairingInfo后显示二维码和“等待手机扫码”。手机主按钮“扫码连接”，扫描后严格解析，展示“连接到电脑 <IPv4>:<port>”供用户确认，确认前不连接、不发token；确认后沿现有TLS完整pin/证书有效期校验及AUTH。用户应扫描自己电脑当前显示的配对码，不自动信任来自网络/相册/第三方链接的地址。

电脑倒计时到期：清除QR与secret，显示“二维码已过期，请刷新”。刷新必须调用现有NetworkSession.renew_pairing()，发出新token并废除旧token，不能只重画旧码或延长时间戳。成功消费、停止、换接口、关闭窗口时清除QR/手机暂存token；连接失败不自动提交旧token或自动重连。已存在有效会话时不刷新（现有backend返回busy），用户先停止会话。

DER/证书SHA256等术语移至“高级设置”；主界面不要求逐字手抄。高级设置保留手动IP/端口/完整pin/token兜底，安全校验一致；扫码拒绝时不静默转成不安全手动流程，不把六位数字单独当作现有认证的替代。

## QR文本与schema

二维码为**直接UTF-8 JSON object**，不是URL/深链接，不添加ce://、http(s)://或网页跳转。无base64外层、无压缩、无浏览器唤起。载荷1至1024 UTF-8字节。schema恰好7个字段，字段次序接收端无关，生成端按下列顺序紧凑输出：

```json
{"type":"ce-connection-pairing","version":1,"host":"192.168.42.100","port":27184,"certificate_sha256":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef","token":"AAAAAAAAAAAAAAAAAAAAAAAAAA","expires_at_unix_ms":1796868120000}
```

**以上所有认证材料为固定假样例，不可用于实际配对；时间戳可已过期，只用于格式互通。** 可机读相同对象见pairing-qr-v1-golden.json；不保存真实二维码图像。

| 字段 | 类型与严格规则 |
|---|---|
| type | string，必须为ce-connection-pairing |
| version | 整数1；bool、1.0、字符串或未知版本拒绝 |
| host | 7–15字符、标准十进制IPv4，四段，不带前导零/空白；仅RFC1918 10/8、172.16/12、192.168/16及IPv4 link-local169.254/16 |
| port | 整数1024–65535，不接受bool/float/字符串 |
| certificate_sha256 | 64字符小写hex，完整DER证书SHA256；不截短、无冒号/空格/前缀 |
| token | 26字符大写Base32 A-Z2-7，无padding/分隔符，保持原后端128位随机值；不是六位码 |
| expires_at_unix_ms | 1至2^53-1整数，UTC Unix毫秒；仅有效期提示，不接受bool/float/无限数 |

拒绝未知/缺失/重复字段、非object、BOM、无效UTF-8、NaN/Infinity/指数溢出、字段嵌套或错误类型；错误提示统一“不支持的配对二维码，请扫描电脑上当前显示的二维码”，不回显原文/secret。严格schema意味着以后加字段必须升配对QR版本并先协调，不能各端自加。

不解析DNS名称、IPv6、localhost、loopback、0.0.0.0、广播/组播/公网IP或host中的端口/用户名/路径；不调用系统“打开链接”或任意URL scheme handler。该host范围是本QR v1用于USB局域网络的输入限制，不改变既有wire。UI生成前须让用户选择实际USB网卡地址，不能凭一个私网IPv4就声称它已被识别为USB。

## 过期与secret生命周期

后端120秒monotonic TTL、五次错误锁定和原子单次消费仍为权威。expires_at_unix_ms由电脑在收到新发出的PairingInfo时计算为当前UTC毫秒+expires_in_seconds*1000，仅帮助显示；同一token不能重新计算截止时间以延寿。电脑用首次接收时的monotonic倒计时管理显示，系统改时不能延长后端token寿命。

手机本地时钟可用于“可能已过期”的提示，但不能据手机时间延长有效期、改变AUTH、跳过pin或从二维码本身证明token有效。扫到旧码即使显示未过期，也由server拒绝已过期/已消费/被刷新废除的token；提示“二维码已过期，请刷新”并回到扫码。拒绝/失败不自动反复提交造成锁定。局部时间偏差仅影响提示，权限和实际过期仍由server判定。

QR与token只在内存和当前屏幕瞬时使用；不得写日志、设置文件、Git、分析事件、异常正文、自动截图/相册或持久剪贴板。相机帧/扫码结果不落盘，应用切后台/停止配对时清除可见秘密。不得调用浏览器、网络生成二维码服务或上传载荷；图形生成在电脑本地完成。Android相机授权/扫码库及UI本地QR库由各工程师实现，依赖提案各自管理，不改变本合同安全要求。

## 核心接入/API与验收

后端无需改wire或NetworkSession：仍使用start_listening()/renew_pairing()返回的PairingInfo。独立辅助模块network/pairing_qr.py提供build_pairing_payload(info, *, expires_at_unix_ms:int)->str与parse_pairing_payload(payload:str|bytes)->QrPairingInfo；无网络/文件/相机副作用，解析结果frozen且token的repr隐藏。错误只返回固定ValueError，不包含原始载荷。二维码图片由UI生成，核心不引入图形依赖。

Android实现必须复用同schema、黄金样例与负例，扫码只是暂存填参，不是手机已连接/已授权/已显示画面。QA验证字段严校验、scheme/未知host拒绝、扫码确认前零网络、badpin不发AUTH、旧码刷新失效、过期/消费/取消/后台清除、零secret日志；最后再测USB网卡真实扫码与画面。只通过文本单测不能宣布用户扫码成功。
