import pandas as pd
from datetime import timedelta
from typing import List
from core.models import MolaSonucu, CiftOkutma, gorev_mola_limiti, CIFT_OKUTMA_ESIGI_DK, vardiya_bul, mola_limiti_hesapla


def cift_okutma_tespit(satirlar: pd.DataFrame) -> List[CiftOkutma]:
    """
    Aynı kişinin kayıtlarında CIFT_OKUTMA_ESIGI_DK dakika içinde aynı tipte
    iki kayıt varsa çift okutma olarak işaretler.
    Farklı günlerin kayıtları karşılaştırılmaz.
    """
    bulunanlar = []
    for i in range(len(satirlar) - 1):
        satir = satirlar.iloc[i]
        sonraki = satirlar.iloc[i + 1]
        t1 = satir["zaman"]
        t2 = sonraki["zaman"]
        tip1 = satir["GirisCikisTipi"]
        tip2 = sonraki["GirisCikisTipi"]

        # Farklı takvim günlerindeki kayıtları karşılaştırma
        if t1.date() != t2.date():
            continue

        if tip1 == tip2:
            fark_dk = abs((t2 - t1).total_seconds() / 60)
            if fark_dk <= CIFT_OKUTMA_ESIGI_DK:
                tip_str = "giris" if tip1 == 1 else "cikis"
                bulunanlar.append(CiftOkutma(
                    zaman=t1.strftime("%H:%M"),
                    tip=tip_str,
                ))
    return bulunanlar


def ham_veri_isle(df: pd.DataFrame) -> pd.DataFrame:
    """
    Meyer'den gelen ham kart kayıtlarını çalışma/mola periyotlarına dönüştürür.

    Her ardışık kayıt çifti bir periyot tanımlar:
      Giriş(1) -> Çıkış(2) = çalışma
      Çıkış(2) -> Giriş(1) = mola

    Gece vardiyası geçişi (23:xx -> 00:xx) otomatik düzeltilir.
    Çift okutmalar (CIFT_OKUTMA_ESIGI_DK eşiği) atlanır ama kaydedilir.
    """
    df = df.copy()
    df["zaman"] = pd.to_datetime(df["GirisCikisZamani"])
    df = df.sort_values(["PersonelID", "zaman"]).reset_index(drop=True)

    kayitlar = []

    for pid, grup in df.groupby("PersonelID"):
        satirlar = grup.reset_index(drop=True)
        cift_listesi = cift_okutma_tespit(satirlar)

        # Tekrarlı kayıtları temizle: art arda aynı tip gelirse sadece ilkini tut
        # (farklı turnikeden çift giriş/çıkış durumu)
        temiz = []
        for _, satir in satirlar.iterrows():
            if temiz and temiz[-1]["GirisCikisTipi"] == satir["GirisCikisTipi"]:
                fark_dk = abs((satir["zaman"] - temiz[-1]["zaman"]).total_seconds() / 60)
                if fark_dk <= CIFT_OKUTMA_ESIGI_DK:
                    # Gerçek çift okutma — atla
                    continue
                else:
                    # Farklı turnikeden giriş/çıkış — öncekini sil, yenisini ekle
                    temiz.pop()
            temiz.append(satir.to_dict())

        temiz_df = pd.DataFrame(temiz).reset_index(drop=True)

        for i in range(len(temiz_df) - 1):
            satir = temiz_df.iloc[i]
            sonraki = temiz_df.iloc[i + 1]

            t1 = satir["zaman"]
            t2 = sonraki["zaman"]
            tip1 = satir["GirisCikisTipi"]
            tip2 = sonraki["GirisCikisTipi"]

            if tip1 == 1 and tip2 == 2:
                tip = "calisma"
            elif tip1 == 2 and tip2 == 1:
                tip = "mola"
            else:
                continue

            if t2 < t1:
                t2 = t2 + timedelta(days=1)

            sure_sn = (t2 - t1).total_seconds()
            sure_dk = sure_sn / 60  # float olarak tut, yuvarlama yapma

            if sure_dk <= 0 or sure_dk > 1440:
                continue

            # 240 dakikadan uzun mola = vardiyalar arası geçiş, hesaba katma
            if tip == "mola" and sure_dk > 240:
                continue

            kayitlar.append({
                "personel_id": pid,
                "ad": satir["Ad"],
                "soyad": satir["Soyad"],
                "gorev": satir["Gorev"],
                "giris": t1,
                "cikis": t2,
                "sure_dk": sure_dk,
                "tip": tip,
                "cift_okutma_listesi": cift_listesi,
            })

    return pd.DataFrame(kayitlar) if kayitlar else pd.DataFrame(
        columns=["personel_id", "ad", "soyad", "gorev", "giris", "cikis", "sure_dk", "tip", "cift_okutma_listesi"]
    )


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
        # O boşluktan sonraki ilk giriş yeni vardiyayı temsil eder.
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

    return sonuclar


def excel_hazirla(sonuclar: List[MolaSonucu], kaydet_yolu: str) -> None:
    """Sonuçları renkli Excel raporu olarak kaydeder."""
    from openpyxl import Workbook
    from openpyxl.styles import PatternFill, Font, Alignment

    wb = Workbook()
    ws = wb.active
    ws.title = "Mola Analizi"

    basliklar = [
        "Ad Soyad", "Gorev", "Calisma Suresi", "Mola Suresi",
        "Izin Verilen (dk)", "Mola (dk)", "Asim (dk)", "Cift Okutma", "Durum",
    ]
    ws.append(basliklar)

    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")

    kirmizi = PatternFill(start_color="FFCCCC", end_color="FFCCCC", fill_type="solid")
    sari    = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")
    mor     = PatternFill(start_color="EDE9FE", end_color="EDE9FE", fill_type="solid")

    for s in sonuclar:
        cift_str = f"{len(s.cift_okutma_listesi)} adet" if s.cift_okutma else "-"
        if s.anomali:
            durum = "Anomali"
        elif s.cift_okutma:
            durum = "Cift Okutma"
        elif s.asim_dk > 0:
            durum = "Asim"
        else:
            durum = "Normal"

        ws.append([
            s.ad_soyad, s.gorev,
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

    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 18

    wb.save(kaydet_yolu)


def hareket_listesi_olustur(df_ham: pd.DataFrame, personel_id: int) -> list:
    """
    Ham veriden tek kişinin giriş/çıkış timeline'ını üretir.
    Detay paneli için kullanılır.
    """
    df = df_ham[df_ham["PersonelID"] == personel_id].copy()
    df["zaman"] = pd.to_datetime(df["GirisCikisZamani"])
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
            # DÜZELTME #4: Ham veri zaten sıralı olduğu için t2 < t sadece
            # gece yarısı geçişinde olur — düzeltmeyi burada da uygula.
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
    İK'nın alıştığı formatta Excel raporu üretir:
    - Başlık satırı
    - Her kişi+gün için satır satır giriş/çıkış
    - Her bloğun altında toplam çalışma + toplam ara süre özeti
    - Limiti aşanların özet satırı sarı, anomaliler kırmızı, çift okutmalar mor

    DÜZELTME #3: Önceki sürümde yalnızca kişi bazlı gruplama vardı; çok günlük
    veri geldiğinde tüm günler tek blokta birleşiyor, özet satırları
    mola_hesapla'nın gün bazlı sonuçlarıyla tutarsız hale geliyordu.
    Artık (personel_id, gün) bazında gruplanıyor.

    DÜZELTME #5: sonuc_dict anahtarı (ad_soyad, tarih) çiftine güncellendi;
    aynı kişinin birden fazla günü olduğunda son gün diğerlerinin üzerine
    yazılmıyordu.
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

    # Başlık
    ws.append(["Üretim Turnike Toplam Ara Süre Raporu"])
    ws.merge_cells("A1:H1")
    ws["A1"].font = Font(bold=True, color="FFFFFF", size=12)
    ws["A1"].fill = baslik_fill
    ws["A1"].alignment = Alignment(horizontal="center")

    # Kolon başlıkları
    ws.append(["Ad", "Soyad", "Tarih", "Giriş", "Çıkış", "Çalışma Süre", "Ara Süre", "Görev"])
    for cell in ws[2]:
        cell.font = Font(bold=True)
        cell.fill = gri
        cell.alignment = Alignment(horizontal="center")

    # DÜZELTME #5: Anahtar (ad_soyad, tarih) — çok günlü veride kayıp önlenir.
    sonuc_dict = {(s.ad_soyad, s.tarih): s for s in sonuclar}

    def dk_fmt(dk: int) -> str:
        return f"{int(dk) // 60:02d}:{int(dk) % 60:02d}"

    df_ham = df_ham.copy()
    df_ham["zaman_dt"] = pd.to_datetime(df_ham["GirisCikisZamani"])
    df_ham["gun"] = df_ham["zaman_dt"].dt.date

    # DÜZELTME #3: (PersonelID, gün) bazında grupla
    for (pid, gun), grup in df_ham.groupby(["PersonelID", "gun"]):
        satirlar = grup.sort_values("zaman_dt").reset_index(drop=True)
        ad    = satirlar.iloc[0]["Ad"].strip()
        soyad = satirlar.iloc[0]["Soyad"].strip()
        gorev = satirlar.iloc[0]["Gorev"].strip()
        ad_soyad = (ad + " " + soyad).upper()
        tarih_str = str(gun)  # YYYY-MM-DD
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

        # Özet satırı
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

    # Sütun genişlikleri
    for i, g in enumerate([14, 14, 12, 8, 8, 12, 10, 24], 1):
        ws.column_dimensions[ws.cell(row=1, column=i).column_letter].width = g

    wb.save(kaydet_yolu)