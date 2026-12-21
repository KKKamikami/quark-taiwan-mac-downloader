#!/usr/bin/env python3
"""
macOS Resumable Downloader — 通用型標準 HTTP/HTTPS 跨海高速斷點續傳引擎
特色（純 Python 標準函式庫，零第三方依賴，100% 標準 RFC HTTP/HTTPS）：
1. 多 DNS 並發 TLS 握手健康節點探測（自動避開跨海逾時 CDN IP，透過 curl --resolve 鎖定最快可用節點）
2. 大小檔智慧雙引擎分流：< 5 MB 走 curl 防卡死逾時；>= 5 MB 優先走 aria2c 8 執行緒（--file-allocation=none）
3. 無 aria2c 環境自動無縫切換至內建純 Python 8 執行緒 HTTP Range 分片斷點續傳引擎（.dlmeta 斷點記錄）
4. 自動批次佇列、精確位元組完檔驗證、已完檔自動略過、指數退避重試與磁碟剩餘空間安全鎖
"""

import argparse
import concurrent.futures
import json
import os
import re
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DOWNLOAD_DIR = BASE_DIR / "downloads"
DEFAULT_USER_AGENT = "mac-resumable-downloader/1.0 (macOS)"
MIN_FREE_DISK_BYTES = 5 * 1024 * 1024 * 1024  # 5 GB 安全門檻

ARIA2_PROGRESS_RE = re.compile(
    r"\[#[0-9a-f]+\s+([^/\s]+)/([^\s(]+)\((\d+)%\)\s+CN:(\d+)\s+DL:([^\s\]]+)(?:\s+ETA:([^\s\]]+))?\]"
)

_CDN_IP_CACHE: Dict[str, Tuple[str, float]] = {}
_CDN_IP_LOCK = threading.Lock()


def format_size(num_bytes: float) -> str:
    size = float(max(num_bytes, 0))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} PB"


def format_eta(seconds: float) -> str:
    if seconds <= 0 or seconds > 86400 * 30:
        return "--"
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h > 0:
        return f"{h}h{m:02d}m{sec:02d}s"
    if m > 0:
        return f"{m}m{sec:02d}s"
    return f"{sec}s"


def sanitize_filename(name: str) -> str:
    cleaned = urllib.parse.unquote(name).strip()
    cleaned = re.sub(r'[\\/:*?"<>|\r\n]+', "_", cleaned)
    cleaned = cleaned.strip(". ")
    return cleaned or f"download_{int(time.time())}"


def _find_aria2c() -> Optional[str]:
    found = shutil.which("aria2c")
    if found:
        return found
    for cand in (
        str(BASE_DIR / "bin" / "aria2c"),
        "/opt/homebrew/bin/aria2c",
        "/usr/local/bin/aria2c",
    ):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return None


def _probe_tls_ip(host: str, ip: str, port: int = 443, timeout: float = 3.0) -> Optional[float]:
    t0 = time.monotonic()
    ctx = ssl.create_default_context()
    try:
        with socket.create_connection((ip, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            with ctx.wrap_socket(sock, server_hostname=host):
                return time.monotonic() - t0
    except Exception:
        return None


def resolve_healthy_cdn_ip(
    host: str, port: int = 443, force_refresh: bool = False
) -> Optional[str]:
    """跨系統 DNS / 8.8.8.8 / 1.1.1.1 收集不同 /24 子網候選 IP 並進行並發 TLS 握手健康探測"""
    if not host:
        return None
    cache_key = f"{host}:{port}"
    now = time.monotonic()
    with _CDN_IP_LOCK:
        cached = _CDN_IP_CACHE.get(cache_key)
        if not force_refresh and cached and cached[1] > now:
            return cached[0]

    candidates: List[str] = []
    seen_subnets = set()

    def _add_ips(ip_list: List[str]) -> None:
        for ip in ip_list:
            parts = ip.split(".")
            if len(parts) != 4 or not all(p.isdigit() for p in parts):
                continue
            subnet = ".".join(parts[:3])
            if subnet not in seen_subnets and ip not in candidates:
                seen_subnets.add(subnet)
                candidates.append(ip)

    try:
        os_ips = [
            info[4][0]
            for info in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)
        ]
        _add_ips(os_ips)
    except Exception:
        pass

    dig = shutil.which("dig")
    if dig:
        for dns in ("", "@8.8.8.8", "@1.1.1.1"):
            try:
                cmd = [dig, "+short", "+time=2", "+tries=1"] + ([dns] if dns else []) + [host]
                out = subprocess.run(cmd, capture_output=True, text=True, timeout=4).stdout
                _add_ips([x.strip() for x in out.splitlines() if x.strip()])
            except Exception:
                pass

    if not candidates:
        return None

    best_ip: Optional[str] = None
    best_lat = 999.0
    pool = candidates[:8]
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(pool)) as ex:
        futs = {ex.submit(_probe_tls_ip, host, ip, port, 3.0): ip for ip in pool}
        for fut in concurrent.futures.as_completed(futs):
            ip = futs[fut]
            lat = fut.result()
            if lat is not None and lat < best_lat:
                best_lat = lat
                best_ip = ip
                if lat < 0.5:
                    break

    if best_ip:
        with _CDN_IP_LOCK:
            _CDN_IP_CACHE[cache_key] = (best_ip, time.monotonic() + 300.0)
    return best_ip


def _filename_from_cd(cd_header: str) -> str:
    if not cd_header:
        return ""
    m_star = re.search(r"filename\*\s*=\s*(?:UTF-8''|utf-8'')([^;]+)", cd_header)
    if m_star:
        return sanitize_filename(m_star.group(1).strip(' "\''))
    m_plain = re.search(r'filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;]+)', cd_header)
    if m_plain:
        raw = (m_plain.group(1) or m_plain.group(2) or "").strip(' "\'')
        return sanitize_filename(raw)
    return ""


def probe_remote_file(
    url: str, headers: Optional[Dict[str, str]] = None, timeout: int = 20
) -> Dict[str, Any]:
    """以標準 HTTP HEAD（失敗則改以 Range: bytes=0-0）探測遠端檔名、大小與是否支援斷點續傳"""
    req_headers = {"User-Agent": DEFAULT_USER_AGENT}
    if headers:
        req_headers.update(headers)

    final_url = url
    total_size = 0
    accept_ranges = False
    cd_name = ""

    def _inspect_resp(resp: Any, is_range_probe: bool = False) -> None:
        nonlocal final_url, total_size, accept_ranges, cd_name
        final_url = resp.geturl() or final_url
        h = resp.headers
        cd_name = _filename_from_cd(h.get("Content-Disposition", "")) or cd_name
        ar = (h.get("Accept-Ranges") or "").lower()
        if "bytes" in ar:
            accept_ranges = True
        if is_range_probe:
            cr = h.get("Content-Range", "")
            m = re.search(r"/(\d+)$", cr)
            if m:
                total_size = int(m.group(1))
                accept_ranges = True
        if total_size <= 0 and h.get("Content-Length"):
            try:
                val = int(h["Content-Length"])
                if not is_range_probe or val > 1:
                    total_size = val
            except ValueError:
                pass

    try:
        req = urllib.request.Request(url, headers=req_headers, method="HEAD")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            _inspect_resp(resp, is_range_probe=False)
    except Exception:
        pass

    if total_size <= 0 or not accept_ranges:
        try:
            r_headers = dict(req_headers)
            r_headers["Range"] = "bytes=0-0"
            req = urllib.request.Request(url, headers=r_headers, method="GET")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                _inspect_resp(resp, is_range_probe=True)
        except Exception:
            pass

    parsed = urllib.parse.urlparse(final_url)
    url_name = Path(urllib.parse.unquote(parsed.path)).name
    filename = cd_name or (sanitize_filename(url_name) if url_name else sanitize_filename(parsed.hostname or "file"))
    return {
        "final_url": final_url,
        "filename": filename,
        "size": total_size,
        "accept_ranges": accept_ranges,
    }


def _python_multithread_download(
    url: str,
    dest: Path,
    headers: Dict[str, str],
    expected_size: int,
    accept_ranges: bool,
    log_cb: Callable[[str], None],
    progress_cb: Optional[Callable[[Dict[str, Any]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    workers: int = 8,
    chunk_size: int = 4 * 1024 * 1024,
) -> None:
    """純 Python 8 執行緒 HTTP Range 分片斷點續傳引擎（無需 aria2c 或第三方套件）"""
    dest.parent.mkdir(parents=True, exist_ok=True)
    meta_path = Path(str(dest) + ".dlmeta")

    if expected_size <= 0 or not accept_ranges:
        log_cb(f"[Python 串流引擎] 伺服器未提供 Range/大小資訊，使用單連線下載 -> {dest.name}")
        req = urllib.request.Request(url, headers=headers)
        downloaded = 0
        t0 = time.monotonic()
        with urllib.request.urlopen(req, timeout=60) as resp, dest.open("wb") as fp:
            while True:
                if cancel_event and cancel_event.is_set():
                    raise RuntimeError("使用者已停止下載")
                buf = resp.read(128 * 1024)
                if not buf:
                    break
                fp.write(buf)
                downloaded += len(buf)
                dt = max(time.monotonic() - t0, 0.2)
                if progress_cb:
                    progress_cb(
                        {
                            "percent": min(100, int(downloaded * 100 / expected_size)) if expected_size > 0 else 0,
                            "downloaded_str": format_size(downloaded),
                            "total_str": format_size(expected_size) if expected_size > 0 else "--",
                            "speed_str": f"{format_size(downloaded / dt)}/s",
                            "eta_str": format_eta((expected_size - downloaded) / (downloaded / dt)) if expected_size > 0 and downloaded > 0 else "--",
                            "connections": 1,
                            "engine": "純 Python 串流引擎",
                        }
                    )
        return

    num_chunks = (expected_size + chunk_size - 1) // chunk_size
    done_chunks: set[int] = set()
    if meta_path.exists() and dest.exists() and dest.stat().st_size == expected_size:
        try:
            saved = json.loads(meta_path.read_text(encoding="utf-8"))
            if saved.get("total_size") == expected_size and saved.get("chunk_size") == chunk_size:
                done_chunks = set(saved.get("done", []))
        except Exception:
            done_chunks = set()

    if not dest.exists() or dest.stat().st_size != expected_size:
        done_chunks = set()
        with dest.open("wb") as fp:
            fp.truncate(expected_size)

    pending = [i for i in range(num_chunks) if i not in done_chunks]
    log_cb(
        f"[Python {workers} 執行緒引擎] 啟動 HTTP Range 斷點續傳 -> {dest.name}（剩餘分片 {len(pending)}/{num_chunks}）"
    )

    lock = threading.Lock()
    downloaded_bytes = sum(
        min(chunk_size, expected_size - idx * chunk_size) for idx in done_chunks if idx < num_chunks
    )
    active_conns = 0
    speed_window: List[Tuple[float, int]] = [(time.monotonic(), downloaded_bytes)]
    last_emit = [0.0]

    def emit_progress(force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - last_emit[0] < 0.8:
            return
        last_emit[0] = now
        speed_window.append((now, downloaded_bytes))
        while len(speed_window) > 2 and now - speed_window[0][0] > 6.0:
            speed_window.pop(0)
        dt = max(now - speed_window[0][0], 0.4)
        spd = max(0.0, (downloaded_bytes - speed_window[0][1]) / dt)
        pct = min(100, int(downloaded_bytes * 100 / expected_size)) if expected_size > 0 else 0
        eta = (expected_size - downloaded_bytes) / spd if spd > 100 else 0
        if progress_cb:
            progress_cb(
                {
                    "percent": pct,
                    "downloaded_str": format_size(downloaded_bytes),
                    "total_str": format_size(expected_size),
                    "speed_str": f"{format_size(spd)}/s",
                    "eta_str": format_eta(eta),
                    "connections": active_conns,
                    "engine": f"純 Python {workers} 執行緒引擎",
                }
            )

    def fetch_chunk(idx: int) -> None:
        nonlocal downloaded_bytes, active_conns
        if cancel_event and cancel_event.is_set():
            return
        start = idx * chunk_size
        end = min(expected_size - 1, start + chunk_size - 1)
        expected_len = end - start + 1
        with lock:
            active_conns += 1
        try:
            r_headers = dict(headers)
            r_headers["Range"] = f"bytes={start}-{end}"
            req = urllib.request.Request(url, headers=r_headers)
            buf = bytearray()
            with urllib.request.urlopen(req, timeout=60) as resp:
                while True:
                    if cancel_event and cancel_event.is_set():
                        return
                    part = resp.read(128 * 1024)
                    if not part:
                        break
                    buf.extend(part)
                    with lock:
                        downloaded_bytes += len(part)
                        emit_progress()
            if len(buf) != expected_len:
                raise RuntimeError(f"分片 {idx} 長度不完整 ({len(buf)} != {expected_len})")
            with lock:
                with dest.open("r+b") as fp:
                    fp.seek(start)
                    fp.write(buf)
                done_chunks.add(idx)
                meta_path.write_text(
                    json.dumps(
                        {"total_size": expected_size, "chunk_size": chunk_size, "done": sorted(done_chunks)}
                    ),
                    encoding="utf-8",
                )
        finally:
            with lock:
                active_conns = max(0, active_conns - 1)

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(fetch_chunk, i) for i in pending]
        for fut in concurrent.futures.as_completed(futs):
            if cancel_event and cancel_event.is_set():
                raise RuntimeError("使用者已手動停止下載（已保留 .dlmeta 斷點進度）")
            fut.result()

    if len(done_chunks) == num_chunks:
        meta_path.unlink(missing_ok=True)
        emit_progress(force=True)


def download_single_url(
    url: str,
    output_dir: Path = DEFAULT_DOWNLOAD_DIR,
    custom_name: str = "",
    extra_headers: Optional[Dict[str, str]] = None,
    log_cb: Optional[Callable[[str], None]] = None,
    progress_cb: Optional[Callable[[Dict[str, Any]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
    max_retries: int = 12,
    min_free_bytes: int = MIN_FREE_DISK_BYTES,
) -> Path:
    """下載單一標準 HTTP/HTTPS 檔案（含自動探測、健康節點鎖定、斷點續傳與完檔大小校驗）"""
    log = log_cb or print
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    free_disk = shutil.disk_usage(output_dir).free
    if free_disk < min_free_bytes:
        raise RuntimeError(
            f"磁碟剩餘空間不足（僅剩 {format_size(free_disk)} < {format_size(min_free_bytes)}），已暫停下載以保護系統。"
        )

    headers = {"User-Agent": DEFAULT_USER_AGENT}
    if extra_headers:
        headers.update(extra_headers)

    log(f"探測遠端檔案資訊：{url}")
    info = probe_remote_file(url, headers=headers)
    final_url = info["final_url"]
    filename = sanitize_filename(custom_name) if custom_name else info["filename"]
    expected_size = int(info["size"])
    accept_ranges = bool(info["accept_ranges"])
    dest = output_dir / filename
    aria2_ctrl = Path(str(dest) + ".aria2")
    py_meta = Path(str(dest) + ".dlmeta")

    if (
        expected_size > 0
        and dest.exists()
        and dest.stat().st_size == expected_size
        and not aria2_ctrl.exists()
        and not py_meta.exists()
    ):
        log(f"檔案已完整存在，自動略過：{filename} ({format_size(expected_size)})")
        if progress_cb:
            progress_cb(
                {
                    "file_name": filename,
                    "percent": 100,
                    "downloaded_str": format_size(expected_size),
                    "total_str": format_size(expected_size),
                    "speed_str": "已略過",
                    "eta_str": "0s",
                    "connections": 0,
                }
            )
        return dest

    log(
        f"開始下載：{filename}（大小：{format_size(expected_size) if expected_size > 0 else '未知'}，續傳支援：{'是' if accept_ranges else '否'}）"
    )
    if progress_cb:
        progress_cb(
            {
                "file_name": filename,
                "percent": 0,
                "downloaded_str": "0 B",
                "total_str": format_size(expected_size) if expected_size > 0 else "--",
                "speed_str": "連線中...",
                "eta_str": "--",
                "connections": 0,
            }
        )

    curl = shutil.which("curl")
    aria2 = _find_aria2c()

    for attempt in range(1, max_retries + 1):
        if cancel_event and cancel_event.is_set():
            raise RuntimeError("使用者已停止下載（已保留斷點進度）")
        try:
            # 1. 小檔 (< 5 MB) 使用 curl + 多 DNS 健康 CDN IP TLS 探測鎖定
            if curl and 0 < expected_size < 5 * 1024 * 1024:
                parsed = urllib.parse.urlparse(final_url)
                host = parsed.hostname or ""
                port = parsed.port or (443 if parsed.scheme == "https" else 80)
                resolve_args: List[str] = []
                if parsed.scheme == "https" and host:
                    healthy_ip = resolve_healthy_cdn_ip(host, port=port)
                    if healthy_ip:
                        resolve_args = ["--resolve", f"{host}:{port}:{healthy_ip}"]
                cmd = [
                    curl, "-sS", "-L", "-f",
                    "--connect-timeout", "12",
                    "--speed-time", "15",
                    "--speed-limit", "512",
                    "--max-time", "60",
                    *resolve_args,
                ]
                for k, v in headers.items():
                    cmd += ["-H", f"{k}: {v}"]
                cmd += ["-o", str(dest), final_url]
                res = subprocess.run(cmd, capture_output=True, text=True)
                if res.returncode != 0:
                    if host:
                        with _CDN_IP_LOCK:
                            _CDN_IP_CACHE.pop(f"{host}:{port}", None)
                    err_lines = (res.stderr or "").strip().splitlines()
                    tail = err_lines[-1][:160] if err_lines else "未知錯誤"
                    raise RuntimeError(f"curl 下載失敗 (exit={res.returncode}): {tail}")
                if aria2_ctrl.exists():
                    aria2_ctrl.unlink(missing_ok=True)
                if progress_cb:
                    progress_cb(
                        {
                            "file_name": filename,
                            "percent": 100,
                            "downloaded_str": format_size(expected_size),
                            "total_str": format_size(expected_size),
                            "speed_str": "已完成",
                            "eta_str": "0s",
                            "connections": 1,
                            "engine": "curl + 健康 CDN IP 探測",
                        }
                    )

            # 2. 大檔優先使用 aria2c 8 執行緒斷點續傳（關閉磁碟預配置、移除限速誤殺門檻）
            elif aria2:
                log(f"[aria2c] 啟動 8 執行緒斷點續傳 -> {filename}")
                cmd = [
                    aria2,
                    "-x", "8",
                    "-s", "8",
                    "-k", "4M",
                    "-c",
                    "--auto-file-renaming=false",
                    "--allow-overwrite=true",
                    "--file-allocation=none",
                    "--connect-timeout=20",
                    "--timeout=60",
                    "--max-tries=10",
                    "--retry-wait=5",
                    "--summary-interval=2",
                    "--dir", str(output_dir),
                    "--out", filename,
                ]
                for k, v in headers.items():
                    cmd += ["--header", f"{k}: {v}"]
                cmd.append(final_url)
                proc = subprocess.Popen(
                    cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
                )
                assert proc.stdout is not None
                for line in proc.stdout:
                    if cancel_event and cancel_event.is_set():
                        proc.send_signal(signal.SIGINT)
                        try:
                            proc.wait(timeout=5)
                        except subprocess.TimeoutExpired:
                            proc.kill()
                        raise RuntimeError("使用者已手動停止下載（已保留 .aria2 斷點進度）")
                    line = line.strip()
                    if not line:
                        continue
                    m = ARIA2_PROGRESS_RE.search(line)
                    if m and progress_cb:
                        progress_cb(
                            {
                                "file_name": filename,
                                "downloaded_str": m.group(1),
                                "total_str": m.group(2),
                                "percent": int(m.group(3)),
                                "connections": int(m.group(4)),
                                "speed_str": f"{m.group(5)}/s",
                                "eta_str": m.group(6) or "--",
                                "engine": "aria2c 8 執行緒引擎",
                            }
                        )
                    elif any(k in line for k in ("NOTICE", "ERROR", "OK  |", "ERR |", "complete")):
                        log(line)
                ret = proc.wait()
                if ret != 0:
                    raise RuntimeError(f"aria2c 下載中斷 (exit code={ret})")

            # 3. 乾淨 Mac 無 aria2c 時自動降級為內建純 Python 8 執行緒斷點續傳引擎
            else:
                _python_multithread_download(
                    url=final_url,
                    dest=dest,
                    headers=headers,
                    expected_size=expected_size,
                    accept_ranges=accept_ranges,
                    log_cb=log,
                    progress_cb=progress_cb,
                    cancel_event=cancel_event,
                    workers=8,
                )

            # 完檔精確位元組與殘留檔驗證
            if expected_size > 0:
                actual = dest.stat().st_size if dest.exists() else 0
                if actual != expected_size:
                    raise RuntimeError(f"完檔大小驗證不符 ({actual} != {expected_size})")
            if aria2_ctrl.exists() or py_meta.exists():
                raise RuntimeError("偵測到未完成的斷點控制檔，將自動重試補齊")

            if progress_cb:
                final_sz = dest.stat().st_size if dest.exists() else expected_size
                progress_cb(
                    {
                        "file_name": filename,
                        "percent": 100,
                        "downloaded_str": format_size(final_sz),
                        "total_str": format_size(final_sz),
                        "speed_str": "已完成",
                        "eta_str": "0s",
                        "connections": 0,
                    }
                )
            log(f"下載並驗證完成：{dest}")
            return dest

        except Exception as e:
            if cancel_event and cancel_event.is_set():
                raise
            if attempt >= max_retries:
                raise
            wait_s = min(4 * attempt, 25)
            log(f"傳輸中斷（{str(e)[:140]}），{wait_s} 秒後進行第 {attempt}/{max_retries} 次斷點續傳...")
            time.sleep(wait_s)

    return dest


def download_batch(
    urls: List[str],
    output_dir: Path = DEFAULT_DOWNLOAD_DIR,
    extra_headers: Optional[Dict[str, str]] = None,
    log_cb: Optional[Callable[[str], None]] = None,
    progress_cb: Optional[Callable[[Dict[str, Any]], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> List[Path]:
    """依序下載多個 URL，回報批次進度與單檔即時進度"""
    clean_urls = [u.strip() for u in urls if u.strip() and not u.strip().startswith("#")]
    if not clean_urls:
        raise ValueError("請至少提供一個有效的 http:// 或 https:// 網址。")

    results: List[Path] = []
    total = len(clean_urls)
    for idx, url in enumerate(clean_urls, 1):
        if cancel_event and cancel_event.is_set():
            raise RuntimeError("使用者已停止批次下載（已保留斷點進度）")
        if progress_cb:
            progress_cb({"file_index": idx, "file_total": total})
        p = download_single_url(
            url=url,
            output_dir=output_dir,
            extra_headers=extra_headers,
            log_cb=log_cb,
            progress_cb=lambda info, i=idx, n=total: progress_cb({**info, "file_index": i, "file_total": n})
            if progress_cb
            else None,
            cancel_event=cancel_event,
        )
        results.append(p)
    return results


def parse_header_lines(raw_headers: List[str]) -> Dict[str, str]:
    headers: Dict[str, str] = {}
    for line in raw_headers:
        if ":" in line:
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip()
            if k and v:
                headers[k] = v
    return headers


def main() -> int:
    parser = argparse.ArgumentParser(
        description="macOS 跨海高速斷點續傳下載器（標準 HTTP/HTTPS，零第三方依賴）"
    )
    parser.add_argument("urls", nargs="*", help="一或多個 http(s):// 下載網址")
    parser.add_argument("-i", "--input-file", help="批次網址清單文字檔（每行一個網址）")
    parser.add_argument("-o", "--output", default=str(DEFAULT_DOWNLOAD_DIR), help="下載儲存目錄")
    parser.add_argument("-n", "--name", default="", help="自訂檔名（僅限單一網址）")
    parser.add_argument("-H", "--header", action="append", default=[], help="自訂標準 HTTP Header（格式 Key: Value）")
    parser.add_argument("--probe", action="store_true", help="僅探測遠端檔名、大小與續傳支援，不下載")
    args = parser.parse_args()

    urls = list(args.urls)
    if args.input_file:
        urls.extend(Path(args.input_file).read_text(encoding="utf-8").splitlines())
    urls = [u.strip() for u in urls if u.strip() and not u.strip().startswith("#")]

    if not urls:
        parser.print_help()
        return 1

    extra_headers = parse_header_lines(args.header)

    if args.probe:
        for u in urls:
            info = probe_remote_file(u, headers=extra_headers)
            print(
                f"{info['filename']} | {format_size(info['size']) if info['size'] > 0 else '未知大小'} | Range={'支援' if info['accept_ranges'] else '不支援'}"
            )
        return 0

    if len(urls) == 1:
        download_single_url(
            urls[0],
            output_dir=Path(args.output),
            custom_name=args.name,
            extra_headers=extra_headers,
        )
    else:
        download_batch(urls, output_dir=Path(args.output), extra_headers=extra_headers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
