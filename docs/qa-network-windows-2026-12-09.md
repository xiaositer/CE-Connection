# Windows新路线独立QA（2026-12-09）

## 2026-12-10最终本机复测：W01–W03及新身份JVM模拟均通过

本节覆盖下文旧“JVM固定路径阻塞”状态，历史失败保留。Windows独立网络26项（12.725秒）、UI9项（2.948秒）全部通过、零skip；对应冻结四文件哈希见紧接的回归节，执行后仍一致。W01–W03已关闭于该本机覆盖范围，不代表所有安全/性能风险穷尽。

Android新入口已静态复核并独立实跑，命令为项目现有check-jvm.ps1 -IdentityDirectory android/.tools/jvm-identity-qa-20261210-d11603f5e7be4f31a3a472f0de6a9fd4。执行前断言该路径不存在，由真实ensure_identity创建，未复制旧密钥、不更改旧目录权限。新入口仅允许android/.tools下jvm-identity-前缀直系子目录，拒绝symlink/junction；参数由PowerShell透传Python，未patch安全函数。

实际输出badpin: PASS及normal: PASS，整个命令退出0。生产M1Wire/M1Client/PinnedTls/AnnexB重新JVM编译后与真实WindowsNetworkSession在127.0.0.1:27189互通；覆盖错误pin拒绝、正常token/START/结构性IDR AU、跨心跳间隔后STOP及黄金头/JSON/AVCC/SPS检查。结构性NAL不是可解码手机屏幕，不能把它和UI离线真实H264测试相加成手机端到端。新私钥只保留在忽略测试目录，未输出内容。

本次模拟入口前后SHA256一致：check-jvm.ps1=47F0B7668ED3970AA859648830EC3A831C3B3F1928DBD1861F61F8572B954CED；simulate_m1.py=7B0C6D6F28559F61C69C5D0F5C56F446DC64D5312F49A1B109564443940CAE7F。原旧路径版本不再作为当前测试入口，但旧失败仍是有效历史。

**阶段判定：本轮指定的Windows安全修复及新身份生产JVM模拟本地门禁解除，可交总管评估首次v2实机安排。** 未安装手机、未绑定真实USB、不假设共享已打开。USB接口归属/可达、实际APK运行、MediaProjection同意/拒绝/撤销/锁屏、MediaCodec真实解码可见画面、旋转停止/重配对与稳定性均未验收；不自动批准有限控制或延期中文/拖动。v1继续冻结备用。本轮QA仅改报告，不改产品、不提交。

## 2026-12-10冻结修复独立复测：W01–W03已解除，JVM入口仍阻塞

**Windows本机W01–W03专项门禁解除（仅下表冻结版本及实际覆盖）。** 本轮独立网络26项全通过、0失败/错误/skip，12.725秒；UI相邻9项全通过、0失败/错误/skip，2.948秒，两命令退出0。不是引用此前开发26项或旧QA20/9记录。Android生产JVM新身份模拟仍有入口阻塞，故不能将全部v2本地互通前置或实机门禁表述为已完成。

执行命令为项目.venv python -m unittest discover -s tests -p 'test_network*.py' -v及'test_ui*.py'，PYTHONPATH=src、PYTHONDONTWRITEBYTECODE=1，UI设offscreen。只使用loopback/临时身份；未安装依赖或手机、未绑定真实USB、不改既有身份ACL、不操作ADB/v1。测试结束相应线程/socket由测试finally关闭，不留运行测试会话。

### 新版独立证据

- W01：已有目录额外Everyone读取权限被拒绝，未生成private.key、前后ACL相同；安全新身份可生成和复用；已有私钥增加Everyone读权限后，ensure_identity及NetworkSession.start_listening均拒绝，监听线程未启动，ACL未被静默修改。以上Windows ACL用例实际执行，未skip。允许主体仅当前用户/SYSTEM的安全检查不是被绕过。
- W02：未知字段顶层、嵌套数组/对象1e999/-1e999/1e10000均拒绝，合法1e100可保留；递归边界有新执行证据。
- W03：真实TCP连接保持打开、等待实际SSLSocket进入握手后调用close，连续3轮均在2.5秒断言内返回、worker退出、state=stopped；即时关闭与畸形握手两路径亦通过。没有像旧复现那样先关客户端再认定服务端关闭成功。
- 相邻网络20项及UI9项亦重新执行，涵盖真实loopback TLS/黄金报文/认证前拒绝/容量/STOP，以及mock UI、真实合成H264解码、代际reset/撤权清帧。尚不覆盖手机MediaCodec、真实USB、实际权限流程或所有恶意负载，不能外推安全全面审计或性能通过。

### 冻结哈希（运行前后核验一致）

| 文件 | SHA256 |
| --- | --- |
| src/ce_connection/network/certificates.py | 10394E791A0C69F993ADC8B32B848B29B03AC74D61780068DB9C5D78EEC638FC |
| src/ce_connection/network/wire.py | 93BB79648AD9B2B0608E76BCF40668CAE0993CE8D3452CF01AA56BC60386966F |
| src/ce_connection/network/session.py | E4EFD042E3A204AD0ABCFB6E5375A5EB5B9386B51A2418AFBCFFB6C581B65C81 |
| tests/test_network_regressions.py | DF1BF8604C15D825E1C3E8FA7A7D3246DD03B8744A9086C6F58478A2D8839845 |

### 尚需开发处理：JVM模拟新身份注入点

本轮静态核对android/tools/simulate_m1.py第14行固定ensure_identity(ROOT / 'android/.tools/simulation-identity')；run(mode)无身份参数，主入口只run('badpin')/run('normal')。android/tools/check-jvm.ps1第9行调用Python时也无身份路径参数。两文件当前哈希分别5906C19C0CD28804A3F5B2853D05E29771B1B12097CA65637E3FB1C6EC1EF08D和88AC6C2E2C918E094E33EBDDE0F6EE5626230DB81BE0CF7951F9A79EAC7172E9。

要求Android工程师仅改测试入口支持显式新专属身份目录，并由PowerShell入口透传。QA将提供不存在的新测试目录，真实ensure_identity建立安全权限；不得改旧目录ACL、删除旧身份、复用不安全目录、patch安全函数或以skip算通过。本轮没有重新运行固定旧目录必然重触的模拟；该项明确阻塞/未执行，不冒记badpin/normal通过。新入口交付后复核哈希再独立跑生产JVM互通。

v1已用户确认并冻结备用；APK静态身份验签证据仍按具体包哈希有效，但Android运行/跨端/USB实机仍未测。待JVM新身份互通及后续明确阶段完成，由总管协调首次v2手机安装。以下旧阻断/旧快照仅保留历史，不覆盖本节新版专项解除结论。

## 2026-12-10恢复：新版独立QA待交付范围

用户已确认v1成功及线缆原因，v1冻结备用；QA不再旧路线测试或换线。恢复v2，仅本机安全回归与JVM生产代码模拟，现阶段不安装手机、不绑定真实USB或对外监听、不改环境/产品。以下为静态准备，不是修复验收；此前20/9通过和W01–W03失败均保留历史。

当前代码已有ACL拒绝额外主体/目录或文件、JSON递归非finite检查、握手前发布实际SSLSocket等修改，也出现test_network_regressions.py。但交付说明仍是旧20项记录，尚未收到本轮最终修复冻结/自测交付，因此本轮未提前并行运行共享测试，也未关闭原阻断。

静态读取快照（非最终批准hash）：certificates.py=042923DE19499980729619C5216B44EEEF5B45003DE11970EBB61032EF65E6FA；wire.py=93BB79648AD9B2B0608E76BCF40668CAE0993CE8D3452CF01AA56BC60386966F；session.py=E4EFD042E3A204AD0ABCFB6E5375A5EB5B9386B51A2418AFBCFFB6C581B65C81。

正式交付后独立分列验证：W01已有目录Everyone额外权限拒绝且不静默改ACL、已有私钥额外权限拒绝生成与监听、新专属安全身份及复用；W02顶层/嵌套/数组的1e999/-1e999等非有限值拒绝，合法有限数保留；W03真实loopback未完成握手时在客户端仍连接条件下关闭，断言线程/连接有界释放并重复小次数覆盖竞态。不得引用旧测试通过替代新回归。按实际修改再运行相邻网络/UI回归，报告真实数量、失败及skip。

Android安装前包身份核验仍有效于此前固定APK哈希（F0A3...E3C7），不自动覆盖任何新包。JVM模拟原曾因旧身份目录ACL拒绝阻塞；核心修复明确交付后使用新专属测试身份重跑，不改既有身份ACL/不关闭安全校验，不修改生产代码。当前simulate_m1.py哈希5906C19C0CD28804A3F5B2853D05E29771B1B12097CA65637E3FB1C6EC1EF08D，其固定旧simulation-identity路径尚需在QA隔离夹具/可注入路径中明确处理，不能擅用旧不安全目录。

仍阻断：W01–W03独立新版回归未完成、生产Android模拟尚未恢复通过、新USB实机/MediaProjection与真实端到端未验收。只在本机阻断解除后由总管安排v2首次手机安装与网络测试；不把用户v1成功确认扩大为v2通过。

## 结论

独立复测网络20项、UI9项全部通过且零跳过，但补充负例复现私钥ACL泄漏风险，**不能将当前Windows实现视为安全可用阶段验收通过**。可保存明确标注缺陷的WIP源码/测试快照；安全缺陷处理后需按修改范围复测，再决定可用阶段提交。Android实际编译/APK、双端协议互通、USB网络和手机授权/可见画面本轮均未验收。旧ADB失败和延期中文/拖动不在本次测试中恢复。

## 独立运行结果（不引用开发自测代替）

项目.venv、PYTHONPATH=D:\CE-Connection\src、PYTHONDONTWRITEBYTECODE=1，UI另设QT_QPA_PLATFORM=offscreen。使用已有依赖，不安装、不改产品/索引、不操作手机、ADB、共享、路由、防火墙。不触碰Android工具链；只在loopback监听，临时证书位于.runtime随机目录，测试结束清理。

| 独立命令 | 结果 | 覆盖 |
| --- | --- | --- |
| python -m unittest discover -s tests -p 'test_network*.py' -v | 20通过，0失败/错误/skip，0.416s，退出0 | pin字节比较、token一次消费/过期/失败次数/并发、真实loopback TLS、拆分hello、认证前视频拒绝、M1控制拒绝、发布黄金报文逐字节、JSON/头限长、配置/结构性NAL/STOP、事件容量与帧队列恢复 |
| python -m unittest discover -s tests -p 'test_ui*.py' -v | 9通过，0失败/错误/skip，2.829s，退出0 | 4项网络UI/解码＋5项旧UI；真实libx264编码128×72样例经PyAV→QImage/QPixmap、代际reset/等待IDR/恢复、撤权清帧、3次空闲解码线程关闭、配对码清除和停止 |

开发记录20/9与本次实跑数量一致，但结果分别记账。网络测试的NAL夹具是结构性字节，不可解码为实际手机画面；UI用真正压缩视频但后端I/O为mock，两者没有合成为真实TLS到GUI端到端。pin负例仅测试模拟客户端显式比较，不证明Android生产pin/有效期实现；黄金匹配不证明Android实现一致。

## 补充缺陷与门禁

### W01 私钥继承额外读取ACL：P1，安全验收阻断

在.runtime临时专属目录中创建identity子目录，给该子目录显式Everyone:(OI)(CI)R，然后调用真实ensure_identity。没有真实用户密钥；未输出密钥正文。icacls检查生成private.key实际结果：

```text
NT AUTHORITY\SYSTEM:(I)(F)
当前用户:(I)(F)
Everyone:(I)(R)
```

certificates.py调用/inheritance:r及/grant:r只移除继承和替换指定主体权限，不清除目录原有额外显式ACE；新私钥继承该Everyone读取。新目录安全不能保证传入已有目录安全；文档已提示风险，但生成接口仍会返回成功、UI可使用该密钥。要求开发在生成/使用私钥前拒绝或安全处理多余授权，并核对文件实际ACL（包括已有身份文件），不要只依据icacls执行成功。总管交回开发；QA不修产品。可复现步骤：临时目录→icacls目录/grant *S-1-1-0:(OI)(CI)R→ensure_identity→icacls private.key。最后TemporaryDirectory清理成功。

### W02 严格JSON非有限数绕过：P2，协议一致性缺口

独立调用decode_json(b'{"unknown":1e999}')返回{'unknown': inf}而非拒绝。parse_constant只拦NaN/Infinity字面量，未拦指数溢出形成的非有限float；未知key虽可忽略仍须满足严格JSON值约束。应递归拒绝非有限number并加负例。M1动作字段为严格integer且控制被拒绝，目前未证明由此可执行控制，不夸大为已注入漏洞。

### W03 未完成TLS握手时关闭：P2，关闭失败路径/限制

真实loopback监听后只建TCP不发TLS hello，等待0.15秒调用close()，3.015秒抛NetworkError('close_timeout')，此时worker仍活。关闭测试客户端raw后再次close，worker_alive=False。原因静态路径：wrap_socket握手期间self._socket仍指向已被SSL包装接管的raw对象，关闭它未及时中断正在握手的SSL socket。现API明确允许close_timeout，故不是“函数永不返回”或吞错；但不能声称所有网络线程在首次3秒内已释放。要求开发补可中断握手或明确可靠重试/回收证据，UI超时应保留窗口等待，不能误报资源释放。测试结束已清理，没有遗留loopback线程/连接。

## 重点审查判定及未测限制

认证前只允许HELLO/AUTH的接收头检查、token错误拒绝、M1控制不接收、逐类型长度上限及128事件容量已有独立执行证据。帧队列背压测试直接调用内部处理，并非真实高码率慢端；未测洪泛公平性、全部5秒半帧边界、2秒写阻塞、6秒心跳、长时内存曲线。stop优先标志存在，正常认证后STOP流转通过；手机STOPPED资源布尔与实际设备释放未能证明。撤权及停止UI清图、reset epoch防迟到输出的路径已静态核对及部分mock覆盖，尚无真实TLS事件与GUI组合验证。

解码器只验证小尺寸本地样例；尚未测真实MediaCodec码流、旋转0/90/180/270、1280/30性能、畸形SPS导致原生解码阻塞/分配，以及线程超时退出再试。Python线程不能强制终止原生decode；该风险不由9项通过解除。绑定具体IPv4仅证明具体地址监听，不自动证明所选接口是手机USB共享。TLS服务端不能代Android证明用户核对pin。证书期限生成/私钥匹配、轮换与错误证书等未完整独立覆盖。

## 文件范围与SHA256

以下是本轮执行后读取的候选快照。当前仅可作为带上述缺陷的WIP阶段源码/测试提交依据，**不是无条件功能验收文件名单**；总管提交前复核哈希，变动需重新评估。UI部分本机mock/解码覆盖通过，可独立保存，但依赖后端安全修复才可面向真实配对。Android文件/工具、私钥/证书/缓存/日志不属于此清单，QA不提交推送。

| 文件 | SHA256 |
| --- | --- |
| src/ce_connection/network/__init__.py | 128D4E79B373B1CE0CF5BA9533D925D6344FFBB77B96F6891F82D6E967EE3DF9 |
| src/ce_connection/network/certificates.py | 74EDCCB39268813826710B82FE337538332FED36610540958EA899B5E627A10D |
| src/ce_connection/network/security.py | 5B8BE80077B6CFD7E3EEFCCAE02B78616E58E6C18E973CCFB34B4307B8179E20 |
| src/ce_connection/network/session.py | 268974EF45BB9027E8157D08DF9898AAED3000EF4C627A3A69D476686B19D131 |
| src/ce_connection/network/wire.py | 120A80A7F0854CDBA4799A410C63E3DF15FC3BF3EDDA9994A5CBDD0574D7FCB0 |
| src/ce_connection/ui/decoder.py | 3FB8521F66525DCEE2EC833CE3185CBFC3989657000D839091AFAC321D2772F2 |
| src/ce_connection/ui/network_view.py | 1552855B26EC6C31140BC1A2B3253776CEF66866CD48ABE61467638668F4FEDA |
| src/ce_connection/ui/routes.py | 9CD197B03437899A88CCCB851F3D3033DD926C6F2F71AB5E945D15FD70266EC9 |
| src/ce_connection/ui/window.py | 52A847C658E154711D443A59266E68D6569C5358706E71536E570B2B04206B41 |
| tests/test_network_security.py | 244BE2D40AC63F89104443793D98F914A54F0CC525C280D91381EFE1DEFEC51F |
| tests/test_network_transport.py | 9D04876810025BD84D21DD69ACC77C7438F9842BF814920DBACFACD48F85C2FC |
| tests/test_ui_network.py | 5E42F097AB8DA3E12BBA13AF14E110247FF58BE9FF07E4333ADE1014E073D317 |
| requirements.txt | 3E60DD5315DE7BEA41C02411CDED653B39FB724380432579728D813EA2A9671C |
| docs/protocol-v2.md | DE5374AE34089B6FFA8FF3D69762E524C7EDA5A77709E3BE0320D18B7B30D274 |
| docs/protocol-v2-golden.json | 16EEF74B5655911C8410A35FD811E70FD2D5DF2E6FC40FEA7A42615FBFF7DD5C |
| docs/network-implementation.md | 70D21F798D345150F24DFDC9841815407A3C62F81C74F6CF3CE093FB04D0649C |
| docs/ui-notes.md | 16DDDEA518908F156DEB4E62E9F857015CA6FA1C080A8F4FD1E08931BE1BC335 |

补充测试通过stdin临时Python执行：JSON溢出、临时目录ACL、真实TCP半握手close负例；非产品代码修改，命令输出保留于本聊天工具记录。没有为修复添加或修改开发测试。下一步由总管将W01–03交开发，按实际修改安排有界独立复测；AndroidAPK与跨端/USB实机仍须另行交付与验收。
