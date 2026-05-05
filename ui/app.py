import streamlit as st
import pandas as pd
import httpx
from datetime import date, timedelta

API_URL = "http://localhost:8000"

st.set_page_config(
    page_title="PDKS Mola Analizi",
    page_icon="🏭",
    layout="wide",
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans:wght@300;400;500&display=swap');

html, body, [class*="css"] { font-family: 'IBM Plex Sans', sans-serif; }
h1, h2, h3 { font-weight: 500 !important; letter-spacing: -0.01em !important; }

/* Metrik kartları — her iki temada da çalışır */
[data-testid="metric-container"] {
    border: 0.5px solid rgba(128,128,128,0.2);
    border-radius: 10px;
    padding: 14px 16px !important;
}
[data-testid="metric-container"] label {
    font-size: 11px !important;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    opacity: 0.6 !important;
}
[data-testid="metric-container"] [data-testid="stMetricValue"] {
    font-family: 'IBM Plex Mono', monospace !important;
    font-size: 22px !important;
    font-weight: 500 !important;
}

/* Tablo */
[data-testid="stDataFrame"] {
    border: 0.5px solid rgba(128,128,128,0.2) !important;
    border-radius: 10px !important;
    overflow: hidden !important;
}
[data-testid="stDataFrame"] th {
    font-size: 11px !important;
    text-transform: uppercase !important;
    letter-spacing: 0.05em !important;
    opacity: 0.7 !important;
}
[data-testid="stDataFrame"] td {
    font-size: 13px !important;
}

/* Butonlar */
[data-testid="stButton"] button {
    font-family: 'IBM Plex Sans', sans-serif !important;
    font-size: 13px !important;
    font-weight: 500 !important;
    border-radius: 6px !important;
    transition: opacity 0.15s !important;
}
[data-testid="stButton"] button:hover { opacity: 0.85 !important; }
[data-testid="stButton"] button[kind="primary"] {
    border: none !important;
}

/* Input */
[data-testid="stTextInput"] input {
    font-size: 13px !important;
    border-radius: 6px !important;
}

/* Selectbox */
[data-testid="stSelectbox"] > div > div {
    border-radius: 6px !important;
    font-size: 13px !important;
}

/* Detay paneli — hem dark hem light */
.detay-panel {
    border: 0.5px solid rgba(128,128,128,0.25);
    border-radius: 10px;
    padding: 16px 20px;
    margin-top: 4px;
}
.detay-baslik {
    font-size: 11px; font-weight: 500; text-transform: uppercase;
    letter-spacing: 0.05em; opacity: 0.5; margin-bottom: 14px;
}
.tl-wrap { display: flex; flex-direction: column; gap: 0; }
.tl-satir { display: flex; align-items: stretch; gap: 0; }
.tl-sol { display: flex; flex-direction: column; align-items: center; width: 24px; flex-shrink: 0; }
.tl-cizgi { width: 1.5px; flex: 1; min-height: 12px; margin-top: 2px; }
.tl-cizgi-calisma { background: #22c55e; opacity: 0.5; }
.tl-cizgi-mola    { background: #f59e0b; opacity: 0.5; }
.tl-cizgi-asim    { background: #ef4444; opacity: 0.6; }
.tl-cizgi-cift    { background: #a78bfa; opacity: 0.5; }
.tl-cizgi-bos     { background: transparent; }
.tl-sag { padding: 0 0 12px 10px; flex: 1; }
.tl-zaman { font-family: 'IBM Plex Mono', monospace; font-size: 12px; font-weight: 500; }
.tl-zaman-cift { color: #a78bfa !important; }
.tl-tip  { font-size: 11px; opacity: 0.5; }
.tl-tip-cift { color: #a78bfa !important; font-weight: 500; opacity: 1 !important; }
.tl-sure-calisma { font-family: 'IBM Plex Mono', monospace; font-size: 11px; color: #22c55e; }
.tl-sure-mola    { font-family: 'IBM Plex Mono', monospace; font-size: 11px; color: #f59e0b; }
.tl-sure-asim    { font-family: 'IBM Plex Mono', monospace; font-size: 11px; color: #ef4444; font-weight: 500; }
.ozet-satir {
    display: flex; gap: 24px; margin-top: 12px; padding-top: 12px;
    border-top: 0.5px solid rgba(128,128,128,0.2); flex-wrap: wrap;
}
.ozet-item-label { font-size: 11px; opacity: 0.5; }
.ozet-item-val   { font-family: 'IBM Plex Mono', monospace; font-size: 13px; font-weight: 500; margin-top: 2px; }
.cift-uyari {
    display: flex; align-items: center; gap: 8px;
    background: rgba(139,92,246,0.1); border: 0.5px solid rgba(139,92,246,0.3);
    border-radius: 6px; padding: 7px 12px; margin-bottom: 12px;
    font-size: 12px; color: #a78bfa;
}
.nokta-giris { width: 9px; height: 9px; border-radius: 50%; background: #22c55e; flex-shrink: 0; margin-top: 4px; }
.nokta-cikis { width: 9px; height: 9px; border-radius: 50%; border: 1.5px solid rgba(128,128,128,0.5); flex-shrink: 0; margin-top: 4px; }
.nokta-cift  { width: 9px; height: 9px; border-radius: 50%; background: #a78bfa; flex-shrink: 0; margin-top: 4px; box-shadow: 0 0 0 3px rgba(167,139,250,0.2); }

/* Tablo satır renkleri — yarı saydam, her iki temada çalışır */
/* Streamlit dataframe renkleri style.apply ile geliyor, CSS'e gerek yok */
</style>
""", unsafe_allow_html=True)


def dk_fmt(dk: int) -> str:
    return f"{dk // 60:02d}:{dk % 60:02d}"


def detay_html(kisi: dict, hareketler: list) -> str:
    cift_sayi = len(kisi.get("cift_okutma_listesi", []))
    html = ""
    if cift_sayi > 0:
        html += f'<div class="cift-uyari">⚠ {cift_sayi} adet çift okutma tespit edildi</div>'

    html += '<div class="tl-wrap">'
    toplam_mola = 0

    for i, h in enumerate(hareketler):
        is_cift = h.get("cift", False)
        son = (i == len(hareketler) - 1)

        if is_cift:
            nokta = '<div class="nokta-cift"></div>'
        elif h["tip"] == "giris":
            nokta = '<div class="nokta-giris"></div>'
        else:
            nokta = '<div class="nokta-cikis"></div>'

        if son:
            cizgi_cls = "tl-cizgi-bos"
        elif h.get("stip") == "calisma":
            cizgi_cls = "tl-cizgi-calisma"
        elif h.get("stip") == "mola":
            cizgi_cls = "tl-cizgi-asim" if h.get("sure", 0) + toplam_mola > kisi["izin_verilen_mola_dk"] else "tl-cizgi-mola"
        elif is_cift:
            cizgi_cls = "tl-cizgi-cift"
        else:
            cizgi_cls = "tl-cizgi-bos"

        zaman_cls = "tl-zaman tl-zaman-cift" if is_cift else "tl-zaman"
        tip_label = f"Çift okutma ({'Giriş' if h['tip'] == 'giris' else 'Çıkış'})" if is_cift else ("Giriş" if h["tip"] == "giris" else "Çıkış")
        tip_cls = "tl-tip-cift" if is_cift else "tl-tip"

        sure_html = ""
        if h.get("sure") and h.get("stip"):
            sure = h["sure"]
            if h["stip"] == "calisma":
                sure_html = f'<span class="tl-sure-calisma">{dk_fmt(sure)} çalışma</span>'
            elif h["stip"] == "mola":
                toplam_mola += sure
                cls = "tl-sure-asim" if toplam_mola > kisi["izin_verilen_mola_dk"] else "tl-sure-mola"
                uyari = " ⚠" if toplam_mola > kisi["izin_verilen_mola_dk"] else ""
                sure_html = f'<span class="{cls}">{dk_fmt(sure)} mola{uyari}</span>'

        html += f"""<div class="tl-satir">
          <div class="tl-sol">{nokta}<div class="tl-cizgi {cizgi_cls}"></div></div>
          <div class="tl-sag">
            <div class="{zaman_cls}">{h['zaman']}</div>
            <div style="display:flex;gap:8px;align-items:center;margin-top:2px;">
              <span class="{tip_cls}">{tip_label}</span>{sure_html}
            </div>
          </div>
        </div>"""

    html += "</div>"
    mola_renk = "#ef4444" if kisi["asim_dk"] > 0 else "#f59e0b"
    calisma_fmt = dk_fmt(kisi['calisma_dk'])
    mola_fmt    = dk_fmt(kisi['mola_dk'])
    izin_fmt    = dk_fmt(kisi['izin_verilen_mola_dk'])
    asim_dk     = kisi['asim_dk']
    cift_adet   = len(kisi['cift_okutma_listesi'])

    asim_parca  = (
        '<div class="ozet-item">'
        '<div class="ozet-item-label">Asim</div>'
        '<div class="ozet-item-val" style="color:#ef4444">+' + str(asim_dk) + ' dk</div>'
        '</div>'
    ) if asim_dk > 0 else ""

    cift_parca  = (
        '<div class="ozet-item">'
        '<div class="ozet-item-label">Cift okutma</div>'
        '<div class="ozet-item-val" style="color:#a78bfa">' + str(cift_adet) + ' adet</div>'
        '</div>'
    ) if kisi['cift_okutma'] else ""

    html += (
        '<div class="ozet-satir">'
        + '<div class="ozet-item"><div class="ozet-item-label">Toplam calisma</div>'
        + '<div class="ozet-item-val" style="color:#22c55e">' + calisma_fmt + '</div></div>'
        + '<div class="ozet-item"><div class="ozet-item-label">Toplam mola</div>'
        + '<div class="ozet-item-val" style="color:' + mola_renk + '">' + mola_fmt + '</div></div>'
        + '<div class="ozet-item"><div class="ozet-item-label">Izin verilen</div>'
        + '<div class="ozet-item-val">' + izin_fmt + '</div></div>'
        + asim_parca + cift_parca
        + '</div>'
    )
    return html


# ---------- Sidebar ----------
with st.sidebar:
    st.markdown("**Tarih Aralığı**")
    bugun = date.today()
    baslangic = st.date_input("Başlangıç", value=bugun - timedelta(days=1), label_visibility="collapsed")
    st.markdown("<div style='text-align:center;opacity:0.4;font-size:12px;margin:-6px 0'>—</div>", unsafe_allow_html=True)
    bitis = st.date_input("Bitiş", value=bugun, label_visibility="collapsed")

    # Tarih değişince görev listesini yeniden çek
    tarih_key = f"{baslangic}_{bitis}"
    if st.session_state.get("_gorev_tarih_key") != tarih_key:
        try:
            r_gorev = httpx.post(
                f"{API_URL}/gorevler",
                json={"baslangic_tarih": str(baslangic), "bitis_tarih": str(bitis)},
                timeout=10,
            )
            if r_gorev.status_code == 200:
                st.session_state["_tum_gorevler"] = r_gorev.json()
            else:
                st.session_state["_tum_gorevler"] = []
        except Exception:
            st.session_state["_tum_gorevler"] = []
        st.session_state["_gorev_tarih_key"] = tarih_key
        # Tarih değişince checkbox state'lerini sıfırla (tümü seçili)
        for k in list(st.session_state.keys()):
            if k.startswith("_gorev_") and k != "_gorev_tarih_key":
                del st.session_state[k]

    tum_gorevler = st.session_state.get("_tum_gorevler", [])

    st.markdown("<br>", unsafe_allow_html=True)

    if tum_gorevler:
        secili_gorevler = [g for g in tum_gorevler if st.session_state.get(f"_gorev_{g}", True)]
        secili_sayi = len(secili_gorevler)

        with st.expander(f"Görevler  ({secili_sayi}/{len(tum_gorevler)} seçili)", expanded=False):
            g1, g2 = st.columns(2)
            if g1.button("Tümünü Seç", use_container_width=True):
                for g in tum_gorevler:
                    st.session_state[f"_gorev_{g}"] = True
                st.rerun()
            if g2.button("Temizle", use_container_width=True):
                for g in tum_gorevler:
                    st.session_state[f"_gorev_{g}"] = False
                st.rerun()

            st.markdown("<div style='height:4px'></div>", unsafe_allow_html=True)
            for g in tum_gorevler:
                key = f"_gorev_{g}"
                if key not in st.session_state:
                    st.session_state[key] = True
                st.checkbox(g, key=key)

        secili_gorevler = [g for g in tum_gorevler if st.session_state.get(f"_gorev_{g}", True)]
    else:
        secili_gorevler = None
        st.caption("Görev listesi yüklenemedi — API bağlı mı?")

    st.markdown("<br>", unsafe_allow_html=True)
    analiz_btn = st.button("Analizi Başlat", type="primary", use_container_width=True)
    st.divider()
    try:
        r = httpx.get(f"{API_URL}/saglik", timeout=3)
        if r.json().get("veritabani") == "bağlı":
            st.success("✅ Veritabanı bağlı")
        else:
            st.error("❌ Veritabanı bağlantı hatası")
    except Exception:
        st.warning("⚠️ API sunucusuna ulaşılamıyor")

# ---------- Başlık ----------
st.markdown("## 🏭 PDKS Mola Analizi")
st.caption("Meyer PDKS · Otomatik mola aşımı ve çift okutma tespiti")

# ---------- Analiz ----------
def _tarih_parcala(bas, bit, parca_gun=7):
    """Tarih aralığını parca_gun'lük dilimlere böler."""
    from datetime import timedelta
    parcalar = []
    t = bas
    while t <= bit:
        parca_bitis = min(t + timedelta(days=parca_gun - 1), bit)
        parcalar.append((str(t), str(parca_bitis)))
        t = parca_bitis + timedelta(days=1)
    return parcalar

if analiz_btn:
    if not secili_gorevler:
        st.warning("En az bir görev seçmelisiniz.")
        st.stop()
    gonder_gorevler = None if (tum_gorevler and set(secili_gorevler) == set(tum_gorevler)) else secili_gorevler

    parcalar = _tarih_parcala(baslangic, bitis, parca_gun=7)
    tum_veriler = []
    hata = None

    progress = st.progress(0, text="Veriler çekiliyor...")
    for i, (p_bas, p_bit) in enumerate(parcalar):
        progress.progress((i) / len(parcalar), text=f"Hafta {i+1}/{len(parcalar)} çekiliyor... ({p_bas} – {p_bit})")
        try:
            r = httpx.post(
                f"{API_URL}/analiz",
                json={
                    "baslangic_tarih": p_bas,
                    "bitis_tarih": p_bit,
                    "secili_gorevler": gonder_gorevler,
                },
                timeout=60,
            )
            if r.status_code == 200:
                tum_veriler.extend(r.json())
            elif r.status_code != 404:  # 404 = o haftada kayıt yok, normal
                hata = f"API hatası ({p_bas}): {r.json().get('detail', r.status_code)}"
                break
        except Exception as e:
            hata = f"Bağlantı hatası ({p_bas}): {e}"
            break

    progress.progress(1.0, text="Tamamlandı.")

    if hata:
        st.error(hata)
        st.stop()

    if not tum_veriler:
        st.warning("Belirtilen tarih aralığında kayıt bulunamadı.")
        st.stop()

    veriler = tum_veriler
    df = pd.DataFrame(veriler)
    st.session_state["veriler"] = veriler
    st.session_state["df"] = df
    st.session_state["baslangic"] = str(baslangic)
    st.session_state["bitis"] = str(bitis)
    st.session_state["secili_gorevler"] = gonder_gorevler

if "df" not in st.session_state:
    st.markdown("""
    <div style='margin-top:4rem;text-align:center;opacity:0.5;'>
        <div style='font-size:2.5rem;margin-bottom:1rem'>🏭</div>
        <div style='font-size:15px;font-weight:500;margin-bottom:6px'>Analiz başlatılmadı</div>
        <div style='font-size:13px'>Sol panelden tarih seçip <b>Analizi Başlat</b>'a basın.</div>
    </div>
    """, unsafe_allow_html=True)
    st.stop()

df = st.session_state["df"]
veriler = st.session_state["veriler"]

tab1, tab2, tab3, tab4 = st.tabs(["📋 Analiz", "👤 Kişi Özeti", "📊 Görev Özeti", "📈 Grafik"])

with tab1:
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Toplam Çalışan", len(df))
    c2.metric("Mola Aşımı", int((df["asim_dk"] > 0).sum()))
    c3.metric("Anomali", int(df["anomali"].sum()))
    c4.metric("Çift Okutma", int(df["cift_okutma"].sum()))
    c5.metric("Toplam Aşım (dk)", int(df["asim_dk"].sum()))

    st.divider()

    fc1, fc2, fc3, fc4, fc5 = st.columns([2, 1, 1, 1, 1])
    with fc1:
        arama = st.text_input("", placeholder="🔍  Ad soyad ara...", label_visibility="collapsed")
    with fc2:
        f_asim = st.checkbox("Aşım")
    with fc3:
        f_anomali = st.checkbox("Anomali")
    with fc4:
        f_cift = st.checkbox("Çift Okutma")
    with fc5:
        f_vardiya = st.selectbox("", ["Tüm Vardiya", "Gündüz", "Ara", "Gece"], label_visibility="collapsed")

    df_goster = df.copy()
    if f_asim:    df_goster = df_goster[df_goster["asim_dk"] > 0]
    if f_anomali: df_goster = df_goster[df_goster["anomali"] == True]
    if f_cift:    df_goster = df_goster[df_goster["cift_okutma"] == True]
    if arama:
        import unicodedata
        def normalize_tr(s):
            # Türkçe büyük/küçük harf normalize: ı→I, i→I, İ→I, I→I
            s = s.replace("ı", "I").replace("i", "I").replace("İ", "I")
            s = s.replace("ğ", "G").replace("Ğ", "G")
            s = s.replace("ü", "U").replace("Ü", "U")
            s = s.replace("ş", "S").replace("Ş", "S")
            s = s.replace("ö", "O").replace("Ö", "O")
            s = s.replace("ç", "C").replace("Ç", "C")
            return s.upper()
        arama_norm = normalize_tr(arama)
        df_goster = df_goster[df_goster["ad_soyad"].apply(normalize_tr).str.contains(arama_norm, na=False, regex=False)]
    if f_vardiya != "Tüm Vardiya":
        df_goster = df_goster[df_goster["vardiya"] == f_vardiya]

    def durum(r):
        if r["anomali"]:     return "🔴 Anomali"
        if r["cift_okutma"]: return "🟣 Çift Okutma"
        if r["asim_dk"] > 0: return "🟡 Aşım"
        return "🟢 Normal"

    df_goster = df_goster.copy()
    df_goster["durum"] = df_goster.apply(durum, axis=1)
    df_goster["cift_adet"] = df_goster["cift_okutma_listesi"].apply(
        lambda x: f"{len(x)} adet" if isinstance(x, list) and len(x) > 0 else "—"
    )
    # "None" yazmaması için anomali notunu temizle
    df_goster["anomali_aciklama"] = df_goster["anomali_aciklama"].fillna("—")
    df_goster["anomali_aciklama"] = df_goster["anomali_aciklama"].replace("", "—")

    def satir_rengi(satir):
        if satir["Anomali Notu"] not in ["—", None]:
            return ["background-color:rgba(239,68,68,0.12)"] * len(satir)
        if "🟣" in str(satir["Durum"]):
            return ["background-color:rgba(167,139,250,0.12)"] * len(satir)
        if satir["Aşım"] != "—":
            return ["background-color:rgba(245,158,11,0.1)"] * len(satir)
        return [""] * len(satir)

    # tarih/vardiya sütunu yoksa boş ekle
    if "tarih" not in df_goster.columns:
        df_goster["tarih"] = "—"
    if "vardiya" not in df_goster.columns:
        df_goster["vardiya"] = "—"

    # Dakikayı HH:MM formatına çevir
    df_goster["calisma_fmt"] = df_goster["calisma_dk"].apply(lambda x: f"{int(x)//60:02d}:{int(x)%60:02d}")
    df_goster["mola_fmt"]    = df_goster["mola_dk"].apply(lambda x: f"{int(x)//60:02d}:{int(x)%60:02d}")
    df_goster["izin_fmt"]    = df_goster["izin_verilen_mola_dk"].apply(lambda x: f"{int(x)//60:02d}:{int(x)%60:02d}")
    df_goster["asim_fmt"]    = df_goster["asim_dk"].apply(lambda x: f"{int(x)//60:02d}:{int(x)%60:02d}" if x > 0 else "—")

    sutunlar = {
        "ad_soyad": "Ad Soyad", "gorev": "Görev", "tarih": "Tarih",
        "vardiya": "Vardiya",
        "calisma_fmt": "Çalışma", "mola_fmt": "Mola",
        "izin_fmt": "İzin", "asim_fmt": "Aşım",
        "anomali_aciklama": "Anomali Notu",
        "durum": "Durum",
    }
    df_tablo = df_goster.rename(columns=sutunlar)[list(sutunlar.values())]

    st.caption(f"{len(df_tablo)} kayıt gösteriliyor")

    st.divider()

    # Detay paneli — tablodan tıklanan satır seçimi
    st.markdown("**Giriş / Çıkış Detayı**")
    st.caption("Tablodaki bir satıra tıklayın.")

    secim = st.dataframe(
        df_tablo.style.apply(satir_rengi, axis=1),
        use_container_width=True,
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="detay_tablo",
    )

    secilen_satirlar = secim.selection.rows if secim.selection else []
    if secilen_satirlar:
        secilen_idx = secilen_satirlar[0]
        secilen = df_tablo.iloc[secilen_idx]["Ad Soyad"]
        kisi_data = next((v for v in veriler if v["ad_soyad"] == secilen), None)
        if kisi_data:
            hareketler = kisi_data.get("hareketler", [])
            if not hareketler:
                st.info("Bu kişi için hareket kaydı bulunamadı.")
            else:
                html = f'<div class="detay-panel"><div class="detay-baslik">Giriş / Çıkış Hareketleri — {secilen}</div>'
                html += detay_html(kisi_data, hareketler)
                html += "</div>"
                st.markdown(html, unsafe_allow_html=True)
    else:
        st.markdown("<div style='opacity:0.4;font-size:13px;margin-top:4px'>Detay görmek için tabloda bir satıra tıklayın.</div>", unsafe_allow_html=True)

    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        try:
            r_detay = httpx.post(
                f"{API_URL}/analiz/excel-detay",
                json={
                    "baslangic_tarih": st.session_state["baslangic"],
                    "bitis_tarih": st.session_state["bitis"],
                    "secili_gorevler": st.session_state.get("secili_gorevler"),
                },
                timeout=180,
            )
            if r_detay.status_code == 200:
                st.download_button(
                    label="📥 Detaylı Excel (İK Formatı)",
                    data=r_detay.content,
                    file_name=f"mola_detay_{st.session_state['baslangic']}_{st.session_state['bitis']}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )
        except Exception:
            st.warning("Detaylı Excel oluşturulamadı.")

    with col2:
        try:
            r_ozet = httpx.post(
                f"{API_URL}/analiz/excel",
                json={
                    "baslangic_tarih": st.session_state["baslangic"],
                    "bitis_tarih": st.session_state["bitis"],
                    "secili_gorevler": st.session_state.get("secili_gorevler"),
                },
                timeout=180,
            )
            if r_ozet.status_code == 200:
                st.download_button(
                    label="📊 Özet Excel",
                    data=r_ozet.content,
                    file_name=f"mola_ozet_{st.session_state['baslangic']}_{st.session_state['bitis']}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    use_container_width=True,
                )
        except Exception:
            st.warning("Özet Excel oluşturulamadı.")

with tab2:
    kisi_ozet = df.groupby(["ad_soyad", "gorev"]).agg(
        gun_sayisi=("tarih", "nunique"),
        toplam_calisma_dk=("calisma_dk", "sum"),
        toplam_mola_dk=("mola_dk", "sum"),
        toplam_izin_dk=("izin_verilen_mola_dk", "sum"),
        toplam_asim_dk=("asim_dk", "sum"),
        asim_gun=("asim_dk", lambda x: (x > 0).sum()),
        anomali_gun=("anomali", "sum"),
    ).reset_index()

    def dk_fmt_ko(dk):
        dk = int(dk)
        return f"{dk // 60:02d}:{dk % 60:02d}"

    kisi_ozet["Calisma"]      = kisi_ozet["toplam_calisma_dk"].apply(dk_fmt_ko)
    kisi_ozet["Toplam Mola"]  = kisi_ozet["toplam_mola_dk"].apply(dk_fmt_ko)
    kisi_ozet["Izin Verilen"] = kisi_ozet["toplam_izin_dk"].apply(dk_fmt_ko)
    kisi_ozet["Toplam Asim"]  = kisi_ozet["toplam_asim_dk"].apply(dk_fmt_ko)

    ko_goster = kisi_ozet.rename(columns={
        "ad_soyad": "Ad Soyad", "gorev": "Gorev",
        "gun_sayisi": "Gun", "asim_gun": "Asim Gunu", "anomali_gun": "Anomali Gunu",
        "Calisma": "Calisma", "Toplam Mola": "Toplam Mola",
        "Izin Verilen": "Izin Verilen", "Toplam Asim": "Toplam Asim",
    })[["Ad Soyad", "Gorev", "Gun", "Calisma", "Toplam Mola", "Izin Verilen", "Toplam Asim", "Asim Gunu", "Anomali Gunu"]]
    ko_goster.columns = ["Ad Soyad", "Görev", "Gün", "Çalışma", "Toplam Mola", "İzin Verilen", "Toplam Aşım", "Aşım Günü", "Anomali Günü"]
    ko_goster = ko_goster.sort_values("Toplam Aşım", ascending=False)

    def kisi_rengi(satir):
        if satir["Anomali Günü"] > 0:
            return ["background-color:rgba(239,68,68,0.12)"] * len(satir)
        if satir["Toplam Aşım"] != "00:00":
            return ["background-color:rgba(245,158,11,0.1)"] * len(satir)
        return [""] * len(satir)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Toplam Kişi", len(ko_goster))
    k2.metric("Aşım Yapan", int((kisi_ozet["toplam_asim_dk"] > 0).sum()))
    k3.metric("Toplam Aşım (dk)", int(kisi_ozet["toplam_asim_dk"].sum()))
    k4.metric("Anomali", int((kisi_ozet["anomali_gun"] > 0).sum()))

    st.divider()

    ko_arama = st.text_input("", placeholder="🔍  Ad soyad ara...", label_visibility="collapsed", key="ko_arama")
    if ko_arama:
        def normalize_tr2(s):
            for a, b in [("\u0131","I"),("i","I"),("\u0130","I"),("\u011f","G"),("\u011e","G"),
                         ("\xfc","U"),("\xdc","U"),("\u015f","S"),("\u015e","S"),
                         ("\xf6","O"),("\xd6","O"),("\xe7","C"),("\xc7","C")]:
                s = s.replace(a, b)
            return s.upper()
        arama_n = normalize_tr2(ko_arama)
        ko_goster = ko_goster[ko_goster["Ad Soyad"].apply(normalize_tr2).str.contains(arama_n, na=False, regex=False)]

    st.caption(f"{len(ko_goster)} kişi gösteriliyor")
    st.dataframe(ko_goster.style.apply(kisi_rengi, axis=1), use_container_width=True, hide_index=True)
    st.divider()

    try:
        import io
        from openpyxl import Workbook
        from openpyxl.styles import PatternFill, Font, Alignment as XLAlign

        def kisi_ozet_excel(df_in):
            wb = Workbook()
            ws = wb.active
            ws.title = "Kisi Ozeti"
            ws.append(["Ad Soyad", "Gorev", "Gun Sayisi", "Toplam Calisma",
                        "Toplam Mola", "Izin Verilen", "Toplam Asim (dk)",
                        "Toplam Asim", "Asim Gunu", "Anomali Gunu"])
            for cell in ws[1]:
                cell.font = Font(bold=True)
                cell.alignment = XLAlign(horizontal="center")
            kirmizi = PatternFill(start_color="FFCCCC", end_color="FFCCCC", fill_type="solid")
            sari    = PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")
            for _, row in df_in.iterrows():
                ws.append([
                    row["ad_soyad"], row["gorev"], int(row["gun_sayisi"]),
                    row["Calisma"], row["Toplam Mola"], row["Izin Verilen"],
                    int(row["toplam_asim_dk"]), row["Toplam Asim"],
                    int(row["asim_gun"]), int(row["anomali_gun"]),
                ])
                satir_no = ws.max_row
                if row["anomali_gun"] > 0:
                    for cell in ws[satir_no]: cell.fill = kirmizi
                elif row["toplam_asim_dk"] > 0:
                    for cell in ws[satir_no]: cell.fill = sari
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = 18
            buf = io.BytesIO()
            wb.save(buf)
            buf.seek(0)
            return buf.read()

        excel_bytes = kisi_ozet_excel(kisi_ozet)
        st.download_button(
            label="📥 Kişi Özeti Excel",
            data=excel_bytes,
            file_name=f"kisi_ozet_{st.session_state['baslangic']}_{st.session_state['bitis']}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
    except Exception as e:
        st.warning(f"Excel olusturulamadi: {e}")

with tab4:
    gorev_ozet = df.groupby("gorev").agg(
        Toplam=("ad_soyad", "count"),
        Aşım=("asim_dk", lambda x: (x > 0).sum()),
        Anomali=("anomali", "sum"),
        CiftOkutma=("cift_okutma", "sum"),
        OrtAsim=("asim_dk", "mean"),
        ToplamAsim=("asim_dk", "sum"),
    ).reset_index()
    gorev_ozet.columns = ["Görev", "Toplam", "Aşım", "Anomali", "Çift Okutma", "Ort. Aşım (dk)", "Toplam Aşım (dk)"]
    gorev_ozet["Ort. Aşım (dk)"] = gorev_ozet["Ort. Aşım (dk)"].round(1)

    def gorev_rengi(s):
        if s["Anomali"] > 0:  return ["background-color:rgba(239,68,68,0.12)"] * len(s)
        if s["Aşım"] > 0:     return ["background-color:rgba(245,158,11,0.1)"] * len(s)
        return [""] * len(s)

    st.dataframe(gorev_ozet.style.apply(gorev_rengi, axis=1), use_container_width=True, hide_index=True)
    st.divider()
    st.markdown("**Görev Bazlı Toplam Aşım (dk)**")
    st.bar_chart(gorev_ozet.set_index("Görev")[["Toplam Aşım (dk)"]], color="#f59e0b")

with tab3:
    st.info("Aylık karşılaştırma için birden fazla güne ait veri seçin.")
    asim_df = df[df["asim_dk"] > 0].groupby("gorev").agg(
        Aşım=("asim_dk", lambda x: (x > 0).sum()),
        ToplamAsim=("asim_dk", "sum"),
        Anomali=("anomali", "sum"),
    ).reset_index().rename(columns={"gorev": "Görev", "ToplamAsim": "Toplam Aşım (dk)"})
    st.bar_chart(asim_df.set_index("Görev")[["Toplam Aşım (dk)"]], color="#ef4444")