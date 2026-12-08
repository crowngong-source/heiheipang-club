# 黑黑胖俱樂部（heiheipang-club）

Yahoo Fantasy 籃球「九大類別對戰制（H2H 9-Cat）」聯盟分析工具：
自動抓取全聯盟名單與 NBA 數據，產出聯盟排名、本週對戰預測、交易評估，寫入聯盟共用的 Google Sheets。

## 專案結構

```
hhp_club/
  config.py         設定（機密值從環境變數讀取）
  yahoo_client.py   F1 Yahoo 登入、名單、本週對戰
  nba_client.py     F1 NBA 球員清單、逐場數據（含快取與重試）、賽程
  name_matcher.py   F2 球員名字比對（重音、後綴、手動對照表、待確認清單）
  analysis.py       F3 球員平均、隊伍九大類別、聯盟排名；球員近況判讀
  matchup.py        F4 每週對戰預測
  trade.py          F5 交易評估
  sheets_writer.py  F6 整理分頁並寫入 Google Sheets／Excel
  pipeline.py       串接 F2～F6 的核心流程 build_report()
main.py             線上模式主程式
scripts/
  make_fixtures.py  產生離線測試資料（虛構）
  demo_offline.py   不連網，用測試資料跑完整流程
tests/test_core.py  單元與整合測試（TC01～TC13）
```

## 安裝

```bash
pip install -r requirements.txt
```

## 離線測試（不需要任何帳號）

```bash
python scripts/make_fixtures.py
python -m pytest -v
python scripts/demo_offline.py --excel output/demo.xlsx
```

## 線上執行

1. 在 https://developer.yahoo.com/apps/create/ 建立 App（權限：Fantasy Sports → Read），
   把 Client ID／Secret 寫入 `oauth2.json`：`{"consumer_key": "...", "consumer_secret": "..."}`
2. Google Cloud 服務帳戶金鑰存成 `credentials.json`，並把服務帳戶 email 加為試算表編輯者。
3. 設定環境變數並執行：

```bash
export YAHOO_LEAGUE_ID=12345        # 聯盟網址中的數字
python main.py                       # 全季平均
python main.py --recent 10           # 近 10 場
python main.py --trade "黑黑胖隊|球員A,球員B|球員C"
```

`oauth2.json`、`credentials.json` 已列入 `.gitignore`，請勿上傳。
