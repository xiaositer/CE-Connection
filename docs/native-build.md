# scrcpy 原生输入调查构建（2026-12-08）

## 用户决定延期：已停止

以下构建及复测步骤仅为历史记录，不再执行。便携工具链与签名依赖已在项目忽略目录安装，原生构建运行到产物/测试阶段；用户取消时已核实并关闭该目录内本次专项进程，未把构建当作功能验收。所有下载、缓存、源码、补丁与已有产物保留，未替换官方scrcpy。原生事件轨迹尚未在手机完成，拖动问题仍为本期已知限制。中文/剪贴板专项产品入口已隔离，详见input-investigation.md最终收尾。

## 范围与状态

仅提交 `patches/scrcpy-5.0.1-input-capture.patch` 和本说明；源码、便携工具链、缓存及产物均在已忽略 `tools/downloads/scrcpy-input-fix/`。不全局安装、不改系统PATH、不替换 `tools/scrcpy/`。补丁目前是 **CE_TRACE r1 事件追踪**，不改变输入行为，不能称为修复。

官方源码：https://github.com/Genymobile/scrcpy/archive/refs/tags/v5.0.1.zip

下载归档SHA256：`79CD9D6EAF874F41CBFF081014DDC15A4E4A3E156C7B338DD199B3BCB701302D`。校验值是本地记录，不冒充上游发布签名。

便携基础包：https://repo.msys2.org/distrib/x86_64/msys2-base-x86_64-20261120.tar.xz

本地SHA256：`BD267F65E3656706D5E3B27D4F7D6C498E8EE3A54FCC3BE200B7079BFC01F74A`。官方目录提供.sig，没有.sha256；从官方HTTPS下载，初始化官方pacman密钥环，依赖包保持签名检查。未将本地哈希声称为独立真实性验证。

## 已执行准备

归档解压为 `scrcpy-5.0.1/` 与 `msys64/`。MSYS2首次设置文件和密钥环均建立在该根目录。shell报告 `CE_LOCAL_ROOT=D:\CE-Connection\tools\downloads\scrcpy-input-fix\msys64\`。

依赖名称大小写纠正：sdl3为小写。当前mingw64库不提供libusb，SDK鼠标与UHID控制不依赖USB/OTG客户端库，因此本轮 `-Dusb=false`，不声称AOA/OTG测试通过。pacman解析124包，下载263.86MiB，安装1752.92MiB；正在本地准备gcc、meson、ninja、pkgconf、sdl3、ffmpeg及签名依赖。

## 重现命令

以下环境变量只设在当前子进程会话，不用setx：

```powershell
$env:MSYSTEM='MINGW64'
$env:CHERE_INVOKING='1'
$env:MSYS2_PATH_TYPE='minimal'
& 'D:\CE-Connection\tools\downloads\scrcpy-input-fix\msys64\usr\bin\bash.exe' -lc 'pacman -S --noconfirm --needed mingw-w64-x86_64-gcc mingw-w64-x86_64-meson mingw-w64-x86_64-ninja mingw-w64-x86_64-pkgconf mingw-w64-x86_64-sdl3 mingw-w64-x86_64-ffmpeg'
```

在本地MSYS2 MinGW shell中（从归档原文应用补丁一次；现工作目录已应用）：

```bash
cd /d/CE-Connection/tools/downloads/scrcpy-input-fix/scrcpy-5.0.1
meson setup ../build-trace --buildtype=debug -Dcompile_server=false -Dportable=true -Dusb=false
ninja -C ../build-trace
meson test -C ../build-trace --print-errorlogs
```

不要盲目执行release脚本（包含清理及额外下载）。运行时通过当前进程PATH引用本地 `msys64/mingw64/bin` 依赖，ADB和SCRCPY_SERVER_PATH分别绑定现有官方5.0.1 adb.exe、scrcpy-server；无需重新构建server。客户端启动使用明确标题 `CE-native-trace-r1`，`CE_INPUT_TRACE=1`。先在不接手机条件下执行 `--version` 和上游单元测试，再协调独占手机窗口，不能在QA或用户另一个窗口仍活跃时启动第二个控制会话。

## 追踪内容及验收限制

input_manager入口：时间戳、SDL motion/button/window enter/leave/focus事件、窗口坐标、SDL event按钮位、内部按钮位、global鼠标按钮位、窗口flags。mouse_sdk：送入控制队列前Android motion/click action、坐标与buttons。没有键值、文字、剪贴板或页面正文。跟踪会增加日志开销，性能对照必须同工具链、同依赖、同参数，分别trace关闭与开启，不把新SDL/FFmpeg依赖变化误认为补丁效果。

日志是队列前证据，不保证Android收到；若需确认服务端丢弃坐标/事件，下一步仅添加对应坐标/action的server侧日志，再单独批准该范围。不基于主观桌面偏移直接补UP。

完整路径：按住窗口内快速拖动→一直按住移出窗口→快速移回→内释放；另测外释放再移回、出窗后失焦。每条10次，核对DOWN/MOVE/UP生命周期、内部与global状态及坐标范围。实际重放仍需目标机安全页面与独占窗口协调。当前不将源码编译或日志启动作为用户功能验收。
