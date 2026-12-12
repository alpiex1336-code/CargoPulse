# CargoPulse

[English](README.md) | **繁體中文**

CargoPulse 是航空貨運決策支援應用程式，使用合成資料探索航班中斷後的復原方案及
截載前配載規劃。系統結合中英雙語 Next.js／React 工作介面、FastAPI、PostgreSQL、
持久化背景工作程序、HiGHS 最佳化求解器，以及獨立實作的驗證程序。

**合成資料／未連接航空公司系統。** 建議及已記錄的決策均留在 CargoPulse 內，
未啟用航空公司連接器或對外營運寫入。Protect 合成沙盒已可使用，但實際營運的
Protect 執行仍停用。公開 L1 發布仍因**待完成驗收而受阻**；本機運作或原始碼發布
不代表航空公司認可，也不代表已具備正式環境上線條件。

## 看一次貨運復原決策

![CargoPulse Recover 使用合成資料展示復原方案比較與決策審閱](apps/web/evidence/recover-plan-1440.png)

在本機重現示範：進入 **Recover**，選擇參考中斷情景，按 **Start demo scenario（開始示範情景）**，再執行求解。將建議的復原方案與參考策略比較，然後開啟決策頁面，查看操作人員在記錄決策前需要審閱的資料。系統以獨立於求解器的程序檢查建議分配。

[在本機啟動示範](#在本機啟動)

## 這個版本提供甚麼

- **Recover 復原**（`/operations`）：以種子產生香港樞紐中斷情景，或匯入來源資料；
  驗證並提交資料快照、建立情景、查看候選路線排除原因及緊急程度、求解並比較參考
  策略，再由人員審閱及記錄決策。流程包含持久化工作、JSON／CSV／PDF 匯出及稽核紀錄。
- **Protect 截載前規劃**（`/protect`）：在同一合成航班及訂艙資料下，比較最佳化配載
  與按優先級填載。這個無狀態沙盒只模擬總業載重量及容積；未模擬艙位、配載平衡、
  危險品隔離或配載控制審批，也不儲存營運方案。
- **Proof 驗證**（`/proof`）：執行 Recover 及 Protect 的合成情景比較。Recover 重新
  驗證各策略方案；對最多 10 個貨櫃的情景，另嘗試獨立窮舉檢查，並明確報告搜尋上限。
  Protect 提供參考規則校準及成對航班批次比較。這些是有範圍限制的模型實驗，不能證明
  真實航空營運成效，亦不能證明所有情景均達到最優解。
- **更新後的工作介面**：英文／繁體中文切換、航線及貨物視覺化、求解與決策動畫、
  簡報導覽、日夜主題、可選音效及降低特效的控制項。
- **管治功能**：租戶與角色權限、不可變更的來源／決策／稽核紀錄、另一位經理審核
  政策，以及私有物件儲存。

Recover 計算 ULD／貨櫃的分配；Protect 使用已訂艙貨件／AWB。兩者的分母及實驗假設
不同，不應合併成單一成效聲稱。

## 在本機啟動

安裝 Docker Engine、Compose 及 Python 3，並為整套服務預留至少 4 GB 記憶體。
在儲存庫根目錄執行：

```sh
python3 scripts/configure_local.py
docker compose up --build -d
```

開啟 [CargoPulse 本機網站](http://localhost:3000)。設定程序會產生不納入 Git 的
本機資料庫及 Redis 密碼。Compose 只將網頁連接埠綁定至本機 loopback；API、
PostgreSQL、Redis 及背景工作程序均保留在私有網路。

如要更改連接埠，每次 Compose 指令均須使用相同設定：

```sh
CARGOPULSE_PORT=3101 docker compose up --build -d
```

然後開啟 [localhost:3101](http://localhost:3101)。若同時啟動另一份專案副本，還須使用
不同的 Compose 專案名稱；請參閱[隔離啟動指引](docs/RUNNING.md#isolate-a-second-checkout)。
如需保留本機資料，請勿使用 `down --volumes`。

### 試用工作介面

1. 使用有清楚標示的開發身分，例如 `manager` 登入。其他身分包括 `steward`、
   `controller`、`manager-reviewer`、`auditor` 及屬於另一租戶的 `controller-b`。
   正式環境設定不提供開發身分登入。
2. 在 **Recover** 選擇隨機或參考中斷情景，按 **Start demo scenario**（開始示範情景）。
   查看情景、執行求解器、比較方案及審閱決策頁面，亦可手動匯入 JSON／CSV。
3. 開啟 **Protect**，調整種子、已訂艙貨件數量及超額訂艙程度，比較兩種配載選擇。
4. 開啟 **Proof** 進行合成演算法實驗；使用 **Present** 進入示範導覽，透過語言控制項
   切換應用程式介面語言。

應用程式的語言偏好與儲存庫 README 的語言連結各自獨立。GitHub 會透過頁首連結
開啟所選 Markdown 文件，不會按瀏覽器語言自動選擇 README。

## 驗證及發布狀態

這個版本修改了前端、契約、API、最佳化及驗證程式碼。2026-11-12 的測試總數
（263 項 Python、14 項 Chrome）及 2026-11-13 的映像掃描，均屬於**先前候選版本的
歷史紀錄**，不能當作這份更新後原始碼已重新通過驗證。請參閱附日期的
[測試報告](TEST_REPORT.md)、[安全審查](SECURITY_REVIEW.md)及[發布報告](RELEASE_REPORT.md)，
了解當時的紀錄及限制。那些報告中 Protect 停用的描述屬於早期發布範圍；目前已有上述
合成沙盒。

更新後的原始碼已於 2026-11-15 在本機啟動：操作主頁成功顯示，API 就緒檢查回報
PostgreSQL、Redis、私有儲存、求解器及驗證程序可用。這項檢查未涵蓋完整復原流程、
Protect 或 Proof，亦未重跑完整測試或重新建置／掃描容器映像。

指定執行環境為 Python 3.12.16 及 Node 24.22.2。依賴版本固定於 `uv.lock`、具雜湊
驗證的 `requirements.lock` 及 `package-lock.json`。在已準備好的開發環境執行：

```sh
uv sync --frozen
npm ci
make contracts
uv run python scripts/check_repository.py
uv run ruff check services packages scripts tests infra
npm run typecheck
uv run pytest
npm run e2e
```

整合測試需要隔離的測試資料庫、Redis 及運行中的應用程式；請依照
[啟動及驗證指引](docs/RUNNING.md)設定。部分測試會重設其專用資料庫，跳過的整合測試
不能算作通過。[GitHub Actions 工作流程](.github/workflows/verify.yml)定義了建置、
整合測試、依賴及 HIGH／CRITICAL 映像檢查；有這份設定不代表這個版本已成功執行。

正式發布仍須完成目標主機與 TLS、企業 OIDC／MFA、私有儲存與備份、監控、安全與法律
審查，以及由負責人作出發布決定。詳見[發布關卡](ops/02_RELEASE_GATES.md)。

## 專案結構及文件

原始碼：[alpiex1336-code/CargoPulse](https://github.com/alpiex1336-code/CargoPulse)，
分支為 `main`。本機憑證、開發環境、資料庫磁碟區及備份不納入版本控制。

- `apps/web`：操作工作介面、視覺化及同源 API 代理。
- `services/api`：驗證身分、資料匯入、持久化流程及分析 API。
- `services/worker`：Recover／Protect 求解器、背景工作及驗證。
- `packages/contracts`：Pydantic 契約、OpenAPI 及產生的 TypeScript。
- `tests`：後端、契約、最佳化、驗證、瀏覽器及發布檢查。
- `infra`：容器建置及部署設定。
- `specs`、`ops`、`agents`、`references`：規劃要求、營運指引及原始參考資料；
  規格要求本身不代表已完成實作。

延伸閱讀：[本機啟動](docs/RUNNING.md)、[API／契約](docs/CONTRACTS.md)、
[部署](docs/PRODUCTION_DEPLOYMENT.md)、[復原演練](RESTORE_DRILL.md)、
[依賴](docs/DEPENDENCIES.md)、[原始規劃 README](docs/PLANNING_PACKAGE_README.md)。
舊有的[中文使用說明](中文使用說明.md)是規劃文件包的導讀，並非目前的中文 README。
修改功能、啟動方式或驗證聲稱時，請同步維護本文件及 [README.md](README.md)。
