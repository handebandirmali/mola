# PDKS Mola Analiz Sistemi

Meyer PDKS veritabanından otomatik mola aşımı tespiti.

## Kurulum

```bash
pip install -r requirements.txt
```

Windows'ta ODBC sürücüsü gerekli:
- "ODBC Driver 17 for SQL Server" kurulu olmalı
- İndir: https://aka.ms/downloadmsodbcsql

## Yapılandırma

```bash
# .env.example dosyasını .env olarak kopyala
copy .env.example .env

# .env dosyasını Not Defteri ile aç ve doldur:
# DB_SERVER   → IT'den aldığın sunucu IP'si
# DB_PORT     → 1433 (değiştirme)
# DB_NAME     → Veritabanı adı (IT'den öğren)
# DB_USER     → IT'nin açtığı kullanıcı adı
# DB_PASSWORD → IT'nin verdiği şifre
```

## Çalıştırma

**1. Terminali aç, proje klasörüne gir:**
```bash
cd pdks
```

**2. API sunucusunu başlat:**
```bash
uvicorn api.main:app --host 0.0.0.0 --port 8000
```

**3. Yeni bir terminal aç, Streamlit'i başlat:**
```bash
streamlit run ui/app.py --server.port 8501
```

**4. Tarayıcıda aç:**
```
http://localhost:8501
```

## Testleri Çalıştır

```bash
pytest tests/ -v
```

## Klasör Yapısı

```
pdks/
├── .env.example       ← Bağlantı ayarları şablonu
├── .env               ← Gerçek ayarlar (bunu doldur, kimseyle paylaşma)
├── config.py          ← .env dosyasını okur
├── requirements.txt   ← Python paketleri
├── core/
│   ├── database.py    ← SQL Server bağlantısı (Pool + Sicil tabloları)
│   ├── models.py      ← Veri modelleri + mola limitleri
│   └── hesaplama.py   ← Mola hesaplama motoru
├── api/
│   └── main.py        ← FastAPI (3 endpoint: analiz, excel-ozet, excel-detay)
├── ui/
│   └── app.py         ← Streamlit arayüzü
└── tests/
    └── test_hesaplama.py
```

## Sorun Giderme

**"bağlantı hatası" yazıyor:**
- .env dosyasını kontrol et
- IP ve port doğru mu?
- Aynı ağda mısın?

**"Kayıt bulunamadı" yazıyor:**
- Tarih aralığını genişlet
- Pool tablosunda o tarihe ait veri var mı?

**Import hatası:**
- `cd pdks` klasöründeyken çalıştır
- `pip install -r requirements.txt` yaptın mı?