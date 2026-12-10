# Android扫码版安装前审核与更新（2026-12-10）

## 实际结论

固定扫码版APK包身份/同签名/Manifest及生产扫码流程静态审核无新增安装阻断，已按用户授权单次更新手机同包App至0.3.0-M1/code3。真实电脑产品入口已打开并响应，尚未点击接收或生成当次QR，等待用户相机许可/扫码确认/屏幕授权。**没有真机扫码、配对、MediaProjection或画面成功证据。** 旧手动流程未完成不改记成功，电脑本机14项通过不代替App通过。

## 冻结包与构建证据

APK=android/app/build/outputs/apk/debug/app-debug.apk，3,249,488字节；SHA256=484D94ABEBEBFDFBF9075A31E1237B4A7380681CDCB7E31223038D54F6178878，与经理转交开发最终值一致。aapt2直接读取包内package=com.ceconnection.capture、versionCode3、versionName0.3.0-M1，min33/target34/compile34。

现有JDK+apksigner独立验证APK v2=true，1个RSA2048签名者，证书SHA256=0d5b4a97d4a8613bd99e81f00de1b6bdfa517146b460de3b858b036f19deeb0d。与此前已核验code2签名一致。

开发最终说明曾因额度失败未能落盘（经理传达），QA不因此改称没有产物：实际读取android/.tools/qr-final-build.log显示assembleDebug/lintDebug、BUILD SUCCESSFUL in1m48s、44 tasks（15执行/29最新）。独立读lint TXT/XML均为0 errors/6 warnings：CustomX509TrustManager、DataExtractionRules、MissingApplicationIcon、三处SetTextI18n。本轮没有重跑整组Android构建，不以日志核对冒称QA全量重编译。一次可选额外JVM QR解析补查因工作区额度不足未执行，未计通过；既有核心5/41、UI14及ZXing离线像素检查的已执行证据保留。

## Manifest及生产代码静态审核

包内新增CAMERA，硬件camera/autofocus均非必需；保留INTERNET、FOREGROUND_SERVICE、MEDIA_PROJECTION、POST_NOTIFICATIONS，无录音/反控。自己的ScanActivity明确exported=false、CaptureService=false，主CaptureActivity仅为启动入口导出。库附带CaptureActivity无intent-filter/未声明导出，不是对外扫码入口。

- PairingQr.parse使用实际七字段合同、UTF8 1024字节、精确键集合及M1严格JSON；IPv4范围/整数/完整pin/Base32 token/整数截止时间受限，错误固定且repr隐藏secret。扫码结果没有当URL执行。
- ScanActivity只QR_CODE，本地DecoratedBarcodeView/ZXing解析，active/delivered防重复回调，结果仅返回本App Activity；返回结果先经生产parse。未见帧存图、上传、剪贴板或日志。FLAG_SECURE保护扫码页；onPause清active并pauseAndWait；cameraError返回取消，拒绝相机时退出/显示手动兜底，不自动授予权限。
- CaptureActivity扫码结果只填字段、暂存scanned并显示电脑host/port确认对话框；连接仅发生在用户正面确认后的startConnection。取消/停止清理临时对象/输入，onStop清scanned、dialog、pin/token。没有扫码后立即联网或立即采集的调用；真实Android生命周期仍待实测，不把静态路径视作动态证明。
- 所有程序创建EditText都isSaveEnabled=false，包括pin/token；onSaveInstanceState仅保存pending布尔，不保存QR/secret；appInstanceId可存preferences，但不是token/pin。未见secret持久化。继承系统状态及后台过程未运行仪器测试，结论限源码防护已存在。
- MediaProjection仍独立按钮且要求canAuthorize，系统许可必须用户点击；扫码确认不自动授予采集，M1 TLS/pin仍由既有生产client完成。

源码快照：CaptureActivity.kt=5911A31C47CC9013826F2FD7D6FEBA49779A0427849C60C3D2EE04DA8BBD3188；ScanActivity.kt=12B81DB0F3924C0D8A652B8C5A03653EBDB40CC60F9A58727675AA386AE9F6C0；PairingQr.kt=1D538F8842E66F3EE65482C319BD54D3E24E885CA5593098CA94E1EF30DAB6AD。读取时源码修改时间均早于最终APK，不虚构已从DEX逐行反编译比对。

## 已授权同签名更新

13:43后核查当前USB测试机6723adef=device，已装App为code2/version0.2.0-M1。只对该包pm path返回的base.apk执行pull至忽略QA目录，独立apksigner确认现装包v2签名证书与新APK相同，再单次v1 adb install -r固定新APK；输出Success，安装后包信息code3/version0.3.0-M1。没有强卸载、不覆盖不同签名、不用-g、不自动处理通知/相机/屏幕权限。本次ADB仅侧载，不是v2运行依赖证据。

当前手机USB共享：Remote NDIS接口49以太网3，192.168.131.247/24，PNP VID22D9/PID2766，与此前已核对父serial一致；ASIX接口10不是该手机。没有改路由、驱动或防火墙。

## 用户操作前窗口状态

启动前未发现旧产品实例；直接项目pythonw.exe -m ce_connection，launcher18568、窗口PID21148、标题CE-Connection、Responding=True。仅准备真实产品入口，不使用临时协议或手动长码；27184监听数0，未生成会提前失效的真实QR。产品首次点击“扫码连接”将按核心严格ACL后台创建/复用新专属身份，QR仅内存显示。

用户步骤：电脑网络页填已确认USB IPv4后点扫码连接；手机打开CE屏幕共享开发版，自己允许相机、扫电脑当前QR并确认；配对后电脑请求共享，再由手机点授权并确认系统共享。拒绝也必须正常处理，不自动点许可。仅非敏感测试页面；真实配对/采集/解码/停止、相机拒绝/后台、USB调试关闭运行仍未测。

QA仅改报告/忽略QA辅助产物，没有修产品、提交或推送。扫码接收端未监听，无当前码写日志/Git；产品窗口有意留给用户操作，不能声称已退出。用户停止时再正常关闭和核对本次监听/线程清理。
