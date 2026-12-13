"""設定模組：集中管理所有參數。機密值一律從環境變數讀取，不寫死在程式碼裡。"""
import os
from dataclasses import dataclass, field
from datetime import date


def current_nba_season_year(today: date | None = None) -> int:
    """依日期推算目前 NBA 賽季的『結束年份』。

    NBA 例行賽 10 月開打：10～12 月屬於下一年結束的賽季（2026/12 → 2026-27 賽季 = 2027），
    1～9 月屬於當年結束的賽季（2027/03 → 2027）。
    """
    today = today or date.today()
    return today.year + 1 if today.month >= 10 else today.year


def _season_year_from_env() -> int:
    value = os.getenv("NBA_SEASON_YEAR", "").strip()
    return int(value) if value else current_nba_season_year()


@dataclass
class Settings:
    # Yahoo 聯盟網址 https://basketball.fantasysports.yahoo.com/nba/XXXXX 中的數字
    yahoo_league_id: str = os.getenv("YAHOO_LEAGUE_ID", "")
    oauth_file: str = os.getenv("YAHOO_OAUTH_FILE", "oauth2.json")
    # NBA 賽季以「結束年份」表示：2026-27 賽季 = 2027。
    # 沒設定環境變數時依今天日期自動判斷，避免換季後還在抓上一季的數據
    nba_season_year: int = field(default_factory=_season_year_from_env)
    # NBA 數據來源：bbref = Basketball-Reference（預設；NBA 官網常封鎖雲端主機）、nba = nba_api
    stats_source: str = os.getenv("STATS_SOURCE", "bbref")
    # Google Sheets
    google_credentials: str = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    # 試算表名稱；也可以填試算表網址或 ID（網址 /d/ 後面那一串），最不會出錯
    spreadsheet_name: str = os.getenv("SPREADSHEET_NAME", "黑黑胖俱樂部")
    # 分析參數
    recent_games: int = int(os.getenv("RECENT_GAMES", "10"))       # 「近 N 場」的 N
    min_games_warning: int = 5                                     # 樣本少於此數時加註提醒
    exclude_statuses: tuple = ("INJ",)                             # 長期傷兵不列入本週預測
    cache_dir: str = os.getenv("CACHE_DIR", "cache")
    alias_file: str = os.getenv("ALIAS_FILE", "name_aliases.csv")  # 手動名字對照表

    @property
    def yahoo_season_year(self) -> int:
        """Yahoo 用賽季『開始年份』：2026-27 賽季 = 2026"""
        return self.nba_season_year - 1

    @property
    def nba_api_season(self) -> str:
        """nba_api 的賽季字串，例如 '2026-27'"""
        return f"{self.nba_season_year - 1}-{str(self.nba_season_year)[-2:]}"
