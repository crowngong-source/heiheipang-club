# 黑黑胖俱樂部（heiheipang-club）

Yahoo Fantasy 籃球「九大類別對戰制（H2H 9-Cat）」聯盟分析工具：
自動抓取全聯盟名單與 NBA 數據，產出聯盟排名、本週對戰預測、交易評估，寫入聯盟共用的 Google Sheets。

## 專案結構

```
hhp_club/
  config.py         設定（機密值從環境變數讀取）
  yahoo_client.py   F1 Yahoo 登入、名單、本週對戰
  manual_source.py  F1 備援：從 CSV／Google 試算表讀名單與對戰表（Yahoo API 無法使用時）
  bbref_client.py   F1 Basketball-Reference 球員清單、逐場數據、賽程（預設數據來源）
  nba_client.py     F1 NBA 官網（nba_api）球員清單、逐場數據、賽程（--stats nba）
  name_matcher.py   F2 球員名字比對（重音、後綴、手動對照表、待確認清單）
  analysis.py       F3 球員平均、隊伍九大類別、聯盟排名；球員近況判讀
  matchup.py        F4 每週對戰預測
  trade.py          F5 交易評估
  sheets_writer.py  F6 整理分頁並寫入 Google Sheets／Excel
  pipeline.py       串接 F2～F6 的核心流程 build_report()
main.py             線上模式主程式
templates/          人工名單與對戰表的 CSV 範本
scripts/
  make_fixtures.py  產生離線測試資料（虛構）
  demo_offline.py   不連網，用測試資料跑完整流程
tests/test_core.py  單元與整合測試（TC01～TC13、TC18～TC29）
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

賽季預設依今天日期自動判斷（10～12 月算下一年結束的賽季，例如 2026/12 → 2026-27），
需要看別的賽季時再設 `export NBA_SEASON_YEAR=2027`。

## NBA 數據來源

預設從 [Basketball-Reference](https://www.basketball-reference.com) 抓取（NBA 官網常封鎖 Colab 等雲端主機）。
該網站限制每分鐘最多 20 次請求、超過會封鎖 1 小時，因此程式每 3.5 秒才抓一位球員：
**第一次執行約 10 分鐘**，之後 12 小時內重跑會使用 `cache/` 的快取（可用環境變數 CACHE_HOURS 調整）。若仍收到 429，程式會停止抓取並用已取得的資料繼續。
改回 NBA 官網：`python main.py ... --stats nba`。

**Google Colab 會被 Basketball-Reference 封鎖（HTTP 403）**，所以另外提供快照：
在連得到網站的電腦執行 `python scripts/update_snapshot.py`，會把名單上所有球員的逐場數據與整季賽程存到 `data/snapshot/`；
推上 GitHub 後，Colab 用 `--snapshot data/snapshot` 讀快照，完全不連網站（擷取時間會顯示在第一行）。

## 不用 Yahoo API：人工維護的名單（備援模式）

Yahoo Fantasy API 存取權還在審核、或暫時連不上時，可以改讀兩份 CSV，其餘流程（NBA 數據、分析、寫入 Google Sheets）完全相同。

1. 複製 `templates/rosters_template.csv` → `rosters.csv`，每位球員一列：
   - `team_name`：隊名（對戰表要用一模一樣的寫法）
   - `yahoo_name`：Yahoo 上顯示的球員名字（英文）
   - `status`：選填，長期傷兵填 `INJ`（不列入本週預測）
   - `position`：選填
2. 複製 `templates/matchups_template.csv` → `matchups.csv`，每組對戰一列：
   `week, start, end, team_a, team_b`（日期格式 `2026-12-14`）。整季填一次即可。
3. 執行（`data/rosters.csv` 是本聯盟 2026/12 的實際名單；`name_aliases.csv` 已補上縮寫名字的對照）：

```bash
python main.py --rosters data/rosters.csv --matchups data/matchups.csv
python main.py --rosters rosters.csv --matchups matchups.csv            # 自動挑今天所在的週
python main.py --rosters rosters.csv --matchups matchups.csv --week 9   # 指定週次
```

也可以把名單放在 Google 試算表給全聯盟一起維護：「檔案 → 共用 → 發布到網路 → 選該分頁 → CSV」，
把產生的網址直接當成 `--rosters`／`--matchups` 的值。

`oauth2.json`、`credentials.json` 已列入 `.gitignore`，請勿上傳。
