# 2026-12-14 USB 打开失败后独立 QA 复核

用户点击后截图为 USB 打开阶段断开。此前离屏 QA 在 bus 1、ports (13,) 看到 OnePlus 10 Pro 22d9:2765。此次只读 SetupAPI 与 libusb 均确认当前同端口为 18d1:2d01，Android Accessory Interface，driver_status=missing。OEM 模式已切换到 AOA，不能把该提示直接视为拔线或二维码算法异常。

- 当前 MI00 的 LastArrivalDate 为 2026-12-14 10:41:21，FirstInstallDate 为 12-11 14:49:35。Kernel-PnP/Configuration 最近记录中相关配置事件是 12-11，未取得此次独立配置事件或请求级日志。不能还原截图发生瞬间抛错的确切代码行。
- 父设备 usbccgp、MI01 ADB Interface WINUSB/winusb.inf 均问题码 0，无 adb 进程。MI00 名称 Android Accessory Interface，硬件 ID USB\VID_18D1&PID_2D01&MI_00，问题码 28，Service 与 INF 为空。
- pnputil /enum-devices 针对该实例带 /drivers /interfaces 显示 CM_PROB_FAILED_INSTALL、0xC0000490，未列出匹配驱动或设备接口。实例 Device Parameters 中 DeviceInterfaceGUIDs、DeviceInterfaceGUID 均无值。未发现本机可直接匹配的签名包，不能据此排除系统 WinUSB 可手动绑定。
- 当前明确阻塞为配件数据接口未绑定驱动。现有线支持本次枚举与模式切换，尚不能判定持续传输稳定性。仅凭本次快照不能确定弹出断开错误是否另涉及旧句柄失效。

未发 51/52/53，未操作窗口、ADB、驱动或注册表写入，未验证 claim、TLS、扫码和视频。本次只读检查时工作区已有后续开发变化，结果不作新错误处理逻辑的验收。
