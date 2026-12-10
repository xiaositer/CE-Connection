# 配对QR独立本机QA（2026-12-10）

## 新扫码包安装准备更新

最终0.3.0-M1/code3包484D94ABEBEBFDFBF9075A31E1237B4A7380681CDCB7E31223038D54F6178878已独立验签/Manifest/静态扫码确认与状态保存审核，无新增安装前阻断；核对已装code2同签名后单次更新Success，现包code3。详情见qa-android-qr-package-2026-12-10.md。真实产品入口已打开，尚未生成QR或监听27184，等待用户相机许可与扫码确认。下文“等待新包”仅为此前状态，不影响未完成实机结论；本机结果仍不代替真机扫码成功。

## 限定结论

按经理批准七字段合同，**Python文本封装、电脑QR真实像素可读性及本机生命周期覆盖通过**：核心5项、UI14项均零skip，另独立41个合同边界断言、ZXing离线像素解码与真实后端token失效检查通过。开发自测与以下QA执行分别记账，非照抄开发13/14或核心5项结果。

这不是手机扫码或实机投屏验收。Android新扫码APK、相机许可/拒绝兜底、扫码只填+确认前零网络、手机后台清秘密、实际USB扫码→TLS→MediaProjection→可见画面仍未测。旧手动实机因可用性反馈未完成，不写成功；已安装旧0.2.0-M1不与新版UI混测。此刻未发现阻断所测本机范围的具体缺陷，实际冻结交付须经理按下表哈希核对。

## 独立执行证据

使用既有.venv，PYTHONPATH=src、PYTHONDONTWRITEBYTECODE=1，UI=offscreen；不安装测试依赖、不改产品/手机/系统网络、不触发真实相机或生成真实配对QR。仅固定黄金假数据用于文本/二维码；真实后端token仅在内存验证，未打印/存储。无截图、PNG/扫码帧上传或写文件。

| 执行项 | 实际结果 | 范围 |
| --- | --- | --- |
| unittest discover -s tests -p test_network_pairing_qr.py -v | 5通过，0失败/错误/skip，0.006s，退出0 | 黄金回环、repr隐藏、严格字段/地址/格式、重复字段及指数溢出拒绝、时间提示不当授权 |
| 独立stdin合同边界脚本 | 41个断言通过，退出0 | 精确1024字节含JSON合法尾部空白可接受、1025拒绝；每个字段缺失/重复、允许网段边界/邻接非允许网段、各字段嵌套对象拒绝、空/非object/无效UTF8/多文档/1e0版本拒绝、生成字段顺序 |
| unittest discover -s tests -p test_ui*.py -v | 14通过，0失败/错误/skip，5.429s，退出0 | QR新增5项＋原9项；准确载荷、静区、隐藏高级信息、后台身份准备/ACL失败闭合、过期/刷新/paired/停止清除、刷新中停止晚到结果不复活，相邻真实本地H264与UI |
| 真实UI像素→独立ZXing | 解码成功且UTF8文本逐字等于生成载荷，七字段等于黄金对象，退出0 | ui.pairing_qr.qr_image生成276×276 QImage，经内存RGB整数管道交现有Android缓存ZXing core3.5.3 QRCodeReader；不是从segno矩阵反推或只检查图像非空 |
| 实际NetworkSession token生命周期 | 全部断言通过，退出0 | loopback临时安全身份；start_listening发A→renew发B，A拒绝/B可消费一次/第二次拒绝；再发C并将该测试对象deadline置0后拒绝；close撤销D且worker退出 |

最后token过期为测试对象截止时间边界注入，不是假称实际等待了120秒；生命周期直接检查生产token库，不是完整TLS AUTH重放实测。此前TLS/token回归保持独立证据，但不把它与UI mock叠加为真实手机结果。UI mock的B/C为固定假token，仅证明调用renew与显示清理；实际backend检查补证刷新确实失效，不能以只重画QR冒充刷新。

离线解码辅助Java仅存于忽略目录.runtime/qa-qr-readability/QrDecode.java及class，已有项目JDK编译，无下载依赖；QR像素从Python stdin传Java，不保存图像/载荷。所用输入来自pairing-qr-v1-golden.json，全部认证材料是假值。相关命令与输出在本聊天工具记录；不输出真正运行时token。

## 静态审查

核心仅生成/解析UTF8直接JSON，1–1024字节且恰7字段，标准允许IPv4/整数端口/完整小写pin/大写token/整数毫秒检查；无URL打开、socket、相机、文件副作用，固定ValueError不回显载荷。过期字段只提示，server原monotonic TTL和一次消费为权威，M1 TLS wire未改。

UI调用同一个build_pairing_payload；segno本地QR/M纠错/4模块静区/整数4倍像素，经QImage深拷贝。未见save、网络生成服务、截图或剪贴板调用。首个PairingInfo确定monotonic显示deadline，未以重画延长同token；renew调用实际核心接口。已配对时拒绝刷新，停止/关闭/错误/过期清QR与高级token，stop_pending阻止晚到renew结果复活。自动身份由后台调用严格ensure_identity，不在UI降低ACL；失败文案不回显异常secret。

目前未完整实测进程强杀时内存生命周期、电脑最小化/Android后台行为、相机拒绝/受限设置、各物理屏幕缩放/亮度/扫描距离、真实恶意图像解码压力。桌面离线可读性不能替代手机实际扫描。实际监听前必须核对真实USB接口，不能凭QR中私网地址就判USB来源。

## 对齐状态

| 计划范围 | 当前独立状态 |
| --- | --- |
| Q01格式与电脑QR像素 | 本机通过；Android生产schema与相机仍待交付 |
| Q02/03非法/超长/类型/地址/pin格式 | Python层通过；Android/真实扫码未测 |
| Q04/05过期/消费/刷新 | UI mock及生产token库覆盖通过；完整手机TLS旧码拒绝未测 |
| Q06扫码只填+确认前零网络 | 未测，等待新APK |
| Q07手机badpin不发AUTH | 新扫码流程未测；旧生产JVM已有独立限定证据，不冒充新流程 |
| Q08/09相机许可/帧隐私 | 未测；仅电脑生成器静态无上传/存图 |
| Q10停止关闭清秘密 | 电脑mock通过，真机后台/扫描取消待测 |
| Q11/12系统采集许可与USB完整画面 | 未测，旧手动不算成功 |

## 快照SHA256

下列为本次执行时文件，生成器/UI/core关键文件在运行前后哈希一致。等待经理明确最终冻结；改动应按差异复测，不无限重复整套。报告只覆盖表内组件及既有相邻测试，不提交APK/缓存/私钥/真实QR。

| 文件 | SHA256 |
| --- | --- |
| docs/pairing-qr-v1.md | 507D9D910651474E54D267437CA999DA4B762CA953F5A9614EB0681C27730FA0 |
| docs/pairing-qr-v1-golden.json | 086E2DA740F142BE8DF6BE4342554D8F075B4A729D9125EA03E5E2D4BF796B34 |
| src/ce_connection/network/pairing_qr.py | DA4853B56F555ABD548C9D2BF44A08E0F51627B985A550FE706CD37DF315FF27 |
| tests/test_network_pairing_qr.py | 03DE5622842B32ECE03C35A571DA2D7750F629B44EAD7385C09C006AF25C4E69 |
| src/ce_connection/ui/pairing_qr.py | EFF9E272C423FA8F2E05E809AAC4DCC7FEE2ED9FFD9CCCCFAF7154492B6DC6BE |
| src/ce_connection/ui/network_view.py | 3B3BD5D63CE7F9349208C7A154F6D815C420B5A46B01E0882AE47A28D22FDF2C |
| tests/test_ui_pairing_qr.py | 470138E72A32BA55B3213290E075050173B14D68EEA66860714B11D473909AB7 |
| requirements.txt | D64A33DA1A4409F06520798CE77C91AE1A4AFEA56BD978EAEC3A012E78C5605A |

下一步等待新扫码APK实际build/签名/版本hash及手机生产解析/确认交付，再安排安装前包核验与用户相机/扫码确认。当前不再要求手动长指纹或120秒旧码操作，不安装手机、不提交推送。
