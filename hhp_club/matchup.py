"""F4 每週對戰預測模組

預估值 = 球員場均 × 該球員所屬 NBA 球隊在對戰週內的出賽場次
命中率 = 預估總命中數 ÷ 預估總出手數
差距小於門檻的類別標示為「接近／可翻盤」。
"""
import pandas as pd

from .analysis import CATEGORIES, COUNTING, LOWER_IS_BETTER

PCT_CLOSE = 0.010      # 命中率差距小於 1 個百分點視為接近
COUNT_CLOSE = 0.10     # 計數類別差距小於 10% 視為接近


def games_in_window(schedule: pd.DataFrame, start, end) -> dict:
    """
    schedule：欄位 GAME_DATE、HOME、AWAY（球隊三碼縮寫）。
    回傳 {球隊縮寫: 在 [start, end] 期間的出賽場次}
    """
    s = schedule.copy()
    s["GAME_DATE"] = pd.to_datetime(s["GAME_DATE"], format="mixed").dt.normalize()
    mask = (s["GAME_DATE"] >= pd.Timestamp(start)) & (s["GAME_DATE"] <= pd.Timestamp(end))
    week = s.loc[mask]
    counts = pd.concat([week["HOME"], week["AWAY"]]).value_counts()
    return counts.to_dict()


def project_team(player_avgs: pd.DataFrame, players: list, team_games: dict) -> dict:
    """回傳一隊的九大類別預估值，以及每位球員的預估出賽場次（供明細顯示）。"""
    df = player_avgs[player_avgs["Player_Name"].isin(players)].copy()
    df["G"] = df["NBA_TEAM"].map(team_games).fillna(0)
    proj = {cat: float((df[cat] * df["G"]).sum()) for cat in COUNTING}
    fgm, fga = (df["FGM"] * df["G"]).sum(), (df["FGA"] * df["G"]).sum()
    ftm, fta = (df["FTM"] * df["G"]).sum(), (df["FTA"] * df["G"]).sum()
    proj["FG%"] = float(fgm / fga) if fga else 0.0
    proj["FT%"] = float(ftm / fta) if fta else 0.0
    proj["總出賽場次"] = int(df["G"].sum())
    return proj


def compare(team_a: str, proj_a: dict, team_b: str, proj_b: dict) -> tuple[pd.DataFrame, str]:
    """逐類別比較兩隊預估值，回傳 (比較表, 預估比分字串)。"""
    rows, wins_a, wins_b = [], 0, 0
    for cat in CATEGORIES:
        a, b = proj_a[cat], proj_b[cat]
        better_a = a < b if cat in LOWER_IS_BETTER else a > b
        if a == b:
            winner = "平手"
        else:
            winner = team_a if better_a else team_b
            wins_a += better_a
            wins_b += not better_a
        if cat in ("FG%", "FT%"):
            close = abs(a - b) < PCT_CLOSE
            gap = f"{abs(a - b) * 100:.1f} 個百分點"
        else:
            base = max(abs(a), abs(b), 1e-9)
            close = abs(a - b) / base < COUNT_CLOSE
            gap = f"{abs(a - b):.1f}"
        nd = 3 if cat in ("FG%", "FT%") else 1
        rows.append({"類別": cat, team_a: round(a, nd), team_b: round(b, nd),
                     "預估勝方": winner, "差距": gap, "提示": "接近／可翻盤" if close else ""})
    score = f"{team_a} {wins_a} : {wins_b} {team_b}"
    return pd.DataFrame(rows), score
