"""F6 輸出模組：把分析結果整理成分頁，寫入 Google Sheets（或離線時寫成 Excel）。

所有分頁內容都是 {分頁名稱: DataFrame}，讓「整理資料」和「上傳」分開，
方便在沒有網路時測試。
"""
import os

import pandas as pd

SHEET_RANKING = "聯盟排名"
SHEET_MATCHUP = "本週對戰預測"
SHEET_TRADE = "交易評估"
SHEET_UNMATCHED = "待確認球員"
SHEET_LOG = "執行紀錄"


def ranking_sheet(totals: pd.DataFrame, ranks: pd.DataFrame) -> pd.DataFrame:
    """每隊一列：各類別『數值（名次）』，例如 0.482 (3)。"""
    out = pd.DataFrame(index=ranks.index)
    for cat in ranks.columns.drop("平均名次"):
        val = totals.loc[ranks.index, cat]
        fmt = val.map(lambda v: f"{v:.3f}") if cat.endswith("%") else val.map(lambda v: f"{v:.1f}")
        out[cat] = fmt + " (" + ranks[cat].astype(str) + ")"
    out["平均名次"] = ranks["平均名次"]
    return out.reset_index().rename(columns={"team_name": "隊伍"})


def matchup_sheet(blocks: list) -> pd.DataFrame:
    """blocks：[(標題, 比分, 比較表), ...]，上下堆疊成一張表，中間空一列。"""
    parts = []
    for title, score, table in blocks:
        header = pd.DataFrame([{"類別": f"【{title}】預估 {score}"}])
        t = table.copy()
        t.columns = ["類別", "隊伍A預估", "隊伍B預估", "預估勝方", "差距", "提示"]
        parts += [header, t, pd.DataFrame([{}])]
    return pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()


def log_sheet(stamp: str, n_players: int, matched: dict, unmatched: list, errors: list) -> pd.DataFrame:
    rate = len(matched) / n_players if n_players else 0
    return pd.DataFrame([{
        "執行時間": stamp, "名單球員數": n_players, "比對成功": len(matched),
        "比對成功率": f"{rate:.1%}", "待確認": len(unmatched),
        "錯誤": "；".join(errors) if errors else "無",
    }])


def write_excel(frames: dict, path: str) -> None:
    """離線版輸出：每個分頁一張工作表。"""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with pd.ExcelWriter(path) as xw:
        for title, df in frames.items():
            df.to_excel(xw, sheet_name=title[:31], index=False)


def _open_spreadsheet(gc, name_or_id: str):
    """接受試算表名稱、ID 或網址。

    用名稱開啟依賴 Google Drive 的搜尋索引，剛分享給服務帳戶的檔案常常要等一陣子才搜得到，
    所以找不到時改從「服務帳戶可存取的試算表清單」逐一比對名稱。
    """
    import gspread
    if name_or_id.startswith("https://"):
        return gc.open_by_url(name_or_id)
    if len(name_or_id) >= 40 and " " not in name_or_id:      # 試算表 ID（網址 /d/ 後面那串）
        return gc.open_by_key(name_or_id)
    try:
        return gc.open(name_or_id)
    except gspread.SpreadsheetNotFound:
        for f in gc.list_spreadsheet_files():
            if f["name"].strip() == name_or_id.strip():
                return gc.open_by_key(f["id"])
        raise gspread.SpreadsheetNotFound(
            f"找不到試算表「{name_or_id}」：請確認名稱，並把試算表分享給 credentials.json 裡的 client_email（編輯者）")


def _a1(title: str) -> str:
    """A1 表示法的分頁名稱：用單引號包起來，名稱裡的單引號要寫兩次（例如 Chen Ti's Team）。"""
    return "'" + title.replace("'", "''") + "'"


def _values(df: pd.DataFrame) -> list:
    """DataFrame → 二維清單（含表頭）；NaN 變空白、numpy 數字轉成一般數字，才能送進 API。"""
    body = df.astype(object).where(df.notna(), "")
    rows = [[v.item() if hasattr(v, "item") else v for v in r] for r in body.values.tolist()]
    return [[str(c) for c in df.columns]] + rows


def write_google_sheets(frames: dict, spreadsheet_name: str, credentials_file: str) -> str:
    """寫入 Google Sheets。

    Google 限制每分鐘 60 次寫入；若每個分頁分別新增、清空、寫入，16 個分頁就會超過上限（429）。
    因此全部合併成 4 次批次請求：新增／調整分頁大小、清空、寫入資料、排列分頁順序。
    """
    import gspread
    from google.oauth2.service_account import Credentials

    scopes = ["https://www.googleapis.com/auth/spreadsheets",
              "https://www.googleapis.com/auth/drive"]
    # BackOffHTTPClient：遇到 429（超過每分鐘寫入額度）會自動等待後重試
    gc = gspread.authorize(Credentials.from_service_account_file(credentials_file, scopes=scopes),
                           http_client=gspread.BackOffHTTPClient)
    sh = _open_spreadsheet(gc, spreadsheet_name)

    # 1. 缺少的分頁一次新增；已存在的分頁調整大小以容納資料
    existing = {ws.title: ws for ws in sh.worksheets()}
    reqs = []
    for title, df in frames.items():
        size = {"rowCount": max(len(df) + 1, 100), "columnCount": max(len(df.columns), 26)}
        if title in existing:
            reqs.append({"updateSheetProperties": {
                "properties": {"sheetId": existing[title].id, "gridProperties": size},
                "fields": "gridProperties(rowCount,columnCount)"}})
        else:
            reqs.append({"addSheet": {"properties": {"title": title, "gridProperties": size}}})
    sh.batch_update({"requests": reqs})

    # 2. 清空舊資料、3. 寫入新資料（各一次請求）
    sh.values_batch_clear(body={"ranges": [_a1(t) for t in frames]})
    sh.values_batch_update(body={"valueInputOption": "RAW",
                            "data": [{"range": f"{_a1(t)}!A1", "values": _values(df)}
                                     for t, df in frames.items()]})

    # 4. 依 frames 的順序排列分頁，讓「本週對戰預測」固定在第一頁
    ids = {ws.title: ws.id for ws in sh.worksheets()}
    order = list(frames) + [t for t in ids if t not in frames]
    sh.batch_update({"requests": [
        {"updateSheetProperties": {"properties": {"sheetId": ids[t], "index": i}, "fields": "index"}}
        for i, t in enumerate(order)]})
    return sh.url
