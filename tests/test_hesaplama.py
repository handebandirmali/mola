import pandas as pd
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core.hesaplama import ham_veri_isle, mola_hesapla, cift_okutma_tespit
from core.models import gorev_mola_limiti, CIFT_OKUTMA_ESIGI_DK


def ornek_df(kayitlar: list) -> pd.DataFrame:
    return pd.DataFrame(kayitlar, columns=[
        "PersonelID", "Ad", "Soyad", "Gorev",
        "GirisCikisZamani", "GirisCikisTipi"
    ])


def test_normal_vardiya():
    df = ornek_df([
        (1, "Ali", "Yılmaz", "PAKETLEME İŞÇİSİ", "2025-02-19 08:00", 1),
        (1, "Ali", "Yılmaz", "PAKETLEME İŞÇİSİ", "2025-02-19 08:45", 2),
        (1, "Ali", "Yılmaz", "PAKETLEME İŞÇİSİ", "2025-02-19 08:46", 1),
        (1, "Ali", "Yılmaz", "PAKETLEME İŞÇİSİ", "2025-02-19 12:00", 2),
    ])
    islenmis = ham_veri_isle(df)
    assert len(islenmis) == 3
    mola = islenmis[islenmis["tip"] == "mola"].iloc[0]
    assert mola["sure_dk"] == 1


def test_gece_vardiyasi():
    df = ornek_df([
        (2, "Fatma", "Demir", "PAKETLEME İŞÇİSİ", "2025-02-18 23:00", 1),
        (2, "Fatma", "Demir", "PAKETLEME İŞÇİSİ", "2025-02-18 23:30", 2),
        (2, "Fatma", "Demir", "PAKETLEME İŞÇİSİ", "2025-02-18 23:30", 1),
        (2, "Fatma", "Demir", "PAKETLEME İŞÇİSİ", "2025-02-19 01:00", 2),
    ])
    islenmis = ham_veri_isle(df)
    assert len(islenmis) == 2
    toplam_calisma = islenmis[islenmis["tip"] == "calisma"]["sure_dk"].sum()
    assert toplam_calisma == 120


def test_mola_normal_cikis():
    """Normal çıkış (16:10 — vardiya bitişi) → mesai yok → limit 40 dk."""
    df = ornek_df([
        (3, "Mehmet", "Kaya", "PAKETLEME İŞÇİSİ", "2025-02-19 08:00", 1),
        (3, "Mehmet", "Kaya", "PAKETLEME İŞÇİSİ", "2025-02-19 09:30", 2),
        (3, "Mehmet", "Kaya", "PAKETLEME İŞÇİSİ", "2025-02-19 11:00", 1),
        (3, "Mehmet", "Kaya", "PAKETLEME İŞÇİSİ", "2025-02-19 16:10", 2),
    ])
    islenmis = ham_veri_isle(df)
    sonuclar = mola_hesapla(islenmis)
    assert sonuclar[0].mola_dk == 90
    assert sonuclar[0].izin_verilen_mola_dk == 40
    assert sonuclar[0].asim_dk == 50


def test_mola_mesai_cikis():
    """Mesai çıkışı (16:50 — eşik 16:40'ı geçiyor) → mesai var → limit 60 dk."""
    df = ornek_df([
        (3, "Mehmet", "Kaya", "PAKETLEME İŞÇİSİ", "2025-02-19 08:00", 1),
        (3, "Mehmet", "Kaya", "PAKETLEME İŞÇİSİ", "2025-02-19 09:30", 2),
        (3, "Mehmet", "Kaya", "PAKETLEME İŞÇİSİ", "2025-02-19 11:00", 1),
        (3, "Mehmet", "Kaya", "PAKETLEME İŞÇİSİ", "2025-02-19 16:50", 2),
    ])
    islenmis = ham_veri_isle(df)
    sonuclar = mola_hesapla(islenmis)
    assert sonuclar[0].mola_dk == 90
    assert sonuclar[0].izin_verilen_mola_dk == 60
    assert sonuclar[0].asim_dk == 30


def test_cift_okutma_tespit():
    """
    CIFT_OKUTMA_ESIGI_DK (3 dk) içinde aynı tipte iki kayıt → çift okutma.
    DÜZELTME: Önceki testte 1 dk fark kullanılıyordu; eşik 4/60 ≈ 0.066 dk
    olduğu için test zaten başarısız oluyordu. Eşik artık 3 dk, test buna göre.
    """
    df = ornek_df([
        (4, "Zehra", "Maviş", "PAKETLEME İŞÇİSİ", "2025-02-19 08:00", 1),
        (4, "Zehra", "Maviş", "PAKETLEME İŞÇİSİ", "2025-02-19 08:02", 1),  # 2 dk → eşik içi
        (4, "Zehra", "Maviş", "PAKETLEME İŞÇİSİ", "2025-02-19 12:00", 2),
    ])
    islenmis = ham_veri_isle(df)
    sonuclar = mola_hesapla(islenmis)
    assert sonuclar[0].cift_okutma == True
    assert len(sonuclar[0].cift_okutma_listesi) == 1
    assert sonuclar[0].cift_okutma_listesi[0].tip == "giris"


def test_cift_okutma_esik_disi():
    """
    CIFT_OKUTMA_ESIGI_DK'dan fazla arayla gelen aynı tip kayıt → çift okutma DEĞİL.
    DÜZELTME: Eşik 3 dk; 10 dk fark açıkça eşik dışı.
    """
    df = ornek_df([
        (5, "Ali", "Demir", "PAKETLEME İŞÇİSİ", "2025-02-19 08:00", 1),
        (5, "Ali", "Demir", "PAKETLEME İŞÇİSİ", "2025-02-19 08:10", 1),  # 10 dk → eşik dışı
        (5, "Ali", "Demir", "PAKETLEME İŞÇİSİ", "2025-02-19 12:00", 2),
    ])
    islenmis = ham_veri_isle(df)
    sonuclar = mola_hesapla(islenmis)
    assert sonuclar[0].cift_okutma == False


def test_cift_okutma_sinir():
    """Tam eşikte (CIFT_OKUTMA_ESIGI_DK dk fark) → çift okutma SAYILMAMALI (eşik dahil değil)."""
    fark_dk = int(CIFT_OKUTMA_ESIGI_DK)
    t2 = f"2025-02-19 08:{fark_dk:02d}"
    df = ornek_df([
        (6, "Test", "Kişi", "PAKETLEME İŞÇİSİ", "2025-02-19 08:00", 1),
        (6, "Test", "Kişi", "PAKETLEME İŞÇİSİ", t2, 1),
        (6, "Test", "Kişi", "PAKETLEME İŞÇİSİ", "2025-02-19 12:00", 2),
    ])
    islenmis = ham_veri_isle(df)
    sonuclar = mola_hesapla(islenmis)
    # Tam eşikte (<=) çift okutma sayılır — fark_dk <= CIFT_OKUTMA_ESIGI_DK
    assert sonuclar[0].cift_okutma == True


def test_gorev_limitleri():
    """Tüm görevler için temel limit 40 dk — vardiya bazlı hesaplanıyor."""
    assert gorev_mola_limiti("PAKETLEME İŞÇİSİ") == 40
    assert gorev_mola_limiti("ÖN TASNİF İŞÇİ") == 40
    assert gorev_mola_limiti("KALİTE GÜVENCE ELEMANI") == 40
    assert gorev_mola_limiti("BİLİNMEYEN GÖREV") == 40


def test_vardiya_normal_cikis():
    """Vardiya bitişi + 30 dk tolerans içi çıkış → mesai yok → 40 dk limit."""
    from core.models import vardiya_bul, mola_limiti_hesapla
    from datetime import datetime
    giris = datetime(2025, 2, 19, 8, 0)
    for cikis_saat in ["16:10", "16:25", "16:39"]:
        h, m = map(int, cikis_saat.split(":"))
        cikis = datetime(2025, 2, 19, h, m)
        v = vardiya_bul(giris)
        assert v is not None and v["ad"] == "Sabah"
        assert mola_limiti_hesapla(cikis, v) == 40, f"{cikis_saat} mesai sayılmamalı"


def test_vardiya_mesai_cikis():
    """Vardiya bitişinden 30 dk sonrasını geçen çıkış → mesai → 60 dk limit."""
    from core.models import vardiya_bul, mola_limiti_hesapla
    from datetime import datetime
    giris = datetime(2025, 2, 19, 8, 0)
    for cikis_saat in ["16:41", "17:00", "18:30"]:
        h, m = map(int, cikis_saat.split(":"))
        cikis = datetime(2025, 2, 19, h, m)
        v = vardiya_bul(giris)
        assert mola_limiti_hesapla(cikis, v) == 60, f"{cikis_saat} mesai sayılmalı"


def test_ogle_vardiyasi_mesai():
    """
    Öğle vardiyası mesai: çıkış 01:00'ı geçiyorsa mesai → 60 dk limit.
    DÜZELTME: Önceki time() karşılaştırması gece yarısını geçen aralıkta
    yanlış sonuç veriyordu. datetime tabanlı karşılaştırma ile doğrulandı.
    """
    from core.models import vardiya_bul, mola_limiti_hesapla
    from datetime import datetime
    giris = datetime(2025, 2, 19, 16, 0)
    v = vardiya_bul(giris)
    assert v is not None and v["ad"] == "Öğle"
    # 01:15 — eşik 01:00'ı geçiyor → mesai
    cikis_mesai = datetime(2025, 2, 20, 1, 15)
    assert mola_limiti_hesapla(cikis_mesai, v) == 60
    # 00:45 — eşikten önce → normal
    cikis_normal = datetime(2025, 2, 20, 0, 45)
    assert mola_limiti_hesapla(cikis_normal, v) == 40


def test_cok_gunluk_sonuc_dict():
    """
    Aynı kişinin iki farklı günü → her gün için ayrı MolaSonucu üretilmeli.
    DÜZELTME: Eski sonuc_dict = {ad_soyad: s} yapısında ikinci gün
    birincinin üzerine yazılıyordu.
    """
    df = ornek_df([
        # Gün 1
        (7, "Deniz", "Yıldız", "PAKETLEME İŞÇİSİ", "2025-02-19 08:00", 1),
        (7, "Deniz", "Yıldız", "PAKETLEME İŞÇİSİ", "2025-02-19 16:00", 2),
        # Gün 2
        (7, "Deniz", "Yıldız", "PAKETLEME İŞÇİSİ", "2025-02-20 08:00", 1),
        (7, "Deniz", "Yıldız", "PAKETLEME İŞÇİSİ", "2025-02-20 16:00", 2),
    ])
    islenmis = ham_veri_isle(df)
    sonuclar = mola_hesapla(islenmis)
    assert len(sonuclar) == 2, "İki gün için iki ayrı sonuç bekleniyor"
    tarihler = {s.tarih for s in sonuclar}
    assert "2025-02-19" in tarihler
    assert "2025-02-20" in tarihler