"""F3 分析模組：球員平均、隊伍九大類別、聯盟排名

九大類別（Yahoo 預設 H2H 9-Cat）：
FG%、FT%、3PM、PTS、REB、AST、STL、BLK、TOV（失誤越少越好）
重點：命中率不能把球員的命中率直接平均，必須用「總命中數 ÷ 總出手數」。
"""
import pandas as pd

COUNTING = ["3PM", "PTS", "REB", "AST", "STL", "BLK", "TOV"]
CATEGORIES = ["FG%", "FT%"] + COUNTING
LOWER_IS_BETTER = {"TOV"}
RAW_COLS = ["MIN", "FGM", "FGA", "FTM", "FTA", "FG3M", "REB", "AST", "STL", "BLK", "TOV", "PTS"]


def player_averages(gamelogs: pd.DataFrame, last_n: int | None = None) -> pd.DataFrame:
    """
    gamelogs：nba_api PlayerGameLog 格式的逐場資料，需額外含 Player_Name 欄。
    last_n  ：只取每位球員最近 N 場；None 表示全季。
    回傳每位球員一列：GP、各項場均、FG%、FT%、NBA_TEAM（最近一場所屬球隊）。
    """
    df = gamelogs.copy()
    df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"], format="mixed")
    df = df.sort_values(["Player_Name", "GAME_DATE"], ascending=[True, False])
    if last_n:
        df = df.groupby("Player_Name", group_keys=False).head(last_n)

    g = df.groupby("Player_Name")
    avg = g[RAW_COLS].mean()
    tot = g[RAW_COLS].sum()
    avg["GP"] = g.size()
    avg["FG%"] = tot["FGM"] / tot["FGA"].where(tot["FGA"] > 0)
    avg["FT%"] = tot["FTM"] / tot["FTA"].where(tot["FTA"] > 0)
    # MATCHUP 例如 "LAL vs. BOS" 或 "LAL @ BOS"，前三碼是球員所屬球隊
    avg["NBA_TEAM"] = g["MATCHUP"].first().str[:3]
    avg = avg.rename(columns={"FG3M": "3PM"})
    return avg.reset_index()


def team_totals(player_avgs: pd.DataFrame, rosters: pd.DataFrame) -> pd.DataFrame:
    """
    rosters：欄位 team_name、player（需已轉成 NBA 名字）。
    回傳每隊一列：計數類別為「隊上球員場均總和」，命中率以總和計算。
    """
    merged = rosters.merge(player_avgs, left_on="player", right_on="Player_Name", how="inner")
    sums = merged.groupby("team_name")[["FGM", "FGA", "FTM", "FTA"] + COUNTING].sum()
    out = sums[COUNTING].copy()
    out.insert(0, "FG%", sums["FGM"] / sums["FGA"])
    out.insert(1, "FT%", sums["FTM"] / sums["FTA"])
    out["球員數"] = merged.groupby("team_name").size()
    return out


def league_ranking(teams: pd.DataFrame) -> pd.DataFrame:
    """每個類別在聯盟中的名次（1 = 最好），並計算平均名次作為總體戰力參考。"""
    ranks = pd.DataFrame(index=teams.index)
    for cat in CATEGORIES:
        ranks[cat] = teams[cat].rank(ascending=cat in LOWER_IS_BETTER, method="min").astype(int)
    ranks["平均名次"] = ranks[CATEGORIES].mean(axis=1).round(2)
    return ranks.sort_values("平均名次")


def strengths_and_weaknesses(ranks: pd.DataFrame, team: str, n_teams: int) -> dict:
    """前 1/3 視為強項、後 1/3 視為弱項，供 Sheets 上色與文字提示。"""
    row = ranks.loc[team, CATEGORIES]
    cut = max(1, n_teams // 3)
    return {
        "強項": [c for c in CATEGORIES if row[c] <= cut],
        "弱項": [c for c in CATEGORIES if row[c] > n_teams - cut],
    }


def player_trends(gamelogs: pd.DataFrame, window: int = 5) -> pd.DataFrame:
    """
    比較每位球員「全季」與「近 window 場」的上場時間、出手數、命中率與得分，
    並給出簡單判讀，幫助分辨「角色變小（沒球權）」還是「只是手感差」。
    （對應訪談 Q5、Q6：想看上場時間與出手次數，避免衝動丟掉球員）
    """
    season = player_averages(gamelogs).set_index("Player_Name")
    recent = player_averages(gamelogs, last_n=window).set_index("Player_Name")
    out = pd.DataFrame(index=season.index)
    for col in ["MIN", "FGA", "PTS"]:
        out[f"{col}（全季→近{window}場）"] = [
            f"{season.loc[p, col]:.1f} → {recent.loc[p, col]:.1f}" for p in season.index]
    out[f"FG%（全季→近{window}場）"] = [
        f"{season.loc[p, 'FG%']:.3f} → {recent.loc[p, 'FG%']:.3f}" for p in season.index]
    out["近況判讀"] = [_judge(season.loc[p], recent.loc[p], window) for p in season.index]
    return out.reset_index()


def _judge(season, recent, window) -> str:
    if season["GP"] < window:
        return "樣本不足"
    if recent["MIN"] < season["MIN"] * 0.85:
        return "上場時間減少：留意角色或傷勢"
    if recent["MIN"] > season["MIN"] * 1.15:
        return "上場時間增加：角色變重"
    if recent["FG%"] < season["FG%"] - 0.05 and recent["FGA"] >= season["FGA"] * 0.9:
        return "出手照常、命中率低迷：多半是手感，先別急著丟"
    if recent["FG%"] > season["FG%"] + 0.05:
        return "手感火燙"
    return "穩定"
