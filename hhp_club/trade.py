"""F5 交易評估模組：比較交易前後的隊伍九大類別數值與聯盟名次。"""
import pandas as pd

from .analysis import CATEGORIES, team_totals, league_ranking


class TradeError(ValueError):
    pass


def apply_trade(rosters: pd.DataFrame, team: str, send: list, receive: list) -> pd.DataFrame:
    """回傳交易後的名單：send 從 team 移出、receive 加入 team（並從原隊伍移出）。"""
    mine = set(rosters.loc[rosters["team_name"] == team, "player"])
    missing = [p for p in send if p not in mine]
    if missing:
        raise TradeError(f"以下送出球員不在「{team}」名單中：{missing}")
    unknown = [p for p in receive if p not in set(rosters["player"])]
    if unknown:
        raise TradeError(f"以下換入球員不在聯盟任何名單中：{unknown}")

    after = rosters[~rosters["player"].isin(send + receive)]
    partner_of = rosters.set_index("player")["team_name"]
    # 送出的球員歸到「換入球員原本所屬的隊伍」（一對一或多對多皆可，以第一位換入球員的隊伍為交易對象）
    partner = partner_of[receive[0]] if receive else None
    added = [{"team_name": team, "player": p} for p in receive]
    if partner:
        added += [{"team_name": partner, "player": p} for p in send]
    return pd.concat([after, pd.DataFrame(added)], ignore_index=True)


def evaluate_trade(player_avgs, rosters, team, send, receive) -> pd.DataFrame:
    before_tot = team_totals(player_avgs, rosters)
    after_rosters = apply_trade(rosters, team, send, receive)
    after_tot = team_totals(player_avgs, after_rosters)
    before_rank, after_rank = league_ranking(before_tot), league_ranking(after_tot)

    rows = []
    for cat in CATEGORIES:
        b_val, a_val = before_tot.loc[team, cat], after_tot.loc[team, cat]
        b_rk, a_rk = int(before_rank.loc[team, cat]), int(after_rank.loc[team, cat])
        if a_rk < b_rk:
            arrow = f"▲ 進步 {b_rk - a_rk} 名"
        elif a_rk > b_rk:
            arrow = f"▼ 退步 {a_rk - b_rk} 名"
        else:
            arrow = "－ 不變"
        nd = 3 if cat.endswith("%") else 1
        rows.append({"類別": cat, "交易前": round(b_val, nd), "交易後": round(a_val, nd),
                     "交易前名次": b_rk, "交易後名次": a_rk, "變化": arrow})
    return pd.DataFrame(rows)
