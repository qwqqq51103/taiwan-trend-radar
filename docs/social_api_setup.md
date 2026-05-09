# IG / TikTok / Threads 串接說明

## Instagram Graph API

用途：

- 抓授權 IG Business / Creator 帳號的貼文與 Reels。
- 抓指定 hashtag 的近期公開媒體。

限制：

- 需要 Meta Developer App。
- IG 帳號需為 Business 或 Creator。
- IG 帳號需連到 Facebook Page。
- Hashtag Search 有查詢數與資料欄位限制，不適合無限制掃全平台。

`.env`：

```env
INSTAGRAM_ACCESS_TOKEN=
INSTAGRAM_BUSINESS_ACCOUNT_ID=
INSTAGRAM_GRAPH_API_VERSION=v24.0
INSTAGRAM_HASHTAGS=台北展覽,台北市集,快閃店,期間限定
```

collector：

- `collectors/instagram_collector.py`

## TikTok Research API

用途：

- 用 TikTok 官方 Research API 查公開影片。
- 依 `keyword`、`region_code`、日期區間查詢影片互動數。

限制：

- 需向 TikTok 申請 Research API。
- 通常偏研究用途，需審核。
- 不建議使用非官方爬蟲作為主資料源。

`.env`：

```env
TIKTOK_RESEARCH_ACCESS_TOKEN=
TIKTOK_REGION_CODES=TW
TIKTOK_HASHTAGS=台北展覽,快閃店,台灣美食
```

collector：

- `collectors/tiktok_research_collector.py`

## Threads API

用途：

- 抓授權 Threads 帳號自己的 threads。
- 抓單篇 thread insights，例如 views、likes、replies、reposts、quotes。

限制：

- Threads API 主要是帳號管理、發文、回覆管理、成效分析。
- 目前不適合作為全平台熱門搜尋 API。
- 對這套趨勢雷達而言，Threads 比較適合作為「你自己的帳號或授權帳號內容表現」訊號。

`.env`：

```env
THREADS_ACCESS_TOKEN=
THREADS_API_BASE_URL=https://graph.threads.net/v1.0
```

Meta App 權限通常至少需要：

- `threads_basic`
- `threads_manage_insights`

如果之後要發文或管理回覆，才需要額外權限：

- `threads_content_publish`
- `threads_manage_replies`

collector：

- `collectors/threads_collector.py`

## 建議判讀

- IG/TikTok/Threads 是社群熱度訊號，不應單獨決定爆紅。
- 較可信的題材通常需要至少兩種來源同步，例如：
  `public_event + youtube`、`news + youtube`、`instagram + tiktok + news`。
- Threads 若只抓自己的帳號，應視為「自家內容成效」，不是全站趨勢。
