# Mobicus · Private AI Workspace

一個跑在自己電腦、手機打開就用得嘅 AI app。你掌控接口、掌控工具、掌控代碼。

- **Mobicus 外殼**：首頁（日期／第幾天／協作者）、氣泡＋頭像、思考摘要、訊息操作（重 roll／修改／分支／上下文起點／刪除）
- **聊天**：OpenAI 相容接口（DeepSeek / OpenAI / 本地 Ollama 都得），多對話，手機優先
- **MCP 工具**：喺 app 內新增 MCP 伺服器（stdio 或 http），模型可提出工具呼叫，但每次執行前都會彈出批准視窗
- **改 code**：app 內建編輯器，直接改 `app.py` / `app.html`，儲存、重啟
- **記憶**：SQLite 單庫、摘要標籤、磁鐵召回（照《Mobicus 記憶系統 SPEC》）
- **雙方思考**：訊息可以附「心底話」，模型只見到標記，要自己呼叫工具先讀到；讀過即鎖定
- **語音**：語音輸入／AI 語音回覆（瀏覽器 STT + TTS）；另可錄製語音訊息並在對話中播放
- **專注模式**：撳「視」，開住鏡頭做嘢；佢一路望住，按畫面變化決定幾時觀察、幾時開口
- **環境檢查**：「設」→ 一撳檢查 HTTPS／API／MCP／麥克風／相機，紅咗直接教你點修
- **Gateway**：OpenAI、DeepSeek、Anthropic、Gemini 四家供應商；可按自訂順序自動故障切換，保留各自 Key／模型設定
- **Group / Knock**：多角色 AI 群組、提醒事件與背景推送
- **Nutrition**：餐點照片分析、熱量／蛋白質目標、飲食紀錄；估算先確認才保存
- **訊息**：已讀回條、引用／搜尋、30 分鐘未回覆提醒、圖片／檔案／語音訊息
- **時間工具**：鬧鐘、倒數計時器、秒錶；伺服器背景推送需先設定 VAPID

核心使用 Python 標準庫 + SQLite，冇 npm、冇 Docker、冇前端框架；啟用 Web Push 時另需安裝 `requirements.txt` 內的 `pywebpush`。

![聊天](docs/preview.png)

---

## 1. 啟動（3 分鐘）

```bash
cd ~/Documents/deepseek-harness/default-workspace/starhub-lite
python3 app.py
```

或雙擊 **`start.command`**。終端機會印：

```
電腦：     http://127.0.0.1:8000
手機：     http://10.17.8.178:8000   ← 同一個 Wi-Fi 下開這個
```

## 2. 填接口

右上角 **設** → 接口地址 / API Key / 模型名 → 儲存 → **連線測試**。
Key 只存喺你電腦嘅 `memory.db`，唔會回傳瀏覽器、唔會寫入前端。

## 3. 手機打開

1. 手機同電腦同一個 Wi-Fi
2. Safari 開 `http://10.17.8.178:8000`
3. 使用 HTTPS；Safari 分享 → **加入主畫面**（全螢幕、似 app）
4. iOS/iPadOS 16.4 或以上可在加入主畫面後啟用 Web Push；伺服器需先完成 VAPID 設定（見 `PUSH_SETUP.md`）
4. 電腦唔好瞓：`caffeinate -dimsu`

---

## 4. 外殼細節（手機框／開機／斷線）

- **電腦打開**：桌面使用較寬工作區；手機保留直向 iMessage 版面，訊息氣泡會按螢幕自動調整
- **開機遮罩**：先顯示 Dashboard，再於背景載入對話資料，避免等完整歷史載完先入首頁
- **斷線提示**：每 15 秒 ping 一次 `/api/health`，連唔到就喺頂部出紅字（同 Möbius 個維護簾同一個思路，但只係提示，唔會鎖住你）

![電腦手機框](docs/desktop.png)

## 5. Mobicus 外殼

![首頁](docs/home.png)

| 位置 | 做咩 |
|---|---|
| 首頁 | 日期／第幾天／協作者名／「又見面了」／主動·世界書·記憶·對話回顧 |
| ☰ | 對話設置、對話索引、模型·推理強度、佈局、記憶、MCP、改 code、語音、專注、環境檢查 |
| ▤ 佈局 | 逐句式／段落式／劇本、顯示頭像、兩個名字 |
| ◫ 對話 | 開新對話、改名、刪除、切換、搜尋訊息 |
| ⚙ | 接口地址／Key／模型名／視覺模型 |

對話入面：

![對話](docs/chat.png)

- 頭像＋氣泡；點氣泡出操作：**重 roll、複製、修改、分支、上下文起點、刪除**
- 每條訊息下面有 **模型 · tokens · 時間**（tokens 係估算，唔係供應商回傳）
- 協作者嘅旁白收做「**思考摘要 ▾**」，點開先睇
- **＋** 打開「加入內容」：最近照片／拍照／照片圖庫／選取文件／工具箱／**上下文賬本**／心底話

![加入內容](docs/plus.png)

**上下文賬本**：睇上一輪嘅模型、輸入／輸出 tokens、歷史條數、記憶條數、工具數、prompt 指紋，同成段 system 原文。

模型同推理強度：

![模型](docs/model.png)

> 呢版係「樣＋核心工具」：外觀主題（ wallpaper、精調、思考流光、方案）、世界書、應用桌面、供應商多帳戶、真實 token 用量／緩存命中率未做。
> 世界書暫時會開 `persona.md` 俾你改。

## 6. MCP 工具與逐次批准

按 **具** → **＋** → 填名稱、類型、指令或網址 → **測試連線**。
見到工具清單就代表通；之後聊天時模型可以自行判斷是否需要呼叫，但每次呼叫都必須先由管理員在彈窗按「Yes / 只允許這次」。按 No 或 180 秒無回應就不會執行。

![MCP](docs/mcp.png)

### stdio（喺你電腦跑一個 MCP server）

| 用途 | 指令 | 參數 |
|---|---|---|
| 讀寫檔案 | `npx` | `-y @modelcontextprotocol/server-filesystem ~/Documents` |
| 上網抓頁 | `uvx` | `mcp-server-fetch` |
| GitHub | `npx` | `-y @modelcontextprotocol/server-github`（要喺「環境變數」填 `{"GITHUB_PERSONAL_ACCESS_TOKEN":"ghp_..."}`） |
| 自己寫 | `python3` | `my_mcp.py` |

第一次跑 `npx` 會慢（要下載），測試時等一等。

### http（遠端 MCP）

填完整網址（多數以 `/mcp` 結尾），需要 token 就喺 Headers 填
`{"Authorization":"Bearer xxx"}`。

### 佢點樣用工具

模型提出 `[[MCP:伺服器.工具 {"參數":...}]]` → 彈出批准視窗（顯示工具與參數）→ 你按 Yes → 系統執行 → 結果回灌 →
模型再開口。一次最多 3 個工具、最多 2 輪，失敗會照實同你講（唔會假裝成功）。
每次呼叫都記入 `tool_calls` 表，可以審計。

> ⚠️ stdio MCP = 你的 Mobicus VPS 上執行程式／命令，不是在瀏覽器執行。只啟用可信任 Server，並限制它能存取的路徑與權限。

## 7. 改 code（新）

按 **碼**：左邊揀檔案，下面直接改，**儲存**，再 **重啟 app**。

![改 code](docs/code.png)

- 改 `.html` → 儲存後 reload 就見到
- 改 `.py` → 要按「重啟 app」（會斷線幾秒，自動重連）
- 每次儲存自動備份去 `.backups/<時間>/`
- 只可以改專案內、指定副檔名（.py/.html/.css/.js/.json/.md/.txt/.sh/.yml）
- 路徑有 `..` 或超出專案一律拒絕

## 8. 心底話（雙方思考）

輸入框左邊 **＋** 可以加一段「心底話」。呢段字**唔會**直接送入模型，
模型只會收到：

```
〔這條訊息附有使用者的心裡話 · 9 字 · #12〕
```

佢想知就要自己呼叫 `read_user_thought(message_id)`；系統會驗證編號、
記錄首次讀取時間，之後呢段心底話由伺服器鎖定，唔可以再改。

- 未讀：點一下自己氣泡下面嘅心底話可以改／清空
- 已讀：會標「已讀」，唯讀
- 每次發送帶 `client_turn_id`，重試唔會重複寫入
- 上限 4000 字，超過直接拒絕（唔會偷偷截斷）

![心底話](docs/thought.png)

## 9. 語音（講 → 聽）

撳右上 **話** 進入通話畫面：

1. 第一次會問麥克風權限 → 允許
2. 講完停一秒，佢會自己送出去
3. 回覆會**逐句**讀出（講完一句先合成下一句，唔會等整段）
4. 講嘢嘅時候會關咪，避免自己把聲再觸發自己（外放都唔會自問自答）
5. 「靜音」關咪但照讀；「鍵盤」可以打字；「掛斷」收線

![語音](docs/voice.png)

**限制（老實講）**：呢版用瀏覽器內建語音辨識 + 朗讀，唔使 key、
唔使錢，但——

- iPhone Safari 嘅語音辨識睇 iOS 版本，唔得就用「鍵盤」打字，**朗讀一定得**
- 未做 PDF 第 4–7 章嘅 server 端 PCM 串流（TTS 供應商 + 0.5 秒緩衝排程），
  所以「首聲延遲」係瀏覽器 TTS 嘅速度，唔係真正串流級
- 未做插話打斷（同 PDF 一致，v1 只做輪流講）

**手機用語音之前一定要 HTTPS**：

```bash
./tunnel.sh          # 需要 cloudflared；會印一條 https://xxxx.trycloudflare.com
# 或者
./make-cert.sh && python3 app.py --https
```

## 10. 專注模式（視頻陪伴）

撳右上 **視** → 寫低今場想做咩 → 開始。之後相機會開住，計時器行，佢會：

- 本地眼每 250ms 睇一次畫面變化（郁動／靜止／光暗），呢層唔花錢、唔上傳
- 有變化先上傳一格 JPEG；冇變化就每 10 秒先「想」一次（呢層先花錢）
- 觀察結果係結構化 JSON：scene／subject_state／salience／uncertain／comment
- 只有佢覺得值得講、而且狀態係「待機」先會開口；你一打字，佢即刻收聲（代際 +1）
- 結束之後自動寫一條記憶：「專注 N 分鐘做 X，觀察咗 M 次，多數係專心」

![專注模式](docs/focus.png)

**要一個識睇圖嘅模型**：去「設」填「視覺模型」（例如 `gpt-4o-mini`、`qwen-vl-max`）。
留空就用你原本個模型；如果佢唔支援圖片，畫面會提示一次，然後暫停觀察 5 分鐘，
相機同計時照行。

**私隱**：原始畫面只喺記憶體，唔會落碟、唔會入 log、唔會入備份；
但每次「觀察」會將一幅 JPEG 送去你嘅模型供應商。唔想上傳就唔好開「視」。

**同 PDF 嘅差距**：PDF 第 9–10 章嘅雙向實時通道（WebSocket + 串流音訊 + 插話仲裁）
未做；呢版係「定時觀察 + 主動開口 + 你一講就停」嘅版本，狀態機（IDLE/LISTENING/
GENERATING/SPEAKING/INTERRUPTED）同代際位已經照住實作，所以之後接 WebSocket 唔使重寫。

## 11. 四份 PDF 進度

| PDF | 狀態 | 已有 | 差咩 |
|---|---|---|---|
| 記憶系統 | ✅ 基本完成 | 單庫、UTC、水位線打標、召回預算、分層 prompt + 指紋、軟刪 | 動作標記（WALLET/REMIND）、失敗回灌、還原演習 |
| 雙方思考 | ✅ 基本完成 | 人類附言欄、存在標記、`read_user_thought` 工具、讀取狀態＋事件、已讀鎖定、未讀可改（含歷史表）、`thought` 旁白氣泡 | 多用戶隔離（目前單人）、工具說明嘅顯示開關 |
| 實時語音 | 🟡 瀏覽器版可用 | 講→聽、逐句朗讀、靜音／鍵盤／掛斷、句子穩定切分（唔會讀出暗號） | server 端 TTS + PCM 排程、插話、雙語 EN/ZH |
| 視頻陪伴 | 🟡 專注模式 MVP | 鏡頭、本地眼（郁動偵測）、自適應上傳（1–10 秒）、結構化觀察、主動開口、你一講即停、結束入記憶 | 雙向 WebSocket、串流音訊、插話仲裁完整版、本地姿態模型 |

排序上，下一步係**雙方思考**（只改資料表同 prompt，唔需要新服務），
之後**語音**，最後**視頻**。語音同視頻都一定要先過 HTTPS。

## 12. HTTPS（做語音/相機之前必須）

iOS 只准 HTTPS 用麥克風／相機。

```bash
./make-cert.sh && python3 app.py --https     # 自簽，手機要接受警告
# 或者最穩：
brew install cloudflared && cloudflared tunnel --url http://localhost:8000
```

## 13. 備份

```bash
mkdir -p backups && cp memory.db "backups/memory-$(date +%F).db"
```

備份要試過還原先算數。

## 14. 安全（重要）

呢個 app 冇登入：

- 同一個 Wi-Fi 嘅任何人都開得到你嘅對話、記憶，**改得到你嘅 code**
- 唔好 router port-forward 出公網
- 出街用就加 Cloudflare Access 或 Tailscale
- 改 code 之前，至少備份一次 `app.py`（儲存時已經自動留底）

## 15. 檔案結構

```
starhub-lite/
├── app.py                  # HTTP + SQLite + LLM + 記憶 + 工具迴圈
├── mcp_client.py           # 極簡 MCP client（stdio / streamable http）
├── static/app.html         # 手機介面（單檔，冇 build step）
├── static/manifest.webmanifest + icon-*.png
├── persona.md              # 人格設定
├── .env.example
├── make-cert.sh            # 自簽憑證
├── start.command           # 雙擊啟動
├── tunnel.sh               # 一鍵開臨時 HTTPS（cloudflared）
├── selftest.py             # 42 項驗收（temp 環境，唔會掂真 DB）
├── CHECKLIST.md            # 手機逐項實測清單
├── uploads/                # 你喺 app 內上傳嘅相／檔案（唔會入備份）
├── docs/                   # 截圖（首頁／對話／加入內容／模型／MCP／語音／專注）
└── dev/
    ├── mock_llm.py         # 假 LLM，離線試 UI
    ├── fake_mcp.py         # 假 MCP（stdio），測工具迴圈
    └── fake_mcp_http.py    # 假 MCP（http + SSE）
```

## 16. 同 AI 迭代嘅正確講法

一次一件事，講「邊份 PDF、第幾章、要見到咩」：

> 照《雙方思考功能實現教程》第 1–5 章，加人類附言欄同 `read_user_thought` 工具。
> 先寫一個會失敗嘅測試（紅），再改到過（綠）。改完要跑得返，唔好一次改三樣。

## 17. 環境檢查（手機實測用）

「設」→ **環境檢查**：一次過列出瀏覽器層（HTTPS、相機、麥克風、語音）同伺服器層
（Python、資料庫、模型接口、MCP、憑證、磁碟）嘅狀態，唔通嘅項目直接寫「點修」。

![環境檢查](docs/diag.png)

- 淺檢查：唔會花錢、唔會連模型
- 「深入檢查模型」：真連一次，量延遲
- 「檢查 MCP」：逐個伺服器連一次，數工具

手機實測逐步清單：[CHECKLIST.md](CHECKLIST.md)

## 18. 驗收（一鍵跑）

```bash
python3 selftest.py
```

佢會喺 temp 目錄複製一份乾淨專案，起假 LLM、假 MCP（stdio + http）、假 HTTPS，
逐項跑 38 個檢查，唔會掂你真正嘅 `memory.db`：

| 組 | 檢查 |
|---|---|
| 聊天／記憶 | 串流、暗號剝除、水位線打標、摘要標籤、磁鐵召回 |
| 雙方思考 | 標記、讀取工具、seen 時間、已讀 409、超長 400 |
| MCP | stdio 儲存／測試／呼叫、http SSE、聊天工具迴圈（真係執行） |
| 編輯器 | 清單、讀、寫、自動備份、路徑穿越防護 |
| 專注模式 | 開場、首次觀察、too_soon、same_frame、完場摘要、寫入記憶 |
| 語音 | 句子事件、唔讀暗號、能力查詢 |
| 重啟 | 重啟後仲上得返 |
| 升級 | 舊 schema 自動加欄、舊資料完整 |
| HTTPS | 起得返、回報 secure |
| 診斷 | 淺檢查唔花錢、模型真連、MCP 逐個連 |
| 外殼 | 多對話、重 roll、修改、分支、刪除、搜尋、上傳附件、賬本 |
| 角色／世界書 | 角色 CRUD、開場白、人格注入；世界書三種觸發 |

最近一次結果：**74 PASS / 0 FAIL**。

## 19. 冇 Key 都想試 UI？

```bash
python3 dev/mock_llm.py 8899
LLM_API_BASE=http://127.0.0.1:8899/v1 LLM_API_KEY=x LLM_MODEL=mock python3 app.py
```

測試 MCP：`python3 dev/fake_mcp.py`（stdio）或 `python3 dev/fake_mcp_http.py 8898`（http）。

## 20. 角色（新）

「☰ → 角色」可以開多個協作者：名字、標籤、人格、開場白。㩒角色卡就將**目前對話**換成佢；
開新對話可以揀角色，開場白會自動入對話。人格會覆蓋 `persona.md`，寫入 prompt 嘅 `[persona]`。

![角色](docs/roles.png)

## 21. 完整版路線圖

你話要「完整版」——Möbius 有 20+ 個模組，以下係對應清單同現況（✅ 有、🟡 簡化、⏳ 未做）：

| 模組 | 現況 | 下一步 |
|---|---|---|
| 對話 / 多對話 / 分支 | ✅ | — |
| 記憶（標籤＋召回） | ✅ | 自動摘要、重要度 |
| 雙方思考（心底話） | ✅ | 多用戶 |
| 角色 roles | ✅ | 角色卡頭像上傳 |
| 世界書 lorebook | ✅ | 常駐／關鍵詞／遞歸（下步：遞歸多層、優先級 UI） |
| 朋友圈 moments | 🟡 | 發帖／讚／留言＋角色回覆（下步：定時自動發、圖片） |
| 主動訊息 | 🟡 專注模式有 | 定時／事件觸發 |
| 語音 VoiceUI | 🟡 瀏覽器 | 波形、打斷、server PCM |
| 錢包 wallet | ⏳ | 記帳＋動作標記 |
| 日曆 calendar-ai | ⏳ | 提醒、日程注入 |
| 群組 groups | ⏳ | 多角色同場 |
| 共讀 reading / notebook | ⏳ | 角色陪讀、筆記 |
| 商店 shop / peek / side-chat | ⏳ | 最後 |
| 主題 / 桌布 / 外觀 | ⏳ | 外觀、精調、思考流光 |
| 多供應商帳戶 | ⏳ | 供應商＋Key 清單 |
| APK / 同步 / 加密 | ⏳ | 最後 |

建議節奏：**每週 1–2 個模組**，每個都要過 `selftest.py` 同手機實測。完整版大約 4–6 週。

## 22. 世界書（新）

「☰ → 世界書」：每條設定有名、關鍵詞、模式、內容。

- **常駐**：每次都在（用喺世界觀、硬規則）
- **關鍵詞**：你講到先注入（例：講「舊屋」先出舊屋設定）
- **遞歸**：命中其他設定先出現（二層關聯）

命中先入 prompt 嘅 `[world]`，唔命中唔花 token；有 1200 字預算，超咗由低優先嘅開始截。
開場白、角色、世界書三者可以一齊用。

![世界書](docs/lore.png)

## 23. UI 改版（Möbius 手機感）

- **桌布**：晨霧／暖砂／夜藍，鋪滿成部機（連 header 同 footer）
- **狀態欄**：時間、訊號、電量；可喺「佈局」關掉
- **App 圖示格**：對話／角色／世界書／記憶／語音／專注／工具／設定
- **iMessage 氣泡**：你嘅係藍色漸變、右邊；小機係灰色、左邊；圓角尾巴
- **夜藍桌布**：氣泡、文字自動轉深色底

「▤ 佈局」可以即時換桌布、開關狀態欄、改氣泡樣式（逐句／段落／劇本）同兩個名字。

## 24. 朋友圈（新）

「🌸 朋友圈」或「☰ → 朋友圈」：角色會發帖，你可以讚、留言，角色會用自己人格回你一句。
「＋」留空＝叫佢自己寫一條（會參考角色人格同最近記憶）。

![朋友圈](docs/moments.png)

## 25. 伺服器語音（C）

`/api/tts` 用 macOS 內建 `say`（預設 Sinji 粵語）＋ `afconvert` 轉 m4a，零依賴、免 key。
通話畫面會優先播伺服器音檔；失敗（例如唔係 macOS）自動退回瀏覽器 TTS。

驗證：`curl -X POST /api/tts -d '{"text":"你好"}'` 回 `audio/mp4`（本機實測 13KB）。

> 下一步 A（官方 MCP SDK）要 Python 3.10+；D（Pipecat 實時語音）要獨立進程。兩者都要另開一輪做，唔可以同 C 一次過上。

## Phase 2 surfaces

Phase 2 adds three read-only product surfaces while retaining the existing app:

- **Archive** indexes uploaded image/video/audio files and active memory summaries.
- **Training Slip** summarizes saved Focus sessions and observations.
- **Device Hub** shows local server, HTTPS/voice and configured MCP status.

See `PHASE2-CHANGELOG.md` for implementation details and limitations. The Phase 2 API additions do not change the SQLite schema.


## 12. Mobicus 新功能與使用教程

- **逐次工具批准**：AI 可自行提出內建工具或已啟用 MCP 工具呼叫；每次執行前都會彈出批准視窗。你按「Yes / 只允許這次」才執行，按「No / 拒絕」或 180 秒逾時則取消。批准不會永久授權。
- **重新連線**：API 讀取會避免使用舊快取，遇到暫時網絡錯誤會有限次重試；瀏覽器恢復連線或從背景返回時，會自動更新對話列表與訊息。
- **品牌**：網站標題、登入頁及 PWA 名稱改為 Mobicus。
- **完整操作教程**：登入後選單 →「使用教程」，或直接開啟 `/guide.html`。教程包含首次接入、聊天、MCP、工具批准、Memory Center、角色、安全及排錯流程圖。

工具批准流程：

```text
你提出任務 → AI 選擇工具 → Mobicus 顯示工具名稱與參數
                                  ├─ Yes → 執行這一次 → 回傳真實結果
                                  └─ No  → 不執行 → AI 以拒絕結果繼續回覆
```

**注意**：這次改善了暫時性 API 讀取失敗及網絡恢復行為，但若仍然頻繁斷線，應查看 VPS systemd 日誌、瀏覽器 Network/Console 及反向代理記錄；不能單憑前端改善就保證所有卡頓已解決。

### 安全資料庫遷移預演工具

Release 1 加入 `release_migration_check.py`。它會以 SQLite backup API 將指定的既有資料庫複製到暫存目錄，只對暫存副本執行兩次 `app.init_db()`，並檢查：

- SQLite integrity check。
- 舊訊息筆數及內容指紋有否改變。
- Release 1 所需新資料表是否建立。
- 原有 settings（包括既有 Gateway／Serein 設定）是否保留。
- 第二次啟動遷移是否仍然成功。

執行方式（傳入既有資料庫路徑；工具不會對來源資料庫執行遷移）：

```bash
python3 release_migration_check.py /path/to/copied/memory.db
```

工具只輸出檢查結果、筆數及設定項目數，不會輸出對話內容、設定值或 API Key。CI 已用隔離測試資料庫驗證此工具；正式發布前仍須對 production database 的一致性副本執行同一預演，並另行完成備份還原演習。

## Mobicus Release 1 — 新功能開發狀態

> **開發分支說明（2026-11-28）**：以下記錄目前開發分支的功能基礎與驗收限制。此段不代表功能已部署到正式網站。正式發布前仍須完成資料庫遷移演練、備份／回復測試及桌面與 iPhone 實機驗收。

### Podcast

目前開發分支包含 Podcast 頻道／單集管理與每日播放紀錄的後端基礎：

- 可建立自訂頻道及加入單集音訊來源。
- 每日播放紀錄支援開始、保存進度及繼續播放。
- Podcast GET 及所有播放動作使用伺服器設定的 `mobicus_timezone` 日期；前端先取得伺服器日期，避免瀏覽器時區不同導致開始／進度／完成請求被錯誤拒絕。
- Media Session 的 Lock Screen actions 個別安全註冊，避免不支援的 action 令播放器初始化中斷。
- 每個本地日期只允許完成一集；完成後當日不能再完成第二集。
- 完成請求必須提供接近音訊結尾的播放位置；日期由伺服器按設定時區判定，不能只靠瀏覽器傳入日期。
- 播放進度必須屬於當日已開始的同一集；拒絕非有限數值及越界數值。
- 播放器不應自動播放下一集。

**尚待驗收／擴充**：iPhone Safari 背景播放與 Lock Screen 控制、RSS 自動匯入、AI 推薦、Apple Podcasts catalog 連結，以及 IELTS 內容推薦。外部 Apple Podcasts 播放無法可靠回報 Mobicus 的完成狀態，因此不能用它作為每日完成鎖定的唯一依據。

### Automatic Memory Compression

目前開發分支包含 experience 分段、每日彙總及對話上下文整合的後端基礎：

- 將累積對話整理成可回顧的 experience segments。
- 以排程彙總前一日經驗，預設每日凌晨 4 時執行。
- 將昨日摘要與今日經驗提供給後續對話使用。
- 記錄實際處理的對話事件；不把模型隱藏的 Chain of Thought 當成可保存記憶。
- 摘要模型暫時失敗時不推進訊息 watermark，保留錯誤紀錄並由後續 worker tick 重試；每日彙總完成後不會重複建立同日回顧。

**尚待驗收**：重啟後補跑、重複執行冪等性、時區／夏令時間邊界、摘要失敗重試、低成本模型實際呼叫，以及正式資料庫遷移測試。

### Scheduled Character Interactions

目前開發分支包含角色排程與背景處理的後端基礎：

- 可設定角色聯絡排程、星期及時區。
- 支援 Quiet Hours 與近期使用者活動時暫緩。
- 背景工作程序負責檢查到期排程及處理記憶彙總。
- AI 生成前先以 `schedule_id + local_date` 建立唯一 processing claim，避免多個 worker 重複生成／發送同一天的角色訊息。
- Worker 中斷留下的 processing claim 超過 10 分鐘會被重新接管；失敗的執行可在下一輪重試。

**尚待驗收**：真實服務重啟情境與多程序併發壓力測試、跨時區測試、推送失敗重試、iOS Web Push 實機驗收，以及角色主動訊息的完整 UI 設定流程。

### 其他 Release 1 基礎

- **Companion Studio**：Persona Masks、關係事件、Pending Thoughts、Daily Experiences 及 Life Log 的基礎。
- **Serein security**：Gateway key 加密儲存、嚴格 URL／網路目的地限制及安全測試。
- **Messaging foundation**：訊息紀錄與搜尋相關基礎、Push endpoint 驗證及回歸測試。
- **Gateway reliability**：認證錯誤（HTTP 401／403）不再當成可切換供應商的暫時性錯誤。

### Release 驗收狀態

| 項目 | 狀態 |
|---|---|
| 開發分支自動化測試 | 最新 commit `f31b9862`：StarHub Lite self-test 141 PASS / 0 FAIL；Mobicus development checks PASS |
| Podcast 後端限制與測試 | 已加入；仍需端到端及 iPhone 驗收 |
| Memory Compression 排程 | 有後端基礎；仍需冪等性、重啟及時區測試 |
| Scheduled Interactions | 有後端基礎；仍需重複發送、Push 及實機測試 |
| 隔離測試資料庫的舊 schema 升級／新表建立／既有設定保留／二次啟動 | 已通過；141 PASS / 0 FAIL，新增 snapshot migration tool test PASS |
| Production database migration（以正式資料庫副本演練） | 未完成 |
| Production backup／rollback rehearsal | 未完成 |
| Desktop／iPhone acceptance | 未完成 |
| Production deployment | 未發布；須經獨立發布批准 |

> **安全提醒**：開發分支的功能、測試結果及 README 說明，不代表正式網站已更新。不要把未驗收的開發分支直接部署到 production。
