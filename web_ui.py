#!/usr/bin/env python3
"""
macOS Resumable Downloader — 視覺化本機 Web 介面（純 Python 標準函式庫，零外部套件依賴）
"""

import json
import os
import subprocess
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List

import downloader

PORT = int(os.environ.get("MAC_DL_PORT", "8770"))

job_lock = threading.Lock()
cancel_event = threading.Event()
job_state: Dict[str, Any] = {
    "running": False,
    "status": "idle",
    "logs": [],
    "error": "",
    "output_dir": str(downloader.DEFAULT_DOWNLOAD_DIR),
    "progress": {
        "file_index": 0,
        "file_total": 0,
        "file_name": "",
        "percent": 0,
        "downloaded_str": "0 B",
        "total_str": "--",
        "speed_str": "--",
        "eta_str": "--",
        "connections": 0,
        "engine": "自動偵測（aria2c / curl / Python 8 執行緒）",
    },
}


def append_log(msg: str) -> None:
    ts = time.strftime("%H:%M:%S")
    with job_lock:
        job_state["logs"].append(f"[{ts}] {msg}")
        if len(job_state["logs"]) > 300:
            job_state["logs"] = job_state["logs"][-300:]


def update_progress(info: Dict[str, Any]) -> None:
    with job_lock:
        job_state["progress"].update(info)


def start_batch_thread(urls: List[str], extra_headers: Dict[str, str]) -> None:
    with job_lock:
        if job_state["running"]:
            raise RuntimeError("目前已有下載任務執行中，請先停止或等待完成。")
        cancel_event.clear()
        job_state["running"] = True
        job_state["status"] = "running"
        job_state["logs"] = []
        job_state["error"] = ""
        job_state["progress"] = {
            "file_index": 0,
            "file_total": len(urls),
            "file_name": "正在探測遠端檔案...",
            "percent": 0,
            "downloaded_str": "0 B",
            "total_str": "--",
            "speed_str": "準備中...",
            "eta_str": "--",
            "connections": 0,
            "engine": "aria2c / curl / Python 8 執行緒",
        }

    def worker() -> None:
        try:
            downloader.download_batch(
                urls=urls,
                output_dir=downloader.DEFAULT_DOWNLOAD_DIR,
                extra_headers=extra_headers,
                log_cb=append_log,
                progress_cb=update_progress,
                cancel_event=cancel_event,
            )
            with job_lock:
                job_state["status"] = "done"
                job_state["progress"]["percent"] = 100
                job_state["progress"]["speed_str"] = "全部完成"
                job_state["progress"]["eta_str"] = "0s"
        except Exception as e:
            append_log(f"[通知] {e}")
            with job_lock:
                job_state["status"] = "stopped" if cancel_event.is_set() else "error"
                job_state["error"] = str(e)
        finally:
            with job_lock:
                job_state["running"] = False

    threading.Thread(target=worker, daemon=True).start()


HTML_PAGE = f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>夸克網盤・台灣跨海高速斷點續傳下載器（macOS）</title>
<style>
  :root {{
    --bg:#0b1120; --card:#131c31; --panel:#0f172a; --border:#26334d;
    --text:#f1f5f9; --muted:#94a3b8; --accent:#38bdf8;
    --ok:#22c55e; --warn:#f59e0b; --err:#ef4444;
  }}
  * {{ box-sizing:border-box; }}
  body {{
    margin:0; padding:26px 16px; background:var(--bg); color:var(--text);
    font-family:-apple-system,BlinkMacSystemFont,"PingFang TC","Noto Sans TC",sans-serif;
  }}
  .wrap {{ max-width:860px; margin:0 auto; display:flex; flex-direction:column; gap:18px; }}
  h1 {{ margin:0; font-size:22px; display:flex; align-items:center; flex-wrap:wrap; gap:10px; }}
  .badge {{ font-size:12px; padding:3px 10px; border-radius:999px; background:#0ea5e922; color:var(--accent); border:1px solid #38bdf844; }}
  .card {{ background:var(--card); border:1px solid var(--border); border-radius:16px; padding:20px; box-shadow:0 8px 24px rgba(0,0,0,.25); }}
  .card h2 {{ margin:0 0 12px 0; font-size:15.5px; color:#e2e8f0; display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; }}
  textarea, input[type=text] {{
    width:100%; padding:11px 13px; border-radius:10px;
    border:1px solid var(--border); background:var(--panel); color:var(--text);
    font-size:13.5px; font-family:ui-monospace,SFMono-Regular,Menlo,monospace; outline:none;
  }}
  textarea:focus, input:focus {{ border-color:var(--accent); }}
  .row {{ display:flex; gap:10px; flex-wrap:wrap; align-items:center; margin-top:12px; }}
  button {{
    padding:10px 16px; border-radius:10px; border:none; cursor:pointer;
    font-weight:600; font-size:13.5px; transition:opacity .15s;
  }}
  button:hover {{ opacity:.88; }}
  button:disabled {{ opacity:.45; cursor:not-allowed; }}
  .btn-ok {{ background:var(--ok); color:#052e16; }}
  .btn-danger {{ background:var(--err); color:#fff; }}
  .btn-ghost {{ background:#26334d; color:var(--text); }}
  .prog-card {{ margin-top:16px; padding:16px; border-radius:12px; background:var(--panel); border:1px solid var(--border); }}
  .prog-top {{ display:flex; justify-content:space-between; align-items:baseline; gap:12px; margin-bottom:8px; }}
  .prog-file {{ font-size:13.5px; font-weight:600; word-break:break-all; }}
  .prog-pct {{ font-size:22px; font-weight:800; color:var(--accent); white-space:nowrap; }}
  .bar-track {{ width:100%; height:14px; background:#1e293b; border-radius:999px; overflow:hidden; border:1px solid #334155; }}
  .bar-fill {{ height:100%; width:0%; border-radius:999px; background:linear-gradient(90deg, #0ea5e9, #38bdf8, #22c55e); transition:width .35s ease; }}
  .metrics {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(150px, 1fr)); gap:10px; margin-top:12px; }}
  .metric {{ padding:10px 12px; border-radius:10px; background:#131c31; border:1px solid var(--border); }}
  .metric .k {{ font-size:11.5px; color:var(--muted); margin-bottom:4px; }}
  .metric .v {{ font-size:15px; font-weight:700; color:var(--text); }}
  pre.log {{
    margin:12px 0 0 0; background:#020617; border:1px solid var(--border);
    border-radius:10px; padding:12px; height:210px; overflow:auto;
    font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:12px; line-height:1.5; color:#cbd5e1;
  }}
  details {{ margin-top:12px; }}
  summary {{ cursor:pointer; color:var(--muted); font-size:13px; }}
  .muted {{ color:var(--muted); font-size:12.5px; margin-top:4px; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>
    夸克網盤・台灣跨海高速斷點續傳下載器（macOS）
    <span class="badge">純標準 HTTP/HTTPS 直連 · 健康 CDN 節點探測 · 8 執行緒續傳 · 零外部依賴</span>
  </h1>

  <div class="card">
    <h2>
      <span>貼上標準 HTTP / HTTPS 直連檔案網址（支援夸克已授權直連與多行批次）</span>
      <button class="btn-ghost" style="padding:6px 12px; font-size:12.5px;" onclick="openDownloads()">在 Finder 開啟下載資料夾</button>
    </h2>
    <textarea id="urlBox" rows="4" placeholder="每行貼上一個標準 http:// 或 https:// 直接檔案連結（例如瀏覽器下載管理員複製的直連網址、GitHub Release、ISO 映像檔或大型壓縮檔；不支援需登入的分享網頁）..."></textarea>

    <details>
      <summary>進階選填：自訂標準 HTTP Headers（例如 Referer）</summary>
      <div style="margin-top:8px;">
        <textarea id="headerBox" rows="2" placeholder="每行一組 Key: Value，例如：&#10;Referer: https://example.com/"></textarea>
      </div>
    </details>

    <div class="row">
      <button id="dlBtn" class="btn-ok" onclick="startDownload()">開始高速下載</button>
      <button id="stopBtn" class="btn-danger" onclick="stopDownload()" style="display:none;">停止下載（保留斷點）</button>
    </div>

    <div class="prog-card">
      <div class="prog-top">
        <div>
          <div id="progFile" class="prog-file">待機中 — 請貼上網址並點擊「開始高速下載」</div>
          <div id="progCount" class="muted">批次進度：-- ｜ 引擎：自動偵測</div>
        </div>
        <div id="progPct" class="prog-pct">0%</div>
      </div>
      <div class="bar-track"><div id="barFill" class="bar-fill"></div></div>
      <div class="metrics">
        <div class="metric"><div class="k">已下載 / 總大小</div><div id="mSize" class="v">0 B / --</div></div>
        <div class="metric"><div class="k">即時速度</div><div id="mSpeed" class="v">--</div></div>
        <div class="metric"><div class="k">預估剩餘時間 (ETA)</div><div id="mEta" class="v">--</div></div>
        <div class="metric"><div class="k">並發連線數</div><div id="mConn" class="v">--</div></div>
      </div>
    </div>

    <details open>
      <summary>即時執行日誌（自動續傳與完檔驗證紀錄）</summary>
      <pre id="logBox" class="log">等待開始... 檔案將儲存至：{downloader.DEFAULT_DOWNLOAD_DIR}</pre>
    </details>
  </div>
</div>

<script>
let pollTimer = null;
const api = (p, o) => fetch(p, o).then(r => r.json());

async function startDownload() {{
  const rawUrls = document.getElementById('urlBox').value || '';
  const rawHeaders = document.getElementById('headerBox').value || '';
  const urls = rawUrls.split(/\\r?\\n/).map(s => s.trim()).filter(s => s && !s.startsWith('#'));
  if (!urls.length) {{ alert('請先貼上至少一個 http:// 或 https:// 網址'); return; }}
  const d = await api('/api/download', {{
    method: 'POST',
    headers: {{ 'Content-Type': 'application/json' }},
    body: JSON.stringify({{ urls, headers: rawHeaders }})
  }});
  if (!d.ok) {{ alert(d.error); return; }}
  startPolling();
}}

async function stopDownload() {{
  await api('/api/stop', {{ method: 'POST' }});
}}

async function openDownloads() {{
  await api('/api/open', {{ method: 'POST' }});
}}

function startPolling() {{
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(refreshJob, 1000);
  refreshJob();
}}

async function refreshJob() {{
  const d = await api('/api/job');
  const p = d.progress || {{}};
  const pct = Math.max(0, Math.min(100, Number(p.percent || 0)));
  document.getElementById('progPct').textContent = pct + '%';
  document.getElementById('barFill').style.width = pct + '%';
  document.getElementById('progFile').textContent = p.file_name || '待機中';
  document.getElementById('progCount').textContent =
    `批次進度：${{p.file_total ? `第 ${{p.file_index}} / ${{p.file_total}} 檔` : '--'}} ｜ 引擎：${{p.engine || '自動偵測'}}`;
  document.getElementById('mSize').textContent = `${{p.downloaded_str || '0 B'}} / ${{p.total_str || '--'}}`;
  document.getElementById('mSpeed').textContent = p.speed_str || '--';
  document.getElementById('mEta').textContent = p.eta_str || '--';
  document.getElementById('mConn').textContent = p.connections ? `${{p.connections}} 條` : '--';

  document.getElementById('dlBtn').disabled = !!d.running;
  document.getElementById('stopBtn').style.display = d.running ? 'inline-block' : 'none';

  const logBox = document.getElementById('logBox');
  if (d.logs && d.logs.length) {{
    logBox.textContent = d.logs.join('\\n');
    logBox.scrollTop = logBox.scrollHeight;
  }}
  if (!d.running && pollTimer && d.status !== 'idle') {{
    clearInterval(pollTimer);
    pollTimer = null;
  }}
}}

refreshJob();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send_json(self, payload: Any, code: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/":
            raw = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if path == "/api/job":
            with job_lock:
                snap = {
                    "running": job_state["running"],
                    "status": job_state["status"],
                    "error": job_state["error"],
                    "output_dir": job_state["output_dir"],
                    "progress": dict(job_state["progress"]),
                    "logs": list(job_state["logs"]),
                }
            self._send_json(snap)
            return
        self.send_error(404)

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/download":
            try:
                body = self._read_json()
                urls = body.get("urls") or []
                raw_headers = (body.get("headers") or "").splitlines()
                extra_headers = downloader.parse_header_lines(raw_headers)
                start_batch_thread(urls, extra_headers)
                self._send_json({"ok": True})
            except Exception as e:
                self._send_json({"ok": False, "error": str(e)}, code=400)
            return
        if path == "/api/stop":
            cancel_event.set()
            append_log("[提示] 收到停止請求，正在保留斷點進度並安全停止...")
            self._send_json({"ok": True})
            return
        if path == "/api/open":
            downloader.DEFAULT_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
            subprocess.Popen(["open", str(downloader.DEFAULT_DOWNLOAD_DIR)])
            self._send_json({"ok": True})
            return
        self.send_error(404)


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://127.0.0.1:{PORT}"
    print(f"視覺化下載介面已啟動：{url}", flush=True)
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止本機服務。")


if __name__ == "__main__":
    main()
