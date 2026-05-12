from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.engine import Engine
from typing import Optional
import pandas as pd
import time
from config import get_settings

settings = get_settings()

GIRIS_TERMINALLER = [1013, 1015]
CIKIS_TERMINALLER = [1014, 1016]
TUM_TERMINALLER = GIRIS_TERMINALLER + CIKIS_TERMINALLER

_engine: Optional[Engine] = None

# Bellek önbelleği — aynı tarih aralığı tekrar istenirse DB'ye gitme
_cache: dict = {}
CACHE_TTL_SANIYE = 600  # 10 dakika (eski: 5 dk — aylık sorgularda ilk istek yavaş olmasın)


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(
            settings.db_url,
            pool_pre_ping=True,
            pool_size=10,
            max_overflow=20,
            pool_timeout=60,   # FIX: 30 → 60 sn — aylık büyük sorgularda bağlantı beklemesi
            pool_recycle=1800,
        )
    return _engine


def test_connection() -> bool:
    try:
        engine = get_engine()
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False


def fetch_raw_records(start_date: str, end_date: str) -> pd.DataFrame:
    """
    Pool ve Sicil tablolarından ham giriş/çıkış kayıtlarını çeker.
    Sonuçlar 10 dakika önbellekte tutulur — aynı tarih tekrar istenirse DB'ye gitmez.
    """
    cache_key = f"{start_date}_{end_date}"
    now = time.time()

    # Önbellekte varsa döndür
    if cache_key in _cache:
        df_cached, ts = _cache[cache_key]
        if now - ts < CACHE_TTL_SANIYE:
            return df_cached.copy()

    query = """
        SELECT
            p.SicilID,
            s.Ad,
            s.Soyad,
            ISNULL(g.Ad, N'BİLİNMEYEN GÖREV') AS Gorev,
            p.TerminalID,
            p.EventTime
        FROM Pool p WITH (NOLOCK)
        INNER JOIN Sicil s WITH (NOLOCK) ON s.ID = p.SicilID
        LEFT JOIN cbo_Gorev g WITH (NOLOCK) ON g.ID = s.Gorev
        WHERE
            p.EventTime >= CAST(:start_date AS DATETIME)
            AND p.EventTime < DATEADD(day, 1, CAST(:end_date AS DATETIME))
            AND p.TerminalID IN (1013,1014,1015,1016)
            AND (p.Deleted IS NULL OR p.Deleted = 0)
        ORDER BY p.SicilID, p.EventTime
        OPTION (RECOMPILE)
    """

    engine = get_engine()
    with engine.connect() as conn:
        df = pd.read_sql(
            text(query),
            conn,
            params={"start_date": start_date, "end_date": end_date},
        )

    df = df.rename(columns={
        "SicilID":    "PersonelID",
        "Ad":         "Ad",
        "Soyad":      "Soyad",
        "Gorev":      "Gorev",
        "EventTime":  "GirisCikisZamani",
        "TerminalID": "GirisCikisTipi",
    })

    def terminal_tip(tid):
        if tid in GIRIS_TERMINALLER:
            return 1
        elif tid in CIKIS_TERMINALLER:
            return 2
        return None

    df["GirisCikisTipi"] = df["GirisCikisTipi"].apply(terminal_tip)
    df = df.dropna(subset=["GirisCikisTipi"])
    df["GirisCikisTipi"] = df["GirisCikisTipi"].astype(int)

    # Önbelleğe al
    _cache[cache_key] = (df.copy(), now)
    # Önbellek fazla büyümesin — 20'den fazla giriş varsa eskiyi temizle
    if len(_cache) > 20:
        eskiler = sorted(_cache.items(), key=lambda x: x[1][1])
        for k, _ in eskiler[:5]:
            del _cache[k]

    return df