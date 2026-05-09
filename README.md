# Taiwan Trend Radar V1

台灣社群爆紅內容預測系統（Trend Radar AI）V1。  
這個版本聚焦在「短時間異常成長，但還沒完全被吃完紅利」的內容訊號偵測，並提供可直接執行的每日流程：

`collect -> score -> report -> send`

## 1. 專案架構

```text
.
├─ main.py
├─ config.py
├─ database.py
├─ scoring.py
├─ email_sender.py
├─ ai_reporter.py
├─ keyword_manager.py
├─ logger_config.py
├─ README.md
├─ requirements.txt
├─ .env.example
├─ collectors/
│  ├─ __init__.py
│  ├─ base_collector.py
│  ├─ youtube_collector.py
│  ├─ google_trends_collector.py
│  ├─ google_places_collector.py
│  ├─ event_platform_collector.py
│  ├─ news_collector.py
│  ├─ instagram_collector_stub.py
│  └─ tiktok_collector_stub.py
├─ repositories/
│  ├─ __init__.py
│  ├─ keyword_repository.py
│  ├─ item_repository.py
│  ├─ metric_repository.py
│  ├─ score_repository.py
│  └─ report_repository.py
├─ prompts/
│  └─ daily_trend_report_prompt.txt
├─ sql/
│  ├─ 001_create_tables.sql
│  └─ 002_seed_keywords.sql
└─ logs/
   └─ trend_radar.log
```

## 2. 功能說明

### 2.1 關鍵字管理
- 從 `trend_keywords` 讀取啟用中關鍵字。
- 每個關鍵字包含類別、城市、權重、啟用狀態。

### 2.2 Collector
- `YouTubeCollector`
  - 使用 YouTube Data API 搜尋近 1/3/7 天影片。
- `GoogleTrendsCollector`
  - 使用 `pytrends` 取得台灣搜尋趨勢分數。
- `GooglePlacesCollector`
  - 使用 Google Places API 搜尋地點、評論數與評分。
- `EventPlatformCollector`
  - V1 提供可擴充 provider registry 與 fake/stub。
- `NewsCollector`
  - 使用 Google News RSS 取得近期新聞訊號。
- `InstagramCollectorStub`
  - 保留未來串接 Instagram Graph API。
- `TikTokCollectorStub`
  - 保留未來串接 TikTok Research API。

### 2.3 評分
- `growth_score`
- `platform_score`
- `engagement_score`
- `freshness_score`
- `shooting_score`
- `final_score`

公式：

```text
final_score =
growth_score * 0.40
+ platform_score * 0.25
+ engagement_score * 0.20
+ freshness_score * 0.10
+ shooting_score * 0.05
```

### 2.4 報告
- 若有 `OPENAI_API_KEY`，走 OpenAI 相容 `/chat/completions`。
- 若沒有 LLM 設定或呼叫失敗，改用本機模板輸出完整中文報告。

### 2.5 Email
- 支援 Gmail App Password。
- 每次寄送成功/失敗/略過都寫入 `trend_email_logs`。

## 3. 安裝教學

### 3.1 Python 環境

建議使用 Python 3.11 以上。

Windows PowerShell：

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Linux / macOS：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3.2 建立 MySQL 資料庫

先登入 MySQL：

```sql
SOURCE sql/001_create_tables.sql;
SOURCE sql/002_seed_keywords.sql;
```

若你是用命令列：

```bash
mysql -u root -p < sql/001_create_tables.sql
mysql -u root -p trend_radar < sql/002_seed_keywords.sql
```

### 3.3 設定 `.env`

複製 `.env.example` 為 `.env`，再填入你的設定：

```text
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=password
MYSQL_DATABASE=trend_radar

SMTP_HOST=smtp.gmail.com
SMTP_PORT=465
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your_app_password
EMAIL_RECEIVER=receiver@gmail.com

YOUTUBE_API_KEY=
GOOGLE_MAPS_API_KEY=
OPENAI_API_KEY=

APP_TIMEZONE=Asia/Taipei
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
ENABLE_FAKE_DATA=true
ENABLE_LIVE_COLLECTORS=false
MYSQL_CONNECT_TIMEOUT=10
LOG_LEVEL=INFO
```

## 4. 執行方式

### 4.1 單步執行

```bash
python main.py collect
python main.py score
python main.py report
python main.py send
```

### 4.2 每日完整流程

```bash
python main.py daily
```

流程如下：

1. 讀取 `trend_keywords`
2. 呼叫各 Collector
3. 寫入 `trend_items`
4. 寫入 `trend_item_sources`
5. 寫入 `trend_metrics_daily`
6. 計算 `trend_scores`
7. 產生 `trend_reports`
8. 寄送 Email
9. 寫入 `trend_email_logs`

## 5. Fake Mode 測試

若目前沒有 API key，可保留：

```text
ENABLE_FAKE_DATA=true
ENABLE_LIVE_COLLECTORS=false
```

With `ENABLE_FAKE_DATA=true`, external live collectors are off by default so the
`daily` command can finish without waiting on Google Trends, Google News,
YouTube, or Places. Set `ENABLE_LIVE_COLLECTORS=true` to call real external
sources.

此時：
- YouTube / Trends / Places / Event / News 會使用 fallback 或 fake sample。
- IG / TikTok 仍只會輸出 stub log，不會違規抓資料。
- 可以完整測試 `daily` 流程。

## 6. Windows 工作排程器設定

### 方法一：工作排程器 GUI

1. 開啟「工作排程器」。
2. 建立基本工作。
3. 名稱填入：`Taiwan Trend Radar Daily`
4. 觸發程序：每日。
5. 動作：啟動程式。
6. 程式或指令碼：

```text
python
```

7. 新增引數：

```text
main.py daily
```

8. 起始於：

```text
C:\Users\chiat\Desktop\台灣社群爆紅內容預測系統
```

### 方法二：PowerShell 建立排程

```powershell
$action = New-ScheduledTaskAction -Execute "python" -Argument "main.py daily" -WorkingDirectory "C:\Users\chiat\Desktop\台灣社群爆紅內容預測系統"
$trigger = New-ScheduledTaskTrigger -Daily -At 09:00
Register-ScheduledTask -TaskName "Taiwan Trend Radar Daily" -Action $action -Trigger $trigger -Description "台灣爆紅趨勢雷達每日任務"
```

## 7. Linux crontab 設定方式

編輯 crontab：

```bash
crontab -e
```

每天早上 9 點執行：

```cron
0 9 * * * cd /path/to/trend-radar && /path/to/python main.py daily >> logs/cron.log 2>&1
```

## 8. 測試方式

### 8.1 最小流程測試

1. 建立 `.env`
2. MySQL 匯入 SQL
3. `ENABLE_FAKE_DATA=true`
4. 執行：

```bash
python main.py daily
```

### 8.2 建議驗證清單

- `trend_keywords` 是否有資料
- `trend_items` 是否建立項目
- `trend_item_sources` 是否依 `(source, external_id)` 去重
- `trend_metrics_daily` 是否同日 upsert
- `trend_scores` 是否成功計算
- `trend_reports` 是否有文字報告
- `trend_email_logs` 是否寫入結果

### 8.3 語法檢查

```bash
python -m compileall .
```

## 9. 趨勢階段說明

- `A_ALREADY_VIRAL`：已經爆紅
- `B_FAST_GROWING`：快速成長
- `C_EARLY_SIGNAL`：早期訊號
- `D_HIGH_POTENTIAL`：高潛力
- `E_SPONSORED_SUSPECT`：疑似業配推動
- `F_NOT_RECOMMENDED`：不建議跟拍

## 10. 未來擴充建議

### 10.1 Instagram / TikTok
- 以官方 API 為主，不使用違反條款的暴力爬蟲。
- 加入 hashtag、Reels、地標、影片互動成長率。
- 可為短影音題材單獨建立 `short_video_topics` 聚合表。

### 10.2 Dashboard
- 可使用 FastAPI + Jinja2 或 Streamlit 快速做管理後台。
- 顯示每日 TOP 20、趨勢階段分佈、平台來源比例、城市熱區。
- 加入 item drill-down，查看近 7 天指標變化折線圖。

### 10.3 評分升級
- 納入 keyword weight。
- 增加小帳號自然擴散偵測。
- 增加「疑似媒體推動 / 品牌推動 / 真實消費者擴散」分類器。
- 加入更多異常偵測方法，例如 z-score、EWMA、移動平均偏差。

### 10.4 資料來源擴充
- KKTIX / Accupass / OPENTIX 官方資料串接。
- KKday / Klook 官方搜尋 API 或合作 feed。
- PTT / Dcard / Threads 合法資料源或第三方授權資料。

## 11. 開發進度表

| 項目 | 狀態 | 說明 |
|---|---|---|
| MySQL 建表 SQL | 完成 | `sql/001_create_tables.sql` |
| 關鍵字 seed | 完成 | `sql/002_seed_keywords.sql` |
| 設定檔與環境變數 | 完成 | `config.py`、`.env.example` |
| SQLAlchemy 模型 | 完成 | `database.py` |
| Repository 層 | 完成 | `repositories/` |
| Keyword Manager | 完成 | `keyword_manager.py` |
| YouTube Collector | 完成 | 真實 API + fake fallback |
| Google Trends Collector | 完成 | `pytrends` + fallback |
| Google Places Collector | 完成 | 真實 API + fallback |
| Event Platform Collector | 完成 | provider skeleton + fake stub |
| News Collector | 完成 | Google News RSS |
| Instagram / TikTok Stub | 完成 | 保留 API 介面 |
| 趨勢評分 | 完成 | `scoring.py` |
| AI / 模板報告 | 完成 | `ai_reporter.py` |
| Email 寄送 | 完成 | `email_sender.py` |
| CLI 流程 | 完成 | `main.py` |
| 排程文件 | 完成 | README 第 6、7 節 |
| 測試說明 | 完成 | README 第 8 節 |

## 12. 注意事項

- 若 `MYSQL_DATABASE` 尚未建立，請先手動匯入 SQL。
- 若沒有 API key，請開啟 fake mode 測試流程。
- `pytrends` 為非官方工具，實務上建議保留 fallback 與重試機制。
- 初版分數模型偏規則式，後續可再導入機器學習或更多社群訊號。
