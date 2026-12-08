"""F1 資料擷取（NBA 端）：球員清單、逐場數據、賽程。

逐場數據會存成本地快取（cache/<賽季>/<player_id>.csv），
同一天內重跑不會重新下載，降低被 NBA 網站限制連線的風險。
"""
import os
import time
from datetime import date, datetime

import pandas as pd


def load_player_index() -> list:
    from nba_api.stats.static import players
    return players.get_players()


def _cache_path(cache_dir: str, season: str, player_id: int) -> str:
    folder = os.path.join(cache_dir, season)
    os.makedirs(folder, exist_ok=True)
    return os.path.join(folder, f"{player_id}.csv")


def fetch_gamelog(player_id: int, season: str, cache_dir: str = "cache",
                  retries: int = 3, pause: float = 0.6) -> pd.DataFrame:
    path = _cache_path(cache_dir, season, player_id)
    if os.path.exists(path) and date.fromtimestamp(os.path.getmtime(path)) == date.today():
        return pd.read_csv(path)

    from nba_api.stats.endpoints import playergamelog
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            df = playergamelog.PlayerGameLog(
                player_id=player_id, season=season,
                season_type_all_star="Regular Season", timeout=30,
            ).get_data_frames()[0]
            df.to_csv(path, index=False)
            time.sleep(pause)
            return df
        except Exception as e:               # noqa: BLE001
            last_err = e
            time.sleep(pause * 2 ** attempt)  # 指數退避後重試
    raise RuntimeError(f"抓取球員 {player_id} 失敗（已重試 {retries} 次）：{last_err}")


def fetch_schedule(season: str, cache_dir: str = "cache") -> pd.DataFrame:
    """回傳整季賽程：GAME_DATE、HOME、AWAY（球隊三碼縮寫）。"""
    path = os.path.join(cache_dir, season, "schedule.csv")
    if os.path.exists(path):
        return pd.read_csv(path)
    from nba_api.stats.endpoints import scheduleleaguev2
    raw = scheduleleaguev2.ScheduleLeagueV2(season=season).get_data_frames()[0]
    sched = pd.DataFrame({
        "GAME_DATE": pd.to_datetime(raw["gameDate"], format="mixed").dt.date,
        "HOME": raw["homeTeam_teamTricode"],
        "AWAY": raw["awayTeam_teamTricode"],
    }).dropna()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    sched.to_csv(path, index=False)
    return sched


def run_stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")
