"""F1 資料擷取（Basketball-Reference 端）：球員清單、逐場數據、賽程。

NBA 官網（stats.nba.com）常封鎖 Colab 等雲端主機，因此預設改從
https://www.basketball-reference.com 讀取，輸出欄位與 nba_client 完全相同，分析程式不用改。

使用規則：Sports Reference 限制每分鐘最多 20 次請求，超過會被封鎖 1 小時。
本模組每次請求至少間隔 3.5 秒，並把結果快取在 cache/bbref-<賽季>/，12 小時內重跑不會重抓；
一旦收到 429（請求過多）就立刻停止，不重試，避免封鎖時間延長。
"""
import os
import re
import time

import pandas as pd

BASE = "https://www.basketball-reference.com"
HEADERS = {"User-Agent": "heiheipang-club/1.0 (student fantasy-basketball project)"}
MIN_INTERVAL = 3.5            # 秒；20 次／分鐘 = 3 秒一次，多留一點餘裕
CACHE_HOURS = float(os.getenv("CACHE_HOURS", "12"))   # 快取幾小時內有效（報告前先跑一次即可）
MONTHS = ["october", "november", "december", "january", "february", "march", "april"]
# Basketball-Reference 有三隊縮寫和 NBA／Yahoo 不同，統一轉成 NBA 寫法
TEAM_FIX = {"BRK": "BKN", "PHO": "PHX", "CHO": "CHA"}

_last_request = [0.0]
# 快照模式：只讀 data/snapshot 裡事先抓好的檔案，完全不連網站。
# Basketball-Reference 會封鎖 Google Colab 等雲端主機（HTTP 403），上台示範時用這個模式。
OFFLINE = [False]


class BBRefError(RuntimeError):
    pass


class RateLimited(BBRefError):
    """收到 429：已被暫時封鎖，應停止所有請求。"""


def _get(url: str) -> str:
    import requests
    wait = MIN_INTERVAL - (time.monotonic() - _last_request[0])
    if wait > 0:
        time.sleep(wait)
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
    finally:
        _last_request[0] = time.monotonic()
    if resp.status_code == 429:
        raise RateLimited("Basketball-Reference 回應 429（請求太頻繁），約 1 小時後再試；已抓到的資料有快取，不會重抓")
    if resp.status_code == 403:
        raise BBRefError(f"{url} 回應 HTTP 403：網站拒絕這台主機連線（Google Colab 等雲端主機常被封鎖）。"
                         "請改用快照：加上 --snapshot data/snapshot")
    if resp.status_code != 200:
        raise BBRefError(f"{url} 回應 HTTP {resp.status_code}")
    resp.encoding = "utf-8"
    return resp.text


def _soup(html: str):
    from bs4 import BeautifulSoup
    # 部分表格被包在 HTML 註解裡（網頁用 JavaScript 才顯示），先把註解記號拿掉
    return BeautifulSoup(html.replace("<!--", "").replace("-->", ""), "lxml")


def _cell(row, *stats):
    """依 data-stat 取儲存格；網站改版過欄位代號，所以接受多個候選名稱。"""
    for s in stats:
        c = row.find(["td", "th"], attrs={"data-stat": s})
        if c is not None:
            return c
    return None


def _text(row, *stats) -> str:
    c = _cell(row, *stats)
    return c.get_text(strip=True) if c is not None else ""


def _fresh(path: str) -> bool:
    if OFFLINE[0]:
        if not os.path.exists(path):
            raise BBRefError(f"快照裡沒有 {os.path.basename(path)}，請先在連得到網站的電腦執行 scripts/update_snapshot.py")
        return True
    return os.path.exists(path) and time.time() - os.path.getmtime(path) < CACHE_HOURS * 3600


def use_snapshot(snapshot_dir: str, season_year: int) -> str:
    """切換成快照模式，回傳快照的擷取時間（供畫面與執行紀錄顯示）。"""
    folder = os.path.join(snapshot_dir, f"bbref-{season_year}")
    if not os.path.isdir(folder):
        raise BBRefError(f"找不到快照資料夾 {folder}")
    OFFLINE[0] = True
    info = os.path.join(folder, "snapshot_info.txt")
    return open(info, encoding="utf-8").read().strip() if os.path.exists(info) else "（未記錄擷取時間）"


def _cache(cache_dir: str, season_year: int, name: str) -> str:
    folder = os.path.join(cache_dir, f"bbref-{season_year}")
    if not OFFLINE[0]:
        os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, name)


# ---------- 球員清單 ----------
def parse_player_index(html: str) -> list:
    """從「本季場均」頁面取出 [{'id': 'jokicni01', 'full_name': 'Nikola Jokić'}, ...]。"""
    players = {}
    for a in _soup(html).select('td[data-stat="name_display"] a, td[data-stat="player"] a'):
        m = re.search(r"/players/\w/([\w.]+)\.html", a.get("href", ""))
        if m and m.group(1) not in players:          # 季中被交易的球員會出現多列
            players[m.group(1)] = a.get_text(strip=True)
    return [{"id": pid, "full_name": name} for pid, name in players.items()]


def load_player_index(season_year: int, cache_dir: str = "cache") -> list:
    """本季有出賽紀錄的所有球員。本季還沒上場的球員不會在名單裡（會列入待確認）。"""
    path = _cache(cache_dir, season_year, "players.csv")
    if _fresh(path):
        return pd.read_csv(path, dtype=str).to_dict("records")
    players = parse_player_index(_get(f"{BASE}/leagues/NBA_{season_year}_per_game.html"))
    if not players:
        raise BBRefError("球員清單頁面解析不到任何球員（網站可能改版）")
    pd.DataFrame(players).to_csv(path, index=False)
    return players


# ---------- 逐場數據 ----------
_LOG_TABLE_IDS = ("player_game_log_reg", "pgl_basic")
_NUM = {"FGM": ("fg",), "FGA": ("fga",), "FTM": ("ft",), "FTA": ("fta",), "FG3M": ("fg3",),
        "REB": ("trb",), "AST": ("ast",), "STL": ("stl",), "BLK": ("blk",), "TOV": ("tov",), "PTS": ("pts",)}


def _minutes(text: str):
    if not text:
        return None
    if ":" in text:
        m, s = text.split(":")[:2]
        return int(m) + int(s) / 60
    try:
        return float(text)
    except ValueError:
        return None                                   # Inactive、Did Not Play 等


def parse_gamelog(html: str) -> pd.DataFrame:
    """把球員逐場頁面轉成 nba_api PlayerGameLog 相同欄位（只取例行賽、有上場的比賽）。"""
    soup = _soup(html)
    table = next((soup.find("table", id=t) for t in _LOG_TABLE_IDS if soup.find("table", id=t)), None)
    if table is None:   # 後備：找第一個有 fga 欄位、且不是季後賽的表格
        table = next((t for t in soup.find_all("table")
                      if t.find(attrs={"data-stat": "fga"}) and "post" not in (t.get("id") or "")
                      and "playoff" not in (t.get("id") or "")), None)
    rows = []
    if table is not None and table.tbody is not None:
        for tr in table.tbody.find_all("tr"):
            if "thead" in (tr.get("class") or []):
                continue
            mins = _minutes(_text(tr, "mp"))
            game_date = _text(tr, "date", "date_game")
            if mins is None or not game_date:
                continue
            team = _text(tr, "team_name_abbr", "team_id")
            opp = _text(tr, "opp_name_abbr", "opp_id")
            away = _text(tr, "game_location") == "@"
            row = {"GAME_DATE": game_date,
                   "MATCHUP": f"{TEAM_FIX.get(team, team)} {'@' if away else 'vs.'} {TEAM_FIX.get(opp, opp)}",
                   "MIN": round(mins, 2)}
            for col, stats in _NUM.items():
                v = _text(tr, *stats)
                row[col] = float(v) if v not in ("", None) else 0.0
            rows.append(row)
    cols = ["GAME_DATE", "MATCHUP", "MIN"] + list(_NUM)
    return pd.DataFrame(rows, columns=cols)


def fetch_gamelog(player_id: str, season_year: int, cache_dir: str = "cache") -> pd.DataFrame:
    path = _cache(cache_dir, season_year, f"{player_id}.csv")
    if _fresh(path):
        return pd.read_csv(path)
    df = parse_gamelog(_get(f"{BASE}/players/{player_id[0]}/{player_id}/gamelog/{season_year}"))
    df.to_csv(path, index=False)
    return df


# ---------- 賽程 ----------
def _team_from_cell(cell) -> str:
    a = cell.find("a") if cell is not None else None
    m = re.search(r"/teams/(\w{3})/", a.get("href", "")) if a else None
    code = m.group(1) if m else ""
    return TEAM_FIX.get(code, code)


def parse_schedule(html: str) -> pd.DataFrame:
    rows = []
    for tr in _soup(html).select("table#schedule tbody tr"):
        if "thead" in (tr.get("class") or []):
            continue
        d = _text(tr, "date_game", "date")
        home = _team_from_cell(_cell(tr, "home_team_name"))
        away = _team_from_cell(_cell(tr, "visitor_team_name"))
        if d and home and away:
            rows.append({"GAME_DATE": pd.to_datetime(d, format="mixed").date(), "HOME": home, "AWAY": away})
    return pd.DataFrame(rows, columns=["GAME_DATE", "HOME", "AWAY"])


def _months_between(start, end) -> list:
    out, cur = [], pd.Timestamp(start).replace(day=1)
    while cur <= pd.Timestamp(end):
        name = cur.strftime("%B").lower()
        if name in MONTHS:
            out.append(name)
        cur = (cur + pd.DateOffset(months=1)).replace(day=1)
    return out


def fetch_schedule(season_year: int, start, end, cache_dir: str = "cache") -> pd.DataFrame:
    """只抓對戰週涵蓋的月份（通常 1～2 頁），回傳 GAME_DATE、HOME、AWAY。"""
    frames = []
    for month in _months_between(start, end):
        path = _cache(cache_dir, season_year, f"schedule-{month}.csv")
        if _fresh(path):
            frames.append(pd.read_csv(path))
            continue
        df = parse_schedule(_get(f"{BASE}/leagues/NBA_{season_year}_games-{month}.html"))
        df.to_csv(path, index=False)
        frames.append(df)
    if not frames or all(f.empty for f in frames):
        raise BBRefError(f"{start}～{end} 的賽程解析不到任何比賽")
    return pd.concat(frames, ignore_index=True)
