pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Networking
import Quickshell.Bluetooth

// NetworkManager + BlueZ, via Quickshell's native D-Bus bindings. Event-driven.
Singleton {
    id: root

    // ── network ────────────────────────────────────────────────────────
    readonly property var wifiDevice: {
        const ds = Networking.devices.values
        for (const d of ds) if (d.type === DeviceType.Wifi) return d
        return null
    }
    readonly property var wiredDevice: {
        const ds = Networking.devices.values
        for (const d of ds) if (d.type === DeviceType.Wired && d.connected) return d
        return null
    }
    readonly property bool wifiEnabled: Networking.wifiEnabled
    readonly property var  wifiNetworks: wifiDevice ? wifiDevice.networks.values : []
    readonly property var  activeWifi: {
        for (const n of wifiNetworks) if (n.connected) return n
        return null
    }
    readonly property bool   wifiConnected: !!activeWifi
    readonly property string ssid: activeWifi ? activeWifi.name : ""
    // 0…1 whichever way Quickshell reports it (0…1 now, 0…100 in older versions)
    function level(n) { const s = n ? n.signalStrength : 0; return Math.max(0, Math.min(1, s > 1 ? s / 100 : s)) }
    readonly property real   strength: level(activeWifi)
    readonly property bool   wired: !!wiredDevice
    readonly property bool   online: Networking.connectivity === NetworkConnectivity.Full
    readonly property string icon: wired ? "ethernet" : (!wifiEnabled || !wifiConnected) ? "wifi-off" : "wifi"
    readonly property string label: wired ? "Wired" : !wifiEnabled ? "Wi-Fi off" : wifiConnected ? ssid : "Not connected"

    // ── the list of networks in Settings ───────────────────────────────
    // A snapshot: it is looked up once when the page opens and again only when "Scan" is pressed.
    // It never moves by itself, and not at all while `holdWifi` is set (a password is being typed).
    property var  wifiList: []          // [{ ssid, signal 0…100, open }]
    property var  _newList: null        // found while the list was held: shown afterwards
    property bool holdWifi: false
    readonly property bool wifiScanning: scanProc.running
    onHoldWifiChanged: if (!holdWifi && _newList) { wifiList = _newList; _newList = null }

    function wifi(name) { for (const n of wifiNetworks) if (n.name === name) return n; return null }

    function _read(text) {
        const best = {}
        for (const line of text.split("\n")) {
            const m = /^([^:]*):(\d+):([^:]*):(.*)$/.exec(line)
            if (!m) continue
            const ssid = m[4].replace(/\\(.)/g, "$1"), signal = parseInt(m[2])
            if (ssid && (!best[ssid] || best[ssid].signal < signal)) best[ssid] = { ssid: ssid, signal: signal, open: m[3].trim() === "" || m[3].trim() === "--" }
        }
        const on = root.ssid
        if (on && !best[on]) best[on] = { ssid: on, signal: Math.round(root.strength * 100), open: false }
        const list = Object.values(best).sort((x, y) => ((y.ssid === on) - (x.ssid === on)) || (y.signal - x.signal))
        if (!list.length && wifiList.length) return
        if (holdWifi) _newList = list
        else { wifiList = list; _newList = null }
    }

    Process {
        id: scanProc
        property bool again: false      // first what is known already, at once; then one real scan
        command: ["nmcli", "-t", "-e", "yes", "-f", "IN-USE,SIGNAL,SECURITY,SSID", "dev", "wifi", "list", "--rescan", again ? "yes" : "no"]
        stdout: StdioCollector { onStreamFinished: root._read(this.text) }
        onExited: if (!again) { again = true; Qt.callLater(() => scanProc.running = true) }
    }
    function scan(fresh) {
        if (scanProc.running || !wifiEnabled) return
        savedProc.running = true
        scanProc.again = !!fresh
        scanProc.running = true
    }

    // networks whose password this PC has. The live list above only holds the connected one while nothing scans
    property var wifiSaved: []
    Process {
        id: savedProc
        command: ["nmcli", "-t", "-e", "yes", "-f", "TYPE,NAME", "con", "show"]
        stdout: StdioCollector {
            onStreamFinished: root.wifiSaved = this.text.split("\n").filter(l => l.startsWith("802-11-wireless:")).map(l => l.slice(16).replace(/\\(.)/g, "$1"))
        }
    }
    Process { id: forgetProc; onExited: savedProc.running = true }
    function forgetWifi(ssid) { forgetProc.command = ["nmcli", "con", "delete", "id", ssid]; forgetProc.running = true }

    function setWifi(on) { Networking.wifiEnabled = on }

    property string joining: ""         // the network being connected to
    property string joinFailed: ""      // the one that did not work
    signal joined(string ssid)
    Process {
        id: joinProc
        onExited: code => {
            const name = root.joining
            root.joining = ""
            savedProc.running = true
            if (code === 0) root.joined(name)
            else root.joinFailed = name
        }
    }
    function connectWifi(ssid, password) {
        if (!ssid || joinProc.running) return
        joinFailed = ""; joining = ssid
        joinProc.command = ["nmcli", "-w", "40", "dev", "wifi", "connect", ssid].concat(password ? ["password", password] : [])
        joinProc.running = true
    }

    // ── bluetooth ──────────────────────────────────────────────────────
    readonly property var  adapter: Bluetooth.defaultAdapter
    readonly property bool btAvailable: !!adapter
    readonly property bool btEnabled: adapter ? adapter.enabled : false
    readonly property var  btDevices: adapter ? adapter.devices.values : []
    readonly property var  btConnected: btDevices.filter(d => d.connected)
    readonly property string btLabel: !btAvailable ? "No adapter" : !btEnabled ? "Off"
                                    : btConnected.length ? btConnected.map(d => d.name || d.deviceName).join(", ") : "On"

    property int btScanRemaining: 0
    readonly property bool btScanning: btScanRemaining > 0 || (adapter ? adapter.discovering : false)

    Timer {
        id: btScanCountdown
        interval: 1000
        repeat: true
        running: root.btScanRemaining > 0
        onTriggered: {
            root.btScanRemaining--
            if (root.btScanRemaining <= 0) {
                root.stopBtScan()
            }
        }
    }

    function setBt(on) {
        if (adapter) {
            adapter.enabled = on
            if (on) startBtScan(30)
            else stopBtScan()
        }
    }

    function setDiscovering(on) {
        if (adapter) {
            adapter.discovering = on
            if (on && btScanRemaining <= 0) btScanRemaining = 30
            else if (!on) btScanRemaining = 0
        }
    }

    function startBtScan(seconds) {
        if (!adapter) return
        if (!adapter.enabled) adapter.enabled = true
        adapter.discovering = true
        btScanRemaining = seconds || 30
    }

    function stopBtScan() {
        btScanRemaining = 0
        if (adapter) adapter.discovering = false
    }
}
