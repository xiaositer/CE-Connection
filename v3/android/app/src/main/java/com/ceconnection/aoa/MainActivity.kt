package com.ceconnection.aoa

import android.Manifest
import android.app.*
import android.content.*
import android.content.pm.PackageManager
import android.hardware.usb.*
import android.media.projection.MediaProjectionManager
import android.os.*
import android.view.WindowManager
import android.widget.*
import java.util.UUID

/** No saved credentials, network addresses, auto-shared screen or implicit control consent. */
class MainActivity : Activity() {
    private lateinit var text: TextView
    private lateinit var diagnostics: TextView
    @Volatile private var previousExit = "查询中"
    private lateinit var usb: UsbManager
    private val main = Handler(Looper.getMainLooper())
    private var pairing: Pairing? = null
    private var candidate: UsbAccessory? = null
    private var connected: UsbAccessory? = null
    private var client: AoaClient? = null
    private var scanning = false
    private val projectionPrompt = ProjectionPrompt<AoaClient>()
    private var pendingGrant: Pair<AoaClient, Intent>? = null
    private var scannedPairing = false
    private var captureStarting = false
    private var foreground = false
    private var permissionPending = false
    private var dialog: AlertDialog? = null
    private var controlPrompt: AlertDialog? = null
    private var controlTicket: Any? = null
    private var controlOwner: AoaClient? = null
    private var controlDeadline = 0L
    private val controlTimeout = Runnable { checkRequest() }

    private fun clearRequest() {
        val ticket = controlTicket ?: return
        main.removeCallbacks(controlTimeout)
        controlTicket = null
        controlOwner?.control(false, "denied", ticket)
        controlOwner = null
        controlPrompt?.dismiss()
        controlPrompt = null
    }

    private fun checkRequest() {
        val ticket = controlTicket ?: return
        val c = controlOwner ?: return
        fun valid() = !isFinishing && !isDestroyed && client === c &&
            ActiveConnection.client === c && c.awaitingControl(ticket) &&
            SystemClock.elapsedRealtime() < controlDeadline &&
            !getSystemService(KeyguardManager::class.java).isKeyguardLocked &&
            getSystemService(PowerManager::class.java).isInteractive
        if (!valid()) { clearRequest(); return }
        if (!foreground || controlPrompt != null) return
        fun eligible() = foreground && valid() && controlTicket === ticket
        val touch = c.touchMode
        controlPrompt = AlertDialog.Builder(this).setTitle(if (touch) "允许外接触控实验模式？" else "允许本次电脑控制？")
        .setMessage(if (touch) "允许已配对电脑通过 USB 模拟单指触控和键盘。触控可能落在其他应用，请用手机手指确认。锁屏、停止或断开后结束。"
            else "允许这次已配对连接通过 USB 键盘和鼠标操作手机。锁屏、停止或断开后结束。")
        .setNegativeButton("拒绝") { _, _ -> c.control(false, "denied", ticket) }
        .setOnCancelListener { c.control(false, "denied", ticket) }
        .setPositiveButton("本次允许", null).show()
        val dialog = checkNotNull(controlPrompt)
        var fingerId = -1
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnTouchListener { button, event ->
            val clean = internalFinger(event) && event.x >= 0 && event.x < button.width &&
                event.y >= 0 && event.y < button.height && dialog.window?.decorView?.hasWindowFocus() == true
            when {
                !clean || event.actionMasked == android.view.MotionEvent.ACTION_CANCEL -> fingerId = -1
                event.actionMasked == android.view.MotionEvent.ACTION_DOWN -> fingerId = event.deviceId
                event.actionMasked == android.view.MotionEvent.ACTION_UP && fingerId == event.deviceId -> {
                    fingerId = -1
                    val grant = eligible() && controlPrompt === dialog
                    c.control(grant, if (grant) "user" else "denied", ticket)
                    dialog.dismiss()
                }
            }
            true
        }
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener { /* Touch-only consent. */ }
        dialog.setOnDismissListener {
            if (controlTicket === ticket) clearRequest()
        }
    }

    private val usbPermission = "com.ceconnection.aoa.USB_PERMISSION"
    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) {
            if (intent?.action == usbPermission) {
                permissionPending = false
                val a = intent.getParcelableExtra(UsbManager.EXTRA_ACCESSORY, UsbAccessory::class.java)
                if (a != null && a == candidate && usb.hasPermission(a) && intent.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false) && !isFinishing && !isDestroyed) open(a)
                else { clearPairing(); show("USB 配件授权未完成，请重新扫码") }
            } else if (intent?.action == UsbManager.ACTION_USB_ACCESSORY_DETACHED) {
                val a = intent.getParcelableExtra(UsbManager.EXTRA_ACCESSORY, UsbAccessory::class.java)
                if (a == candidate || a == connected) end("USB 已拔出，本次授权结束")
            }
        }
    }
    private val expiry = object : Runnable {
        override fun run() {
            val p = pairing
            checkRequest()
            if (foreground) diagnostics.text = "最近采集：${ExitHistory.latest(this@MainActivity)}\n" +
                "上次进程退出：$previousExit（可能与采集无关）\n" +
                "键鼠控制：" + (if (client?.controlActive == true) "已开启，电脑按 F8 退出" else "未开启") + "\n" +
                (client ?: ActiveConnection.client)?.summary().orEmpty()
            if (p != null && !p.validNow()) { dialog?.dismiss(); dialog = null; clearPairing(); show("二维码已过期，请在电脑刷新") }
            main.postDelayed(this, 1000)
        }
    }
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        projectionPrompt.restoreCode(savedInstanceState?.getInt("lastRequest") ?: 100)
        Thread({ previousExit = ExitHistory.previousProcess(applicationContext) }, "ce-exit-check").start()
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        usb = getSystemService(UsbManager::class.java)
        val layout = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(28, 28, 28, 28) }
        layout.addView(TextView(this).apply { text = "CE v3 AOA · ${packageManager.getPackageInfo(packageName, 0).versionName}\nUSB 配件连接，无需 IP。每次共享都需系统授权。" })
        text = TextView(this); layout.addView(text)
        fun button(label: String, action: () -> Unit) { layout.addView(Button(this).apply { text = label; setOnClickListener { action() } }) }
        button("扫码连接并申请投屏") {
            if (client?.isClosed == false) { show("请先停止当前连接"); return@button }
            clearPairing()
            if (checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) scan()
            else requestPermissions(arrayOf(Manifest.permission.CAMERA), 10)
        }
        button("高级手动配置") { manual() }
        button("手动申请屏幕共享") { requestProjection(manual = true) }
        button("关闭本次控制") { client?.control(false, "user"); show("已关闭本次控制") }
        button("键鼠 / 触控自动测试") {
            val current = client
            if (foreground && current === ActiveConnection.client && current?.controlActive == true) {
                if (current.supportsAuto(current.activeGrant())) startActivity(Intent(this, HidCheckActivity::class.java))
                else show("请使用桌面 2116 或更新版本，并授权键盘和鼠标")
            } else show("请先在电脑勾选键鼠控制，在手机允许并保持投屏窗口聚焦")
        }
        button("外接触控手动诊断") {
            val current = client
            if (foreground && current === ActiveConnection.client && current?.controlActive == true && current.touchMode)
                startActivity(Intent(this, HidCheckActivity::class.java).putExtra("manualDiagnostic", true))
            else show("请先在电脑选择外接触控实验模式并在手机授权")
        }
        button("停止并断开") { end("已停止，需重新配对") }
        button("打开清晰度测试图") {
            val owner = client
            if (foreground && captureStarting && owner === ActiveConnection.client && owner?.isStreaming == true) {
                startActivity(Intent(this, QualityChartActivity::class.java))
            } else show("请在投屏开始后打开测试图")
        }
        layout.addView(TextView(this).apply { text = "扫码仅离线解析。相机拒绝时可粘贴电脑提供的配对 JSON；不打开其中的链接。反控还需手机明确许可，中文任意文本不支持。" })
        diagnostics = TextView(this)
        layout.addView(diagnostics)
        setContentView(ScrollView(this).apply { addView(layout) })
        registerReceiver(receiver, IntentFilter().apply { addAction(usbPermission); addAction(UsbManager.ACTION_USB_ACCESSORY_DETACHED) }, RECEIVER_NOT_EXPORTED)
        main.post(expiry)
        show("请在电脑选择 USB 设备并显示 AOA 配对码，然后扫码")
    }
    private fun show(value: String) { if (!isDestroyed) text.text = value }
    private fun clearPairing() { pairing?.clear(); pairing = null; candidate = null; scannedPairing = false }
    private fun requestProjection(manual: Boolean = false) {
        val c = client
        if (c == null || !c.canAuthorize) {
            if (manual) show("请先扫码连接，等待电脑的投屏请求")
            return
        }
        val eligible = foreground && !isFinishing && !isDestroyed && !captureStarting &&
            c === ActiveConnection.client && !getSystemService(KeyguardManager::class.java).isKeyguardLocked &&
            getSystemService(PowerManager::class.java).isInteractive
        if (!projectionPrompt.begin(c, eligible, manual)) return
        try { startActivityForResult(getSystemService(MediaProjectionManager::class.java).createScreenCaptureIntent(), projectionPrompt.requestCode) }
        catch (_: Exception) {
            projectionPrompt.cancel()
            show("无法打开系统授权，请手动申请屏幕共享或停止连接")
        }
    }
    private fun scan() { scanning = true; startActivityForResult(Intent(this, ScanActivity::class.java), 11) }
    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, results: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, results)
        if (requestCode == 10) {
            if (results.firstOrNull() == PackageManager.PERMISSION_GRANTED) scan()
            else show("相机权限未授予，可使用高级手动配置")
        }
    }
    private fun manual() {
        if (client?.isClosed == false) { show("请先停止当前连接"); return }
        val input = EditText(this).apply {
            hint = "粘贴电脑的 AOA 配对 JSON"
            inputType = android.text.InputType.TYPE_CLASS_TEXT or android.text.InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD or android.text.InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            importantForAutofill = android.view.View.IMPORTANT_FOR_AUTOFILL_NO_EXCLUDE_DESCENDANTS
            imeOptions = android.view.inputmethod.EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING
            isSaveEnabled = false
            filters = arrayOf(android.text.InputFilter.LengthFilter(1024))
        }
        dialog = AlertDialog.Builder(this).setTitle("高级手动配置").setView(input)
            .setNegativeButton("取消") { _, _ -> input.text.clear() }
            .setPositiveButton("检查") { _, _ -> val raw = input.text.toString(); input.text.clear(); acceptQr(raw) }.create()
        dialog!!.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        dialog!!.show()
    }
    private fun acceptQr(raw: String, scanned: Boolean = false) {
        clearPairing()
        try {
            val p = Pairing.parse(raw); pairing = p
            if (scanned) {
                scannedPairing = true
                if (foreground) connectMatched()
                return
            }
            dialog = AlertDialog.Builder(this).setTitle("确认连接这台电脑")
                .setMessage("请核对这是本电脑刚显示的 v3 AOA 配对码。只连接标识匹配的 USB 配件；屏幕共享稍后另行授权。")
                .setNegativeButton("取消") { _, _ -> clearPairing() }
                .setOnCancelListener { clearPairing() }
                .setPositiveButton("确认连接") { _, _ -> connectMatched() }.show()
        } catch (_: Exception) { clearPairing(); show("二维码无效或已过期，请使用电脑当前的 v3 AOA 配对码") }
    }
    private fun connectMatched() {
        scannedPairing = false
        val p = pairing ?: return
        if (!p.validNow()) { clearPairing(); show("配对码已过期"); return }
        val choices = runCatching { (usb.accessoryList ?: emptyArray()).filter {
            it.manufacturer == "CE-Connection" && it.model == "CE-Connection-v3" && it.version == "3.0" && (!usb.hasPermission(it) || it.serial == p.channel)
        }
        }.getOrElse { clearPairing(); show("USB 配件已变化，请重新配对"); return }
        if (choices.size != 1) { clearPairing(); show("未找到唯一匹配配件，请检查电脑是否已切换 AOA 后重新扫码"); return }
        val a = choices.single(); candidate = a
        if (usb.hasPermission(a)) open(a) else {
            permissionPending = true
            val result = PendingIntent.getBroadcast(this, 3, Intent(usbPermission).setPackage(packageName), PendingIntent.FLAG_MUTABLE or PendingIntent.FLAG_CANCEL_CURRENT)
            try { usb.requestPermission(a, result) }
            catch (_: Exception) { permissionPending = false; clearPairing(); show("USB 授权无法启动，请重新扫码") }
        }
    }
    private fun open(a: UsbAccessory) {
        val p = pairing ?: return
        if (ActiveConnection.client?.isClosed == false) {
            clearPairing(); show("请先停止当前连接"); return
        }
        captureStarting = false
        if (!p.validNow()) { clearPairing(); show("配对码已过期"); return }
        val c = AoaClient(UUID.randomUUID().toString(), { message -> show(message) })
        client = c; ActiveConnection.client = c; connected = a
        c.onProjectionRequest = { if (client === c) requestProjection() }
        c.onStop = { reason ->
            if (ActiveConnection.client === c) {
                if (captureStarting) startService(Intent(this, CaptureService::class.java).setAction("STOP"))
                else c.released(reason, true)
            }
        }
        c.onControlRequest = { ticket, deadline ->
            clearRequest()
            controlTicket = ticket
            controlOwner = c
            controlDeadline = deadline
            main.postDelayed(controlTimeout, (deadline - SystemClock.elapsedRealtime()).coerceAtLeast(0))
            checkRequest()
        }
        if (runCatching { a.serial == p.channel }.getOrDefault(false).not()) { c.close(); clearPairing(); show("USB 配件标识与二维码不符，请重新配对"); return }
        val token = p.consumeToken(); val pin = p.pin; val channel = p.channel
        clearPairing(); show("正在验证 USB 配件与电脑证书")
        Thread({
            var io: AccessoryIo? = null
            try {
                io = AccessoryIo(usb, a, channel)
                if (c.isClosed) io.close() else c.connect(io, pin, channel, token)
            } catch (_: Exception) { io?.close(); c.close(); main.post { show("USB 无法打开，请检查配件授权后重新配对") } }
        }, "ce-v3-usb-open").start()
    }
    override fun onActivityResult(request: Int, result: Int, data: Intent?) {
        super.onActivityResult(request, result, data)
        if (request == 11) {
            scanning = false
            if (result == RESULT_OK) acceptQr(data?.getStringExtra("pairing_qr") ?: "", scanned = true) else show("扫码已取消，可重试或使用高级手动配置")
        } else if (request > 100) {
            val c = client
            if (!projectionPrompt.finish(c, request) || c == null || c !== ActiveConnection.client ||
                !c.canAuthorize || isFinishing || isDestroyed) return
            if (result == RESULT_OK && data != null) {
                pendingGrant = c to data
                startGrantedCapture()
            } else {
                c.status("awaiting_projection", false, "permission_denied")
                show("未授权屏幕共享。可手动申请或停止并断开。")
            }
        }
    }
    private fun startGrantedCapture() {
        if (!foreground) return
        val (c, data) = pendingGrant ?: return
        pendingGrant = null
        if (c !== client || c !== ActiveConnection.client || !c.canAuthorize || captureStarting ||
            isFinishing || isDestroyed || getSystemService(KeyguardManager::class.java).isKeyguardLocked ||
            !getSystemService(PowerManager::class.java).isInteractive) return
        captureStarting = true
        try {
            startForegroundService(Intent(this, CaptureService::class.java).putExtra("owner", c.sessionId)
                .putExtra("resultCode", RESULT_OK).putExtra("resultData", data))
        } catch (_: Exception) { captureStarting = false; end("无法启动共享前台服务") }
    }
    private fun end(message: String) {
        clearPairing(); dialog?.dismiss(); dialog = null
        val c = client
        c?.control(false, "stopped")
        if (captureStarting && c != null && !c.isClosed) startService(Intent(this, CaptureService::class.java).setAction("STOP"))
        else c?.released("user")
        main.postDelayed({ c?.close() }, 2800)
        captureStarting = false; projectionPrompt.cancel(); pendingGrant = null; connected = null
        show(message)
    }
    override fun onResume() {
        super.onResume()
        foreground = true
        checkRequest()
        if (scannedPairing) connectMatched()
        startGrantedCapture()
        requestProjection()
    }
    override fun onSaveInstanceState(outState: Bundle) {
        outState.putInt("lastRequest", projectionPrompt.requestCode)
        super.onSaveInstanceState(outState)
    }
    override fun onPause() {
        foreground = false
        if (controlPrompt != null) clearRequest()
        super.onPause()
    }
    override fun onStop() {
        foreground = false
        pendingGrant = null
        if (!scanning && !projectionPrompt.active && !permissionPending) {
            clearPairing(); dialog?.dismiss(); dialog = null
            if (!captureStarting) client?.close()
        }
        super.onStop()
    }
    override fun onDestroy() {
        clearRequest()
        main.removeCallbacks(expiry)
        unregisterReceiver(receiver)
        clearPairing(); dialog?.dismiss()
        if (!captureStarting) client?.close()
        super.onDestroy()
    }
}
