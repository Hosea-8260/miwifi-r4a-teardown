#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""collector_demo.py — 局域网 HTTP 明文抓包流的接收与解析（演示/取证用）

用途
----
配合一台**你自己持有**的路由器上产生的 tcpdump 文本输出，把其中的
HTTP 请求行 / Host / User-Agent / DNS 查询抽出来，落 events.jsonl 并
在本地浏览器里看汇总。

安全边界（请先读）
------------------
* 仅限**自有设备、自有网络**上的受控演示与取证。
* 本脚本只监听本机回环地址 127.0.0.1，不主动发包、不扫描、不连接任何设备。
* 它不提供任何获取设备权限的能力；数据流必须由你另行提供（例如手动把
  `tcpdump -i br-lan -A -l` 的输出用 nc 送过来，或从文件重放）。
* 对他人网络使用抓包工具可能违法；本脚本不为此类用途背书。

跑法
----
  终端 A:  python collector_demo.py            # sink 127.0.0.1:8000, 控制台 8090
  终端 B:  nc 127.0.0.1 8000 < capture.txt     # 回放一份 tcpdump -A 输出

然后打开 http://127.0.0.1:8090/ 。
"""
import html
import json
import os
import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from socketserver import ThreadingTCPServer, BaseRequestHandler

BASE = os.path.dirname(os.path.abspath(__file__))
EV_PATH = os.path.join(BASE, "events.jsonl")
LOCK = threading.Lock()
EVENTS = []
_seen = {}

REQ = re.compile(r"(GET|POST|PUT|DELETE|HEAD) (\S+) HTTP/1\.[01]")
HOST = re.compile(r"Host:\s*(\S+)", re.I)
UA = re.compile(r"User-Agent:\s*(.+)$", re.I)
DNSQ = re.compile(r"query\[[A-Za-z]+\]\s+(\S+)\s+from\s+(\S+)")
DNS_A = re.compile(r"\bA\?\s+([a-z0-9][a-z0-9.\-]{2,62}\.[a-z]{2,63})\b", re.I)
TS = re.compile(r"^(\d{2}):(\d{2}):(\d{2})\.\d+")

CLOUD = ("miwifi", "mi.com", "xiaomi", "miui", "bigota")
RISK_KEYS = ("login", "passwd", "password", "pay", "checkout",
             "ebank", "owa", "admin", "mail", "vpn")


def _add(ev):
    with LOCK:
        key = (ev["host"], ev["path"], ev["method"])
        now = ev["ts"]
        if key in _seen and now - _seen[key] < 4:
            return
        _seen[key] = now
        EVENTS.append(ev)
        with open(EV_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")


def load_events():
    if os.path.exists(EV_PATH):
        with open(EV_PATH, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        EVENTS.append(json.loads(line))
                    except ValueError:
                        pass


def _commit(pending, cur_host, cur_ua):
    method, path, pts = pending
    host = cur_host or "-"
    if "192.168.31.1" in host:
        kind = "admin"
    elif any(k in host for k in CLOUD):
        kind = "cloud"
    else:
        kind = "web"
    risk = any(k in (path + " " + host).lower() for k in RISK_KEYS)
    _add({"ts": pts, "method": method, "host": host, "path": path[:120],
          "ua": cur_ua, "kind": kind, "risk": risk})


class Sink(BaseRequestHandler):
    """接收 tcpdump -A 的纯文本流，逐行解析。"""

    def handle(self):
        buf = b""
        cur_host, cur_ua = "", ""
        cur_ts = int(time.time())
        pending = None
        while True:
            try:
                data = self.request.recv(65536)
            except OSError:
                break
            if not data:
                break
            buf += data
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("utf-8", "ignore").rstrip("\r")

                # 1) DNS：dnsmasq 日志格式 或 tcpdump 的 "A? name" 格式
                m = DNSQ.search(line) or DNS_A.search(line)
                if m:
                    host = m.group(1).rstrip(".")
                    _add({"ts": cur_ts, "method": "DNS", "host": host,
                          "path": "/ (DNS)", "ua": "dns",
                          "kind": "cloud" if any(k in host for k in CLOUD) else "web",
                          "risk": any(k in host for k in ("bank", "mail", "vpn", "pay", "company"))})
                    continue

                # 2) 时间戳行：更新当前时间
                m = TS.match(line)
                if m:
                    lt = time.localtime()
                    cur_ts = int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday,
                                              int(m.group(1)), int(m.group(2)),
                                              int(m.group(3)), 0, 0, -1)))
                    continue

                # 3) 请求行：若上一条还没等到 UA，先按已有信息落库
                m = REQ.match(line)
                if m:
                    if pending:
                        _commit(pending, cur_host, cur_ua)
                        pending = None
                    pending = (m.group(1), m.group(2), cur_ts)
                    cur_host, cur_ua = "", ""
                    continue

                # 4) Host 头
                m = HOST.match(line)
                if m:
                    cur_host = m.group(1).strip()
                    continue

                # 5) User-Agent 头：到达时若有待定的请求，整条提交
                m = UA.match(line)
                if m:
                    cur_ua = m.group(1).strip()[:80]
                    if pending:
                        _commit(pending, cur_host, cur_ua)
                        pending = None
                    continue


PAGE = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>LAN HTTP capture console</title><style>
body{margin:0;background:#0d1117;color:#c9d1d9;font:14px/1.6 Consolas,Menlo,monospace}
.top{padding:14px 22px;border-bottom:1px solid #21262d;background:#161b22}
h1{font-size:15px;margin:0;letter-spacing:1px}
.wrap{padding:18px 22px}
.kpi{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:16px}
.kpi div{background:#161b22;border:1px solid #21262d;border-radius:8px;padding:10px 14px}
.kpi span{display:block;font-size:11px;color:#8b949e}
.kpi b{font-size:22px;color:#58a6ff}
table{width:100%;border-collapse:collapse;background:#161b22}
th,td{padding:8px 12px;text-align:left;border-bottom:1px solid #21262d;font-size:13px}
th{color:#8b949e;font-size:11.5px}
.b{display:inline-block;padding:1px 8px;border-radius:4px;font-size:11px}
.web{background:#10222e;color:#58a6ff}
.admin{background:#2a2010;color:#d29922}
.risk{background:#2a1114;color:#f85149}
.cloud{background:#1a1630;color:#a371f7}
.foot{margin-top:12px;font-size:11.5px;color:#8b949e}
</style></head><body>
<div class="top"><h1>LAN HTTP capture console · 仅用于自有网络演示</h1></div>
<div class="wrap">
<div class="kpi">
  <div><span>EVENTS</span><b>__N__</b></div>
  <div><span>UNIQUE HOSTS</span><b>__H__</b></div>
  <div><span>ADMIN</span><b>__A__</b></div>
  <div><span>FLAGGED</span><b>__R__</b></div>
</div>
<table><tr><th>TIME</th><th>METHOD</th><th>HOST</th><th>PATH</th><th>CLASS</th><th>UA</th></tr>
__ROWS__
</table>
<div class="foot">数据来自 tcpdump 文本流解析；标红仅为关键词命中，不代表人工判定。</div>
</div></body></html>"""


def render():
    with LOCK:
        ev = list(EVENTS)
    rows = []
    for e in reversed(ev[-200:]):
        t = time.strftime("%H:%M:%S", time.localtime(e["ts"]))
        cls = {"admin": '<span class="b admin">ADMIN</span>',
               "cloud": '<span class="b cloud">CLOUD</span>'}.get(
                   e.get("kind", "web"), '<span class="b web">WEB</span>')
        if e.get("risk"):
            cls += ' <span class="b risk">KEYWORD</span>'
        rows.append("<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
            t, html.escape(e.get("method", "")), html.escape(e.get("host", "")),
            html.escape(e.get("path", "")), cls, html.escape(e.get("ua", ""))))
    return (PAGE.replace("__N__", str(len(ev)))
            .replace("__H__", str(len(set(e.get("host", "") for e in ev))))
            .replace("__A__", str(sum(1 for e in ev if e.get("kind") == "admin")))
            .replace("__R__", str(sum(1 for e in ev if e.get("risk"))))
            .replace("__ROWS__", "\n".join(rows)))


class Console(BaseHTTPRequestHandler):
    def do_GET(self):
        body = render().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def main():
    load_events()
    threading.Thread(target=lambda: ThreadingTCPServer(("127.0.0.1", 8000), Sink).serve_forever(),
                     daemon=True).start()
    threading.Thread(target=lambda: ThreadingHTTPServer(("127.0.0.1", 8090), Console).serve_forever(),
                     daemon=True).start()
    print("sink 127.0.0.1:8000  console http://127.0.0.1:8090/")
    print("feed: nc 127.0.0.1 8000 < capture.txt")
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
