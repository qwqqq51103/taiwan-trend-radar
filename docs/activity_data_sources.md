# 活動資料真實化策略

活動平台 API 尚未取得前，系統改採「公開候選來源 + 多平台熱度驗證」。

## 已啟用的資料來源

- `event_platform`：保留 collector 名稱，但不再產生 KKTIX/Accupass/OPENTIX/Klook/KKday fake/stub 資料。
- `public_event`：從 `data/watchlist_events.csv` 讀取公開來源。
- 預設 watchlist 已啟用文化部 iCulture 藝文活動開放資料：
  `https://cloud.culture.tw/frontsite/trans/SearchShowAction.do?method=doFindTypeJ&category=all`

文化部資料可提供活動名稱、日期、網址、地點、來源與點閱數。它只能證明「活動存在」，不能單獨證明爆紅。

## Watchlist 欄位

`data/watchlist_events.csv` 支援：

- `name`：來源或活動名稱。
- `url`：公開網址。
- `city`：城市，例：台北、台中、高雄、全台。
- `category`：活動分類。
- `source_type`：`culture_json`、`rss`、`ical`、`html`。
- `provider`：來源名稱。
- `is_active`：`1` 啟用，`0` 停用。
- `notes`：備註。

## 判斷方式

- 只有 `public_event`：LOW 可信度，candidate-only，不放入立即拍攝。
- `public_event + news`：仍偏行銷/曝光訊號，需人工確認。
- `public_event + youtube` 或 `public_event + google_trends`：才可能被視為真正升溫。

## 建議流程

1. 在 `data/watchlist_events.csv` 加入場館、政府、品牌公開活動頁。
2. 執行 `python main.py collect`。
3. 執行 `python main.py score`。
4. 執行 `python main.py report`。
5. 檢查報告中「疑似業配或資料偏單一」與「可觀察題材」。
