# v3 手机清晰度对照图独立验收

0.1.9-AOA code10 离线通过。本轮未连接设备，未启用 ADB，未读取真实会话或日志。

- 沿 CaptureService 的 streaming 上报追踪到 AoaClient 和主界面按钮。独立 Java 探针调用实际 Kotlin 编译类，枚举 paired/streaming、投屏授权、关闭、停止四项共 16 种组合，仅 streaming 且已授权且未关闭、未停止时 isStreaming 为真。按钮另查前台、采集已启动及当前连接对象一致。
- 代码审查确认主界面保留 FLAG_SECURE，采集期间进入图页不会触发主界面 onStop 的未采集断开分支。显式 Intent 不带会话数据。图页只绘制固定样本，不读屏、不申请授权或写文件，返回调用 finish。若进入后断开，留在图页也仅显示合成内容。
- JVM 实测图案净宽 32、288、289、688、1048、1408、3168 px。逐像素核对两方向 1/2 px 黑白周期和末端截断，灰阶与彩条连续覆盖全宽，16 灰阶从黑到白每通道步长 17。字号 12/16/20/24/32/40 px，8 组总高 7360 px。
- 复查窄屏修正。左右各留 16 px，净宽不足 32 px 时不画。文字按各栏可用宽度 breakText 截短，保留字号，极窄栏可能不显示文字。编译类已调用 Paint.breakText。固定工具栏下 ScrollView 占剩余空间，回顶调用 scrollTo(0,0)。
- 对 debug APK 用 aapt 核验包名 com.ceconnection.aoa，启动入口 MainActivity，QualityChartActivity 未导出，权限未增加。classes3.dex 含 ChartView 及 breakText，apksigner 验证 v2 签名通过。验收样本 SHA-256 为 `45F1D8396FF976418E575E4294B120B7229C3D256618EE9EFA098C8EAE317097`。

系统布局、字形和触摸滚动未在 Android 运行时验证。实机复验应在共享整个屏幕后打开图页，检查窄屏彩字、上滑至第八组、回顶和返回，确认原投屏继续且主界面仍受保护。手机绘图像素不保证等于编码输出像素。
