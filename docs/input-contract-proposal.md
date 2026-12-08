# 输入接口增量提案（2026-12-08）

新增独立可选模块 `ce_connection.core.text_input`，不改变冻结UI或既有导出：

```python
paste_text(text: str, *, title: str, pid: int, executable: Path, backend=None) -> None
```

版本text-input-20261208-r1。仅Windows；主动将调用者文本写入PC剪贴板并触发指定scrcpy窗口的MOD+v，不读取原剪贴板。会覆盖原剪贴板且无法无读取恢复；调用者需告知用户。返回仅代表请求已发出，无手机交付ACK，禁止据此显示“输入成功”。核对title/PID/可执行文件路径及前台焦点；不发送Enter。未实机验证，不能视为已解决中文直接IME输入。

仅在 MirrorOptions 尾部追加两个有默认值字段，不改变既有位置参数、函数签名和导出：

```python
keyboard_mode: str = "sdk"  # 仅 sdk / uhid
clipboard_autosync: bool = False
```

命令明确追加 `--keyboard=<mode>`；clipboard_autosync=False 追加 `--no-clipboard-autosync`。关闭自动同步避免读取用户手机剪贴板；用户仍可在 scrcpy 中主动按 Alt+v（MOD+v）将自己准备的文本粘贴到手机。禁止 legacy-paste（中文转按键会失败）。保留 SDK 默认避免未经用户确认把 UHID 当成中文修复。

UI 可后续显示 SDK/UHID 选择与中文粘贴说明；本轮不修改 UI 文件。中文粘贴需目标应用允许粘贴，不承诺密码框或定制编辑器。该能力依赖 scrcpy 5.0.1 原生控制协议，不用 adb input text、不装 APK、不改默认 IME。
