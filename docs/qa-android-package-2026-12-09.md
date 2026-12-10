# Android安装前独立QA（2026-12-09）

## 2026-12-10新身份模拟独立复测通过（最新）

Windows冻结修复已独立网络26项/UI9项零skip通过，W01–W03指定门禁解除。Android测试入口已增加显式新身份路径，QA静态核对后用原不存在的新专属目录android/.tools/jvm-identity-qa-20261210-d11603f5e7be4f31a3a472f0de6a9fd4执行check-jvm.ps1 -IdentityDirectory；真实ensure_identity创建并核验，不修改旧ACL、不关闭pin验证。

本轮实际JVM生产代码编译与loopback模拟返回0，badpin PASS、normal PASS。验证生产transport配对/START、结构性AU、心跳与STOP及黄金报文负例；不是真正MediaProjection/硬件编码或手机画面。当前入口SHA256：check-jvm.ps1=47F0B7668ED3970AA859648830EC3A831C3B3F1928DBD1861F61F8572B954CED；simulate_m1.py=7B0C6D6F28559F61C69C5D0F5C56F446DC64D5312F49A1B109564443940CAE7F，测试前后一致。下文旧固定路径ACL阻塞已解除于新测试入口，但不删改旧失败证据。

指定安装前本机门禁已通过，可由总管协调首次真实APK/USB测试；APK安装、USB共享是否开启、实际采集授权和视频仍未测。本次未安装或操作手机、ADB、实际USB/网络设置。详细冻结哈希和独立26/9结果见qa-network-windows-2026-12-09.md。

## 2026-12-10新版Windows回归后的状态

Windows冻结修复独立网络26项/UI9项零skip通过，W01–W03专项门禁已解除，详见qa-network-windows-2026-12-09.md；这不把下方旧ACL模拟失败删去或改记通过。JVM模拟入口仍固定旧android/.tools/simulation-identity，新身份注入未交付，因此本轮静态确认阻塞，没有再运行旧路径或修改其权限。需开发给simulate_m1.py的run(mode)及主入口增加显式身份路径，并由check-jvm.ps1透传后，QA使用新专属目录独立重测badpin/normal。Android包安装/运行与真实USB仍未测，不因Windows专项解除自动获得实机验收。

## 结论

**实际APK字节/哈希、APK v2签名、打包Manifest与版本检查通过；已有构建/lint产物证据核对通过。生产网络JVM模拟本轮阻塞于Windows身份目录ACL检查，未进入TLS互通。** 尚未安装、运行手机或验证真实屏幕采集，不能标记端到端通过。旧“没有APK”记录仅为历史，不代表当前状态。

Windows W01–W03修复仍需独立复测；P1门禁未解除前不安装手机或开启新路线接收。本次loopback仅为已授权生产代码模拟尝试，不绑定USB/对外接收，不运行ADB或旧v1，不操作共享、路由、防火墙、手机设置、正文、剪贴板。中文/拖动继续延期。未改产品/依赖/ACL，不提交推送。

## 实际包身份及签名

路径：android/app/build/outputs/apk/debug/app-debug.apk，**2,495,454字节**，SHA256 **F0A3A854B1ADFD08E3CDC1F61C2DC0F38B8AB630F418CF998F082B86FCC8E3C7**。开始与结束哈希均核对，和总管交付一致；旧57697d...不作为本次包。

用现有项目JDK直接运行build-tools/34.0.0/lib/apksigner.jar verify --verbose --print-certs：退出0，Verifies；APK Signature Scheme v2=true，1个签名者，RSA2048；DN=CN=Android Debug,O=Android,C=US。签名证书SHA256=0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d，与交付一致。v1/v3/v3.1/v4=false不直接视为目标min33的v2验证失败；这是可识别调试包，不是生产发行签名或可信商店发布验收。无私钥正文读取/输出。

## 打包Manifest独立检查

现有aapt2 dump badging及dump xmltree APK --file AndroidManifest.xml均成功，直接读取包内数据而非只信源码：

- package=com.ceconnection.capture；versionName=0.2.0-M1、versionCode=2；minSDK33、targetSDK34、compileSDK34。
- 四项权限：INTERNET、FOREGROUND_SERVICE、FOREGROUND_SERVICE_MEDIA_PROJECTION、POST_NOTIFICATIONS；无音频/麦克风、无障碍服务声明或反控权限。Activity exported=true为主启动入口，CaptureService exported=false、mediaProjection类型、stopWithTask=true。
- label=CE 屏幕共享开发版，debuggable=true、allowBackup=false。实际打包结果与当前源码/Gradle/output-metadata.json一致。无图标为已知lint警告，不是假称UI视觉通过。

## 构建与lint证据

本轮**未重复运行整组Android Gradle assemble/lint**，以免无必要争用工具链；独立检查开发已交付真实产物：android/.tools/build-final.log显示assembleDebug/lintDebug、BUILD SUCCESSFUL in 2m4s、44 tasks（13执行/31最新）。报告HTML/TXT/XML均存在，XML独立统计5个Warning，无Error，TXT为0 errors,5 warnings。

警告分别CustomX509TrustManager、DataExtractionRules、MissingApplicationIcon、两处SetTextI18n。签名/包存在与构建日志相符，但不把读取日志表述为QA重新完成Android全量构建。CustomTrustManager不能因pin设计或lint警告级别自动视为安全通过；源码PinnedTls实际检查叶证书有效期及完整DER SHA256，手机运行和全部TLS负例仍未验收。备份/设备迁移策略需在以后真实平台验证。

## 生产代码模拟：本轮阻塞，非通过

独立运行android/tools/check-jvm.ps1（项目现有工具，无安装）：脚本先以项目Gradle附带Kotlin1.9.23 JVM编译生产M1Wire/M1Client/PinnedTls/AnnexB及M1JvmCheck，再调用simulate_m1.py。该JVM编译阶段成功到达Python模拟，输出类存在；不是重新构建APK所用Kotlin2.0.21/Android完整编译。

模拟脚本只用127.0.0.1:27189、固定结构性NAL、stdin传递临时token/pin，不向手机连接。设计覆盖badpin、正确配对/START/跨3秒心跳/STOP，以及黄金头/JSON/AVCC/SPS负例；但本轮执行在run('badpin')准备身份时即失败：

```text
ensure_identity(android/.tools/simulation-identity)
verify_private_permissions(directory)
ValueError: Unsafe identity ACL; use a new dedicated private directory
check-jvm.ps1: JVM simulation failed
```

命令退出1，**badpin与normal均未执行完成，零项互通成功**。这是当前Windows证书安全前置拒绝，不是已证实APK协议失败；没有关闭安全校验、修改目录ACL、删除身份或引用开发simulation-final.log冒记本次通过。原目录不动，结果交总管协调Windows安全修复/测试身份准备后再有界复测。不重复运行直到前置明确解决。

## 状态汇总

| 项目 | 独立状态 |
| --- | --- |
| APK存在、字节数、最终哈希 | 通过 |
| APK v2签名与证书身份 | 通过（调试包） |
| APK内版本、Manifest、权限 | 通过（静态包核对） |
| 现有构建/lint日志与产物 | 核对通过；Android全量构建未由QA重跑 |
| 生产网络JVM编译 | 通过（脚本已进入后续Python步骤） |
| 生产网络loopback badpin/normal | 阻塞，ACL前置报错，退出1 |
| Windows P1解除/安全验收 | 待核心修复交付后独立复测 |
| 手机安装/Android系统授权/硬编码/旋转停止 | 未测，本轮未安装 |
| USB网络、实际画面/延迟、30分钟稳定性、跨端端到端 | 未测 |
| 有限控制/中文/剪贴板/拖动 | 本轮不验，延期专项不恢复 |

## 可追溯证据SHA256

| 文件 | SHA256 |
| --- | --- |
| lint-results-debug.xml | EE6B5D58D34F3244BEF3DEEC6A52A5BEA18B0DEEC013127068F6319B1641C616 |
| android/.tools/build-final.log | 9E0221EB221367608414F2F603A08ACA9C36C86D8605F7F41A88F1579F737E7F |
| android/tools/check-jvm.ps1 | 88AC6C2E2C918E094E33EBDDE0F6EE5626230DB81BE0CF7951F9A79EAC7172E9 |
| android/tools/simulate_m1.py | 5906C19C0CD28804A3F5B2853D05E29771B1B12097CA65637E3FB1C6EC1EF08D |
| android/tools/M1JvmCheck.kt | 4019DAA10F671CB2D2F9F4A475BFD48F257F011F5DE7D78C9BA00E56F3D5B0F2 |

git check-ignore确认APK和android/.user-home/debug.keystore均被忽略，不提交私钥、工具或构建包。本报告只作安装前阶段证据，实际安装由总管在Windows门禁解除并提供固定APK/步骤后协调；用户不需再开启Root/ADB以验证新路线。
