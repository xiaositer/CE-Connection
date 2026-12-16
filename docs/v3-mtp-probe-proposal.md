# v3 MTP 原生 WinUSB 核验提案

本机 wpdmtp.inf 第 363 行声明 WinUsb 下层，第 342 行在 PTP.AutoPlayRegistration 中列出 6ac27878…，不能由此推断用户态可直接调用 WinUSB。现有 aoa/usb.py 的 libusb 只读 0xc0/51 失败也不足以判定手机不支持 AOA。

仅接受明确提供的 USB 根实例 22d9:2764。用配置管理器验证当前 WPD、WUDFWpdMtp、USBROOT 下直连 USB(1)，按实例只查 QA 已确认的四个接口类（USB、WPD、影像及 f33fdc04…）的启用路径。每次打开前复核，拒绝歧义。仅输出 GUID、阶段和错误码，不输出序列号或路径。

默认只以 OPEN_EXISTING、共享读写和重叠 I/O 打开并调用 WinUsb_Initialize，随后依次释放。仅显式 --get-protocol 且初始化成功后才允许一次只读 GET_PROTOCOL，固定 0xc0/51、零 value/index、两字节小端。无重试、无切换、无驱动或注册表变动。同步调用耗时由系统决定。初始化成功不代表控制传输可用，版本 1 或 2 也不代表切换或投屏通过。
