# StarHub Lite — Memory Center 規格

版本：1.0  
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
