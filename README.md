
pip install -r requirements.txt


# DB_SERVER   → sunucu IP'si
# DB_PORT     → 1433
# DB_NAME     → Veritabanı adı 
# DB_USER     →  kullanıcı adı
# DB_PASSWORD →  şifre


## Çalıştırma

**api sunucusunu başlat:**
uvicorn api.main:app --host 0.0.0.0 --port 8000

**Yeni bir terminal aç Streamlit'i başlat:**
streamlit run ui/app.py --server.port 8501

**Tarayıcıda aç:**
http://localhost:8501


