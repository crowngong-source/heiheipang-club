"""F1 備援資料來源：從 CSV（或 Google 試算表「發布為 CSV」的網址）讀名單與對戰表。

Yahoo Fantasy API 存取權審核期間，用人工維護的名單取代 yahoo_client，
輸出的欄位與 yahoo_client.get_rosters() / get_week_matchups() 完全相同，
後面的名字比對、分析、寫入 Google Sheets 都不用改。
"""
from datetime import date

import pandas as pd


class ManualDataError(ValueError):
    pass


def _read_csv(path_or_url: str) -> pd.DataFrame:
    # utf-8-sig：Excel 另存的 CSV 開頭會多一個 BOM，不處理的話第一個欄名會壞掉
    df = pd.read_csv(path_or_url, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]
    return df.apply(lambda col: col.str.strip())


def _require(df: pd.DataFrame, cols: list, source: str):
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ManualDataError(f"{source} 缺少欄位：{', '.join(missing)}（現有欄位：{', '.join(df.columns)}）")


def load_rosters(path_or_url: str) -> pd.DataFrame:
    """讀名單。必要欄位：team_name、yahoo_name；選填：status（INJ 等）、position。

    回傳欄位與 yahoo_client.get_rosters() 相同：team_key、team_name、yahoo_name、status、position。
    """
    df = _read_csv(path_or_url)
    _require(df, ["team_name", "yahoo_name"], "名單檔")
    df = df[(df["team_name"] != "") & (df["yahoo_name"] != "")].copy()   # 略過空白列
    if df.empty:
        raise ManualDataError("名單檔沒有任何球員")
    for col in ("status", "position"):
        if col not in df.columns:
            df[col] = ""
    df["status"] = df["status"].str.upper()
    df["team_key"] = df["team_name"]
    dup = df[df.duplicated(["team_name", "yahoo_name"], keep=False)]
    if not dup.empty:
        raise ManualDataError("名單檔有重複的球員：" + "、".join(sorted(set(dup["yahoo_name"]))))
    return df[["team_key", "team_name", "yahoo_name", "status", "position"]].reset_index(drop=True)


def load_matchups(path_or_url: str, week: int | None = None, today: date | None = None):
    """讀整季對戰表，回傳指定週（預設為今天所在的週）的 (week, start, end, [(隊伍A, 隊伍B), ...])。

    欄位：week、start、end（YYYY-MM-DD）、team_a、team_b；每一組對戰一列。
    """
    df = _read_csv(path_or_url)
    _require(df, ["week", "start", "end", "team_a", "team_b"], "對戰表")
    df = df[df["week"] != ""].copy()
    try:
        df["week"] = df["week"].astype(int)
        df["start"] = pd.to_datetime(df["start"]).dt.date
        df["end"] = pd.to_datetime(df["end"]).dt.date
    except (ValueError, TypeError) as e:
        raise ManualDataError(f"對戰表的 week／start／end 格式錯誤：{e}") from e

    if week is None:
        today = today or date.today()
        hit = df[(df["start"] <= today) & (today <= df["end"])]
        if hit.empty:
            raise ManualDataError(f"對戰表裡找不到包含今天（{today}）的週次，請用 --week 指定")
        week = int(hit["week"].iloc[0])

    rows = df[df["week"] == week]
    if rows.empty:
        raise ManualDataError(f"對戰表裡沒有第 {week} 週")
    if rows["start"].nunique() > 1 or rows["end"].nunique() > 1:
        raise ManualDataError(f"第 {week} 週的起訖日期不一致")
    pairs = list(zip(rows["team_a"], rows["team_b"]))
    return week, rows["start"].iloc[0], rows["end"].iloc[0], pairs


def check_teams(rosters: pd.DataFrame, pairs: list):
    """對戰表的隊名必須和名單一字不差，否則該隊會被當成 0 人。"""
    known = set(rosters["team_name"])
    unknown = sorted({t for pair in pairs for t in pair} - known)
    if unknown:
        raise ManualDataError("對戰表的隊名在名單裡找不到：" + "、".join(unknown)
                              + "（名單中的隊名：" + "、".join(sorted(known)) + "）")
