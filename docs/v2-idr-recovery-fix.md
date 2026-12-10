# IDR恢复：证据、接口增量与最小候选（2026-12-10）

## 已证实与待验证

用户PC事件：reason=error、phase=video_frame、failure_point=idr_deadline、last_message_type=11、configs=1、frames_received=371、frames_accepted=53、pending_bytes=0、buffered_bytes=0，rx/tx PING/PONG均6、last_complete_age_ms=328。code4手机先收到N_REMOTE_TIMEOUT然后停止；用户先见延迟/卡住。该次确定是PC的IDR恢复期限，不是半包/入站空闲超时。accepted曾53说明最初IDR已成功，之后重新等待恢复；configs1不支持重复CONFIG。371与53差值含等待IDR时的未接受AU，不能当318个已显示帧被丢弃。

经理指出的更强归属推论经调用点核对成立（限已加载冻结session.py版本）：`_request_keyframe`仅被CONFIG、网络视频队满且当前AU不是IDR、以及已有恢复期限的worker重试调用；实际IDR接受会清deadline，其他调用不会无因创建初始期限。因此configs=1且accepted=53后再次idr_deadline，**可据源码+日志确定发生过PC网络视频队满→背压等待IDR**，不是仅推测背压可能性。无法仅凭这些数值区分触发的是3AU还是8MiB边界、消费为何落后、请求实际发送时刻、手机是否处理请求/何时产IDR；仍不能确定本轮IDR未按期到达的原因。尤其不能把下面可复现的限频窗口缺陷自动等同本轮实机首因。

源码可确认局部缺陷：`_request_keyframe`先设置2秒deadline，再检查每秒一次请求抑制。启动请求后不足1秒出现3AU队列溢出时，新恢复请求尚未发送，deadline已消耗；随后真正发送请求却不重置期限，合法响应实际得到不足2秒窗口。首次背压时就可能发生，不依赖重复CONFIG。这个缺陷是否足以解释本次较晚实机失败仍待请求时序证据，不能把其修复当实机根因已经验收。

## 精确增量提案（不改wire/API/阈值/队列）

- 无公开Python API、消息字段、UI枚举变更。
- 内部单个pending keyframe reason：请求受1秒限频抑制时保留待发意图，worker到期发送；只在实际成功发送该轮第一个REQUEST_KEYFRAME后开始既有2秒恢复期限。
- 已有恢复期限内重试不续期；P帧/心跳不续期；仅接受同代合法IDR解除期限。认证、PTS、NAL/flags、3AU/8MiB、读5秒/写2秒/空闲6秒不变。
- pending等待由上次已发请求+1秒限制，不是无限等待；失败发送仍走现有传输失败清理。新会话/成功IDR撤销pending，防止旧请求跨会话或成功后误发。

基线的“每秒最多一次、请求后2秒仍无IDR失败”落实为实际发送时刻，非加大2秒门限。需真实TLS前后对照及独立QA后才交付。

## 预先验证判据

1. 真实TLS先CONFIG/IDR，再在首请求1秒抑制窗口内填满3AU触发溢出，持续合法P/心跳；收到实际backpressure请求后1.5秒给合法同代IDR。旧实现应提前idr_deadline，新实现应恢复且首个出队帧是IDR、前置P不可取出。
2. 同一背压路径持续P/心跳但不给IDR，仍在实际请求后约2秒idr_deadline，重试不得续期；请求间隔不少于1秒。
3. 实际请求后及时IDR成功，确认pending/deadline清空，无跨轮误请求；错误PTS/flag等既有门禁继续回归。

本轮不改UI/Android，不扩大队列、不放宽门限、不双通道重构；产品自测不等独立QA或实机修复验收。

## 实施与开发前后对照（已冻结，待QA）

按上述精确增量实施，仅session.py与test_network_transport.py产品/测试变更。网络全套41项通过、0跳过、44.091s，exit0；其中transport21项。命令：

```powershell
$env:PYTHONPATH='D:\CE-Connection\src'
$env:PYTHONDONTWRITEBYTECODE='1'
.venv/Scripts/python.exe -m unittest discover -s tests -p 'test_network*.py' -v
```

最终新增3个真实loopback TLS测试：

- `test_suppressed_backpressure_request_gets_full_response_window`：首CONFIG/IDR后4个P帧溢出3AU队列，在限频窗口内保留待发请求；收到真实backpressure请求后持续合法P/心跳，1.5秒再给合法IDR，新实现恢复，出队首帧IDR，pending/deadline清除。
- `test_recovery_retries_and_legal_traffic_do_not_extend_deadline`：同一路径不给IDR，实际请求后约2秒仍错误idr_deadline；至少一次重试且间隔约1秒，合法P/心跳不能续期，configs1、accepted4。测试停止临近预期关闭时继续写，避免未读测试数据干扰TLS ERROR收尾。
- `test_idr_before_deferred_request_cancels_pending_recovery`：PING/PONG作为处理屏障，确认限频pending且deadline尚未启动；自然IDR提前到达后清pending/deadline，越过限频边界无旧恢复请求。

旧版对照不覆盖磁盘候选：内存加载`git show HEAD:src/ce_connection/network/session.py`，先核SHA256为冻结旧值`3B75AE7077C401179749347C781C2A7749EB91D9273F2D64534D8254798FED0C`，用同一最终full-response-window测试运行。旧实现提前关闭，测试FAIL/ERROR；独立捕获tearDown前诊断确认`failure_point=idr_deadline/configs=1/frames_accepted=4/frames_received=88/rx_ping=83`，不是凭EOF推断原因。不同线程调度下EOF或ERROR14先到可不同，不以EOF类型为判据。初版回归未改产品时也已捕获ERROR14 timeout的明确断言失败；最终对照证明增加P/心跳未消除缺陷。新实现该用例通过，真实2秒无IDR负例也通过。

这一修复保护被限频的请求获得完整既有响应窗口，**不证明晚段实机的所有IDR恢复失败均由此解释**。实机已证PC背压，但没有该轮请求发出时刻/请求处理/后续IDR产出证据；UI消费与Android请求处理由各自开发负责，核心不越权修改。QA先独立运行回归/静态核对，再由经理安排同参数实机；成功判据是背压恢复到连续可解码画面且正常停止，单帧或没有异常日志不足验收。仍超时则保留新failure_point/进度/请求与产出时序，不继续增加期限。

冻结SHA256：

- session.py：`F16A3C13A079E361196C0EEAD4A70CC493BAB9CF0144CFEAB812F7F819EA6D0B`
- test_network_transport.py：`3D8FCDAA054290EB657AACAAD36BEA5FEBA766F70FB328E0AC1D7A03115ECD99`

开发进程已结束，临时TLS端点/测试身份由测试清理；未操作手机/ADB/窗口，未提交推送。本候选冻结供独立QA。
