"""F2 球員名字比對模組

Yahoo 與 NBA 官方資料的球員名字常常不一致，例如：
  - 重音符號：Yahoo「Nikola Jokic」 vs NBA「Nikola Jokić」
  - 後綴：「Jaren Jackson Jr.」 vs 「Jaren Jackson Jr」
  - 暱稱：「Nicolas Claxton」 vs 「Nic Claxton」（只能靠手動對照表）
比對順序：手動對照表 → 完全相同 → 正規化後相同；仍失敗者列入「待確認」清單，
不再像雛形程式一樣直接略過。
"""
import csv
import os
import re
import unicodedata

_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}


def normalize_name(name: str) -> str:
    """去除重音、標點、大小寫與 Jr./III 等後綴，回傳可比對的 key。"""
    if not isinstance(name, str):
        return ""
    # NFKD 會把 ć 拆成 c + 重音符號，再把重音符號（combining mark）丟掉
    text = unicodedata.normalize("NFKD", name)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = text.lower().replace("-", " ")
    text = re.sub(r"[^a-z0-9 ]", "", text)          # 去掉 . ' 等標點
    tokens = [t for t in text.split() if t not in _SUFFIXES]
    return " ".join(tokens)


def load_aliases(path: str) -> dict:
    """讀取手動對照表 CSV（欄位：yahoo_name,nba_name）。檔案不存在時回傳空字典。"""
    if not path or not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8") as f:
        return {row["yahoo_name"].strip(): row["nba_name"].strip()
                for row in csv.DictReader(f) if row.get("yahoo_name")}


def match_players(yahoo_names, nba_players, aliases=None):
    """
    yahoo_names : 來自 Yahoo 名單的球員名字（list）
    nba_players : nba_api players.get_players() 的格式，[{'id':..., 'full_name':...}, ...]
    aliases     : {yahoo_name: nba_name} 手動對照表
    回傳 (matched, unmatched)
      matched   : {yahoo_name: {'nba_id': int, 'nba_name': str, 'method': str}}
      unmatched : [yahoo_name, ...]
    """
    aliases = aliases or {}
    exact = {p["full_name"]: p for p in nba_players}
    normalized = {}
    for p in nba_players:
        normalized.setdefault(normalize_name(p["full_name"]), []).append(p)

    matched, unmatched = {}, []
    for name in dict.fromkeys(yahoo_names):          # 去重但保留順序
        if not isinstance(name, str) or not name.strip():
            continue
        target, method = None, None
        if name in aliases and aliases[name] in exact:
            target, method = exact[aliases[name]], "對照表"
        elif name in exact:
            target, method = exact[name], "完全相同"
        else:
            candidates = normalized.get(normalize_name(name), [])
            if len(candidates) == 1:                   # 只有唯一候選才自動配對，避免同名誤配
                target, method = candidates[0], "正規化"
        if target:
            matched[name] = {"nba_id": target["id"], "nba_name": target["full_name"], "method": method}
        else:
            unmatched.append(name)
    return matched, unmatched
