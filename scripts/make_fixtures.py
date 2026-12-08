"""產生離線測試用資料（tests/fixtures/）。

所有球員名字、隊伍與數值都是虛構的，只用來驗證程式邏輯，不代表真實球員表現。
固定亂數種子，每次產生的資料都一樣，測試結果可以重現。
"""
import json
import os
import random
from datetime import date, timedelta

import pandas as pd

random.seed(42)
OUT = os.path.join(os.path.dirname(__file__), "..", "tests", "fixtures")
os.makedirs(OUT, exist_ok=True)

# (Yahoo 名字, NBA 名字, NBA 球隊, 類型, Yahoo 狀態)
PLAYERS = {
    "黑黑胖隊": [
        ("Marko Petrovic", "Marko Petrović", "DEN", "big", ""),       # 重音符號
        ("Darius Cole Jr.", "Darius Cole Jr", "BOS", "wing", ""),       # 後綴標點不同
        ("Tommy Reyes", "Tommy Reyes", "MIA", "guard", ""),
        ("Nicolas Avery", "Nic Avery", "GSW", "guard", ""),             # 暱稱 → 需對照表
        ("Jalen Brooks", "Jalen Brooks", "LAL", "wing", "INJ"),         # 長期傷兵
    ],
    "測試隊B": [
        ("Andre Holt", "Andre Holt", "LAL", "big", ""),
        ("Luka Novak", "Luka Novák", "DAL", "guard", ""),
        ("Chris Ward", "Chris Ward", "NYK", "wing", ""),
        ("Sam Ortiz", "Sam Ortiz", "PHX", "guard", ""),
        ("Kevin Ma", "Kevin Ma", "BOS", "big", ""),
    ],
    "測試隊C": [
        ("Ian Fletcher", "Ian Fletcher", "GSW", "big", ""),
        ("Omar Diallo", "Omar Diallo", "MIA", "wing", ""),
        ("Ryan Park", "Ryan Park", "DEN", "guard", ""),
        ("Ben Carter", "Ben Carter", "NYK", "wing", ""),
        ("Zion Test Rookie", None, None, None, ""),                      # NBA 資料找不到 → 待確認
    ],
    "測試隊D": [
        ("Victor Hale", "Victor Hale", "PHX", "big", ""),
        ("Eli Grant", "Eli Grant", "DAL", "guard", ""),
        ("Noah Kim", "Noah Kim", "LAL", "wing", ""),
        ("Leo Martins", "Leo Martins", "MIA", "guard", ""),
        ("Max Weber", "Max Weber", "DEN", "wing", ""),
    ],
}

PROFILE = {   # 場均基準：FGA, FG%, FTA, FT%, 3PM, REB, AST, STL, BLK, TOV, MIN
    "big":   (13, .56, 6, .70, 0.6, 10.5, 2.5, 0.7, 1.6, 2.0, 31),
    "wing":  (14, .47, 4, .80, 2.0, 5.5, 3.5, 1.2, 0.6, 1.8, 32),
    "guard": (15, .45, 5, .86, 2.6, 4.0, 6.5, 1.3, 0.3, 2.8, 33),
}

rosters, index, logs = [], [], []
pid = 1000
for team, plist in PLAYERS.items():
    for yname, nname, nba_team, kind, status in plist:
        rosters.append({"team_key": team, "team_name": team, "yahoo_name": yname,
                        "status": status, "position": ""})
        if nname is None:
            continue
        pid += 1
        index.append({"id": pid, "full_name": nname})
        fga, fgp, fta, ftp, tpm, reb, ast, stl, blk, tov, mins = PROFILE[kind]
        skill = random.uniform(0.75, 1.3)
        n_games = 3 if yname == "Tommy Reyes" else 12     # 一位樣本數少的球員
        d = date(2026, 10, 21)
        for g in range(n_games):
            d += timedelta(days=random.choice([2, 2, 3]))
            late = g >= n_games - 5                         # 最近 5 場
            role_cut = 0.55 if (late and yname == "Nicolas Avery") else 1.0       # 情境：上場時間被砍
            slump = -0.17 if (late and yname == "Marko Petrovic") else 0.0      # 情境：手感低迷
            a = max(1, round(random.gauss(fga * skill * role_cut, 3)))
            m = min(a, max(0, round(a * random.gauss(fgp + slump, .05))))
            ft_a = max(0, round(random.gauss(fta * skill, 2)))
            ft_m = min(ft_a, max(0, round(ft_a * random.gauss(ftp, .08))))
            t3 = max(0, round(random.gauss(tpm * skill, 1.2)))
            t3 = min(t3, m)
            logs.append({
                "Player_ID": pid, "GAME_DATE": d.isoformat(),
                "MATCHUP": f"{nba_team} {'vs.' if g % 2 else '@'} OPP",
                "MIN": max(8, round(random.gauss(mins * role_cut, 3))),
                "FGM": m, "FGA": a, "FG3M": t3, "FTM": ft_m, "FTA": ft_a,
                "REB": max(0, round(random.gauss(reb * skill, 2.5))),
                "AST": max(0, round(random.gauss(ast * skill, 2))),
                "STL": max(0, round(random.gauss(stl * skill, .9))),
                "BLK": max(0, round(random.gauss(blk * skill, .9))),
                "TOV": max(0, round(random.gauss(tov * skill, 1.2))),
                "PTS": 2 * m + t3 + ft_m, "Player_Name": nname,
            })

# 同名干擾：NBA 資料中另一位 "Eli Grant"（正規化後不唯一 → 不應自動配對？）
# 為了測試「唯一候選才自動配對」，加入兩位正規化後相同的 NBA 球員
index.append({"id": 9001, "full_name": "Chris Wárd"})   # 與 "Chris Ward" 正規化後相同，但完全相同優先

pd.DataFrame(rosters).to_csv(os.path.join(OUT, "rosters.csv"), index=False)
pd.DataFrame(logs).to_csv(os.path.join(OUT, "gamelogs.csv"), index=False)
with open(os.path.join(OUT, "nba_players.json"), "w", encoding="utf-8") as f:
    json.dump(index, f, ensure_ascii=False, indent=1)
with open(os.path.join(OUT, "aliases.csv"), "w", encoding="utf-8") as f:
    f.write("yahoo_name,nba_name\nNicolas Avery,Nic Avery\n")

# 對戰週：2026-12-07（一）～ 2026-12-13（日），各隊出賽場次不同
games_per_team = {"DEN": 4, "BOS": 3, "MIA": 3, "GSW": 2, "LAL": 4, "DAL": 3, "NYK": 2, "PHX": 3}
sched = []
for team, n in games_per_team.items():
    for k in range(n):
        sched.append({"GAME_DATE": (date(2026, 12, 7) + timedelta(days=k * 2)).isoformat(),
                      "HOME": team, "AWAY": "OPP"})
sched.append({"GAME_DATE": "2026-12-15", "HOME": "DEN", "AWAY": "OPP"})   # 對戰週外，不應計入
pd.DataFrame(sched).to_csv(os.path.join(OUT, "schedule.csv"), index=False)
print("fixtures written:", len(rosters), "roster rows,", len(logs), "game rows")
