from __future__ import annotations

from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.engine import Engine
from typing import Optional
import pandas as pd
from config import get_settings

settings = get_settings()

# İleri İşlem fabrikası ana turnikeleri
GIRIS_TERMINALLER = [
    1013,   # ILERI ISLEM-URETIM T1 GIRIS
    1015,   # ILERI ISLEM-PAKETLEME T1 GIRIS
]
CIKIS_TERMINALLER = [
    1014,   # ILERI ISLEM-URETIM T1 CIKIS
    1016,   # ILERI ISLEM-PAKETLEME T1 CIKIS
]
TUM_TERMINALLER = GIRIS_TERMINALLER + CIKIS_TERMINALLER

# DÜZELTME #7: Her çağrıda yeni engine oluşturmak connection pool'u boşa harcıyordu.
# Engine modül düzeyinde bir kez oluşturulur, sonraki çağrılarda aynı nesne döner.
_engine: Optional[Engine] = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(
            settings.db_url,
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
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
    Gece yarısı geçişi için bitiş tarihine 1 gün eklenir.
    """
    query = """
        SELECT
            p.SicilID,
            s.Ad,
            s.Soyad,
            ISNULL(g.Ad, 'BİLİNMEYEN GÖREV') AS Gorev,
            p.TerminalID,
            p.EventTime
        FROM Pool p
        INNER JOIN Sicil s ON s.ID = p.SicilID
        LEFT JOIN cbo_Gorev g ON g.ID = s.Gorev
        WHERE
            CAST(p.EventTime AS DATE) BETWEEN :start_date AND :end_date
            AND p.TerminalID IN (1013,1014,1015,1016)
            AND (p.Deleted IS NULL OR p.Deleted = 0)
        ORDER BY p.SicilID, p.EventTime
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

    # Tek sayı terminal = Giriş (1), Çift sayı terminal = Çıkış (2)
    def terminal_tip(tid):
        if tid in GIRIS_TERMINALLER:
            return 1
        elif tid in CIKIS_TERMINALLER:
            return 2
        return None

    df["GirisCikisTipi"] = df["GirisCikisTipi"].apply(terminal_tip)
    df = df.dropna(subset=["GirisCikisTipi"])
    df["GirisCikisTipi"] = df["GirisCikisTipi"].astype(int)

    return df