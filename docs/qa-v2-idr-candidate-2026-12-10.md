# IDR 恢复候选独立 QA（2026-12-10）

## 结果与范围

本轮独立离线验证通过，可载入受控实机复测；不表示手机延迟与断流已修复。遵守 AGENTS.md，仅审查/运行测试与经理授权的 PC 载入，没有修改产品、手机操作、ADB、配对、共享授权或提交。

独立证据目录：`logs/qa-idr-independent-20261210/`，git check-ignore 已确认。没有使用其他 QA 被中断的结果代替本轮验证。

- 网络 unittest discover test_network*.py：41/41，0 跳过，47.474 秒，exit0。
- UI（Qt offscreen）unittest discover test_ui*.py：24/24，0 跳过，7.078 秒，exit0。
- 六项源码/测试 SHA256 在执行前后与经理冻结值完全一致，完整记录 hashes-after.json。

## 独立审查及测试意义

真实 loopback TLS 三项恢复回归均通过：限频 pending 实际请求发送后 1.5 秒给合法 IDR 能恢复；不给 IDR 时原约2秒期限仍失败，重试和合法心跳/P帧不续期；提前合法 IDR 清除待发恢复请求。源码仅在成功发送首个 REQUEST_KEYFRAME 后启动原期限，已有期限不延长。开发对冻结旧实现运行同用例的失败及诊断已审阅；本 QA 没有另外加载旧产品重跑，不冒称独立实机前后修复通过。

UI 测试独立执行了真实 libx264 128×72、无 B 帧、12 AU 样本：模拟旧 GUI 首 tick 后停搬运使生产网络3AU队列进入等待 IDR；同样源流在新 source 模式30/60fps短突发下，无 GUI 消费仍后台解出12帧且只有单槽合并通知。此为内部真实队列加可解码流，发送端 stub，不等于 TLS/手机端到端，也不外推572×1280实际复杂度。

慢 source/解码替身阻塞时，原网络队列仍有界背压，恢复前不接纳缺参考链的 P 帧，合法新 IDR 后恢复；source 模式拒绝 push 混用。单次首帧早到、迟到初始状态、显式撤销、旧会话通知不消费新图像、停止 suspend 与有界 join 回归通过。既有正常主窗退出协调缺陷仍单独保留；没有因本次个别正常关闭成功宣称已修复。

实机最新 configs1、accepted53 后 idr_deadline，结合冻结源码调用点可确定 PC 网络队满后重新等待 IDR；日志仍不能确定首次消费停顿的具体起点、3AU或字节上限何者先到、Android实际请求执行与IDR产出时刻。因此本轮局部修复和去 GUI 门控仍需实机验收。

## 授权 PC 载入

离线通过后执行经理追加授权。重新核对旧实际 PID38848、父 launcher40488，绝对 exe/commandline、父子关系及14:22:07启动时间匹配，只对该旧项目主窗 CloseMainWindow；本次正常退出成功，未定向强停、未触碰其他程序。确认27184释放，清除本次进程环境的 QT_QPA_PLATFORM，以项目 venv pythonw -m ce_connection 真入口启动最终冻结候选。

15:24:13 新 launcher26716，实际 PID15572，主窗 CE-Connection、Responding=true，stderr为空。USB接口49地址仍192.168.131.247/24。没有生成二维码或配对，无27184监听属未开始接收的预期状态；核查命令末 Get-NetTCPConnection 因无结果返回 exit1，不是产品启动失败（前面进程、哈希、日志核查均完成）。详细身份存 old-process.json/new-process.json。

下一步用户选择 APK / USB 网络只投屏，地址192.168.131.247，点击扫码连接；手机扫码确认、请求共享并手动授权。保持 code4、1280/30/4M 不变，观察持续动态输出与先卡后断是否改善；若仍失败保存 backend failure_point/接收接纳计数和手机首错，勿只靠短暂首帧验收。此操作由经理统一请求，QA未自行开始。
