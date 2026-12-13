"""更新 Basketball-Reference 快照（data/snapshot/），讓 Colab 不用連網站也能執行。

Basketball-Reference 會封鎖 Google Colab 等雲端主機，所以請在「連得到網站」的電腦上執行
（例如組員自己的筆電），完成後把 data/snapshot 推上 GitHub，Colab 就會讀到新數據：

    python scripts/update_snapshot.py
    git add data/snapshot && git commit -m "Update stats snapshot" && git push

會抓：本季球員清單、名單上所有球員的逐場數據、整季賽程（10～4 月）。
網站限制每分鐘 20 次請求，約 10～12 分鐘；12 小時內抓過的檔案會略過。
"""
import os
import sys
from datetime import datetime, timedelta, timezone

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, ROOT)
from hhp_club import bbref_client                                # noqa: E402
from hhp_club.config import Settings                             # noqa: E402
from hhp_club.manual_source import load_rosters                  # noqa: E402
from hhp_club.name_matcher import load_aliases, match_players    # noqa: E402


def main():
    cfg = Settings()
    year = cfg.nba_season_year
    out = os.path.join(ROOT, "data", "snapshot")
    rosters = load_rosters(os.path.join(ROOT, "data", "rosters.csv"))

    print("1/3 球員清單...")
    players = bbref_client.load_player_index(year, out)
    matched, unmatched = match_players(rosters["yahoo_name"].tolist(), players,
                                       load_aliases(os.path.join(ROOT, "name_aliases.csv")))
    print(f"   比對成功 {len(matched)}、找不到 {len(unmatched)}：{unmatched}")

    print("2/3 逐場數據...")
    for i, m in enumerate(matched.values(), 1):
        bbref_client.fetch_gamelog(m["nba_id"], year, out)
        if i % 25 == 0:
            print(f"   {i}/{len(matched)}")

    print("3/3 整季賽程...")
    bbref_client.fetch_schedule(year, f"{year - 1}-10-01", f"{year}-04-30", out)

    # 記錄「最舊一個檔案」的時間：12 小時內抓過的檔案會沿用，所以數據可能比執行時間早
    folder = os.path.join(out, f"bbref-{year}")
    oldest = min(os.path.getmtime(os.path.join(folder, n)) for n in os.listdir(folder) if n.endswith(".csv"))
    taiwan = datetime.fromtimestamp(oldest, timezone(timedelta(hours=8))).strftime("%Y-%m-%d %H:%M")
    with open(os.path.join(folder, "snapshot_info.txt"), "w", encoding="utf-8") as f:
        f.write(f"{taiwan}（台灣時間）擷取")
    print(f"完成：data/snapshot/bbref-{year}（{taiwan} 台灣時間）")


if __name__ == "__main__":
    main()
