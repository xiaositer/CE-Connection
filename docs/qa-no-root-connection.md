# 用户关闭 Root 后独立连接检查（2026-12-08）

## 最新复测：当前 USB 调试连接通过，投屏已关闭

本段优先于下方14:51历史失败记录。用户重新开启USB调试，最新说明该机目前须开启Root才能打开USB调试、暂不能绕过。本次只证明**当前已开启USB调试时可连接**，不能宣称“无Root实测通过”。Root状态依用户陈述；普通shell uid不代表全机无Root。

北京时间14:56:04重新枚举：唯一ADB设备序列号6723adef，状态device，product/model均NE2210；adb -d get-serialno精确匹配同一序列号。普通adb -d shell id返回uid=2000(shell)、context=u:r:shell:s0；getprop ro.product.model返回NE2210。未执行su、adb root或改系统设置。

### 全新会话证据与清理

启动前Win32_Process枚举无已有scrcpy会话，没有关闭其他程序。14:56:43创建本次官方scrcpy 5.0.1进程PID35088，实际路径D:\CE-Connection\tools\scrcpy\scrcpy.exe，实际标题CE-QA-USB-Reconnect-20261208-145643，命令参数：

```text
--serial=6723adef --max-size=1920 --max-fps=30 --video-bit-rate=8M --no-audio --window-title=CE-QA-USB-Reconnect-20261208-145643
```

新日志（非历史日志）为logs/qa-usb-reconnect-20261208-145643.stdout.log及同名.stderr.log。实际输出：

```text
INFO: ADB device found:
INFO:     -->   (usb)  6723adef                        device  NE2210
[server] INFO: Device: [OnePlus] OnePlus NE2210 (Android 13)
INFO: Renderer: direct3d11
INFO: Interop: d3d11va
INFO: Video decoding: d3d11va
INFO: Texture (D3D11VA): 864x1920
scrcpy-server: 1 file pushed, 0 skipped (733930 bytes)
```

运行约6秒后读取本进程窗口状态：标题精确匹配、Responding=True、HasExited=False。finally内重新核实路径和标题后CloseMainWindow返回True；无需强杀，等待后HasExited=True、退出码0，Get-Process核对本PID剩余数量0。**本次投屏已关闭，没有遗留本次窗口**。未kill全局ADB，也未触碰不相关进程。

| 分项 | 最新结果 | 限制 |
| --- | --- | --- |
| USB识别/已授权 | 通过 | 当前USB调试已开启 |
| 普通shell/型号 | 通过 | uid=2000(shell)，NE2210；非全机无Root证明 |
| 新服务与视频链路 | 通过（日志证据） | USB、Android13、D3D11VA、864×1920纹理 |
| 窗口响应与退出 | 通过 | 响应正常，优雅关闭退出0，无本PID残留 |
| 实机画面实际可见 | 未测/未由用户确认 | 不以日志或Responding推定视觉通过；按用户要求现已关闭，不为此重启 |
| 项目GUI端到端/输入/剪贴板/拖动 | 本轮未测 | 官方独立scrcpy不等于项目GUI；专项仍延期 |

本轮仅授权的连接/启动/关闭检查；未读手机正文或剪贴板、未发送按键文字、未改IME/驱动、未安装系统组件、未改产品、未提交推送Git。

## 以下为14:51历史记录（不代表最新连接状态）

## 实际结论

本轮尚不能通过ADB连接。北京时间14:51:07、14:51:45两次执行项目 tools/scrcpy/adb.exe devices -l，均只有 `List of devices attached`，设备列表为空；第一次 `adb -d get-serialno` 返回 `error: no devices found`。不能据此判定关闭Root是原因。

Windows即插即用枚举仍见 `OK / WPD / OnePlus 10 Pro`，但未见匹配ADB/Android的在场设备。WPD可见不等于ADB授权或调试连接可用；本轮无法重新核实NE2210身份、Android版本或普通shell权限。

## 分项状态

| 项目 | 状态 | 新证据及限制 |
| --- | --- | --- |
| USB ADB识别与授权 | 未通过连接检查 | 两次列表为空，不是unauthorized状态；不能判断授权是否仍保留 |
| 普通shell id/型号 | 阻塞 | adb -d shell id与adb -d shell getprop ro.product.model均返回no devices found、退出1；未获得实际uid/型号，未执行su或adb root |
| 当前scrcpy窗口 | 未发现 | Get-Process scrcpy与Win32_Process name=scrcpy.exe查询均无结果，无需关闭任何旧窗口 |
| 新服务/视频解码链路 | 阻塞、未启动 | 无USB设备，未启动scrcpy，无新服务或解码日志；不引用旧日志作为本轮通过证据 |
| 实机可见性 | 未测 | 本轮无新画面；未来启动成功仍需用户确认 |

## 边界及后续

Root已关闭仅引用用户陈述；即便未来shell id显示uid=2000，也只证明当前普通shell身份，不等于全机不存在Root。未读取手机正文/剪贴板、未注入文字/按键、未改IME/系统设置/驱动、未重启ADB服务器，未操作其他程序或删除在研文件。中文与拖动专项仍延期。

由总管向用户说明当前电脑能看见手机WPD，但ADB未连上；如需继续，可由用户确认数据线连接及手机USB调试是否仍开启，出现授权弹窗时允许此电脑。不得用升Root解决。QA未提交推送Git。
