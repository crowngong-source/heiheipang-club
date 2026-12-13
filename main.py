"""黑黑胖俱樂部：主程式（線上模式）

用法：
  python main.py                          # 全季平均
  python main.py --recent 10              # 近 10 場平均
  python main.py --trade "我的隊名|送出球員1,送出球員2|換入球員1"

Yahoo API 無法使用時（例如存取權審核中），改用人工維護的名單與對戰表：
  python main.py --rosters rosters.csv --matchups matchups.csv [--week 8]
兩個參數也可以填 Google 試算表「發布到網路 → CSV」的網址。

NBA 數據預設從 Basketball-Reference 抓取（每 3.5 秒一次，第一次約 10 分鐘，之後當天有快取）；
要改回 NBA 官網（nba_api）：加上 --stats nba
"""
import argparse
import sys

import pandas as pd

from hhp_club.config import Settings
from hhp_club import yahoo_client, nba_client, bbref_client, sheets_writer, manual_source
from hhp_club.name_matcher import load_aliases, match_players
from hhp_club.pipeline import RawData, build_report


def parse_trade(text):
    if not text:
        return None
    team, send, recv = text.split("|")
    split = lambda s: [x.strip() for x in s.split(",") if x.strip()]
    return {"team": team.strip(), "send": split(send), "receive": split(recv)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--recent", type=int, default=None, help="只用近 N 場計算")
    ap.add_argument("--trade", type=str, default=None)
    ap.add_argument("--excel", type=str, default=None, help="另存一份 Excel（除錯用）")
    ap.add_argument("--rosters", type=str, default=None,
                    help="不走 Yahoo API，改讀名單 CSV（檔案路徑或網址）；需搭配 --matchups")
    ap.add_argument("--matchups", type=str, default=None, help="整季對戰表 CSV（檔案路徑或網址）")
    ap.add_argument("--week", type=int, default=None, help="指定週次（預設為本週）")
    ap.add_argument("--snapshot", type=str, default=None,
                    help="不連網站，改讀事先抓好的 Basketball-Reference 快照（例如 data/snapshot）")
    ap.add_argument("--stats", choices=["bbref", "nba"], default=None,
                    help="NBA 數據來源：bbref = Basketball-Reference（預設）、nba = NBA 官網 nba_api")
    args = ap.parse_args(argv)
    if bool(args.rosters) != bool(args.matchups):
        ap.error("--rosters 與 --matchups 必須一起使用")
    cfg = Settings()
    source = args.stats or cfg.stats_source
    if args.snapshot:
        source = "bbref"
        try:
            taken = bbref_client.use_snapshot(args.snapshot, cfg.nba_season_year)
        except bbref_client.BBRefError as e:
            sys.exit(str(e))
        cfg.cache_dir = args.snapshot
        print(f"賽季：{cfg.nba_api_season}；數據來源：Basketball-Reference 快照（{taken}）")
    else:
        print(f"賽季：{cfg.nba_api_season}；數據來源：{'Basketball-Reference' if source == 'bbref' else 'NBA 官網'}")

    if args.rosters:
        print("1/5 讀取人工維護的名單與對戰表（不使用 Yahoo API）...")
        try:
            rosters = manual_source.load_rosters(args.rosters)
            week, start, end, pairs = manual_source.load_matchups(args.matchups, week=args.week)
            manual_source.check_teams(rosters, pairs)
        except manual_source.ManualDataError as e:
            sys.exit(f"名單／對戰表有誤：{e}")
    else:
        print("1/5 登入 Yahoo 聯盟...")
        try:
            league = yahoo_client.connect(cfg.oauth_file, cfg.yahoo_league_id, cfg.yahoo_season_year)
        except yahoo_client.YahooLoginError as e:
            sys.exit(f"{e}\n→ Yahoo API 暫時無法使用時，可改用：python main.py --rosters 名單.csv --matchups 對戰表.csv")
        rosters = yahoo_client.get_rosters(league)
        week, start, end, pairs = yahoo_client.get_week_matchups(league, week=args.week)
    print(f"   {rosters.team_name.nunique()} 隊、{len(rosters)} 位球員；第 {week} 週 {start}～{end}")

    print("2/5 比對球員名字...")
    if source == "bbref":
        try:
            nba_players = bbref_client.load_player_index(cfg.nba_season_year, cfg.cache_dir)
        except bbref_client.BBRefError as e:
            sys.exit(f"無法取得球員清單：{e}")
    else:
        nba_players = nba_client.load_player_index()
    aliases = load_aliases(cfg.alias_file)
    matched, unmatched = match_players(rosters.yahoo_name.tolist(), nba_players, aliases)
    print(f"   成功 {len(matched)}、待確認 {len(unmatched)}")

    print("3/5 讀取 NBA 逐場數據（快照）..." if args.snapshot else "3/5 抓取 NBA 逐場數據（有快取者略過）...")
    logs, errors = [], []
    for i, (yname, m) in enumerate(matched.items(), 1):
        try:
            if source == "bbref":
                df = bbref_client.fetch_gamelog(m["nba_id"], cfg.nba_season_year, cfg.cache_dir)
            else:
                df = nba_client.fetch_gamelog(m["nba_id"], cfg.nba_api_season, cfg.cache_dir)
            if not df.empty:
                df["Player_Name"] = m["nba_name"]
                logs.append(df)
        except bbref_client.RateLimited as e:
            errors.append(str(e))
            print("   ", e, "→ 停止抓取，用已取得的資料繼續")
            break
        except RuntimeError as e:
            errors.append(str(e))
            print("   ", e)
        if i % 25 == 0:
            print(f"   已處理 {i}/{len(matched)}")
    if not logs:
        sys.exit("沒有抓到任何數據，程式結束。")
    try:
        if source == "bbref":
            schedule = bbref_client.fetch_schedule(cfg.nba_season_year, start, end, cfg.cache_dir)
        else:
            schedule = nba_client.fetch_schedule(cfg.nba_api_season, cfg.cache_dir)
    except RuntimeError as e:
        sys.exit(f"無法取得賽程：{e}")

    print("4/5 分析中...")
    raw = RawData(rosters, nba_players, pd.concat(logs, ignore_index=True), schedule,
                  week, str(start), str(end), pairs, aliases)
    frames = build_report(raw, recent_games=args.recent, exclude_statuses=cfg.exclude_statuses,
                          trade_request=parse_trade(args.trade), stamp=nba_client.run_stamp())

    print("5/5 寫入 Google Sheets...")
    if args.excel:
        sheets_writer.write_excel(frames, args.excel)
    url = sheets_writer.write_google_sheets(frames, cfg.spreadsheet_name, cfg.google_credentials)
    print("完成：", url)


if __name__ == "__main__":
    main()
