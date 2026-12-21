# Quark Pan & Cross-Border Direct-Link Downloader for macOS (Taiwan)

[English](#english) | [繁體中文](#繁體中文)

---

## English

A **zero-dependency, 100% standard HTTP/HTTPS** multi-threaded resumable downloader for **macOS** (Apple Silicon & Intel), engineered specifically for **Taiwan and overseas users** downloading large direct links from **Quark Pan (夸克網盤)** and other cross-border CDNs.  
Built purely with the Python standard library — **no private vendor APIs, no client spoofing, no login automation, and zero pip dependencies**.

### Quick Start

1. Download and unzip the latest macOS package:  
   👉 **[Download `QuarkTaiwanMacDownloader.zip` (Latest Release)](https://github.com/KKKamikami/quark-taiwan-mac-downloader/releases/latest/download/QuarkTaiwanMacDownloader.zip)**
   - *(Local clone on macOS)*: You can also `git clone` this repository directly.
2. Double-click **`Start_Mac_Downloader.command`**.
   - *Note*: On first launch, macOS Gatekeeper may warn about an unidentified developer — simply **Right-click → Open → Open** once.
   - The launcher automatically detects Python 3.9+, uses `aria2` if available (or installs it via Homebrew), falls back seamlessly to the **built-in pure-Python 8-thread HTTP Range resumable engine** on clean Macs, enables `caffeinate -i` (anti-sleep), and opens the local Web UI.
3. Obtain a standard direct `http://` / `https://` file link that you already have lawful access to (for example, copy the direct download link from your own browser's Downloads manager, GitHub Releases, OS ISO mirrors, or AI model hubs), paste one or multiple links into the Web UI (with optional standard `Referer` header if required), and click **開始高速下載**.

### Supported vs. Unsupported URLs

| Type | Supported? | Examples |
| :--- | :---: | :--- |
| Standard direct file URLs (`http://` / `https://`) | ✅ Yes | Direct CDN file links copied from your own browser's Download panel (including Quark Pan direct download URLs), GitHub Releases, Hugging Face models, Linux/macOS ISOs, `.zip` / `.7z` archives |
| Share-page web links requiring login / CAPTCHA / countdown | ❌ No | `https://pan.quark.cn/s/...` web share pages or login-gated web portals (this tool intentionally does **not** scrape share pages, automate logins, or call undocumented vendor APIs) |

### Features

- **100% Standard RFC HTTP/HTTPS & Zero Pip Dependencies**: Pure Python standard library (`downloader.py` + `web_ui.py`), working cleanly on any Mac with Python 3.9+.
- **Multi-DNS Parallel TLS-Probed Healthy CDN IP Selection**: Automatically probes diverse `/24` CDN edge IPs across OS DNS, `8.8.8.8`, and `1.1.1.1` via real SNI TLS handshakes, pinning the fastest healthy IP for `curl` (`--resolve`) to avoid Taiwan-to-mainland / cross-border CDN timeout nodes.
- **Smart Dual-Engine Routing**:
  - Small files (`< 5 MB`) use `curl` with anti-stall timeouts and healthy CDN IP pinning.
  - Large files (`>= 5 MB`) use **`aria2c` 8-thread resumable engine** (`--file-allocation=none`, tuned for fluctuating cross-border networks without premature low-speed aborts).
  - Clean Macs without `aria2c` automatically switch to the **built-in pure-Python 8-thread HTTP Range resumable engine** (`.dlmeta` chunk checkpoints).
- **Reliable Batch & Integrity Protection**: Auto-skips completed files, verifies exact byte length (`Content-Length`) and ensures no leftover `.aria2`/`.dlmeta` files, retries automatically with exponential backoff, prevents idle sleep (`caffeinate -i`), and pauses safely if free disk space falls below 5 GB.
- **Local Visual Web UI**: Real-time progress bar, percentage, live speed, ETA, active connections, active engine badge, stop-with-resume, optional custom HTTP headers, and one-click Finder button.

### Engineering Notes & Key Mechanisms

Every resilience mechanism in this tool was added after real-world cross-border multi-GB download testing on macOS from Taiwan.  
👉 See **[`docs/ENGINEERING_MECHANISMS.md`](./docs/ENGINEERING_MECHANISMS.md)** for the full problem-by-problem breakdown.

### CLI Usage

```bash
# Probe remote filename, exact size, and HTTP Range support without downloading
python3 downloader.py --probe "https://example.com/large-file.tar.gz"

# Download a single direct URL (resumes automatically if interrupted)
python3 downloader.py "https://example.com/large-file.tar.gz" -o ./downloads

# Download a batch list (one direct URL per line)
python3 downloader.py -i urls.txt -o ./downloads

# Start the local Web UI manually
python3 web_ui.py
```

### Legal Notice & Disclaimer

- **Pure Standard HTTP/HTTPS Utility**: This repository contains only open-source, RFC-compliant HTTP/HTTPS download code (`curl` / `aria2c` / Python standard library). It does **not** reverse-engineer, call, or bundle any third-party cloud drive's undocumented private API, nor does it spoof proprietary desktop clients.
- **No Circumvention & No Content Hosting**: This tool does **not** bypass authentication, phone-number verification, storage quotas, paywalls, rate limits, or DRM, and does **not** host, provide, or index any files or copyrighted materials.
- **Non-Affiliation & Trademarks**: This is an independent community project and is **not affiliated with, endorsed by, or sponsored by Quark Pan (夸克網盤), UCWeb, or Alibaba Group**. All product names and trademarks belong to their respective owners.
- **User Responsibility**: Users may only download files to which they already hold lawful access and are solely responsible for complying with applicable copyright laws and the Terms of Service of any website or cloud service they interact with.

### License

Licensed under the **MIT License** — see [`LICENSE`](./LICENSE).

> **Keywords**: `Quark Pan`, `Quark Taiwan`, `Quark Mac`, `macOS Downloader`, `Taiwan Cross-Border Download`, `Resumable Download`, `Multi-Thread HTTP Downloader`, `aria2`, `curl`, `Healthy CDN IP Probe`, `HTTP Range`, `Zero Dependency Python`

---

## 繁體中文

一款專為**台灣與海外 macOS 使用者**（支援 Apple Silicon M1–M4 與 Intel Mac）設計的**跨海高速斷點續傳直連下載器**，特別針對台灣下載**夸克網盤直連檔**與各大跨國 CDN 大檔時常見的斷線、逾時、限速中斷痛點進行底層優化。  
完全以 Python 標準函式庫打造、**100% 遵循標準 HTTP/HTTPS 協議**，**不呼叫任何網盤私有 API、不偽造官方客戶端、不繞過帳號或平台限制、零第三方套件依賴**。

### 快速開始

1. 下載最新版 macOS 可攜封裝檔並解壓縮：  
   👉 **[下載 `QuarkTaiwanMacDownloader.zip`（最新版 Release）](https://github.com/KKKamikami/quark-taiwan-mac-downloader/releases/latest/download/QuarkTaiwanMacDownloader.zip)**
   - *（若使用 Git）*：亦可直接 `git clone` 本專案。
2. 雙擊資料夾內的 **`Start_Mac_Downloader.command`**。
   - **說明**：macOS 首次開啟若提示「無法驗證開發者」，請對檔案點**右鍵 → 打開 → 打開**即可（僅首次需要）。
   - 啟動腳本會自動偵測 Python 3.9+（無須 `pip install` 任何套件），偵測或透過 Homebrew 安裝 `aria2`；若為完全乾淨的新 Mac 則自動無縫切換為**內建純 Python 8 執行緒 HTTP Range 斷點續傳引擎**，同時掛載 `caffeinate -i` 防休眠並開啟本機視覺化介面。
3. 在瀏覽器取得你本人已具合法存取權的**標準直連檔案網址**（例如從瀏覽器「下載項目」複製的夸克下載直連、GitHub Release、系統 ISO 映像檔或 AI 模型直連），貼入本機網頁介面（支援多行批次佇列與選填標準 `Referer` Header），按下「**開始高速下載**」即可即時監看進度條、速度、ETA 與連線數。

### 適用網址 vs 不適用網址

| 網址類型 | 是否支援 | 說明與範例 |
| :--- | :---: | :--- |
| 標準直接檔案連結（`http://` / `https://`） | ✅ 支援 | 從個人瀏覽器下載管理員複製的直連檔網址（含夸克網盤已授權之直連下載網址）、GitHub Release、Hugging Face 模型檔、OS 映像檔（ISO）、`.zip` / `.7z` 壓縮檔 |
| 需登入、驗證碼或倒數跳轉的分享網頁 | ❌ 不支援 | `https://pan.quark.cn/s/...` 分享頁面或登入頁（本工具刻意**不爬取分享頁、不自動化登入、不呼叫非公開私有 API**，以確保完全合規） |

### 特色

- **100% 標準 HTTP/HTTPS・零外部依賴・無灰色地帶**：僅使用 Python 標準函式庫與標準 HTTP/HTTPS 傳輸協議，無私有 API 依賴與條款爭議，乾淨透明。
- **多 DNS 並發 TLS 健康 CDN 節點自動探測**：實際操作後發現台灣跨海連線大陸或海外 CDN 常因 DNS 快取抽到逾時節點；本工具會同時彙整系統 DNS、`8.8.8.8` 與 `1.1.1.1` 的不同 `/24` 子網候選 IP，並發執行真實 SNI TLS 握手測試，自動鎖定回應最快的健康節點（`curl --resolve`）。
- **大小檔智慧雙引擎分流**：
  - 小檔（`< 5 MB`）走 `curl` 搭配健康 CDN IP 鎖定與防卡死逾時保護。
  - 大檔（`>= 5 MB`）走 **`aria2c` 8 執行緒斷點續傳**（強制關閉耗時的磁碟預配置，並移除易誤殺波動連線的低速中止門檻）。
  - 無 `aria2c` 的乾淨 Mac 自動啟用**內建純 Python 8 執行緒 HTTP Range 分片斷點續傳引擎**（以 `.dlmeta` 記錄已完成分片）。
- **批次佇列與完檔驗證保護**：自動略過已完檔、精確比對位元組大小與確認無殘留斷點檔、指數退避自動重試、`caffeinate -i` 防休眠與 5 GB 磁碟剩餘空間安全鎖。
- **視覺化 Web 介面**：即時顯示批次進度、單檔百分比進度條、已下載／總大小、即時速度、預估剩餘時間 (ETA)、並發連線數、使用中引擎、停止（保留斷點）與一鍵在 Finder 開啟下載資料夾。

### 實際操作後的工程紀錄與核心防護機制

本工具內建的每一項跨海傳輸與穩定性機制，皆來自於在台灣環境使用 macOS 實際操作後，針對跨海下載大量小檔與大型檔案過程中所遇到的真實網路問題而設計。  
👉 完整說明請見 **[`docs/ENGINEERING_MECHANISMS.md`](./docs/ENGINEERING_MECHANISMS.md)**（詳列「曾經遇到什麼問題 → 加入了什麼重要機制」）。

### 命令列用法

```bash
# 僅探測遠端檔名、精確大小與 Range 續傳支援（不下載）
python3 downloader.py --probe "https://example.com/large-file.tar.gz"

# 下載單一直連檔案（中斷後重新執行即從斷點自動續傳）
python3 downloader.py "https://example.com/large-file.tar.gz" -o ./downloads

# 讀取清單檔批次下載（每行一個直連網址）
python3 downloader.py -i urls.txt -o ./downloads

# 手動啟動視覺化 Web 介面
python3 web_ui.py
```

### 合法性與免責聲明

- **純標準協議工具**：本專案僅包含遵循標準 RFC HTTP/HTTPS 協議之開源下載程式碼（`curl` / `aria2c` / Python 標準函式庫），**不逆向工程、不呼叫亦不包含任何第三方網盤之非公開私有 API，亦不偽造任何商業客戶端識別標頭**。
- **不繞過限制・不提供資源**：本工具**不破解或繞過任何登入驗證、手機門號驗證、空間配額、付費牆、下載限速或 DRM 保護**，且本專案**不託管、不提供、亦不索引任何檔案或受版權保護之內容**。
- **非官方獨立聲明**：本專案為獨立開源技術工具，**與夸克網盤（Quark Pan）、UCWeb 或阿里巴巴集團無任何隸屬、合作、背書或贊助關係**；文中提及之名稱與商標均歸其各自權利人所有。
- **使用者責任**：本工具僅供使用者下載自身已具合法存取權限之檔案；使用者須自行遵守所在地著作權相關法規及目標網站／雲端服務之服務條款，並自負一切使用責任。

### 授權

本專案採用 **MIT License** 授權，詳見 [`LICENSE`](./LICENSE)。

> **關鍵字**：`夸克網盤`、`台灣夸克`、`夸克 Mac`、`夸克下載器`、`macOS 跨海高速下載`、`斷點續傳`、`多執行緒下載`、`aria2`、`curl`、`CDN 健康節點探測`、`HTTP Range`、`零依賴 Python`
