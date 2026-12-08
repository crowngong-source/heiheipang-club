"""設定模組：集中管理所有參數。機密值一律從環境變數讀取，不寫死在程式碼裡。"""
import os
from dataclasses import dataclass, field


@dataclass
class Settings:
    # Yahoo 聯盟網址 https://basketball.fantasysports.yahoo.com/nba/XXXXX 中的數字
    yahoo_league_id: str = os.getenv("YAHOO_LEAGUE_ID", "")
    oauth_file: str = os.getenv("YAHOO_OAUTH_FILE", "oauth2.json")
    # NBA 賽季以「結束年份」表示：2025-26 賽季 = 2026
    nba_season_year: int = int(os.getenv("NBA_SEASON_YEAR", "2026"))
    # Google Sheets
    google_credentials: str = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
    spreadsheet_name: str = os.getenv("SPREADSHEET_NAME", "黑黑胖俱樂部")
    # 分析參數
    recent_games: int = int(os.getenv("RECENT_GAMES", "10"))       # 「近 N 場」的 N
    min_games_warning: int = 5                                     # 樣本少於此數時加註提醒
    exclude_statuses: tuple = ("INJ",)                             # 長期傷兵不列入本週預測
    cache_dir: str = os.getenv("CACHE_DIR", "cache")
    alias_file: str = os.getenv("ALIAS_FILE", "name_aliases.csv")  # 手動名字對照表

    @property
    def yahoo_season_year(self) -> int:
        """Yahoo 用賽季『開始年份』：2025-26 賽季 = 2025"""
        return self.nba_season_year - 1

    @property
    def nba_api_season(self) -> str:
        """nba_api 的賽季字串，例如 '2025-26'"""
        return f"{self.nba_season_year - 1}-{str(self.nba_season_year)[-2:]}"
