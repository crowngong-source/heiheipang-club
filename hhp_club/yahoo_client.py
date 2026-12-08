"""F1 資料擷取（Yahoo 端）：登入聯盟、抓名單、抓本週對戰組合。

需要 oauth2.json（Yahoo 開發者 App 的 consumer_key / consumer_secret），
第一次執行會要求在瀏覽器授權，之後 token 自動更新。
"""
import time

import pandas as pd


class YahooLoginError(RuntimeError):
    pass


def connect(oauth_file: str, league_id: str, season_year: int):
    """登入 Yahoo 並回傳 yahoo_fantasy_api 的 League 物件。"""
    from yahoo_oauth import OAuth2          # 延後匯入：離線測試時不需要安裝
    import yahoo_fantasy_api as yfa
    try:
        sc = OAuth2(None, None, from_file=oauth_file)
        if not sc.token_is_valid():
            sc.refresh_access_token()
        gm = yfa.Game(sc, "nba")
        game_id = gm.game_id()   # 本季 NBA 的代碼，不再呼叫會出錯的 league_ids()
    except Exception as e:                   # noqa: BLE001
        raise YahooLoginError(f"Yahoo 登入失敗：{e}") from e
    key = str(league_id) if ".l." in str(league_id) else f"{game_id}.l.{league_id}"
    return gm.to_league(key)


def get_rosters(league, pause: float = 0.3) -> pd.DataFrame:
    """回傳全聯盟名單：team_key、team_name、yahoo_name、status、position。"""
    rows = []
    for team_key, info in league.teams().items():
        for p in league.to_team(team_key).roster():
            rows.append({
                "team_key": team_key,
                "team_name": info["name"],
                "yahoo_name": p["name"],
                "status": p.get("status", ""),
                "position": p.get("selected_position", ""),
            })
        time.sleep(pause)                    # 避免觸發 Yahoo 請求次數限制
    return pd.DataFrame(rows)


def get_week_matchups(league, week: int | None = None):
    """回傳 (week, start_date, end_date, [(隊伍A, 隊伍B), ...])。"""
    week = week or league.current_week()
    start, end = league.week_date_range(week)
    teams = league.teams()
    seen, pairs = set(), []
    for team_key in teams:
        if team_key in seen:
            continue
        opp_key = league.to_team(team_key).matchup(week)
        seen.update({team_key, opp_key})
        pairs.append((teams[team_key]["name"], teams[opp_key]["name"]))
    return week, start, end, pairs
