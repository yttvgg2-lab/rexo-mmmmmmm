# StarHub Lite — Memory Center 規格

版本：1.1  
架構決策：通用助手 + 多角色；私人管理員模式；Memory Center 優先；工具採 Allowlist。

## 1. 目標與邊界

Memory Center 是現有 SQLite 記憶系統的增量升級，不另建平行資料庫，不重置 messages、memory_entries、memory_tags、conversations、roles 或現有設定。

本階段先完成可追溯的記憶檢索與調查資料模型。向量語義召回必須接入真正的 embedding 模型後才標示為啟用；不得以關鍵字分數冒充向量分數。

## 2. 現有基礎（以 main 分支 9ccafc8 檢視）

- messages 保存原始對話，含 conversation_id、archived、created_at 等欄位。
- memory_entries 保存摘要、detail、source_msg_id、active。
- memory_tags 保存 keyword、emotion、topic 標籤及 weight。
- tagger_watermark 以水位線處理新訊息。
- roles 與 conversations.role_id 已提供角色與會話關聯。
- recall() 現時只做標籤子字串命中，依 SUM(weight) 排序；尚非 FTS5 + 向量混合召回。
- 現有 MCP 可用工具由已啟用伺服器動態列出；Allowlist 仍須獨立實作，不能把「伺服器 enabled」當成「每個工具均獲授權」。

## 3. Memory Center 頁面

### 3.1 Memory Library
- 記憶列表、全文搜尋、依角色／會話／時間／類型篩選。
- 每筆記憶顯示摘要、建立時間、標籤、來源會話及原文連結。
- 記憶狀態：active、archived、soft-deleted；刪除預設軟刪除。
- 不將推測或候選內容直接寫成已確認事實。

### 3.2 Hybrid Retrieval
檢索流程：
1. 正規化查詢（Unicode NFKC、空白與標點整理；保留原始查詢）。
2. 提取顯式線索：引號內容、《書名》、拉丁字詞及中文二／三字片段。
3. 以標籤頻率估算線索稀有度，優先採用全庫較稀有的線索。
4. FTS5 trigram 對摘要與 detail 執行 BM25 排序。
5. 兩字中文名稱使用 memory_tags 精確相等比對作補充路徑；不能依賴 trigram，因其最小 token 長度為三字元。
6. 舊磁鐵標籤召回保留作第三路相容召回。
7. 各路以排名融合（RRF）合併；只有在分數校準及離線評估通過後，才改用共同分數尺度。
8. 回傳來源 ID、原文、會話、時間、召回路徑及排序依據。

FTS5 不可用時，服務應降級至既有標籤召回並回報功能狀態，不可令整個應用啟動失敗。

### 3.3 Vector Retrieval（後續子階段）
- 使用設定中心選定的 embedding provider/model。
- 保存模型名稱、版本、維度及內容雜湊；模型或維度改變時建立新索引版本，不混用向量。
- 向量索引可選 SQLite vec extension 或獨立向量服務；先評估 VPS 可安裝性再選型。
- 未設定 embedding 模型、索引過期或維度不符時，清楚標示向量召回不可用，並回退至 FTS5 + 標籤召回。

### 3.4 Memory Investigation
每份調查包含：
- 標題、目標問題、狀態（open / resolved / inconclusive / archived）。
- 已知線索（claim / clue）、待解問題、候選記憶。
- 證據項目及其來源 message_id / memory_entry_id。
- 證據判斷：supports、scattered、contradicts、undetermined。
- 判斷理由、建立者（system/admin）、時間及審核歷史。

證據關聯必須明確。不同日期、人物或事件的片段不可只因語意相似就合併為同一事件。調查結論必須列出支持與反對證據；證據不足時維持 undetermined。

## 4. 建議資料模型（只新增，不重建舊表）

- memory_fts：FTS5 external-content 索引，對應 memory_entries；以 trigger 同步 insert/update/delete。
- memory_investigations：調查主表。
- memory_investigation_clues：調查線索與待解問題。
- memory_investigation_candidates：候選記憶及排名。
- memory_evidence：證據來源、判斷狀態、理由及來源關聯。
- memory_embeddings：向量模型／版本／維度／內容雜湊及向量資料（向量儲存方案確認後才建表）。

所有新表以 CREATE TABLE IF NOT EXISTS 建立。新增欄位只用 ALTER TABLE ADD COLUMN，先檢查 PRAGMA table_info。禁止 DROP、重建或覆蓋舊記憶表。

## 5. API 草案

- GET /api/memory/status：FTS5、embedding、索引版本與健康狀態。
- GET /api/memory/search?q=...：混合召回結果及來源證據。
- GET /api/memory/entries/{id}：記憶詳情及原文來源。
- GET/POST /api/memory/investigations：列出／建立調查。
- GET/PATCH /api/memory/investigations/{id}：查看／更新調查。
- POST /api/memory/investigations/{id}/evidence：加入證據及判斷。
- 所有 API 均沿用現有管理員 session、Origin 檢查及 no-store 回應策略。

## 6. 角色隔離

- 現有 roles 與 conversations.role_id 是角色隔離的起點。
- 新記憶需記錄 scope：global 或 role；並保留來源 conversation_id。
- 通用助手可讀取 global 記憶；角色只能讀取 global + 自己 role_id 的記憶。
- 角色不得讀取其他角色的私有記憶，除非管理員明確授權。
- 舊資料在遷移初期視為 global，確保既有對話不會消失；日後由管理員逐步分類。

## 7. 安全與工具 Allowlist

- 管理員是唯一使用者；所有 Memory Center API 受登入保護。
- 記憶搜尋只讀，不應觸發外部工具。
- 工具自動執行必須同時符合：伺服器已啟用、工具名稱在明確 allowlist、參數通過 schema 驗證、該角色具有權限。
- 未列入 allowlist 的工具不得執行；高風險工具仍要求管理員確認。
- 每次工具呼叫記錄 request、tool、args（敏感值遮罩）、result、status、duration、角色／會話及錯誤。

## 8. 驗收要求

1. 舊資料庫升級後 messages、memory_entries、memory_tags 數量及內容不變。
2. FTS5 能檢索三字以上中文片段及英文詞。
3. 兩字人名／地名可透過精確標籤路徑命中。
4. BM25 排名與標籤召回可分別查看，融合結果有來源。
5. FTS5 不可用時能安全降級。
6. 相似但屬不同事件的記憶不會被自動合併。
7. 調查可記錄 supports / scattered / contradicts / undetermined 四種證據狀態。
8. API 未登入時回 401；跨來源 POST/PATCH 仍受 Origin 檢查。
9. 全套 selftest 通過；不連真實模型、不使用真實 API key。
10. 部署前建立 SQLite 一致性備份；部署後確認服務健康及舊聊天可讀。

## 9. 開發順序

A. 盤點與規格（本文件）。  
B. FTS5 可選遷移、索引同步及雙字精確標籤召回。  
C. 混合排名、來源追蹤與搜尋 API。  
D. 調查資料表及 CRUD API。  
E. Memory Center UI。  
F. Embedding provider、向量索引及共同尺度校準。  
G. 角色 scope 與 Allowlist 的整合驗收。

每個階段獨立測試、獨立提交；先在 selftest 的臨時資料庫驗證，才部署到正式 VPS。


## 10. 依 ARU 教程補充的記憶資料類型與生命週期

Memory Center 不把所有資料壓成同一種「記憶」。採用不同資料型別，各自保存正文、來源、索引與生命週期：

### 10.1 記憶條目（Memory Entries）
- 保存每輪或每個任務需要知道的短事實：稱呼、偏好、穩定背景、重要日期。
- 每條包含內容、類型、可信度、有效期間、建立來源、最後確認時間及 scope。
- 支援編輯、封存、軟刪除、合併候選；合併必須保留原始來源與可撤銷歷史。
- 不把推測、模型幻覺或未確認候選自動升級為事實。

### 10.2 長期資料（Long-term Documents）
- 保存較長背景、設定、關係資料、研究筆記及持續更新的日誌。
- 正文與檢索索引分離；可編輯、版本化、查看差異及恢復版本。
- 每份文件具有標題、類型、角色 scope、來源、標籤、版本、更新時間及存取權限。
- 召回時先返回相關段落與來源位置；按需讀取全文，避免每輪把所有文件塞進 prompt。

### 10.3 資訊卡（Information Cards）
- 以主題聚合人物、計畫、事件、專案或持續事項。
- 卡片可連結記憶條目、文件、對話及附件，不複製出多份互不一致的正文。
- 支援卡片合併預覽、合併歷史與撤銷。
- 卡片是整理視圖，不代表卡片內所有來源都屬於同一事件；每個關聯仍需保留來源。

### 10.4 日記與每日回顧（Diary / Daily Review）
- 以日期、角色及會話分區，記錄當日對話回顧。
- 區分原始對話、AI 生成的每日摘要、角色日記；三者不可互相覆寫。
- 每日摘要可重新生成，但保留版本與所依據的訊息範圍。
- 角色的「寫日記」權限關閉時，不可透過聊天工具或排程任務繞過。

### 10.5 語義索引（Semantic Index）
- 語義索引只是既有記憶／文件／卡片的檢索副本，不是新的記憶正文。
- 每個索引記錄來源類型、來源 ID、內容雜湊、embedding provider/model、模型版本、維度及索引版本。
- 內容變更時只將對應索引標記為 stale，再增量重建；刪除來源時同步刪除或停用索引。
- 支援按資料類型、角色 scope、時間與權限過濾；先過濾權限再召回，不能先召回跨角色資料再靠 prompt 隱藏。
- 模型更換或維度不同時建立新索引版本，不混合比較未校準的向量分數。

## 11. 對話記憶控制與上下文窗口

### 11.1 記憶納入／排除
- 每條訊息具有 memory_policy：inherit / include / exclude。
- 單條訊息可切換「不進入記憶」；多選訊息可批量排除或恢復繼承。
- 每個會話可設定預設政策；明確 exclude 優先於全局及角色預設。
- 排除只影響未來記憶抽取與檢索，不刪除原始聊天記錄。
- UI 必須顯示排除標記與篩選條件，避免使用者誤以為聊天已刪除。

### 11.2 上下文窗口策略
每個助手／角色可選：
- 全部歷史（受模型 context limit 與預算限制）。
- 最近 N 條訊息。
- 固定起點：從指定訊息開始，後續訊息持續追加。
- 摘要 + 最近 N 條訊息。
- 手動選擇的訊息／文件。

每次模型請求都記錄實際納入的 message IDs、排除原因、摘要版本、檢索結果 ID、token 預算及截斷原因。固定起點不等於置頂訊息；最近 N 條模式不可因每輪起點滑動而意外改變固定前綴。

## 12. 主動消息與日常工具的任務模型

主動消息應是獨立任務，不是單純 setInterval：
- rule：標題、目標、角色、排程、時區、啟用狀態、安靜時段及頻率上限。
- execution：預定時間、實際執行時間、狀態、生成結果、投遞結果及失敗原因。
- 支援建立／查詢／修改／暫停／刪除；每次變更記錄操作者與時間。
- 角色可透過工具提出建立或修改，但仍受管理員 Allowlist 與角色權限控制。
- 伺服器排程負責離線觸發；Web Push 只負責通知投遞。瀏覽器靜音保活不作可靠性承諾。
- 每個角色各自設定主動聯絡開關及間隔；全局關閉時角色設定不得越權啟動。

## 13. 模型供應商、請求線路與上下文賬本

- Provider（供應商）與 Endpoint/Route（線路）分開：一個供應商可有多個自訂端點或模型線路。
- 角色選擇的是已測試並啟用的線路；請求完成後在賬本顯示實際 provider、endpoint 標識、model、協議、延遲、token 用量、快取資訊及錯誤。
- 不將聊天網站 URL 當作 API endpoint；保存前執行連線測試與協議驗證。
- 每輪上下文賬本記錄固定前綴、工具定義、穩定環境、動態時間、檢索結果及本輪訊息的組裝順序。
- API Key 只在伺服器端保存，日誌與診斷匯出必須遮罩密鑰及敏感參數。

## 14. 工具授權 Allowlist 詳細規則

工具自動執行需要同時通過四道檢查：
1. MCP server 或內建工具已啟用。
2. 精確的 server_id + tool_name 已列入管理員 Allowlist。
3. 參數通過工具 schema 驗證及資源範圍限制。
4. 目前助手／角色具有該工具權限。

另設風險等級：
- read：只讀資料，可在明確授權後自動執行。
- write：建立或修改資料，依工具及資源範圍決定自動或確認。
- external：對外傳送、發布或聯絡，預設每次確認。
- destructive：刪除、清空、重置、覆蓋，必須管理員逐次確認。

Allowlist 不等於無限制自動化；高風險等級不能只因工具在清單內就跳過確認。

## 15. UI 導航與頁面資訊架構

Memory Center：
- Overview：記憶健康、索引狀態、近期調查。
- Entries：短記憶條目。
- Documents：長期文件及版本歷史。
- Cards：主題資訊卡。
- Diary：每日回顧及角色日記。
- Search：混合召回、篩選及來源檢視。
- Investigations：線索、候選、證據及結論。
- Indexes：FTS5／Embedding 索引狀態、重建與錯誤。

角色設定中的記憶控制只提供該角色的篩選視圖與快捷操作；完整管理仍在 Memory Center。

## 16. 擴充驗收要求

11. 記憶條目、長期文件、資訊卡及日記可分別建立、搜尋及匯出。
12. 重建語義索引不修改來源正文或版本。
13. 訊息 exclude 不會被記憶抽取器納入，但原始聊天仍可查看。
14. 上下文窗口測試能精確列出實際送入模型的 message IDs。
15. 固定起點、最近 N 條及摘要 + 最近訊息三種模式均有測試。
16. 角色只檢索 global + 自己 scope 的資料；跨角色測試必須拒絕。
17. 資訊卡合併可預覽、保留來源並撤銷。
18. 主動任務支援暫停、重試、時區及安靜時段。
19. Allowlist 未授權工具必須拒絕；destructive 工具逐次要求管理員確認。
20. 請求賬本能追溯模型線路、上下文來源、工具及投遞狀態。

## 17. 已實作項目（Memory Center 第一階段）

以下項目已進入 `main`，並由 GitHub Actions 自動測試：

- Memory Library：條目列表、摘要／正文搜尋、來源訊息、標籤、類型、可信度及狀態。
- 條目生命週期：active、archived、deleted；刪除是軟刪除，原始訊息不會刪除。
- Hybrid Search UI：展示 BM25／標籤／舊式召回路徑、排序分數及來源訊息；未配置向量模型時明確標示未啟用。
- Investigations：建立調查、更新狀態、記錄 clue／question、加入有來源的 evidence，支援 supports／scattered／contradicts／undetermined。
- 候選搜尋：在調查內使用混合搜尋，候選需由管理員明確加入證據，不會自動合併事件。
- Long-term Documents：建立、搜尋、封存、修改及版本歷史；標題或正文變更會追加新版本。
- Information Cards：建立主題卡，連結 memory／document／message 原始來源，不複製來源正文。
- Diary：每日回顧及角色日記以追加版本保存；可記錄來源訊息範圍。
- 前端入口：Home Dashboard 與選單均可開啟 Memory Center，包含 Entries、Hybrid Search、Documents、Cards、Diary、Investigations。

### 已提供 API

- `GET /api/memory/entries?q=&status=`
- `GET /api/memory/entries/{id}`
- `PATCH /api/memory/entries/{id}`
- `GET /api/memory/investigations`
- `POST /api/memory/investigations`
- `GET /api/memory/investigations/{id}`
- `PATCH /api/memory/investigations/{id}`
- `POST /api/memory/investigations/{id}/clues`
- `POST /api/memory/investigations/{id}/evidence`
- `GET /api/memory/documents?q=`
- `POST /api/memory/documents`
- `GET /api/memory/documents/{id}`
- `PATCH /api/memory/documents/{id}`
- `GET /api/memory/cards`
- `POST /api/memory/cards`
- `GET /api/memory/cards/{id}`
- `PATCH /api/memory/cards/{id}`
- `POST /api/memory/cards/{id}/links`
- `GET /api/memory/diary`
- `POST /api/memory/diary`

### 尚未完成／不可宣稱已啟用

- Embedding provider、向量索引及向量召回尚未接入。
- 角色 scope 的權限過濾尚未整合到所有檢索來源；目前仍是私人單一管理員模式。
- 訊息 memory include／exclude、批次篩選及上下文窗口策略尚未完成。
- 候選搜尋目前可加入調查證據，獨立候選審核表及完整候選狀態生命週期仍待後續階段。
- 文件／資訊卡目前以管理介面和來源關聯為主，尚未納入聊天 prompt 的檢索組裝。
