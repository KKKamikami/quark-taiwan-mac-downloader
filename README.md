# macOS Resumable Downloader

[English](#english) | [繁體中文](#繁體中文)

---

## English

A **zero-dependency, 100% standard HTTP/HTTPS** multi-threaded resumable downloader for **macOS** (Apple Silicon & Intel).  
Built with the Python standard library only — no third-party pip packages, no proprietary vendor APIs, and no browser extensions required. Ideal for large archives, OS images, AI models, GitHub releases, and cross-border CDN downloads.

### Quick Start

1. Download and unzip the latest macOS package:  
   👉 **[Download `MacResumableDownloader.zip` (Latest Release)](https://github.com/KKKamikami/mac-resumable-downloader/releases/latest/download/MacResumableDownloader.zip)**
   - *(Local clone on macOS)*: You can also `git clone` this repository directly.
2. Double-click **`Start_Mac_Downloader.command`**.
   - *Note*: On first launch, macOS Gatekeeper may warn about an unidentified developer — simply **Right-click → Open → Open** once.
   - The launcher automatically detects Python 3.9+, uses `aria2` if available (or installs it via Homebrew), falls back seamlessly to the **built-in pure-Python 8-thread HTTP Range resumable engine** on clean Macs, enables `caffeinate -i` (anti-sleep), and opens the local Web UI.
3. Paste one or multiple standard `http://` / `https://` direct download links (one per line) and click **開始高速下載**.

### Features

- **100% Standard RFC HTTP/HTTPS & Zero Pip Dependencies**: Pure Python standard library (`downloader.py` + `web_ui.py`), working cleanly on any Mac with Python 3.9+.
- **Multi-DNS Parallel TLS-Probed Healthy CDN IP Selection**: Automatically probes diverse `/24` CDN edge IPs across OS DNS, `8.8.8.8`, and `1.1.1.1` via real SNI TLS handshakes, pinning the fastest healthy IP for `curl` (`--resolve`) to prevent cross-border connection timeouts.
- **Smart Dual-Engine Routing**:
  - Small files (`< 5 MB`) use `curl` with anti-stall timeouts and healthy CDN IP pinning.
  - Large files (`>= 5 MB`) use **`aria2c` 8-thread resumable engine** (`--file-allocation=none`, tuned for fluctuating networks without premature low-speed aborts).
  - Clean Macs without `aria2c` automatically switch to the **built-in pure-Python 8-thread HTTP Range resumable engine** (`.dlmeta` chunk checkpoints).
- **Reliable Batch & Integrity Protection**: Auto-skips completed files, verifies exact byte length (`Content-Length`) and ensures no leftover `.aria2`/`.dlmeta` files, retries automatically with exponential backoff, prevents idle sleep (`caffeinate -i`), and pauses safely if free disk space falls below 5 GB.
- **Local Visual Web UI**: Real-time progress bar, percentage, live speed, ETA, active connections, active engine badge, stop-with-resume, optional custom HTTP headers, and one-click Finder button.

### Engineering Notes & Key Mechanisms

Every resilience mechanism in this tool was added after real-world cross-border multi-GB download testing on macOS.  
👉 See **[`docs/ENGINEERING_MECHANISMS.md`](./docs/ENGINEERING_MECHANISMS.md)** for the full problem-by-problem breakdown.

### CLI Usage

```bash
# Probe remote filename, exact size, and HTTP Range support without downloading
python3 downloader.py --probe "https://example.com/large-file.tar.gz"

# Download a single file (resumes automatically if interrupted)
python3 downloader.py "https://example.com/large-file.tar.gz" -o ./downloads

# Download a batch list (one URL per line)
python3 downloader.py -i urls.txt -o ./downloads

# Start the local Web UI manually
python3 web_ui.py
```

### License

Licensed under the **MIT License** — see [`LICENSE`](./LICENSE).

> **Keywords**: `macOS Downloader`, `Resumable Download`, `Multi-Thread HTTP Downloader`, `aria2`, `curl`, `Healthy CDN IP Probe`, `Python Standard Library`, `Cross-Border Download`, `HTTP Range`, `Web UI`

---

## 繁體中文

一款**零第三方套件依賴、100% 遵循標準 HTTP/HTTPS 協議**的 **macOS 跨海高速斷點續傳下載器**（支援 Apple Silicon M1–M4 與 Intel Mac）。  
完全以 Python 標準函式庫打造，不呼叫任何特定平台私有 API，適用於下載大型壓縮檔、系統映像檔（ISO）、AI 模型權重、GitHub Release 或任何標準直連檔案。

### 快速開始

1. 下載最新版 macOS 可攜封裝檔並解壓縮：  
   👉 **[下載 `MacResumableDownloader.zip`（最新版 Release）](https://github.com/KKKamikami/mac-resumable-downloader/releases/latest/download/MacResumableDownloader.zip)**
   - *（若使用 Git）*：亦可直接 `git clone` 本專案。
2. 雙擊資料夾內的 **`Start_Mac_Downloader.command`**。
   - **說明**：macOS 首次開啟若提示「無法驗證開發者」，請對檔案點**右鍵 → 打開 → 打開**即可（僅首次需要）。
   - 啟動腳本會自動偵測 Python 3.9+（無須 `pip install` 任何套件），偵測或透過 Homebrew 安裝 `aria2`；若為完全乾淨的新 Mac 則自動無縫切換為**內建純 Python 8 執行緒 HTTP Range 斷點續傳引擎**，同時掛載 `caffeinate -i` 防休眠並開啟本機視覺化介面。
3. 在網頁介面貼上單一或多個標準 `http://` / `https://` 直連網址（支援多行批次佇列），按下「**開始高速下載**」即可即時監看進度條、速度、ETA 與連線數。

### 特色

- **100% 標準 HTTP/HTTPS・零外部依賴**：僅使用 Python 標準函式庫，不綁定任何特定服務商、無帳號授權與條款爭議，乾淨透明。
- **多 DNS 並發 TLS 健康 CDN 節點自動探測**：同時彙整系統 DNS、`8.8.8.8` 與 `1.1.1.1` 的不同 `/24` 子網候選 IP，並發執行真實 SNI TLS 握手測試，自動鎖定回應最快的健康節點（`curl --resolve`），大幅降低跨海連線逾時機率。
- **大小檔智慧雙引擎分流**：
  - 小檔（`< 5 MB`）走 `curl` 搭配健康 CDN IP 鎖定與防卡死逾時保護。
  - 大檔（`>= 5 MB`）走 **`aria2c` 8 執行緒斷點續傳**（強制關閉耗時的磁碟預配置，並移除易誤殺波動連線的低速中止門檻）。
  - 無 `aria2c` 的乾淨 Mac 自動啟用**內建純 Python 8 執行緒 HTTP Range 分片斷點續傳引擎**（以 `.dlmeta` 記錄已完成分片）。
- **批次佇列與完檔驗證保護**：自動略過已完檔、精確比對位元組大小與確認無殘留斷點檔、指數退避自動重試、`caffeinate -i` 防休眠與 5 GB 磁碟剩餘空間安全鎖。
- **視覺化 Web 介面**：即時顯示批次進度、單檔百分比進度條、已下載／總大小、即時速度、預估剩餘時間 (ETA)、並發連線數、使用中引擎、停止（保留斷點）與一鍵在 Finder 開啟下載資料夾。

### 實際操作後的工程紀錄與核心防護機制

本工具內建的每一項跨海傳輸與穩定性機制，皆來自於在 macOS 環境實際操作後，針對大量小檔與大型檔案下載過程中所遇到的真實網路問題而設計。  
👉 完整說明請見 **[`docs/ENGINEERING_MECHANISMS.md`](./docs/ENGINEERING_MECHANISMS.md)**（詳列「曾經遇到什麼問題 → 加入了什麼重要機制」）。

### 命令列用法

```bash
# 僅探測遠端檔名、精確大小與 Range 續傳支援（不下載）
python3 downloader.py --probe "https://example.com/large-file.tar.gz"

# 下載單一檔案（中斷後重新執行即從斷點自動續傳）
python3 downloader.py "https://example.com/large-file.tar.gz" -o ./downloads

# 讀取清單檔批次下載（每行一個網址）
python3 downloader.py -i urls.txt -o ./downloads

# 手動啟動視覺化 Web 介面
python3 web_ui.py
```

### 授權

本專案採用 **MIT License** 授權，詳見 [`LICENSE`](./LICENSE)。

> **關鍵字**：`macOS 下載器`、`跨海高速下載`、`斷點續傳`、`多執行緒下載`、`aria2`、`curl`、`CDN 健康節點探測`、`HTTP Range`、`零依賴 Python`、`視覺化進度條`
