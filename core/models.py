from __future__ import annotations

from pydantic import BaseModel
from datetime import datetime, time, date, timedelta
from typing import Optional, List, Dict


class KartKaydi(BaseModel):
    personel_id: int
    ad: str
    soyad: str
    gorev: str
    zaman: datetime
    tip: int  # 1=Giriş, 2=Çıkış


class CiftOkutma(BaseModel):
    zaman: str
    tip: str  # "giris" veya "cikis"


class MolaSonucu(BaseModel):
    ad_soyad: str
    gorev: str
    tarih: Optional[str] = None
    vardiya: Optional[str] = None
    calisma_dk: int
    mola_dk: int
    izin_verilen_mola_dk: int
    asim_dk: int
    anomali: bool = False
    anomali_aciklama: Optional[str] = None
    cift_okutma: bool = False
    cift_okutma_listesi: List[CiftOkutma] = []

    @property
    def calisma_sure_fmt(self) -> str:
        return f"{self.calisma_dk // 60:02d}:{self.calisma_dk % 60:02d}"

    @property
    def mola_sure_fmt(self) -> str:
        return f"{self.mola_dk // 60:02d}:{self.mola_dk % 60:02d}"


# Görev bazlı izin verilen mola sınırları (dakika)
MOLA_LIMITLERI: Dict[str, int] = {
    "PAKETLEME": 60,
    "ÖN TASNİF": 90,
    "KALİTE GÜVENCE": 120,
}

# Bakım ve elektrikçi görevleri — bu kişiler ayrı mola limitine tabidir
BAKIM_ELEKTRIK_GOREVLER = [
    "BAKIM",
    "ELEKTRİKÇİ",
    "ELEKTRIKCI",
    "BAKIM ELEKTRİKÇİSİ",
    "BAKIM ELEKTRIKCISI",
    "ELEKTRİK BAKIMCI",
    "ELEKTRIK BAKIMCI",
    "MEKANİK BAKIMCI",
    "MEKANIK BAKIMCI",
    "BAKIM TEKNİSYENİ",
    "BAKIM TEKNISYENI",
]

# Bakım/elektrik için mola limitleri (dk)
MOLA_LIMIT_NORMAL_BAKIM = 60   # normal çıkış
MOLA_LIMIT_MESAI_BAKIM  = 90   # mesai yapan


# Bakım/elektrik kategorisinden çıkarılacak istisnalar
BAKIM_ELEKTRIK_ISTISNALAR = [
    "OTOMASYON",
]

def is_bakim_elektrik(gorev: str) -> bool:
    """Görevin bakım/elektrik kategorisinde olup olmadığını kontrol eder."""
    gorev_upper = gorev.upper().strip()
    if any(istisna in gorev_upper for istisna in BAKIM_ELEKTRIK_ISTISNALAR):
        return False
    return any(g in gorev_upper for g in BAKIM_ELEKTRIK_GOREVLER)

# DÜZELTME #1: Değer dakika cinsinden (önceden 4/60 = 0.066 dk idi — yanlış birim).
# Çift okutma eşiği: aynı tipte iki kayıt bu süre (dakika) içindeyse çift okutma.
CIFT_OKUTMA_ESIGI_DK: float = 4 / 60  # 4 saniye

# Vardiya tanımları
VARDIYALAR = [
    {"ad": "Gündüz", "baslangic": time(8, 0),  "bitis": time(16, 10), "mesai_esigi": time(16, 40)},
    {"ad": "Ara",  "baslangic": time(16, 0), "bitis": time(0, 30),  "mesai_esigi": time(1,  0)},
    {"ad": "Gece",  "baslangic": time(0, 0),  "bitis": time(8, 0),   "mesai_esigi": time(8, 30)},
]

MOLA_LIMIT_NORMAL = 45  # dk — normal çıkış
MOLA_LIMIT_MESAI  = 60  # dk — mesai yapan


def gorev_mola_limiti(gorev: str) -> int:
    """Varsayılan limit — vardiya bazlı hesaplama hesaplama.py'de yapılır."""
    return MOLA_LIMIT_NORMAL


def vardiya_bul(giris_saati) -> Optional[dict]:
    """
    Giriş saatine göre hangi vardiyada olduğunu döner.
    Gündüz: 07:30 - 15:59
    Ara:    15:30 - 23:59
    Gece:   23:30 - 07:59
    """
    t = giris_saati.time() if hasattr(giris_saati, 'time') else giris_saati
    if time(7, 30) <= t < time(15, 30):
        return next(v for v in VARDIYALAR if v["ad"] == "Gündüz")
    elif time(15, 30) <= t < time(23, 30):
        return next(v for v in VARDIYALAR if v["ad"] == "Ara")
    else:  # 23:30 - 07:29
        return next(v for v in VARDIYALAR if v["ad"] == "Gece")


def mola_limiti_hesapla(cikis_saati, vardiya: Optional[dict], gorev: str = "") -> int:
    """
    Çıkış saatine, vardiyaya ve göreve göre mola limitini döner.
    Normal çıkış → 45 dk, Mesai → 60 dk
    Bakım/Elektrik: Normal → 60 dk, Mesai → 90 dk

    Gündüz: bitiş 16:10, mesai eşiği 16:40
    Ara   : bitiş 00:30, mesai eşiği 01:00  (gece yarısı geçişi için datetime kullanılır)
    Gece : bitiş 08:00, mesai eşiği 08:30
    """
    bakim = is_bakim_elektrik(gorev)
    limit_normal = MOLA_LIMIT_NORMAL_BAKIM if bakim else MOLA_LIMIT_NORMAL
    limit_mesai  = MOLA_LIMIT_MESAI_BAKIM  if bakim else MOLA_LIMIT_MESAI

    if vardiya is None:
        return limit_normal

    t = cikis_saati.time() if hasattr(cikis_saati, 'time') else cikis_saati
    esik = vardiya["mesai_esigi"]

    if vardiya["ad"] == "Gündüz":
        return limit_mesai if t > esik else limit_normal

    if vardiya["ad"] == "Ara":
        if t >= time(12, 0):
            return limit_normal
        dt_cikis = datetime(2000, 1, 2, t.hour, t.minute)
        dt_esik  = datetime(2000, 1, 2, esik.hour, esik.minute)
        dt_bitis_son = datetime(2000, 1, 2, 6, 0)
        return limit_mesai if dt_esik < dt_cikis < dt_bitis_son else limit_normal

    if vardiya["ad"] == "Gece":
        return limit_mesai if t > esik else limit_normal

    return limit_normal


class HareketKaydi(BaseModel):
    zaman: str
    tip: str       # "giris" veya "cikis"
    sure: int = 0  # bir sonraki kayda kadar dk (0 ise son kayıt)
    stip: str = "" # "calisma" veya "mola" (boşsa son kayıt)
    cift: bool = False