"""離線示範：不連網，用 tests/fixtures 的虛構測試資料跑完整流程。

用法： python scripts/demo_offline.py [--recent N] [--excel output/demo.xlsx] [--html output/demo.html]
"""
import argparse
import json
import os
import sys

import pandas as pd

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
from hhp_club.pipeline import RawData, build_report          # noqa: E402
from hhp_club.name_matcher import load_aliases                # noqa: E402
from hhp_club import sheets_writer                            # noqa: E402

FX = os.path.join(ROOT, "tests", "fixtures")


def load_fixture_raw() -> RawData:
    with open(os.path.join(FX, "nba_players.json"), encoding="utf-8") as f:
        players = json.load(f)
    return RawData(
        rosters=pd.read_csv(os.path.join(FX, "rosters.csv"), keep_default_na=False),
        nba_players=players,
        gamelogs=pd.read_csv(os.path.join(FX, "gamelogs.csv")),
        schedule=pd.read_csv(os.path.join(FX, "schedule.csv")),
        week=8, week_start="2026-12-07", week_end="2026-12-13",
        pairs=[("黑黑胖隊", "測試隊B"), ("測試隊C", "測試隊D")],
        aliases=load_aliases(os.path.join(FX, "aliases.csv")),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--recent", type=int, default=None)
    ap.add_argument("--excel", default=None)
    ap.add_argument("--html", default=None)
    args = ap.parse_args()

    trade = {"team": "黑黑胖隊", "send": ["Tommy Reyes", "Darius Cole Jr"], "receive": ["Andre Holt"]}
    frames = build_report(load_fixture_raw(), recent_games=args.recent,
                          trade_request=trade, stamp="2026-12-07 08:00（離線測試）")

    pd.set_option("display.width", 200, "display.max_columns", 20)
    for title in ["本週對戰預測", "聯盟排名", "交易評估", "明細-黑黑胖隊", "待確認球員", "執行紀錄"]:
        print(f"\n===== {title} =====")
        print(frames[title].fillna("").to_string(index=False))

    if args.excel:
        os.makedirs(os.path.dirname(args.excel) or ".", exist_ok=True)
        sheets_writer.write_excel(frames, args.excel)
        print("\nExcel 已輸出：", args.excel)
    if args.html:
        os.makedirs(os.path.dirname(args.html) or ".", exist_ok=True)
        with open(args.html, "w", encoding="utf-8") as f:
            f.write("<meta charset='utf-8'>")
            for title, df in frames.items():
                f.write(f"<h3 id='{title}'>{title}</h3>" + df.fillna("").to_html(index=False))
        print("HTML 已輸出：", args.html)


if __name__ == "__main__":
    main()
