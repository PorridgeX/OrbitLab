"""Serve the tablet view and the PC's chart library on one selected LAN interface."""
import base64
import io
import ipaddress
import json
import os
import re
import secrets
import socket
import subprocess
import threading

import segno

from canvas_player import LocalPlayer
from orbit.player import DEFAULT, ROOT, Session

PORT = 8765
STATE = ROOT / ".ipad"
PRIVATE = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def interfaces():
    """Prefer the active default route. Never bind to all adapters."""
    script = """
    $routes = Get-NetRoute -AddressFamily IPv4 -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue |
        Sort-Object { $_.RouteMetric + $_.InterfaceMetric }
    foreach ($r in $routes) {
        Get-NetIPAddress -InterfaceIndex $r.InterfaceIndex -AddressFamily IPv4 -AddressState Preferred |
            ForEach-Object { "$($_.IPAddress)/$($_.PrefixLength)" }
    }
    """
    rows = []
    if os.name == "nt":
        try:
            rows = subprocess.check_output(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                creationflags=subprocess.CREATE_NO_WINDOW, timeout=10, stderr=subprocess.DEVNULL,
            ).decode("ascii", "ignore").splitlines()
        except (OSError, subprocess.SubprocessError):
            pass
    if not rows:
        rows = [ip + "/24" for ip in socket.gethostbyname_ex(socket.gethostname())[2]]
    found = []
    for row in rows:
        try:
            nic = ipaddress.IPv4Interface(row.strip())
        except ValueError:
            continue
        if nic not in found and any(nic.network.subnet_of(block) for block in PRIVATE):
            found.append(nic)
    return found


def access_key(folder):
    path = folder / "access.key"
    if path.exists():
        value = path.read_text(encoding="ascii").strip()
        if re.fullmatch(r"[A-Za-z0-9_-]{32}", value):
            return value
    value = secrets.token_urlsafe(24)
    path.write_text(value, encoding="ascii")
    return value


class TabletPlayer(LocalPlayer):
    def __init__(self, nic, port=PORT, folder=STATE):
        if not (nic.ip.is_loopback or any(nic.network.subnet_of(block) for block in PRIVATE)):
            raise ValueError("请选择局域网地址")
        folder.mkdir(exist_ok=True, parents=True)
        key = access_key(folder)
        self.network = nic.network
        self.address = (str(nic.ip), port)
        self.client = None
        self.guard = threading.Lock()
        self.connected = ""
        self.closed = False
        super().__init__(Session(), folder / "player-settings.json", landing=True)
        self.token = "/" + key + "/"
        self.url = self.origin + self.token
        self.assets.update({
            "mobile.css": ROOT / "android/web/mobile.css",
            "tablet.css": ROOT / "ipad/tablet.css",
            "tablet.js": ROOT / "ipad/tablet.js",
        })

    def request(self, conn, req):
        if ipaddress.ip_address(conn.remote_address[0]) not in self.network:
            return conn.respond(403, "Forbidden")
        response = super().request(conn, req)
        # websockets closes every non-upgrade response. Advertise that to Safari
        # so concurrent skin and effect requests never reuse a closed connection.
        if response is not None and "Connection" not in response.headers:
            response.headers["Connection"] = "close"
        return response

    def asset_bytes(self, name, file):
        # Keep the desktop and APK entry points independent of the tablet shell.
        if name == "index.html":
            html = file.read_text(encoding="utf8")
            html = html.replace('initial-scale=1', 'initial-scale=1,viewport-fit=cover')
            html = html.replace("</head>", """
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="theme-color" content="#101522">
<link rel="stylesheet" href="mobile.css">
<link rel="stylesheet" href="tablet.css">
<script defer src="tablet.js"></script>
</head>""")
            html = html.replace("本地曲库", "电脑曲库").replace(" autofocus>", ">")
            return html.encode("utf8")
        if name == "client.js":
            code = file.read_text(encoding="utf8")
            code = code.replace('center:$("center").value,rate,remain,', 'center:$("center").value,rate,remain,decor:false,')
            code = code.replace("const wide=width>=1000 && height>=415 && width-height>=440;", "const wide=false;")
            return code.encode("utf8")
        if name == "library.js":
            # Don't open the iPad keyboard until the search field is tapped.
            return file.read_bytes().replace(b"query.focus();query.select();", b"")
        return super().asset_bytes(name, file)

    @staticmethod
    def decode_message(raw):
        # A browser must never open a native dialog, load an external recent
        # file or write a replay on the host, even through a custom WS client.
        msg = json.loads(raw)
        if not isinstance(msg, dict) or msg.get("op") not in (
            "settings", "landing", "catalog", "song", "restart", "seek", "tick"
        ):
            raise ValueError("iPad 只支持电脑曲库内的歌曲")
        if msg["op"] == "restart" and msg.get("mode") not in ("manual", "auto"):
            raise ValueError("无效播放模式")
        return msg

    def recent_songs(self):
        return [row for row in super().recent_songs() if "file" not in row]

    def connect(self, ws):
        with self.guard:
            available = not self.closed and self.client is None
            if available:
                self.client = ws
                self.connected = ws.remote_address[0]
        if not available:
            ws.close(1008, "Already open")
            return
        try:
            self.landing = True
            if self.session.path != DEFAULT:
                # Returning to the home screen must not fetch the last song again.
                self.session.choose(DEFAULT)
            super().connect(ws)
        finally:
            with self.guard:
                self.client = None
                self.connected = ""

    def __exit__(self, *exc):
        with self.guard:
            self.closed = True
            ws = self.client
        if ws is not None:
            ws.close(1001, "Server stopped")
        super().__exit__(*exc)


def qr_png(url):
    out = io.BytesIO()
    segno.make_qr(url, error="m").save(out, kind="png", scale=5, border=4)
    return out.getvalue()


def window():
    import tkinter as tk
    from tkinter import messagebox, ttk

    root = tk.Tk()
    root.withdraw()
    root.title("Orbit Lab · iPad")
    root.configure(bg="#111526")
    root.resizable(False, False)
    networks = interfaces()
    if not networks:
        messagebox.showerror("Orbit Lab", "找不到局域网地址，请先把电脑和 iPad 连接到同一台路由器。")
        return
    server = None

    def label(text, size, fg="#edeaff", **kwargs):
        return tk.Label(root, text=text, bg="#111526", fg=fg,
                        font=("Microsoft YaHei UI", size), **kwargs)

    def button(text, callback, active=False):
        return tk.Button(root, text=text, command=callback, relief="flat", bd=0, cursor="hand2",
                         font=("Microsoft YaHei UI", 10), padx=13, pady=7,
                         bg="#c1afff" if active else "#292d46", fg="#18142b" if active else "#eeeaff")

    label("Orbit Lab   /   iPad", 18).grid(row=0, column=0, sticky="w", padx=24, pady=20)
    status = label("正在启动…", 10, "#92ecdf")
    status.grid(row=0, column=1, sticky="e", padx=24)
    qr = label("", 10)
    qr.grid(row=1, column=0, rowspan=5, padx=(24, 20))
    label("用 iPad 相机扫码", 15).grid(row=1, column=1, sticky="sw", padx=(0, 24))
    label("两台设备连接同一个可信局域网。\n在 Safari 打开，播放时保留此窗口。\n关闭窗口后，电脑停止提供曲库。", 10,
          "#b8bed8", justify="left").grid(row=2, column=1, sticky="w", padx=(0, 24), pady=8)
    address = tk.StringVar(value=str(networks[0].ip))
    selector = ttk.Combobox(root, values=[str(n.ip) for n in networks], textvariable=address,
                            state="readonly", width=22)
    selector.grid(row=3, column=1, sticky="w")
    link = tk.StringVar()
    tk.Entry(root, textvariable=link, state="readonly", readonlybackground="#1b2137",
             fg="#ceccf8", font=("Consolas", 10), width=65, relief="flat").grid(
        row=6, column=0, columnspan=2, sticky="ew", padx=24, pady=18, ipady=8)

    def copy():
        root.clipboard_clear()
        root.clipboard_append(link.get())
        copy_button.configure(text="已复制")
        root.after(1800, lambda: copy_button.configure(text="复制链接"))

    def close():
        nonlocal server
        if server:
            server.__exit__(None, None, None)
            server = None

    def start(event=None):
        nonlocal server
        nic = next(n for n in networks if str(n.ip) == address.get())
        if server and server.address[0] == str(nic.ip):
            return
        close()
        try:
            server = TabletPlayer(nic)
            server.__enter__()
        except OSError as e:
            if getattr(e, "winerror", None) == 10048:
                messagebox.showinfo("Orbit Lab", "端口 8765 已在使用，请检查是否已打开 iPad 服务窗口。")
            else:
                messagebox.showerror("Orbit Lab", str(e))
            root.destroy()
            return
        link.set(server.url)
        png = qr_png(server.url)
        qr.image = tk.PhotoImage(data=base64.b64encode(png))
        qr.configure(image=qr.image)
        (STATE / "connect.png").write_bytes(png)
        (STATE / "url.txt").write_text(server.url, encoding="ascii")
        root.deiconify()

    def poll():
        peer = server.connected
        status.configure(text=f"已连接  {peer}" if peer else "等待 iPad 连接")
        root.after(1000, poll)

    copy_button = button("复制链接", copy, True)
    copy_button.grid(row=4, column=1, sticky="w", pady=12)
    button("停止服务", root.destroy).grid(row=4, column=1, sticky="e", padx=(0, 24), pady=12)
    selector.bind("<<ComboboxSelected>>", start)
    try:
        start()
        if server:
            poll()
            root.mainloop()
    finally:
        close()


if __name__ == "__main__":
    try:
        window()
    except Exception as exc:
        import logging
        from tkinter import messagebox
        logging.basicConfig(filename=ROOT / "ipad-error.log", encoding="utf8")
        logging.exception("Tablet server")
        messagebox.showerror("Orbit Lab", str(exc))
