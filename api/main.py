import os
import tempfile
from fastapi import FastAPI, HTTPException
from fastapi.background import BackgroundTasks
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import List, Optional

from core.database import fetch_raw_records, test_connection
from core.hesaplama import ham_veri_isle, mola_hesapla, excel_hazirla, hareket_listesi_olustur

app = FastAPI(
    title="PDKS Mola Analiz API",
    description="Meyer PDKS verilerini çekip mola aşımlarını analiz eder",
    version="2.6.0",
)


@app.get("/saglik")
def saglik_kontrol():
    db_durum = test_connection()
    return {"durum": "aktif", "veritabani": "bağlı" if db_durum else "bağlantı hatası"}


class AnalizIstek(BaseModel):
    baslangic_tarih: str
    bitis_tarih: str
    secili_gorevler: Optional[List[str]] = None  # None = tümü


def _filtrele(df, secili_gorevler):
    if secili_gorevler is not None:
        df = df[df["Gorev"].isin(secili_gorevler)].copy()
    return df


@app.post("/analiz", response_model=List[dict])
def analiz_yap(istek: AnalizIstek):
    try:
        df_ham = fetch_raw_records(istek.baslangic_tarih, istek.bitis_tarih)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Veritabanı hatası: {e}")

    if df_ham.empty:
        raise HTTPException(status_code=404, detail="Belirtilen tarih aralığında kayıt bulunamadı")

    df_ham = _filtrele(df_ham, istek.secili_gorevler)
    if df_ham.empty:
        raise HTTPException(status_code=404, detail="Seçilen görevlerde kayıt bulunamadı")

    df_islenmis = ham_veri_isle(df_ham)
    sonuclar = mola_hesapla(df_islenmis)

    # FIX: df_ham'ı PersonelID bazında bir kez grupla — her iterasyonda
    # tüm DataFrame'i taramak yerine O(1) lookup ile kişinin verisini al.
    # 1 aylık veride bu tek değişiklik ~30x hızlanma sağlar.
    df_ham_gruplari = {
        pid: grup.reset_index(drop=True)
        for pid, grup in df_ham.groupby("PersonelID")
    }

    # ad_soyad → personel_id eşlemesi (tek seferde)
    ad_pid_map = (
        df_islenmis[["personel_id", "ad", "soyad"]]
        .drop_duplicates("personel_id")
        .assign(
            ad_soyad=lambda d: (d["ad"].str.strip() + " " + d["soyad"].str.strip()).str.upper()
        )
        .set_index("ad_soyad")["personel_id"]
        .to_dict()
    )

    sonuc_listesi = []
    for s in sonuclar:
        d = s.model_dump()

        pid = ad_pid_map.get(s.ad_soyad)

        if pid is not None and pid in df_ham_gruplari:
            # Sadece o kişinin DataFrame dilimini geç — tüm df_ham değil
            d["hareketler"] = hareket_listesi_olustur(
                df_ham_gruplari[pid], pid, tarih=s.tarih
            )
        else:
            d["hareketler"] = []

        sonuc_listesi.append(d)

    return sonuc_listesi


@app.post("/analiz/excel")
def analiz_excel_ozet(istek: AnalizIstek, background_tasks: BackgroundTasks):
    """Özet Excel — kişi başına tek satır"""
    try:
        df_ham = fetch_raw_records(istek.baslangic_tarih, istek.bitis_tarih)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Veritabanı hatası: {e}")

    if df_ham.empty:
        raise HTTPException(status_code=404, detail="Kayıt bulunamadı")

    df_ham = _filtrele(df_ham, istek.secili_gorevler)
    if df_ham.empty:
        raise HTTPException(status_code=404, detail="Seçilen görevlerde kayıt bulunamadı")

    df_islenmis = ham_veri_isle(df_ham)
    sonuclar = mola_hesapla(df_islenmis)

    tmp = tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False)
    tmp.close()
    excel_hazirla(sonuclar, tmp.name)
    background_tasks.add_task(os.unlink, tmp.name)

    return FileResponse(
        path=tmp.name,
        filename=f"mola_ozet_{istek.baslangic_tarih}_{istek.bitis_tarih}.xlsx",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )