# Android开发交付记录

## 2026-12-10最小Android诊断候选0.3.1（非断连修复结论）

经理批准离线无法定实机根因时交专诊断包，不再扩张主机模拟。现冻结`0.3.1-M1/code4`：APK `D:\CE-Connection\android\app\build\outputs\apk\debug\app-debug.apk`，3,169,987字节，SHA256 **ef6687b3e9332a4ad8b0fb9a181343009cf0d57b76775e5a992194a44389f41c**。正式assembleDebug/lintDebug成功，日志`.tools/diagnostic-031-build.log`：BUILD SUCCESSFUL in3m30s、44任务（19执行/25最新）；lint0错误6警告。apksigner Verifies/v2通过，原调试证书SHA256 `0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d`。源文件/测试清单在`android/diagnostic-0.3.1-source-sha256.txt`。旧已安装0.3/code3与新0.3.1诊断包明确区分，开发未安装新包，交总管/QA决定一次升级采证。

**结论与对照：** 首帧后断连根因尚未证明，不宣称修复。生产writer离开队列synchronized后才取stream/write/flush；未发现业务队列锁持有网络I/O，不能仅凭读写同SSLSocket宣称死锁。已阅读docs/v2-timeout-investigation.md：首个IDR接受后PC会清初始IDR截止，除非重复CONFIG/背压重置，不把后续timeout归因初始2秒等待。Android native TLS/MediaCodec不等于宿主JVM，不能用主机通过排除设备特有问题。

**PING数值假设已证伪：** 用Android13官方libcore JSON源（https://android.googlesource.com/platform/libcore/+/refs/heads/android13-release/json/src/main/java/org/json/ ）原逻辑编译，仅补宿主注解声明，运行真实M1Wire及私有receive路径（内存TLS流，无网络）。直接JSONObject文本构造的小0为Int，但生产自定义M1Wire先raw.toLong再put，存取仍为Long。PING/PONG各覆盖0、1、2^31-1、2^31、2^32-1共10例，PING正常排出PONG、不关闭；5种非法数字值拒绝。日志`.tools/heartbeat-numbers-final.log`为HEARTBEAT_NUMBER_PASS，复现`& .\android\tools\check-heartbeat-numbers.ps1`。没有按猜测接收float/bool或改wire类型。宿主内存receive不是Android手机TLS运行证明。

**仅诊断变更：** CECapture固定tag，固定N_*失败码、readPhase、writer阶段get_stream/write_header/write_body/flush/idle、write_ms、控制/视频队列数、PING/PONG收发计数、CONFIG/FRAME发送计数及gen=1。Service固定S_*起停/格式/编码器/AU拒绝码及stage、首配置/首AU计数。peer ERROR只映射白名单N_REMOTE_*；不记录异常正文/堆栈、payload、图像、用户正文、token/pin或地址。版本仅为QA区分。未改TLS pin、配对、队列策略、锁策略、超时、分辨率/FPS/码率或MediaProjection校验；未缓存stream/改TLS provider去掩盖未证明的锁假设。原通用提示现带固定N_*code供定位。

既有JVM基线以全新专属身份跑过badpin/normal PASS（.tools/timeout-baseline.log），此为结构性AU/短时心跳，不认作实机原因复现或长时稳定性。未新增长时/压力模拟；测试入口临时保持时长/端口扩展已撤回。画质模糊/大延迟另列后续，不混入诊断改码率。

**QA明确目标：** 核对code4/哈希/签名后由独占设备QA安排是否更新；仅一次受控复现，采第一条N_*或S_*及其前后固定计数，和PC timeout.failure_point/origin/phase/配置帧计数对齐。区分N_WRITE_TIMEOUT发生在get_stream/写头/写体/flush，N_READ_TIMEOUT、N_HEARTBEAT_TIMEOUT、N_PEER_EOF与N_REMOTE_TIMEOUT；同时看S_FORMAT_REJECTED/S_AU_REJECTED的stage、撤销/尺寸变化/起停顺序。新源/新日志功能不能冒称已装0.3原有证据。手机/ADB只归QA，本开发未触碰、未安装、未改系统网络、未提交推送；v1不动。

## 2026-12-10首帧后断连排查（未定根因，未出新包）

经理转述真实现象：0.3扫码后短暂有画面，随后手机出现原通用“连接结束或协议验证失败”，同时延迟高/模糊。只读复核CaptureActivity/Service/M1Client/AnnexB/PairingQr及当前PC状态机：手机该句唯一由M1Client.fail发出，可来自读/写异常、5秒读取超时、6秒心跳、2秒写阻塞、服务端ERROR，不能仅凭该句认定授权失败。已见首帧说明该次TLS/配对/用户授权/首次SPS Baseline校验/CONFIG与IDR至少曾成功，不优先猜测首次授权或静态SPS拒绝。onStop仅清扫码暂存/输入框及确认框，不stop连接、不清授权Intent，不支持“切到系统授权页就自动断线”的归因。

优先待证分支：服务端ERROR(timeout/codec/bad_frame等)、网络写阻塞/读超时；高延迟仅支持优先核对背压/关键帧截止，不证明其为根因。编码后续PTS倒退/部分AU/重复格式、Projection撤销/尺寸变化也保留为待证。未改码率/FPS/分辨率、未放宽SPS/部分帧/PTS/权限校验或M1 wire。QA指定docs/qa-v2-no-frame-2026-12-10.md在本轮检查时尚未落盘，本开发未读取未脱敏手机日志、未ADB或手机操作。

仅增量加入脱敏诊断（尚未打入已安装0.3包）：CECapture标签，固定code、内部phase/stage、gen=1、配置/帧计数，不记异常正文/堆栈、token/pin、地址、图像或正文。N_READ_TIMEOUT/N_PEER_EOF/N_TLS/N_READ_OR_PROTOCOL/N_WRITE/N_WRITE_TIMEOUT/N_HEARTBEAT_TIMEOUT/N_AUTH_TIMEOUT/N_CONTROL_QUEUE_LIMIT区分失败层；服务端ERROR只接受固定白名单并映射N_REMOTE_*。Service区分S_START_FAILED、S_FORMAT_REJECTED、S_CODEC_ERROR、S_AU_REJECTED、撤销、尺寸变化及停止；stage定位dimensions/csd/baseline/au_partial_flag/au_length_pts/au_annexb等，首CONFIG/首帧只计数。App错误提示改成固定code以便定位，不回显输入。

上述诊断做过真实SDK34定向Kotlin编译，日志android/.tools/no-frame-compile.log，仅弃用提示；未宣称根因修复或回归通过。根因未确认，因此不升级versionName/code、不重建APK、不刷新冻结0.3哈希清单：现有484d94ab...包仍是原冻结0.3，当前两份生产源的诊断增量待后续证据/经理决策，不得将新源当已在该APK中运行。待QA脱敏证据对齐确定最小修复后，再按指示做有意义回归及正式build/lint/signature/hash。画质/延迟优化另列后续，不混入断连修复；未提交推送。

## 2026-12-10扫码版最终开发候选0.3（当前交付）

额度恢复后仅复核既有证据并补存报告，未改冻结源码/APK、未重建或扩大测试。此前报告写入因额度审核失败未执行；本节现已补存。本包可交独立QA审查，不能据开发通过直接安装或宣称实机验收通过。

APK：`D:\CE-Connection\android\app\build\outputs\apk\debug\app-debug.apk`，3,249,488字节，applicationId=com.ceconnection.capture，versionName=0.3.0-M1，versionCode=3，min33/target34。SHA256 **484d94abebebfdfbf9075a31e1237b4a7380681cdcb7e31223038d54f6178878**。首轮a1b232...预审包已作废；0.2/f0a3...不是扫码包。apksigner verify实跑Verifies/v2通过；原RSA2048调试证书CN=Android Debug,O=Android,C=US，证书SHA256 `0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d`。

**开发构建与自测：** 正式`& .\android\build-local.ps1`的assembleDebug/lintDebug均成功；`.tools/qr-final-build.log`记录BUILD SUCCESSFUL in1m48s、44任务（15执行/29最新）。Lint报告app/build/reports/lint-results-debug.txt为0错误6警告：CustomX509TrustManager、DataExtractionRules、MissingApplicationIcon和三处SetTextI18n，未屏蔽检查。`& .\android\tools\check-pairing-qr.ps1`已通过，`.tools/qr-host-check-final.log`记录核心黄金假样例、29非法载荷拒绝、内存生成QR的0°/90°离线解码；无相机、无网络、无手机。首轮测试的1.0被JSONObject序列化成1而失去负例意义，改原始文本负例后通过，未放宽生产校验。交付源文件SHA256清单见`android/qr-0.3-source-sha256.txt`，不含密钥/缓存/SDK。

实现按批准的docs/pairing-qr-v1.md七字段JSON，只改配对输入，不改M1 TLS wire。主入口“扫码连接”，高级手动配置折叠保留。扫码仅填参并显示目标地址，用户确认前不调用连接；TLS完整pin/有效期/一次token校验保持，屏幕共享另走系统授权。严格检查1024 UTF8字节、恰好七字段/类型/局域网IPv4/端口/小写完整pin/大写token/时间戳，固定错误不回显secret或原载荷。时钟仅提示可能过期，服务端TTL/消费/刷新仍权威。取消、后台、停止清除暂存及输入框秘密；不保存扫码结果/帧、不打开URL、不上传帧。ScanActivity不导出，仅用户点扫码后请求CAMERA；拒绝可手动兜底，onPause调用pauseAndWait，扫码页FLAG_SECURE防截图/任务缩略图。相机实际行为仍待QA。

新增固定离线依赖JourneyApps ZXing Android Embedded4.3.0及ZXing core3.5.3，AndroidX开启，工具/缓存仅项目内。已核对官方Maven HEAD SHA1：AAR=`148ce3deba556cc15fd0b2b32fd3d0c842d91f28`，core JAR=`ca1349214a356cd7958651b2d5a0e1f3811a9c4b`。官方Apache许可证及ZXing NOTICE保留在assets/notices。APK实际权限仅INTERNET、CAMERA、FOREGROUND_SERVICE、FOREGROUND_SERVICE_MEDIA_PROJECTION、POST_NOTIFICATIONS，无音频/存储权限；未恢复无障碍反控、中文或拖动。

**独立QA待验：** 包签名/manifest、确认前零连接、相机授权/拒绝/取消/后台与旋转释放、非法码提示、旧码刷新/过期/消费失效、零secret日志及实际USB扫码画面。总管已转达电脑QImage黄金解码及UI14项通过，属于其他对话证据，本开发未冒领。旧手动实机尚未通过，不把文本或本地QR测试当手机扫码成功。未操作用户手机/ADB、未安装APK、未改系统网络、未提交推送。由总管确认QA门禁后安排更新旧包。

## 2026-12-10专属测试身份入口增量

仅修改android/tools/simulate_m1.py、check-jvm.ps1及Android文档。新增可选IdentityDirectory/CE_ANDROID_JVM_IDENTITY_DIRECTORY，默认每次选新UUID专属路径；路径限制为.tools/jvm-identity-*直接子目录，核心ACL及证书pin保持严格。未删除旧身份、未改已有ACL、未自动迁移私钥或失败回退。核心创建新目录的权限操作保持原实现。

Python语法/隔离路径选择检查与PowerShell解析通过；未导入/启动后端、未监听27189、未运行JVM模拟/构建、未生成身份或改App。脚本SHA256与QA命令见android-development.md首节。APK只读复核仍为f0a3a854b1adfd08e3cdc1f61c2dc0f38b8ab630f418cf998f082b86fcc8e3c7。交总管安排QA在网络/UI任务不占模拟端口时独立执行，未宣称本增量互通通过；未提交推送。

## 2026-12-10恢复主线：Android待命状态

总管恢复v2主线，Android仅核对交付并待命处理具体缺陷。本轮只读核验APK SHA256仍为`f0a3a854b1adfd08e3cdc1f61c2dc0f38b8ab630f418cf998f082b86fcc8e3c7`；Gradle源码版本仍0.2.0-M1/code2，六个Kotlin源码修改时间均早于最终APK，未发现构建后新增的Android源码修改。未重编译、改包、重跑模拟或安装。

当前protocol-v2.md及黄金报文仍为原M1基线；W01–W03核心修复未改变本机模拟使用的ListenOptions/ensure_identity/NetworkSession公开方法，未发现新增Android wire/API适配项（本轮只读对照，不代表新互通验证）。旧`.tools/simulation-identity`目录可能被新的严格ACL检查拒绝；保持拒绝行为，不绕过pin/ACL、不自动复制或迁移旧私钥。Windows W01–W03独立QA及JVM模拟独立QA依总管安排推进。

Android剩余范围仍为实机采集/USB TLS/真实画面、授权撤销锁屏及稳定性验证；旋转停止后需重新配对授权，仍有此前5项lint警告。总管已确认独立包QA另行交付，本对话不冒称重测。未恢复反控/音频/中文或拖动，未操作手机/ADB、未提交推送。本轮仅更新本文恢复记录。

## 2026-12-09最终交付（本节优先于历史状态）

正式命令`& .\android\build-local.ps1`的assembleDebug及lintDebug均成功，日志`android/.tools/build-final.log`：BUILD SUCCESSFUL in2m4s，44任务（13执行/31最新）。Lint报告`android/app/build/reports/lint-results-debug.html`及.txt/.xml为0 errors、5 warnings。已修复两处固定频率定时器补跑风险，改为固定延迟；剩余为CustomX509TrustManager（协议要求显式pin）、DataExtractionRules、MissingApplicationIcon及两处SetTextI18n，未屏蔽检查。

最终APK：`D:\CE-Connection\android\app\build\outputs\apk\debug\app-debug.apk`，2,495,454字节，com.ceconnection.capture，0.2.0-M1/code2，min33、target/compile34。**SHA256 `f0a3a854b1adfd08e3cdc1f61c2dc0f38b8ab630f418cf998f082b86fcc8e3c7`**；此前57697d...为修复前旧构建，不再交付。apksigner验证通过（v2），RSA2048调试证书CN=Android Debug,O=Android,C=US，证书SHA256 `0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d`。密钥仅.user-home/debug.keystore，密钥/SDK/缓存/APK忽略规则均实查通过。

最终`& .\android\tools\check-jvm.ps1`复测通过，日志`.tools/simulation-final.log`：badpin PASS、normal PASS。正常场景跨3秒心跳后STOP，同一生产代码完成真实loopback TLS、配对/START、固定结构性AU和停止；黄金头、JSON负例、AVCC和SPS Baseline正反例亦通过。不是真实画面/USB测试。部分独立checksum文件404未导致绕过校验，后续Gradle完成原官方源下载；官方HEAD的X-Checksum-SHA1也已查到。

尚未手机安装/运行、USB网卡TLS、实际MediaProjection/硬编码/PC解码及30分钟稳定性QA；旋转/尺寸变化停止并要求重新配对授权，无连续代际恢复。无音频、无障碍反控、中文输入或旧拖动。开发未ADB/操作手机/安装APK/提交推送，由总管协调独立QA安装验收。

## 2026-12-09 SDK许可授权后继续开发（当前状态）

总管在聊天中明确授权开发工具接受仅本项目必要的Android SDK标准许可。开发工具于2026-12-09实际接受`android-sdk-license`，SDK安装提示中许可版本为January16,2019，名称Android Software Development Kit License Agreement，官方入口https://developer.android.com/studio/terms 。不是用户手动执行；没有接受账号、付费、商店发布或额外服务合同。安装日志`android/.tools/sdk-install.log`保留实际全文及Accept提示，sdkmanager退出0。

Google官方命令行包`https://dl.google.com/android/repository/commandlinetools-win-15859902_latest.zip`已实际下载，SHA256 `90ae805d20434428bffcb699c290860f19bb5f66a67e6b330067e3de801fb04a`与官方https://developer.android.com/studio/公布值一致；解压到.tools/android-sdk/cmdline-tools/latest。SDK34与BuildTools34.0.0仅用官方sdkmanager安装在.tools/android-sdk，由工具处理组件归档校验，未另行独立重下载核验组件归档。未全局安装、未改驱动/路由/防火墙。

已读取冻结v2.0-M1及黄金报文，新增M1Wire/M1Client/AnnexB，接入Activity真实配对输入与CaptureService编码输出。版本0.2.0-M1/versionCode2。独立读写线程、严格UTF8/重复key/深度/数组/整数校验、完整DER证书pin/有效期、TLS后一次token、START后用户授权、3AU/8MiB队列、溢出CONFIG+IDR恢复、2秒写入看门狗、心跳、STOP/STOPPED、锁屏/撤销释放；不缓存token、不自动重连。API34默认全屏授权。实际SPS检查Baseline，输出部分帧/PTS倒退不猜测修复而停止。旋转/尺寸变化停止当前连接并需重新配对授权，无会话内连续代际恢复。无音频或反控。

恢复后正式Kotlin2.0.21编译及打包已实际完成，已生成 `D:\CE-Connection\android\app\build\outputs\apk\debug\app-debug.apk`（2,418,101字节），版本0.2.0-M1/code2，min33/target34。SHA256 `57697d2b798299a590e99485a676cd5a310fbde12c52782c1d2131111ef2e487`。apksigner verify --verbose --print-certs返回Verifies，APK v2签名通过，RSA2048调试签名，DN `CN=Android Debug, O=Android, C=US`，签名证书SHA256 `0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d`。密钥仅android/.user-home/debug.keystore，git check-ignore确认排除提交。此时整组Gradle构建尚未完成，lint依赖仍解析中，最终结果后续补记，不能把APK出现当lint已通过。

构建期间Gradle自动在同一项目SDK目录安装Platform-Tools37.0.3；没有运行其ADB或任何设备操作。部分Gradle官方依赖下载停滞时，停止本项目daemon后用PowerShell从同一Google Maven/Maven Central取得同版本构件并对照官方SHA1后填入项目缓存；未更换源/版本/关闭lint。Google lint构件校验通过；Kotlin-reflect1.9.20的官方校验URL返回404，手工下载文件未放入缓存，交Gradle从原官方源处理。日志.tools/build-resume.log、build-complete.log及此前分段日志保留真实中断与恢复过程。

主机测试入口android/tools/check-jvm.ps1，使用生产网络代码与已冻结Python后端真实loopback TLS：错误pin拒绝、正确配对/START/结构性AU传递/STOP通过；同时逐个黄金报文头比对，拒绝重复key/NaN/非法数字/多文档、bool冒充int，AVCC转换和不完整AU拒绝检查。模拟只发送固定结构性NAL，不是可解码屏幕画面；不算USB或实机验证。测试依赖org.json jar只在.tools，未加入产品依赖。

独立QA仍需验证实际APK安装、Android13硬件编码、授权拒绝/撤销/锁屏/停止、USB网卡TLS、真实解码与延迟、背压和持续稳定性。开发未操作手机/ADB/安装APK，手机由QA独占；未提交推送。以下为之前阶段的历史记录，许可阻塞已解除。

## 2026-12-09恢复：工具链与M1前置工作

经理授权仅项目内官方工具下载，未授权代接受SDK许可。已通过Adoptium官方API取得Temurin17 Windows x64 ZIP：版本17.0.21.1+2，SHA256 `eafba0944f777abdc74d5aad16049c9b5a1275b6ce99e2939ba9f7f3e6f08c87`；实际ZIP校验一致并解压至android/.tools/jdk-17。来源 `https://api.adoptium.net/v3/assets/latest/17/hotspot?architecture=x64&image_type=jdk&os=windows&vendor=eclipse`，实际发行包由adoptium/temurin17-binaries官方GitHub发布。Gradle8.9从services.gradle.org下载中；另启curl有界下载作为PowerShell下载诊断，不将未校验文件视作可用工具。

**SDK许可阻塞（未代接受）：** 官方下载页 https://developer.android.com/studio 的命令行工具下载要求事先同意Android Software Development Kit License Agreement；完整条款 https://developer.android.com/studio/terms 。第2.1/2.2条说明使用前须同意、点击接受或使用即视作同意；代表组织接受涉及2.4条授权。本对话未下载/使用SDK，未执行sdkmanager --licenses、未写licenses接受哈希、未自动回答y。需要总管取得用户对该官方许可的明确接受，再授权继续下载SDK command-line tools、platforms;android-34、build-tools;34.0.0；不需用户挑选工具或配置环境。

经理在聊天中批准D1 wire为M1实现基线，但仓库文档目前仍标未冻结，待核心负责人更新冻结文档/黄金报文。已开始独立PinnedTls基础实现：只接受用户事先输入的完整64位DER SHA256，检查证书有效期，每次新SSLContext，TLS1.2/1.3，握手成功且pin相符才返回socket；不信任首次网络指纹、不记录token。此工具尚未编译/测试、尚未接Activity，不代表网络协议完成。现有APK源码仍是本地采集原型；不宣称可投屏。

JDK实跑java -version成功，输出Temurin-17.0.21.1+2。构建前置检查再次退出1，现准确停于缺少android/.tools/android-sdk/platforms/android-34/android.jar；未进入Kotlin编译/lint。日志android/.tools/build-check-2026-12-09.log（忽略提交）。APK未生成，无实际APK路径、哈希或签名证书。Gradle官方SHA256文件已取得，值d725d707bfabd4dfdc958c624003b3c80accc03f7037b5122c4b1d0ef15cecab；包下载未完成时不得运行或声称校验通过。

随后PowerShell下载Gradle包完成，实际SHA256与上述官方值一致，解压到android/.tools/gradle-8.9，gradle --version实跑成功（8.9，JVM17.0.21.1）。备用curl JDK下载180秒超时，未使用其不完整ZIP；全部下载残留在.tools忽略目录。现构建所缺的主要本地工具为尚待许可的Android SDK。

独立基础代码验证：用已校验Gradle自带Kotlin1.9.23编译器对PinnedTls.kt执行JVM17编译，退出0，类文件只输出android/.tools/tls-compile。此检查只证明该独立文件可编译，不代表项目Kotlin2.0.21/Android编译、TLS负例测试或模拟端互通通过。备用curl Gradle下载亦180秒超时，未使用不完整文件；下载进程均结束。未操作手机、ADB或安装APK，未提交推送。

D1 Android侧重点：API34应以createConfigForDefaultDisplay请求全屏，不能允许单应用共享后假装全屏；MediaCodec回调需要处理CODEC_CONFIG/PARTIAL_FRAME、AVCC转AnnexB及SPS/PPS/IDR NAL校验；禁B帧并校验能力，不可只依赖关键帧标志。背压需要独立有界发送队列和可关闭socket的写入看门狗，不能在主线程/编码回调阻塞写入。上述是实现要求，未发现必须更改wire的字段阻断。完整连接配对UI、帧解析/状态机、心跳、背压、STOP、模拟端互通尚未交付。

2026-12-08，本开发对话仅新增android/与本文、android-development.md；未修改其他开发对话文件，未提交或推送。

## 本地工具只读检查

Get-Command java/gradle/adb/kotlinc未发现命令，JAVA_HOME、ANDROID_HOME为空。常见Program Files Java/Android/Eclipse Adoptium、用户LocalAppData Android SDK目录未发现工具；不声称已穷尽磁盘。仓库.runtime仅见既有Python/Qt内容。普通exec/node沙箱初始化失败，使用获准沙箱外PowerShell完成只读检查。未安装任何工具、未调用ADB、未操作手机。

## 实跑结果

项目文件已落盘。实跑 `& .\android\build-local.ps1` 返回退出码1，准确报告缺少 `android/.tools/jdk-17/bin/java.exe`；在Gradle启动前停止，未下载内容。缺少工具链，尚未执行Kotlin编译、Android lint或设备运行。未生成APK，无实际APK路径或哈希。交付是待构建原型，不是可投屏演示，不宣称生命周期实机通过。

## 待总管协调

需准备仅项目内的JDK17/Gradle8.9/SDK34工具与依赖下载条件，再构建并交独立QA。需冻结协议后才接Windows。硬件编码能力、旋转停止行为、锁屏释放及OEM前台服务行为均待实测；当前不支持自动旋转恢复。APK安装由用户手动进行，本开发对话不执行安装。调试密钥、工具、缓存、local.properties与SDK路径文件均排除提交。
