from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL

# ai-platform/ (فۆڵدەری سەرەکی، کە .env ی تێدایە)
ROOT_DIR = Path(__file__).resolve().parents[3]
"""Root directory of the project.
/app/app/core/config.py


__file__:
ئەمە گۆڕاوێکی ناوەکییە لە پایتۆندا کە ڕێڕەوی تەواوی ئەو فایلە دەدات کە ئێستا کۆدەکەی تێدا دەنووسرێت (بۆ نموونە: /app/app/core/config.py).

.resolve():
دڵنیا دەبێتەوە کە ڕێڕەوەکە تەواو و پاکە (Absolute Path)، واتە هەر ناڕەوونێکی تێدا بێت (وەک .. یان سمبۆلەکان) لێکی دەداتەوە و ڕێڕەوی ڕاستەقینەی فیزیکی دەهێنێت.

.parents:
ئەمە لیستێکە لە ڕێڕەوی باوانەکان (Directories) بەرەو سەرەوە.

parents[0] دەبێتە بوخچەی باوانی ڕاستەوخۆی فایلەکە (بۆ نموونە /app/app/core).

parents[1] دەبێتە یەک هەنگاو بەرزتر (/app/app).

parents[2] دەبێتە دوو هەنگاو بەرزتر (/app).

parents[3] (کە لێرەدا بەکارهاتووە): سێ هەنگاو دەچێتە سەرەوە تاوەکو دەگاتە بوخچەی سەرەکیی پڕۆژەکە (Project Root).


"""




class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    """
    extra="ignore": ئەگەر .env گۆڕاوی تری تێدا بێت (وەک ئەوانەی دواتر زیاد دەکەین)، هەڵە نادات.
    """

    postgres_user: str
    postgres_password: SecretStr
    postgres_db: str
    postgres_host: str = "localhost"
    postgres_port: int = 5433

    @property
    def database_url(self) -> URL:
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
