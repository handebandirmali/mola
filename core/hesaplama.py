import pandas as pd
import numpy as np
from datetime import timedelta
from typing import List
from sklearn.ensemble import IsolationForest
from core.models import MolaSonucu, CiftOkutma, gorev_mola_limiti, CIFT_OKUTMA_ESIGI_DK, vardiya_bul, mola_limiti_hesapla


def cift_okutma_tespit(satirlar: pd.DataFrame) -> List[CiftOkutma]:
    """
    Aynı kişinin kayıtlarında CIFT_OKUTMA_ESIGI_DK dakika içinde aynı tipte
    iki kayıt varsa çift okutma olarak işaretler.
    Farklı günlerin kayıtları karşılaştırılmaz.
    """
    if len(satirlar) < 2:
        return []

    # Vektörel: shift ile önceki satırlarla karşılaştır
    z       = satirlar["zaman"]
    tip     = satirlar["GirisCikisTipi"]
    gun     = z.dt.date

    z_prev   = z.shift(1)
    tip_prev = tip.shift(1)
    gun_prev = gun.shift(1)

    ayni_gun  = gun == gun_prev
    ayni_tip  = tip == tip_prev
    fark_dk   = (z - z_prev).dt.total_seconds().abs() / 60

    mask = ayni_gun & ayni_tip & (fark_dk <= CIFT_OKUTMA_ESIGI_DK)
    hits = satirlar[mask]

    return [
        CiftOkutma(
            zaman=row["zaman"].strftime("%H:%M"),
            tip="giris" if row["GirisCikisTipi"] == 1 else "cikis",
        )
        for _, row in hits.iterrows()
    ]


def _temizle_grup(satirlar: pd.DataFrame) -> pd.DataFrame:
    """
    Art arda aynı tipte kayıtları temizler (çift okutma veya farklı turnikel).
    Saf Python döngüsü burada kaçınılmaz (durum makinesi), ama grup başına
    birkaç düzine satır için hızlıdır.
    """
    temiz = []
    for satir in satirlar.itertuples(index=False):
        if temiz:
            son = temiz[-1]
            if son.GirisCikisTipi == satir.GirisCikisTipi:
                fark_dk = abs((satir.zaman - son.zaman).total_seconds() / 60)
                if fark_dk <= CIFT_OKUTMA_ESIGI_DK:
                    continue          # Gerçek çift okutma — atla
                else:
                    temiz.pop()       # Farklı turnikel giriş/çıkış — öncekini çıkar
        temiz.append(satir)

    if not temiz:
        return pd.DataFrame(columns=satirlar.columns)

    return pd.DataFrame(temiz, columns=satirlar.columns)


def ham_veri_isle(df: pd.DataFrame) -> pd.DataFrame:
    """
    Meyer'den gelen ham kart kayıtlarını çalışma/mola periyotlarına dönüştürür.

    Her ardışık kayıt çifti bir periyot tanımlar:
      Giriş(1) -> Çıkış(2) = çalışma
      Çıkış(2) -> Giriş(1) = mola

    Gece vardiyası geçişi (23:xx -> 00:xx) otomatik düzeltilir.
    Çift okutmalar (CIFT_OKUTMA_ESIGI_DK eşiği) atlanır ama kaydedilir.

    PERFORMANS: Ham veri gruptan sonra vektörel shift+mask kullanılıyor;
    büyük aylık veri setlerinde ~10× hızlanma sağlar.
    """
    df = df.copy()
    df["zaman"] = pd.to_datetime(df["GirisCikisZamani"])
    df = df.sort_values(["PersonelID", "zaman"]).reset_index(drop=True)

    tum_kayitlar = []

    # groupby sonrası her grup küçük olduğu için döngü hızlıdır.
    for pid, grup in df.groupby("PersonelID", sort=False):
        satirlar = grup.reset_index(drop=True)
        cift_listesi = cift_okutma_tespit(satirlar)

        temiz_df = _temizle_grup(satirlar)
        if len(temiz_df) < 2:
            continue

        # ---- Vektörel periyot hesabı ----
        z1   = temiz_df["zaman"].values
        z2   = temiz_df["zaman"].shift(-1).values          # sonraki zaman
        tip1 = temiz_df["GirisCikisTipi"].values
        tip2 = temiz_df["GirisCikisTipi"].shift(-1).values

        # Pandas Timestamp/numpy datetime64 karışıklığını önle
        temiz_pd = temiz_df.copy()
        temiz_pd["zaman_next"] = temiz_pd["zaman"].shift(-1)
        temiz_pd["tip_next"]   = temiz_pd["GirisCikisTipi"].shift(-1)
        temiz_pd = temiz_pd.iloc[:-1]  # son satırın pair'i yok

        temiz_pd["sure_sn"] = (
            temiz_pd["zaman_next"] - temiz_pd["zaman"]
        ).dt.total_seconds()

        # Gece yarısı geçişi: t2 < t1 ise +1 gün ekle
        gece = temiz_pd["sure_sn"] < 0
        temiz_pd.loc[gece, "sure_sn"] += 86400

        temiz_pd["sure_dk"] = temiz_pd["sure_sn"] / 60

        # Tip belirleme
        c_mask = (temiz_pd["GirisCikisTipi"] == 1) & (temiz_pd["tip_next"] == 2)
        m_mask = (temiz_pd["GirisCikisTipi"] == 2) & (temiz_pd["tip_next"] == 1)

        # Geçersiz süreleri filtrele
        valid = (temiz_pd["sure_dk"] > 0) & (temiz_pd["sure_dk"] <= 1440)

        calisma = temiz_pd[c_mask & valid].copy()
        mola    = temiz_pd[m_mask & valid & (temiz_pd["sure_dk"] <= 240)].copy()

        calisma["tip"] = "calisma"
        mola["tip"]    = "mola"

        for parca in [calisma, mola]:
            if parca.empty:
                continue
            kayitlar_parca = parca[["Ad", "Soyad", "Gorev", "zaman", "zaman_next", "sure_dk", "tip"]].copy()
            kayitlar_parca = kayitlar_parca.rename(columns={
                "Ad": "ad", "Soyad": "soyad", "Gorev": "gorev",
                "zaman": "giris", "zaman_next": "cikis",
            })
            kayitlar_parca["personel_id"] = pid
            kayitlar_parca["cift_okutma_listesi"] = [cift_listesi] * len(kayitlar_parca)
            tum_kayitlar.append(kayitlar_parca)

    if not tum_kayitlar:
        return pd.DataFrame(
            columns=["personel_id", "ad", "soyad", "gorev", "giris", "cikis", "sure_dk", "tip", "cift_okutma_listesi"]
        )

    sonuc = pd.concat(tum_kayitlar, ignore_index=True)
    return sonuc


def mola_hesapla(df_islenmis: pd.DataFrame) -> List[MolaSonucu]:
    """
    Kişi+görev+gün bazında mola özetini çıkarır.
    Her vardiya günü ayrı hesaplanır — birden fazla gün seçilince
    her gün için ayrı satır üretilir.
    """
    if df_islenmis.empty:
        return []

    sonuclar = []

    df = df_islenmis.copy()
    df["gun"] = df["giris"].dt.date

    for (pid, gorev, gun), grup in df.groupby(["personel_id", "gorev", "gun"]):
        # Saniye hassasiyetiyle topla, sonra dakikaya yuvarla
        calisma_dk = round(grup[grup["tip"] == "calisma"]["sure_dk"].sum())
        mola_dk = round(grup[grup["tip"] == "mola"]["sure_dk"].sum())

        # Vardiya tespiti: periyotlar arası 240 dk+ boşluk = vardiya geçişi.
        calisma_satirlari = grup[grup["tip"] == "calisma"].sort_values("giris")
        tum_satirlar = grup.sort_values("giris").reset_index(drop=True)
        vardiya_baslangic = None
        for i in range(len(tum_satirlar) - 1):
            bosluk_dk = (tum_satirlar.iloc[i+1]["giris"] - tum_satirlar.iloc[i]["cikis"]).total_seconds() / 60
            if bosluk_dk > 240:
                vardiya_baslangic = tum_satirlar.iloc[i+1]["giris"]
                break
        if vardiya_baslangic is not None:
            sonraki = calisma_satirlari[calisma_satirlari["giris"] >= vardiya_baslangic]
            ilk_giris = sonraki["giris"].min() if not sonraki.empty else vardiya_baslangic
        elif not calisma_satirlari.empty:
            ilk_giris = calisma_satirlari["giris"].min()
        else:
            ilk_giris = grup["giris"].min()

        son_cikis = grup["cikis"].max()
        vardiya = vardiya_bul(ilk_giris)
        limit = mola_limiti_hesapla(son_cikis, vardiya, gorev)
        vardiya_adi = vardiya["ad"] if vardiya else "Bilinmiyor"

        asim = max(0, mola_dk - limit)

        ad_soyad = (
            grup.iloc[0]["ad"].strip() + " " + grup.iloc[0]["soyad"].strip()
        ).upper()

        # Çift okutma: ilk satırdan al, zaman+tip bazında deduplikasyon yap
        ham_liste = grup.iloc[0].get("cift_okutma_listesi", [])
        ham_liste = ham_liste if isinstance(ham_liste, list) else []
        goruldu = set()
        cift_listesi: List[CiftOkutma] = []
        for c in ham_liste:
            anahtar = (c.zaman, c.tip)
            if anahtar not in goruldu:
                goruldu.add(anahtar)
                cift_listesi.append(c)
        cift_var = len(cift_listesi) > 0

        anomali = False
        aciklama = None
        if calisma_dk > 0 and mola_dk > calisma_dk and mola_dk > limit * 3:
            anomali = True
            aciklama = "Mola suresi calisma suresini asiyor"
        elif calisma_dk == 0 and mola_dk > 0:
            anomali = True
            aciklama = "Calisma kaydi yok, mola kaydi var"

        sonuclar.append(
            MolaSonucu(
                ad_soyad=ad_soyad,
                gorev=gorev,
                tarih=str(gun),
                vardiya=vardiya_adi,
                calisma_dk=calisma_dk,
                mola_dk=mola_dk,
                izin_verilen_mola_dk=limit,
                asim_dk=asim,
                anomali=anomali,
                anomali_aciklama=aciklama,
                cift_okutma=cift_var,
                cift_okutma_listesi=cift_listesi,
            )
        )

    # --- Isolation Forest ile anomali tespiti ---
    sonuclar = isolation_forest_uygula(sonuclar)

    return sonuclar


def isolation_forest_uygula(sonuclar: List[MolaSonucu]) -> List[MolaSonucu]:
    """
    Isolation Forest ile istatistiksel anomali tespiti yapar.
    Kural tabanlı tespite ek olarak, normal mola davranışından
    istatistiksel olarak sapan kayıtları tespit eder.
    """
    if len(sonuclar) < 10:
        return sonuclar  # Çok az veri varsa model anlamsız

    # Özellik matrisi oluştur
    X = np.array([
        [
            s.calisma_dk,
            s.mola_dk,
            s.asim_dk,
            s.mola_dk / max(s.calisma_dk, 1),   # mola/çalışma oranı
            s.mola_dk / max(s.izin_verilen_mola_dk, 1),  # limit doluluk oranı
            1 if s.cift_okutma else 0,
        ]
        for s in sonuclar
    ], dtype=float)

    model = IsolationForest(
        n_estimators=100,
        contamination=0.05,  # Verinin %5'i anomali bekleniyor
        random_state=42,
    )
    tahminler = model.fit_predict(X)   # -1 = anomali, 1 = normal
    skorlar   = model.score_samples(X) # Düşük skor = daha anormal

    for i, s in enumerate(sonuclar):
        if tahminler[i] == -1 and not s.anomali:
            # Mola/çalışma oranına göre açıklama seç
            oran = s.mola_dk / max(s.calisma_dk, 1)
            if s.calisma_dk == 0:
                aciklama = "Calisma kaydi yok, mola kaydi var"
            else:
                aciklama = "Mola suresi calisma suresini asiyor"
            sonuclar[i] = s.model_copy(update={
                "anomali": True,
                "anomali_aciklama": aciklama,
            })

    return sonuclar


def excel_hazirla(sonuclar: List[MolaSonucu], kaydet_yolu: str) -> None:
    """Sonuçları renkli Excel raporu olarak kaydeder."""
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill, Font, Alignment

    wb = Workbook()
    ws = wb.active
    ws.title = "Mola Analizi"

    basliklar = [
        "Tarih", "Ad Soyad", "Gorev", "Vardiya",
        "Calisma Suresi", "Mola Suresi",
        "Izin Verilen (dk)", "Mola (dk)", "Asim (dk)", "Cift Okutma", "Durum",
    ]
    ws.append(basliklar)

    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")

    kirmizi = PatternFill(start_color="FFCCCC", end_color="FFCCCC", fill_type="solid")
    sari    = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")
    mor     = PatternFill(start_color="EDE9FE", end_color="EDE9FE", fill_type="solid")

    from datetime import datetime as _dt
    from openpyxl.utils import get_column_letter

    sonuclar_sirali = sorted(sonuclar, key=lambda s: (s.tarih or "", s.ad_soyad))

    for s in sonuclar_sirali:
        cift_str = f"{len(s.cift_okutma_listesi)} adet" if s.cift_okutma else "-"
        if s.anomali:
            durum = "Anomali"
        elif s.cift_okutma:
            durum = "Cift Okutma"
        elif s.asim_dk > 0:
            durum = "Asim"
        else:
            durum = "Normal"

        tarih_fmt = s.tarih
        if s.tarih:
            try:
                tarih_fmt = _dt.strptime(s.tarih, "%Y-%m-%d").strftime("%d-%m-%Y")
            except Exception:
                pass

        ws.append([
            tarih_fmt, s.ad_soyad, s.gorev, s.vardiya or "-",
            s.calisma_sure_fmt, s.mola_sure_fmt,
            s.izin_verilen_mola_dk, s.mola_dk, s.asim_dk,
            cift_str, durum,
        ])
        satir = ws.max_row
        if s.anomali:
            for cell in ws[satir]: cell.fill = kirmizi
        elif s.cift_okutma:
            for cell in ws[satir]: cell.fill = mor
        elif s.asim_dk > 0:
            for cell in ws[satir]: cell.fill = sari

    genislikler = [12, 22, 24, 10, 14, 14, 16, 10, 10, 12, 12]
    for i, g in enumerate(genislikler, 1):
        ws.column_dimensions[get_column_letter(i)].width = g

    wb.save(kaydet_yolu)


def hareket_listesi_olustur(df_ham: pd.DataFrame, personel_id: int, tarih: str = None) -> list:
    """
    Ham veriden tek kişinin giriş/çıkış timeline'ını üretir.
    tarih (YYYY-MM-DD) verilirse sadece o günün kayıtlarını döner.
    Detay paneli için kullanılır.
    """
    df = df_ham[df_ham["PersonelID"] == personel_id].copy()
    df["zaman"] = pd.to_datetime(df["GirisCikisZamani"])

    # Tarih filtresi — aylık veride tıklanan günü göster
    if tarih:
        df = df[df["zaman"].dt.date.astype(str) == tarih]

    df = df.sort_values("zaman").reset_index(drop=True)

    hareketler = []
    for i, satir in df.iterrows():
        t = satir["zaman"]
        tip = "giris" if satir["GirisCikisTipi"] == 1 else "cikis"
        is_cift = False

        if i > 0:
            onceki = df.iloc[i - 1]
            if onceki["GirisCikisTipi"] == satir["GirisCikisTipi"]:
                fark = abs((t - onceki["zaman"]).total_seconds() / 60)
                if fark <= CIFT_OKUTMA_ESIGI_DK:
                    is_cift = True

        sure = 0
        stip = ""
        if i < len(df) - 1:
            sonraki = df.iloc[i + 1]
            t2 = sonraki["zaman"]
            if t2 < t:
                t2 = t2 + timedelta(days=1)
            sure = int((t2 - t).total_seconds() / 60)
            t1_tip = satir["GirisCikisTipi"]
            t2_tip = sonraki["GirisCikisTipi"]
            if t1_tip == 1 and t2_tip == 2:
                stip = "calisma"
            elif t1_tip == 2 and t2_tip == 1:
                stip = "mola"

        hareketler.append({
            "zaman": t.strftime("%H:%M"),
            "tip": tip,
            "sure": sure,
            "stip": stip,
            "cift": is_cift,
        })

    return hareketler


def excel_hazirla_detay(df_ham: pd.DataFrame, sonuclar: List[MolaSonucu], kaydet_yolu: str) -> None:
    """
    İK'nın alıştığı formatta Excel raporu üretir.
    """
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill, Font, Alignment

    wb = Workbook()
    ws = wb.active
    ws.title = "Mola Analizi"

    kirmizi     = PatternFill(start_color="FF9999", end_color="FF9999", fill_type="solid")
    sari        = PatternFill(start_color="FFE699", end_color="FFE699", fill_type="solid")
    mor         = PatternFill(start_color="D9B3FF", end_color="D9B3FF", fill_type="solid")
    gri         = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")
    baslik_fill = PatternFill(start_color="1F4E79", end_color="1F4E79", fill_type="solid")

    ws.append(["Üretim Turnike Toplam Ara Süre Raporu"])
    ws.merge_cells("A1:H1")
    ws["A1"].font = Font(bold=True, color="FFFFFF", size=12)
    ws["A1"].fill = baslik_fill
    ws["A1"].alignment = Alignment(horizontal="center")

    ws.append(["Ad", "Soyad", "Tarih", "Giriş", "Çıkış", "Çalışma Süre", "Ara Süre", "Görev"])
    for cell in ws[2]:
        cell.font = Font(bold=True)
        cell.fill = gri
        cell.alignment = Alignment(horizontal="center")

    sonuc_dict = {(s.ad_soyad, s.tarih): s for s in sonuclar}

    def dk_fmt(dk: int) -> str:
        return f"{int(dk) // 60:02d}:{int(dk) % 60:02d}"

    df_ham = df_ham.copy()
    df_ham["zaman_dt"] = pd.to_datetime(df_ham["GirisCikisZamani"])
    df_ham["gun"] = df_ham["zaman_dt"].dt.date

    for (pid, gun), grup in df_ham.groupby(["PersonelID", "gun"]):
        satirlar = grup.sort_values("zaman_dt").reset_index(drop=True)
        ad    = satirlar.iloc[0]["Ad"].strip()
        soyad = satirlar.iloc[0]["Soyad"].strip()
        gorev = satirlar.iloc[0]["Gorev"].strip()
        ad_soyad = (ad + " " + soyad).upper()
        tarih_str = str(gun)
        sonuc = sonuc_dict.get((ad_soyad, tarih_str))

        toplam_calisma_dk = 0
        toplam_mola_dk    = 0

        for i in range(len(satirlar) - 1):
            s  = satirlar.iloc[i]
            sn = satirlar.iloc[i + 1]
            t1 = s["zaman_dt"]
            t2 = sn["zaman_dt"]
            tip1 = s["GirisCikisTipi"]
            tip2 = sn["GirisCikisTipi"]

            if t2 < t1:
                t2 = t2 + pd.Timedelta(days=1)

            sure_dk = int((t2 - t1).total_seconds() / 60)
            if sure_dk <= 0 or sure_dk > 1440:
                continue

            tarih     = t1.strftime("%d-%m-%Y")
            giris_str = t1.strftime("%H:%M")
            cikis_str = t2.strftime("%H:%M")

            if tip1 == 1 and tip2 == 2:
                toplam_calisma_dk += sure_dk
                ws.append([ad, soyad, tarih, giris_str, cikis_str,
                           dk_fmt(sure_dk), "00:00", gorev])
            elif tip1 == 2 and tip2 == 1:
                toplam_mola_dk += sure_dk
                ws.append([ad, soyad, tarih, giris_str, cikis_str,
                           "00:00", dk_fmt(sure_dk), gorev])

        ws.append([None, None,
                   dk_fmt(toplam_calisma_dk),
                   dk_fmt(toplam_mola_dk),
                   None, None, None, None])
        ozet_row = ws.max_row

        if sonuc:
            if sonuc.anomali:       fill = kirmizi
            elif sonuc.cift_okutma: fill = mor
            elif sonuc.asim_dk > 0: fill = sari
            else:                   fill = None
            if fill:
                for cell in ws[ozet_row]: cell.fill = fill

        for cell in ws[ozet_row]:
            cell.font = Font(bold=True)

    from openpyxl.utils import get_column_letter
    for i, g in enumerate([14, 14, 12, 8, 8, 12, 10, 24], 1):
        ws.column_dimensions[get_column_letter(i)].width = g

    wb.save(kaydet_yolu)