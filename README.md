# PDKS Mola Analiz Sistemi

Meyer PDKS veritabanından otomatik mola aşımı tespiti.

## Kurulum

pip install -r requirements.txt





# .env dosyasını Not Defteri ile aç ve doldur:
# DB_SERVER   → IT'den aldığın sunucu IP'si
# DB_PORT     → 1433
# DB_NAME     → Veritabanı adı 
# DB_USER     →  kullanıcı adı
# DB_PASSWORD →  şifre


## Çalıştırma

**1. Terminali aç, proje klasörüne gir:**


**2. API sunucusunu başlat:**

uvicorn api.main:app --host 0.0.0.0 --port 8000


**3. Yeni bir terminal aç, Streamlit'i başlat:**

streamlit run ui/app.py --server.port 8501


**4. Tarayıcıda aç:**

http://localhost:8501


