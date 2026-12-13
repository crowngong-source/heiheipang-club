"""單元測試：涵蓋主要功能與重要例外情況。執行：python -m pytest -v"""
import os
import sys

import pandas as pd
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from hhp_club import analysis, matchup, trade                          # noqa: E402
from hhp_club.name_matcher import normalize_name, match_players       # noqa: E402
from hhp_club.pipeline import build_report                            # noqa: E402
from scripts.demo_offline import load_fixture_raw                         # noqa: E402


# ---------- F2 名字比對 ----------
def test_TC01_accent_and_suffix_normalized():
    assert normalize_name("Marko Petrović") == normalize_name("Marko Petrovic")
    assert normalize_name("Darius Cole Jr.") == normalize_name("Darius Cole Jr") == "darius cole"


def test_TC02_alias_and_unmatched():
    nba = [{"id": 1, "full_name": "Nic Avery"}, {"id": 2, "full_name": "Marko Petrović"}]
    matched, unmatched = match_players(
        ["Nicolas Avery", "Marko Petrovic", "Zion Test Rookie"], nba, {"Nicolas Avery": "Nic Avery"})
    assert matched["Nicolas Avery"]["method"] == "對照表"
    assert matched["Marko Petrovic"]["method"] == "正規化"
    assert unmatched == ["Zion Test Rookie"]          # 找不到的不會被默默丟掉


def test_TC03_ambiguous_name_not_auto_matched():
    nba = [{"id": 1, "full_name": "John Smíth"}, {"id": 2, "full_name": "John Smith Jr."}]
    matched, unmatched = match_players(["John Smith"], nba)
    assert "John Smith" in unmatched                  # 兩個候選 → 不自動配對，避免配錯人


# ---------- F3 九大類別 ----------
def _logs():
    return pd.DataFrame([
        # A：2 場，命中率應為 (10+0)/(10+10)=0.5，而不是 (1.0+0.0)/2 的「平均命中率」
        {"Player_Name": "A", "GAME_DATE": "2026-11-01", "MATCHUP": "LAL vs. BOS", "MIN": 30, "FGM": 10, "FGA": 10,
         "FTM": 4, "FTA": 5, "FG3M": 1, "REB": 5, "AST": 3, "STL": 1, "BLK": 0, "TOV": 2, "PTS": 25},
        {"Player_Name": "A", "GAME_DATE": "2026-11-03", "MATCHUP": "LAL @ BOS", "MIN": 30, "FGM": 0, "FGA": 10,
         "FTM": 0, "FTA": 0, "FG3M": 0, "REB": 3, "AST": 1, "STL": 0, "BLK": 0, "TOV": 4, "PTS": 0},
        {"Player_Name": "B", "GAME_DATE": "2026-11-02", "MATCHUP": "BOS vs. LAL", "MIN": 25, "FGM": 3, "FGA": 6,
         "FTM": 1, "FTA": 2, "FG3M": 2, "REB": 8, "AST": 2, "STL": 2, "BLK": 3, "TOV": 1, "PTS": 9},
    ])


def test_TC04_percentage_uses_totals_and_includes_tov():
    avg = analysis.player_averages(_logs()).set_index("Player_Name")
    assert avg.loc["A", "FG%"] == pytest.approx(0.5)
    assert avg.loc["A", "TOV"] == pytest.approx(3.0)
    assert avg.loc["A", "NBA_TEAM"] == "LAL"
    totals = analysis.team_totals(analysis.player_averages(_logs()),
                                  pd.DataFrame({"team_name": ["T", "T"], "player": ["A", "B"]}))
    assert "TOV" in totals.columns                     # 雛形漏掉的失誤類別已納入
    assert totals.loc["T", "FG%"] == pytest.approx((5 + 3) / (10 + 6))


def test_TC05_recent_n_games():
    avg = analysis.player_averages(_logs(), last_n=1).set_index("Player_Name")
    assert avg.loc["A", "GP"] == 1 and avg.loc["A", "PTS"] == 0   # 只取最近一場（11/03）


def test_TC06_tov_ranked_lower_is_better():
    teams = pd.DataFrame({c: [1.0, 2.0] for c in analysis.CATEGORIES}, index=["X", "Y"])
    r = analysis.league_ranking(teams)
    assert r.loc["Y", "PTS"] == 1 and r.loc["X", "TOV"] == 1


# ---------- F4 對戰預測 ----------
def test_TC07_games_counted_only_inside_week():
    sched = pd.DataFrame({"GAME_DATE": ["2026-12-07", "2026-12-09", "2026-12-15"],
                          "HOME": ["DEN", "DEN", "DEN"], "AWAY": ["BOS", "LAL", "BOS"]})
    g = matchup.games_in_window(sched, "2026-12-07", "2026-12-13")
    assert g["DEN"] == 2 and g["BOS"] == 1             # 12/15 在對戰週外，不計


def test_TC08_projection_and_close_flag():
    avg = analysis.player_averages(_logs())
    pa = matchup.project_team(avg, ["A"], {"LAL": 3})
    pb = matchup.project_team(avg, ["B"], {"BOS": 0})  # 本週沒比賽 → 全部 0
    assert pa["PTS"] == pytest.approx(12.5 * 3) and pb["PTS"] == 0
    table, score = matchup.compare("甲", pa, "乙", pb)
    assert set(table["類別"]) == set(analysis.CATEGORIES)
    assert table.loc[table["類別"] == "TOV", "預估勝方"].item() == "乙"   # 失誤少者勝


# ---------- F5 交易評估 ----------
def test_TC09_trade_invalid_player_raises():
    rosters = pd.DataFrame({"team_name": ["T", "U"], "player": ["A", "B"]})
    with pytest.raises(trade.TradeError):
        trade.apply_trade(rosters, "T", ["不存在的球員"], ["B"])


def test_TC10_trade_moves_players_both_ways():
    rosters = pd.DataFrame({"team_name": ["T", "U"], "player": ["A", "B"]})
    after = trade.apply_trade(rosters, "T", ["A"], ["B"]).set_index("player")
    assert after.loc["B", "team_name"] == "T" and after.loc["A", "team_name"] == "U"


# ---------- 整合測試：完整流程 ----------
def test_TC11_full_pipeline_on_fixtures():
    frames = build_report(load_fixture_raw(),
                          trade_request={"team": "黑黑胖隊", "send": ["Tommy Reyes"], "receive": ["Andre Holt"]})
    assert len(frames["聯盟排名"]) == 4
    assert frames["待確認球員"]["Yahoo 名字"].tolist() == ["Zion Test Rookie"]
    log = frames["執行紀錄"].iloc[0]
    assert log["比對成功"] == 19 and log["待確認"] == 1
    assert len(frames["交易評估"]) == 9


# ---------- 訪談回饋新增：球員近況判讀（Q5、Q6） ----------
def _trend_logs(min_late, fg_late):
    rows = []
    for g in range(10):
        late = g >= 5
        mins = min_late if late else 32
        fgm = round(10 * (fg_late if late else 0.50))
        rows.append({"Player_Name": "P", "GAME_DATE": f"2026-11-{g + 1:02d}", "MATCHUP": "LAL vs. BOS",
                     "MIN": mins, "FGM": fgm, "FGA": 10, "FTM": 2, "FTA": 2, "FG3M": 1, "REB": 5,
                     "AST": 3, "STL": 1, "BLK": 0, "TOV": 2, "PTS": 2 * fgm + 3})
    return pd.DataFrame(rows)


def test_TC12_trend_role_cut_vs_cold_shooting():
    cut = analysis.player_trends(_trend_logs(min_late=18, fg_late=0.50), window=5)
    cold = analysis.player_trends(_trend_logs(min_late=32, fg_late=0.30), window=5)
    assert cut["近況判讀"].item().startswith("上場時間減少")
    assert cold["近況判讀"].item().startswith("出手照常、命中率低迷")


def test_TC13_first_tab_is_matchup():
    frames = build_report(load_fixture_raw())
    assert list(frames)[0] == "本週對戰預測"      # 訪談發現四：第一頁就看到本週幾比幾


# ---------- F1 備援：人工維護的名單與對戰表（Yahoo API 審核期間使用） ----------
from datetime import date                                                # noqa: E402
from hhp_club import manual_source                                       # noqa: E402
from hhp_club.config import current_nba_season_year                     # noqa: E402

ROSTERS_CSV = "﻿team_name,yahoo_name,status\n黑黑胖隊, Marko Petrovic ,\n黑黑胖隊,Nicolas Avery,inj\n測試隊B,Jalen Brooks,\n,,\n"
MATCHUPS_CSV = ("week,start,end,team_a,team_b\n"
                "8,2026-12-07,2026-12-13,黑黑胖隊,測試隊B\n"
                "9,2026-12-14,2026-12-20,黑黑胖隊,測試隊B\n")


def test_TC18_manual_rosters_same_shape_as_yahoo(tmp_path):
    p = tmp_path / "rosters.csv"
    p.write_text(ROSTERS_CSV, encoding="utf-8")
    r = manual_source.load_rosters(str(p))
    assert list(r.columns) == ["team_key", "team_name", "yahoo_name", "status", "position"]
    assert len(r) == 3                                   # 空白列略過
    assert r.loc[0, "yahoo_name"] == "Marko Petrovic"    # 前後空白去掉、BOM 不影響欄名
    assert r.loc[1, "status"] == "INJ"                   # 小寫 inj 也能排除傷兵


def test_TC19_manual_matchups_pick_current_week(tmp_path):
    p = tmp_path / "matchups.csv"
    p.write_text(MATCHUPS_CSV, encoding="utf-8")
    week, start, end, pairs = manual_source.load_matchups(str(p), today=date(2026, 12, 15))
    assert (week, str(start), str(end)) == (9, "2026-12-14", "2026-12-20")
    assert pairs == [("黑黑胖隊", "測試隊B")]
    assert manual_source.load_matchups(str(p), week=8)[0] == 8
    with pytest.raises(manual_source.ManualDataError):
        manual_source.load_matchups(str(p), today=date(2027, 3, 1))   # 不在任何一週


def test_TC20_manual_bad_input_raises(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_text("隊伍,球員\nA,B\n", encoding="utf-8")
    with pytest.raises(manual_source.ManualDataError, match="缺少欄位"):
        manual_source.load_rosters(str(bad))
    rosters = pd.DataFrame({"team_name": ["黑黑胖隊"]})
    with pytest.raises(manual_source.ManualDataError, match="測試隊X"):
        manual_source.check_teams(rosters, [("黑黑胖隊", "測試隊X")])  # 隊名打錯要報錯，不能當成 0 人


def test_TC21_season_year_follows_date():
    assert current_nba_season_year(date(2026, 12, 13)) == 2027       # 2026-27 賽季
    assert current_nba_season_year(date(2027, 3, 1)) == 2027
    assert current_nba_season_year(date(2027, 10, 1)) == 2028


def test_TC22_il_slot_excluded_from_weekly_projection():
    raw = load_fixture_raw()
    base = build_report(raw)["本週對戰預測"]
    raw.rosters = raw.rosters.copy()
    raw.rosters.loc[raw.rosters.team_name == "黑黑胖隊", "position"] = "IL"   # 全隊移到 IL
    after = build_report(raw)["本週對戰預測"]
    assert after.iloc[0, 0] != base.iloc[0, 0]
    assert (after.iloc[1:10]["隊伍A預估"] == 0).all()        # 九類預估全為 0（只剩 TOV 0 次贏一類）


def test_TC23_league_data_files_consistent():
    """data/ 裡的實際聯盟資料：隊名一致、每週每隊恰好一場（改名單時防打錯）。"""
    root = os.path.join(os.path.dirname(__file__), "..", "data")
    rosters = manual_source.load_rosters(os.path.join(root, "rosters.csv"))
    teams = set(rosters["team_name"])
    assert len(teams) == 12
    weeks = pd.read_csv(os.path.join(root, "matchups.csv"), dtype=str)["week"].astype(int).unique()
    for w in weeks:
        _, _, _, pairs = manual_source.load_matchups(os.path.join(root, "matchups.csv"), week=int(w))
        manual_source.check_teams(rosters, pairs)
        assert sorted(t for p in pairs for t in p) == sorted(teams)


# ---------- F1 Basketball-Reference 解析（模擬網頁；新舊兩種欄位代號都要能讀） ----------
from hhp_club import bbref_client                                        # noqa: E402

_INDEX_HTML = """<table id="per_game_stats"><tbody>
<tr><td data-stat="name_display"><a href="/players/j/jokicni01.html">Nikola Jokić</a></td></tr>
<tr><td data-stat="name_display"><a href="/players/a/alexani01.html">Nickeil Alexander-Walker</a></td></tr>
<tr><td data-stat="name_display"><a href="/players/a/alexani01.html">Nickeil Alexander-Walker</a></td></tr>
</tbody></table>"""

_LOG_NEW = """<table id="player_game_log_reg"><tbody>
<tr><td data-stat="date">2026-12-10</td><td data-stat="team_name_abbr">BRK</td><td data-stat="game_location">@</td>
<td data-stat="opp_name_abbr">PHO</td><td data-stat="mp">34:30</td><td data-stat="fg">10</td><td data-stat="fga">20</td>
<td data-stat="fg3">2</td><td data-stat="ft">5</td><td data-stat="fta">6</td><td data-stat="trb">8</td><td data-stat="ast">4</td>
<td data-stat="stl">1</td><td data-stat="blk">0</td><td data-stat="tov">3</td><td data-stat="pts">27</td></tr>
<tr class="thead"><th>Rk</th></tr>
<tr><td data-stat="date">2026-12-12</td><td data-stat="team_name_abbr">BRK</td><td data-stat="game_location"></td>
<td data-stat="opp_name_abbr">CHO</td><td data-stat="reason">Inactive</td></tr>
</tbody></table>
<!--<table id="player_game_log_post"><tbody><tr><td data-stat="date">2027-04-20</td><td data-stat="mp">40:00</td>
<td data-stat="fga">30</td></tr></tbody></table>-->"""

_LOG_OLD = """<!--<table id="pgl_basic"><tbody>
<tr><td data-stat="date_game">2026-11-01</td><td data-stat="team_id">DEN</td><td data-stat="game_location"></td>
<td data-stat="opp_id">UTA</td><td data-stat="mp">30</td><td data-stat="fg">5</td><td data-stat="fga">10</td>
<td data-stat="fg3">1</td><td data-stat="ft">2</td><td data-stat="fta">2</td><td data-stat="trb">12</td><td data-stat="ast">9</td>
<td data-stat="stl">2</td><td data-stat="blk">1</td><td data-stat="tov">4</td><td data-stat="pts">13</td></tr>
</tbody></table>-->"""

_SCHED_HTML = """<table id="schedule"><tbody>
<tr><th data-stat="date_game">Mon, Dec 14, 2026</th>
<td data-stat="visitor_team_name"><a href="/teams/BRK/2027.html">Brooklyn Nets</a></td>
<td data-stat="home_team_name"><a href="/teams/DEN/2027.html">Denver Nuggets</a></td></tr>
<tr class="thead"><th>Date</th></tr>
<tr><th data-stat="date_game">Tue, Dec 15, 2026</th>
<td data-stat="visitor_team_name"><a href="/teams/PHO/2027.html">Phoenix Suns</a></td>
<td data-stat="home_team_name"><a href="/teams/CHO/2027.html">Charlotte Hornets</a></td></tr>
</tbody></table>"""


def test_TC24_bbref_player_index_dedup():
    players = bbref_client.parse_player_index(_INDEX_HTML)
    assert players == [{"id": "jokicni01", "full_name": "Nikola Jokić"},
                       {"id": "alexani01", "full_name": "Nickeil Alexander-Walker"}]   # 被交易的球員只留一筆


def test_TC25_bbref_gamelog_new_and_old_layout():
    new = bbref_client.parse_gamelog(_LOG_NEW)
    assert len(new) == 1                                  # Inactive、表頭列、季後賽都不算
    r = new.iloc[0]
    assert r["MATCHUP"] == "BKN @ PHX"                    # BRK/PHO 轉成 NBA 縮寫
    assert r["MIN"] == pytest.approx(34.5) and r["FGA"] == 20 and r["TOV"] == 3 and r["PTS"] == 27
    old = bbref_client.parse_gamelog(_LOG_OLD)            # 舊版：欄位代號不同、表格包在註解裡
    assert old.iloc[0]["MATCHUP"] == "DEN vs. UTA" and old.iloc[0]["REB"] == 12
    # 解析結果可以直接交給原本的分析程式
    avg = analysis.player_averages(new.assign(Player_Name="P"))
    assert avg.loc[0, "NBA_TEAM"] == "BKN" and avg.loc[0, "FG%"] == pytest.approx(0.5)


def test_TC26_bbref_schedule_and_week_games():
    sched = bbref_client.parse_schedule(_SCHED_HTML)
    assert sched[["HOME", "AWAY"]].values.tolist() == [["DEN", "BKN"], ["CHA", "PHX"]]
    games = matchup.games_in_window(sched, "2026-12-14", "2026-12-20")
    assert games == {"DEN": 1, "CHA": 1, "BKN": 1, "PHX": 1}
    assert bbref_client._months_between("2027-02-15", "2027-02-28") == ["february"]
    assert bbref_client._months_between("2026-12-28", "2027-01-03") == ["december", "january"]


def test_TC27_bbref_stops_on_429(monkeypatch):
    class Resp:
        status_code = 429
    import requests
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp())
    monkeypatch.setattr(bbref_client, "MIN_INTERVAL", 0)
    with pytest.raises(bbref_client.RateLimited):
        bbref_client._get("https://www.basketball-reference.com/x")


def test_TC28_trade_accepts_yahoo_or_unaccented_names():
    raw = load_fixture_raw()
    exact = build_report(raw, trade_request={"team": "黑黑胖隊", "send": ["Tommy Reyes"], "receive": ["Andre Holt"]})
    loose = build_report(raw, trade_request={"team": "黑黑胖隊", "send": ["tommy reyes"], "receive": ["andre holt"]})
    assert exact["交易評估"].equals(loose["交易評估"])
    via_yahoo = build_report(raw, trade_request={"team": "黑黑胖隊", "send": ["Nicolas Avery"], "receive": ["Andre Holt"]})
    assert "錯誤" not in via_yahoo["交易評估"].columns          # Yahoo 名字 Nicolas Avery → NBA 名字 Nic Avery


def test_TC29_snapshot_mode_never_uses_network(tmp_path, monkeypatch):
    import requests
    monkeypatch.setattr(bbref_client, "OFFLINE", [False])           # 測試結束自動還原
    monkeypatch.setattr(requests, "get", lambda *a, **k: pytest.fail("快照模式不應連網"))
    folder = tmp_path / "bbref-2027"
    folder.mkdir()
    (folder / "players.csv").write_text("id,full_name\njokicni01,Nikola Jokić\n", encoding="utf-8")
    (folder / "snapshot_info.txt").write_text("2026-12-13 12:17（台灣時間）擷取", encoding="utf-8")
    assert bbref_client.use_snapshot(str(tmp_path), 2027).startswith("2026-12-13")
    assert bbref_client.load_player_index(2027, str(tmp_path))[0]["id"] == "jokicni01"
    with pytest.raises(bbref_client.BBRefError, match="快照裡沒有"):
        bbref_client.fetch_gamelog("curryst01", 2027, str(tmp_path))  # 不在快照裡 → 明確錯誤，不偷偷連網
