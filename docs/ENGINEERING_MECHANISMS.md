# 實際操作後的工程紀錄與核心防護機制（Engineering Mechanisms & Lessons Learned）

本文件記錄本專案在台灣使用 macOS 實際操作後（包含跨海下載夸克網盤直連大檔與各類海外 CDN 檔案、數十 GB 壓縮檔與大量細碎小檔的傳輸情境），**曾經遇到哪些實際問題**，以及為了解決這些問題而在標準 HTTP/HTTPS 程式碼中**加入了哪些重要機制**。

---

## 總覽對照表

| # | 曾經遇到的實際問題 | 加入的核心防護機制 | 對應模組 |
| :-: | :--- | :--- | :--- |
| 1 | 跨海連線至全球／區域 CDN 時，OS DNS 快取抽到連線逾時的節點池（TCP / TLS ClientHello 卡死） | **多 DNS（系統 / 8.8.8.8 / 1.1.1.1）並發 TLS 握手健康探測與 5 分鐘快取**，透過 `curl --resolve` 鎖定最快節點，失敗自動重探 | `resolve_healthy_cdn_ip` |
| 2 | `aria2c` 在 macOS APFS 下載大型檔案時卡在開頭 0% 數十分鐘 | 強制 `--file-allocation=none` 關閉磁碟預配置，啟動後立即開始傳輸 | `download_single_url` |
| 3 | 大量小檔（`< 5 MB`）在 `aria2c` 單連線睡死於 `0 B/s` 數分鐘不回報逾時 | 依檔案大小自動分流：`< 5 MB` 改走 `curl` 防卡死逾時參數，`>= 5 MB` 走 8 執行緒引擎 | `download_single_url` |
| 4 | 跨海頻寬波動或服務端限速時，`aria2c` 低速門檻頻繁報 `errorCode=5` 自我中止重連 | 移除易誤殺波動連線的 `--lowest-speed-limit`，改用溫和的跨海連線與重試參數（`-x 8 -s 8 -k 4M`） | `download_single_url` |
| 5 | 乾淨的新 Mac 沒有安裝 Homebrew 或 `aria2c`，使用者不想手動裝環境 | **內建純 Python 標準函式庫 8 執行緒 HTTP Range 斷點續傳引擎**（`.dlmeta` 分片記錄），零外部依賴開箱即用 | `_python_multithread_download` |
| 6 | 錯誤例外直接拋出完整 `curl` 指令，導致日誌雜亂且可能意外印出自訂 Header | `curl` 改採 `capture_output=True` 僅擷取精簡結束碼與最後一行 `stderr`，絕不將 Header 或完整指令洩漏進錯誤訊息 | `download_single_url` |
| 7 | 下載中途斷線或硬碟寫入不完整，容易留下看似存在但末端截斷的損毀檔案 | 完檔同時驗證**精確位元組大小（`Content-Length`）**與**確認無 `.aria2` / `.dlmeta` 殘留控制檔**，否則自動從斷點補齊 | `download_single_url` |
| 8 | 掛機下載大檔時 macOS 進入閒置休眠、硬碟寫滿，或壓縮打包遺失執行權限 | 啟動即掛載 `caffeinate -i` 防休眠 + 5 GB 硬碟安全門檻自動暫停 + 純英文啟動器搭配 `ditto` 保留執行權限打包 | `Start_Mac_Downloader.command` |

---

## 逐項深入說明

### 1. 多 DNS 並發 TLS 健康 CDN 節點探測
- **遇到的問題**：
  - 跨海連線至多節點 CDN 時，DNS 記錄 TTL 通常很短，會在多組 `/24` 邊緣節點間輪詢。實際操作後發現，部分節點在跨海路由下會於 TCP Connect 或 TLS ClientHello 階段無回應逾時，但同一時間其他 `/24` 節點池僅需 200～350 ms 即可完成 TLS 握手；而 macOS 系統 DNS 快取常會持續回傳同一批異常 IP。
- **加入的機制**：
  - `resolve_healthy_cdn_ip()` 會同時向系統 DNS、`dig` 預設 DNS、`@8.8.8.8` 與 `@1.1.1.1` 查詢候選 IPv4，依 `/24` 子網去重後，**並發執行真實的 3 秒 SNI TLS 握手測試**。
  - 自動挑選最快通過 TLS 握手的健康 IP 快取 5 分鐘，並透過 `curl --resolve <host>:<port>:<ip>` 直接鎖定該健康節點；一旦傳輸失敗立即使該 IP 快取失效並重新探測。

---

### 2. 關閉 `aria2c` 耗時的磁碟預配置（`--file-allocation=none`）
- **遇到的問題**：
  - 下載十數 GB 以上大型檔案時，`aria2c` 預設預先配置整份磁碟空間會在 macOS 上停在 `0%` 許久，造成看似無回應的體驗。
- **加入的機制**：
  - 強制帶入 `--file-allocation=none`，開載瞬間立即啟動 8 條並發連線傳輸。

---

### 3. 大小檔智慧雙引擎分流（避免小檔睡死）
- **遇到的問題**：
  - 批次下載大量小檔（數 KB～數 MB）時，`aria2c` 在跨海環境容易出現單條連線靜止在 `0 B/s` 卻未即時逾時的現象。
- **加入的機制**：
  - 依據 `probe_remote_file()` 取得的檔案大小自動分流：
    - `< 5 MB` 改用系統內建 `curl`，設定明確的 `--connect-timeout 12`、`--speed-time 15 --speed-limit 512` 與 `--max-time 60`，並結合健康 CDN IP 鎖定。
    - `>= 5 MB` 使用 `aria2c` 8 執行緒（或內建純 Python 8 執行緒引擎）。

---

### 4. 移除會誤殺限速連線的 `--lowest-speed-limit`
- **遇到的問題**：
  - 若替 `aria2c` 設定強制最低速門檻，當跨海網路短暫波動或遠端伺服器節流數秒時，會反覆觸發 `errorCode=5` 自我中止重開，反而讓大檔永遠重頭握手。
- **加入的機制**：
  - 移除 `--lowest-speed-limit`，改用平衡的跨海參數（`-x 8 -s 8 -k 4M -c --connect-timeout=20 --timeout=60 --max-tries=10 --retry-wait=5`），並在外層搭配指數退避自動續傳重試。

---

### 5. 零依賴純 Python 8 執行緒 HTTP Range 斷點續傳引擎
- **遇到的問題**：
  - 許多一般 macOS 使用者並未安裝 Homebrew 或 `aria2c`，也不希望在終端機手動安裝套件。
- **加入的機制**：
  - 完整以 Python 標準函式庫實作 `_python_multithread_download()`：先探測伺服器 `Accept-Ranges: bytes` 與 `Content-Length`，將檔案切分為 4 MB 分片由 8 條執行緒並發下載，每寫入一片即即時將已完成分片編號記錄至 `.dlmeta`；若中途停止或斷線，重新啟動會自動跳過已完成分片無縫續傳。

---

### 6. 乾淨的錯誤封裝（避免日誌洩漏敏感 Header）
- **遇到的問題**：
  - 直接使用 `subprocess.run(..., check=True)` 拋出的 `CalledProcessError` 會包含整串指令參數（含完整 URL 與自訂 HTTP Header），不僅日誌難以閱讀，也存在把敏感資訊印入 log 的風險。
- **加入的機制**：
  - 改以 `capture_output=True` 擷取輸出，僅回報 `exit code` 與精簡的最後一行 `stderr`，確保錯誤訊息乾淨且不外洩任何自訂 Header。

---

### 7. 完檔精確位元組與殘留控制檔雙重校驗
- **遇到的問題**：
  - 僅憑「檔案存在」就判定下載完成，容易把中途斷線、末端截斷數百 MB 的不完整檔案誤判為已完成。
- **加入的機制**：
  - 下載結束與略過檢查皆嚴格要求：`dest.stat().st_size == expected_size` **且**目錄內不存在對應的 `.aria2` 或 `.dlmeta` 斷點控制檔，兩者同時滿足才視為完整完檔。

---

### 8. 防休眠、磁碟安全鎖與 macOS 可攜封裝
- **遇到的問題**：
  - 長時間掛機下載時 macOS 閒置休眠會切斷網路；硬碟空間不足可能導致系統異常；傳統 `zip` 壓縮中文檔名或腳本在跨 Mac 解壓時常遺失執行權限。
- **加入的機制**：
  - 啟動腳本透過 `exec caffeinate -i` 防止閒置休眠（提醒：macOS 未外接螢幕直接闔蓋仍會觸發硬體休眠，建議調暗螢幕或鎖定畫面掛機）。
  - 開載前檢查磁碟剩餘空間，低於 5 GB 自動暫停保護系統。
  - 啟動腳本採用純英文檔名 `Start_Mac_Downloader.command`，並使用 macOS 原生 `ditto -c -k --keepParent` 封裝 Release，完整保留執行權限與相容性。
