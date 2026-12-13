"""核心流程：把「已取得的原始資料」轉成所有輸出分頁。

線上模式（main.py）與離線測試模式（scripts/demo_offline.py）都呼叫同一個 build_report，
差別只在資料從 Yahoo/NBA 即時抓取，或從測試資料檔讀入。
"""
from dataclasses import dataclass, field

import pandas as pd

from . import analysis, matchup, trade, sheets_writer as sw
from .name_matcher import match_players, normalize_name


@dataclass
class RawData:
    rosters: pd.DataFrame          # team_name、yahoo_name、status
    nba_players: list              # [{'id', 'full_name'}, ...]
    gamelogs: pd.DataFrame         # 逐場資料（含 Player_Name = NBA 名字）
    schedule: pd.DataFrame         # GAME_DATE、HOME、AWAY
    week: int
    week_start: str
    week_end: str
    pairs: list                    # [(隊伍A, 隊伍B), ...]
    aliases: dict = field(default_factory=dict)


def resolve_names(raw: RawData):
    """把 Yahoo 名字換成 NBA 名字；回傳 (名單, matched, unmatched)。"""
    matched, unmatched = match_players(raw.rosters["yahoo_name"].tolist(), raw.nba_players, raw.aliases)
    r = raw.rosters.copy()
    r["player"] = r["yahoo_name"].map(lambda n: matched.get(n, {}).get("nba_name"))
    return r, matched, unmatched


# 傷兵名單（IL）欄位的球員在 Yahoo 不計分，本週預測不列入
INACTIVE_SLOTS = ("IL", "IL+")


def build_report(raw: RawData, recent_games=None, exclude_statuses=("INJ",),
                 trade_request=None, stamp="", trend_games=5) -> dict:
    errors = []
    rosters, matched, unmatched = resolve_names(raw)
    if "position" not in rosters.columns:
        rosters["position"] = ""
    usable = rosters.dropna(subset=["player"])[["team_name", "player", "status", "position"]]

    avgs = analysis.player_averages(raw.gamelogs, last_n=recent_games)
    totals = analysis.team_totals(avgs, usable)
    ranks = analysis.league_ranking(totals)

    # 本週對戰預測：長期傷兵、放在 IL 欄位的球員不計
    healthy = usable[~usable["status"].isin(exclude_statuses) & ~usable["position"].isin(INACTIVE_SLOTS)]
    games = matchup.games_in_window(raw.schedule, raw.week_start, raw.week_end)
    blocks = []
    for a, b in raw.pairs:
        pa = matchup.project_team(avgs, healthy.loc[healthy.team_name == a, "player"].tolist(), games)
        pb = matchup.project_team(avgs, healthy.loc[healthy.team_name == b, "player"].tolist(), games)
        table, score = matchup.compare(a, pa, b, pb)
        blocks.append((f"第 {raw.week} 週 {a} vs {b}", score, table))

    # 分頁順序：第一頁就是本週對戰預測（訪談發現四：手機打開第一頁就要看到這週幾比幾）
    frames = {
        sw.SHEET_MATCHUP: sw.matchup_sheet(blocks),
        sw.SHEET_RANKING: sw.ranking_sheet(totals, ranks),
    }

    if trade_request:
        try:
            req = dict(trade_request)
            req["send"] = [_to_player(n, rosters) for n in req["send"]]
            req["receive"] = [_to_player(n, rosters) for n in req["receive"]]
            t = trade.evaluate_trade(avgs, usable[["team_name", "player"]], **req)
            frames[sw.SHEET_TRADE] = t
        except trade.TradeError as e:
            errors.append(str(e))
            frames[sw.SHEET_TRADE] = pd.DataFrame([{"錯誤": str(e)}])

    unmatched_df = pd.DataFrame(
        [{"Yahoo 名字": n, "所屬隊伍": rosters.loc[rosters.yahoo_name == n, "team_name"].iloc[0],
          "處理方式": "本季尚未出賽則不需處理；若是名字寫法不同，請在 name_aliases.csv 補上對應名字"} for n in unmatched]
        or [{"Yahoo 名字": "（全部比對成功）"}])
    frames[sw.SHEET_UNMATCHED] = unmatched_df

    # 每隊球員明細：先放近況判讀與上場時間、出手數（訪談 Q5、Q6），再放九大類別場均
    trends = analysis.player_trends(raw.gamelogs, window=trend_games)
    for team in totals.index:
        players = usable.loc[usable.team_name == team, "player"]
        detail = avgs[avgs["Player_Name"].isin(players)].copy()
        detail["備註"] = (detail["GP"] < 5).map({True: "樣本少於 5 場", False: ""})
        cols = ["Player_Name", "NBA_TEAM", "GP", "FG%", "FT%", "3PM", "PTS",
                "REB", "AST", "STL", "BLK", "TOV", "備註"]
        detail = trends.merge(detail[cols].round({"FG%": 3, "FT%": 3, "3PM": 1, "PTS": 1, "REB": 1,
                                                  "AST": 1, "STL": 1, "BLK": 1, "TOV": 1}), on="Player_Name")
        frames[f"明細-{team}"] = detail.rename(columns={"Player_Name": "球員"})

    frames = _move_after(frames, [sw.SHEET_UNMATCHED])
    frames[sw.SHEET_LOG] = sw.log_sheet(stamp, len(raw.rosters), matched, unmatched, errors)
    return frames


def _to_player(name: str, rosters: pd.DataFrame) -> str:
    """交易輸入的名字可以照 Yahoo 寫法，或忽略大小寫、重音、Jr. 等差異，一律換成分析用的名字。"""
    known = rosters.dropna(subset=["player"])
    for col in ("yahoo_name", "player"):
        hit = known.loc[known[col] == name, "player"]
        if not hit.empty:
            return hit.iloc[0]
    key = normalize_name(name)
    for col in ("yahoo_name", "player"):
        hit = known.loc[known[col].map(normalize_name) == key, "player"]
        if len(hit) == 1:
            return hit.iloc[0]
    return name          # 找不到就原樣交給 trade 模組，由它回報「不在名單中」


def _move_after(frames: dict, keys: list) -> dict:
    """把指定分頁移到最後（明細之後），讓常用分頁排在前面。"""
    rest = {k: v for k, v in frames.items() if k not in keys}
    rest.update({k: frames[k] for k in keys if k in frames})
    return rest
