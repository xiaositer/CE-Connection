# v3 AOA MI00 Windows 驱动准备方案（2026-12-11，只读研究）

建议先由经理安排一次**仅MI00的Windows内置WinUSB手动绑定 + 该实例专属接口GUID**。它有Microsoft官方步骤，无需第三方安装器或改Android包，但仍是需管理员执行的系统设备配置，当前尚未执行，不能称已解决。

## 已知目标与前提

QA保存的`logs/v3-qa-20261211-runtime/accessory-interface-problem.json`显示：MI00硬件ID=`USB\VID_18D1&PID_2D01&MI_00`（另有REV_0510变体），ProblemCode=28、DriverInfPath为空；compatible IDs为ff/ff/00类匹配，没有显示`USB\MS_COMP_WINUSB`。故目前不能依赖自动WinUSB匹配。Microsoft说明自动匹配依赖设备报告WINUSB OS descriptor；普通vendor class并不等于已满足该条件。[WinUSB device](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/automatic-installation-of-winusb)

经理另确认MI01 ADB与父Composite正常。目标必须同时核对**当前实例ID、MI_00、18d1:2d01与原物理端口**；不凭友好名选择，不触碰MI01、USB Composite父节点、USB Hub、OEM模式MTP。暂停v3 worker/其他USB占用，准备管理员/UAC权限。下述操作均为待执行方案，不是本轮执行记录。

## 优先方案：内置WinUSB

Microsoft正式支持：设备管理器→目标MI00→更新驱动→浏览我的电脑→让我从列表选取→“通用串行总线设备（Universal Serial Bus devices）”→“WinUSB Device”。若该类或型号不存在，停止，不改选ADB或父设备。使用系统自带Microsoft签名winusb.inf/winusb.sys，无需另造INF或安装根证书。但此路径**不会自动给应用添加设备接口GUID**。[Microsoft安装说明](https://learn.microsoft.com/en-us/windows-hardware/drivers/usbcon/winusb-installation)

因此，reviewable执行清单是：

1. 记录MI00完整实例ID、ProblemCode、Service、INF、Provider、LocationPaths；备份其`Device Parameters`中既有`DeviceInterfaceGUIDs`/`DeviceInterfaceGUID`值及是否原本不存在。不要导出/修改整个USB树。
2. 仅在上述MI00节点按官方向导绑定系统WinUSB。完成后确认该节点Service=WinUSB、ProblemCode=0、驱动发布者/签名来自Microsoft；MI01和父节点绑定不变。
3. 仍只针对该MI00的实际实例键：`HKLM\SYSTEM\CurrentControlSet\Enum\USB\<实际VID/PID/MI_00键>\<实际实例后缀>\Device Parameters`，登记本项目专属`DeviceInterfaceGUIDs`，类型REG_MULTI_SZ。建议评审值`{A6C65F88-2AE2-4A50-8E82-8621075B73F5}`，非secret、非协议字段；已有值时保留并追加，不覆盖。它是**接口GUID**，不是USBDevice安装类GUID `{88BAE032-5A81-49f0-BC3D-A4FF138216D6}`。
4. 若键写入被拒绝，停止并报告；不夺取Enum树所有权、不放宽ACL、不改系统策略。该环境应改走受信任的签名INF包，而非绕过权限。
5. 按官方要求由QA协调拔插同一物理端口。重枚举可能退出AOA，需恢复同一测试流程；不要在本研究中擅自切换设备。换端口可能需重新准备该实例。

libusb明确要求复合设备接口具有Device Interface GUID才能正确枚举。因此只看到WinUSB服务或黄色叹号消失，不等于libusb已能打开MI00；后续由QA验证唯一拓扑、接口0、bulk IN/OUT、claim及TLS，不能扩大到全设备驱动替换。[libusb Windows：复合接口GUID要求与WinUSB限制](https://github.com/libusb/libusb/wiki/Windows#known-restrictions)

## Google驱动与INF备选边界

项目既有`android/.tools/android-sdk/extras`目录不存在；已读QA旧OEM模式驱动记录为Microsoft的wpdmtp.inf、winusb.inf、usb.inf，没有可据以证明“已有Google包覆盖AOA MI00”的证据。Google官方USB驱动页面面向Google设备ADB，不能以MI01 ADB正常推断MI00兼容。[Google USB Driver](https://developer.android.com/studio/run/win-usb)

只读核对AOSP公开`android_winusb.inf`（页面blob=`dcf4c287c9b934bbd5114474adf3c736f769f58a`，该文件DriverVer仍2014/11.0）：其x86/x64型号表没有18d1:2d01的MI00条目；这是该公开源文件的事实，**不代表已审查所有版本Google签名ZIP或当前Windows Driver Store**。本轮没有下载ZIP，也没有修改INF硬件ID后强装。[AOSP公开INF源码](https://android.googlesource.com/platform/development/+/refs/heads/main/host/windows/usb/android_winusb.inf)

若内置向导缺失或GUID写入不允许，产品化备选是合法受信任签名的专用INF/CAT：仅匹配`USB\VID_18D1&PID_2D01&MI_00`，Include/Needs使用系统winusb.inf并声明独立接口GUID；不匹配无MI的整个2d01父设备，也不匹配MI01。需另审平台架构、CAT信任链、包完整性及分发来源。修改现有已签INF会改变包完整性，不能沿用原CAT声称签名仍有效。Windows驱动包签名用于身份和完整性验证；本轮不生成测试根、不禁签名、不用未知Zadig程序、全局filter或usbdk替代。[Microsoft驱动签名](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/driver-signing)

## 回滚与验收边界

先停止v3并协调拔线；只恢复MI00所新增GUID值到备份（若原本无该值则只移除新值），不删其他实例或USB树。原MI00没有驱动，不能承诺“回退驱动”按钮可用；在设备管理器显示隐藏设备，按完整实例ID定位仅该MI00卸载设备，**不勾删除驱动包**。不删除系统winusb.inf/winusb.sys、MI01驱动或父usbccgp。Microsoft说明删除设备节点与删除驱动包不同，PnP重枚举可能自动重装，因此这一步不能保证永久回到Problem28；若要求精确恢复为无驱动，须另审仅本实例null-driver方案，不临时调用全局删除命令。[卸载设备与驱动包的区别](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/how-devices-and-driver-packages-are-uninstalled)

不要用`pnputil /delete-driver ... /uninstall /force`做本方案回滚：它是包级操作，可影响其他使用者；`/add-driver ... /install`也可作用于所有匹配设备。若后来单独引入专用OEM包，只有确认没有其他设备使用、确有该包备份且经理另行评审，才考虑包级清理；本研究不执行这些命令。[PnPUtil作用范围](https://learn.microsoft.com/en-us/windows-hardware/drivers/devtest/pnputil-command-syntax)

验收分两层：驱动准备=仅MI00无错误、Microsoft WinUSB及专属接口GUID可见、MI01/Composite不变；v3可用=QA实际能枚举/claim/TLS并继续采集。第一层不等于第二层，也不证明吞吐或反控通过。当前未知：本机向导是否列出WinUSB、实例键可写性、准备后libusb实际枚举以及拔插后AOA生命周期，均待经理安排。Android源码、APK、版本、签名与hash保持冻结，未构建、下载、安装或操作设备。
