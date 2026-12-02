from flask import Flask, request, render_template, redirect, url_for, flash, session
from db_class import MySqlVeriTabani
from werkzeug.security import generate_password_hash, check_password_hash
import html
import os
import re
import time
import requests
from functools import wraps


app=Flask(__name__)
app.secret_key="ekutuphane_gizli_anahtar"
db = MySqlVeriTabani("ekutuphane")

#429 hatasını yapay zeka yaptı
ARAMA_ONBELLEK = {}
ARAMA_ONBELLEK_SURE = 600  # 10 dakika
GOOGLE_BOOKS_BEKLEME_BITIS = 0.0


def _env_degeri_al(anahtar):
    deger = os.environ.get(anahtar)
    if deger:
        return deger.strip()

    env_yolu = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.isfile(env_yolu):
        try:
            with open(env_yolu, "r", encoding="utf-8") as f:
                for satir in f:
                    satir = satir.strip()
                    if not satir or satir.startswith("#") or "=" not in satir:
                        continue
                    k, v = satir.split("=", 1)
                    if k.strip() == anahtar:
                        return v.strip().strip('"').strip("'")
        except OSError:
            pass
    return ""


def _google_books_ara(aranan):
    global GOOGLE_BOOKS_BEKLEME_BITIS
    api_key = _env_degeri_al("GOOGLE_BOOKS_API_KEY")

    if not api_key and time.time() < GOOGLE_BOOKS_BEKLEME_BITIS:
        return None, 429

    url = "https://www.googleapis.com/books/v1/volumes"
    params = {"q": aranan, "maxResults": 12, "printType": "books"}
    if api_key:
        params["key"] = api_key

    cevap = requests.get(url, params=params, timeout=(4, 8))
    if cevap.status_code == 429:
        if not api_key:
            GOOGLE_BOOKS_BEKLEME_BITIS = time.time() + 300  # 5 dk yedek kaynaklara yönlendir
        return None, 429
    if cevap.status_code != 200:
        return None, cevap.status_code

    veri = cevap.json()
    kitaplar = []
    for item in veri.get("items", []):
        bilgi = item.get("volumeInfo", {})
        gorseller = bilgi.get("imageLinks", {})
        yayin_tarihi = bilgi.get("publishedDate", "")
        yayin_yili = int(yayin_tarihi[:4]) if len(yayin_tarihi) >= 4 and yayin_tarihi[:4].isdigit() else None
        kapak = gorseller.get("thumbnail", "").replace("http://", "https://")

        kitaplar.append({
            "api_id": item.get("id", ""),
            "baslik": bilgi.get("title", "İsimsiz Kitap"),
            "yazarlar": ", ".join(bilgi.get("authors", ["Bilinmeyen Yazar"])),
            "sayfa": bilgi.get("pageCount"),
            "yayin_yili": yayin_yili,
            "kategoriler": ", ".join(bilgi.get("categories", [])),
            "kapak": kapak,
            "aciklama": bilgi.get("description", "Açıklama bulunmuyor.")
        })
    return kitaplar, 200


def _apple_books_ara(aranan):
    url = "https://itunes.apple.com/search"
    params = {
        "term": aranan,
        "media": "ebook",
        "entity": "ebook",
        "limit": 20
    }
    cevap = requests.get(url, params=params, timeout=(4, 8))
    if cevap.status_code != 200:
        return None, cevap.status_code

    kelimeler = [k for k in aranan.lower().split() if len(k) >= 2]
    veri = cevap.json()
    kitaplar = []
    for item in veri.get("results", []):
        baslik = (item.get("trackName") or "").strip()
        yazar = (item.get("artistName") or "Bilinmeyen Yazar").strip()
        eslesme_metni = f"{baslik} {yazar}".lower()
        if kelimeler and not any(k in eslesme_metni for k in kelimeler):
            continue

        track_id = item.get("trackId")
        api_id = f"ab:{track_id}"[:100] if track_id else ""

        yayin_tarihi = item.get("releaseDate") or ""
        yayin_yili = int(yayin_tarihi[:4]) if len(yayin_tarihi) >= 4 and yayin_tarihi[:4].isdigit() else None

        kapak = (item.get("artworkUrl100") or "").replace("100x100bb", "300x300bb")
        kategoriler = ", ".join(g.strip() for g in (item.get("genres") or [])[:3] if isinstance(g, str) and g.strip())

        ham_aciklama = item.get("description") or ""
        temiz_aciklama = re.sub(r"<[^>]+>", " ", html.unescape(ham_aciklama))
        temiz_aciklama = re.sub(r"\s+", " ", temiz_aciklama).strip()

        kitaplar.append({
            "api_id": api_id,
            "baslik": baslik or "İsimsiz Kitap",
            "yazarlar": yazar,
            "sayfa": None,
            "yayin_yili": yayin_yili,
            "kategoriler": kategoriler,
            "kapak": kapak,
            "aciklama": temiz_aciklama or "Açıklama bulunmuyor."
        })
        if len(kitaplar) >= 12:
            break
    return kitaplar, 200


def _open_library_ara(aranan):
    url = "https://openlibrary.org/search.json"
    params = {
        "q": aranan,
        "limit": 12,
        "fields": "key,title,author_name,first_publish_year,number_of_pages_median,cover_i,subject,first_sentence"
    }
    headers = {"User-Agent": "E-Kutuphane/1.0 (berkeakz67@gmail.com)"}
    cevap = requests.get(url, params=params, headers=headers, timeout=(5, 15))
    if cevap.status_code != 200:
        return None, cevap.status_code

    veri = cevap.json()
    kitaplar = []
    for doc in veri.get("docs", []):
        key = (doc.get("key") or "").strip()
        api_id = f"ol:{key}"[:100] if key else ""

        yazar_listesi = doc.get("author_name") or ["Bilinmeyen Yazar"]
        yazarlar = ", ".join(yazar_listesi[:3])

        sayfa = doc.get("number_of_pages_median")
        if not isinstance(sayfa, int):
            sayfa = None

        yayin_yili = doc.get("first_publish_year")
        if not isinstance(yayin_yili, int):
            yayin_yili = None

        konular = doc.get("subject") or []
        kategoriler = ", ".join(k.replace(",", " -").strip() for k in konular[:3] if isinstance(k, str) and k.strip())

        cover_i = doc.get("cover_i")
        kapak = f"https://covers.openlibrary.org/b/id/{cover_i}-M.jpg" if cover_i else ""

        ilk_cumle = doc.get("first_sentence")
        aciklama = "Açıklama bulunmuyor."
        if isinstance(ilk_cumle, list) and ilk_cumle:
            aciklama = str(ilk_cumle[0])
        elif isinstance(ilk_cumle, dict) and ilk_cumle.get("value"):
            aciklama = str(ilk_cumle["value"])
        elif isinstance(ilk_cumle, str) and ilk_cumle.strip():
            aciklama = ilk_cumle.strip()

        kitaplar.append({
            "api_id": api_id,
            "baslik": doc.get("title") or "İsimsiz Kitap",
            "yazarlar": yazarlar,
            "sayfa": sayfa,
            "yayin_yili": yayin_yili,
            "kategoriler": kategoriler,
            "kapak": kapak,
            "aciklama": aciklama
        })
    return kitaplar, 200


def kitap_ara(aranan):
    anahtar = aranan.lower()
    simdi = time.time()
    kayit = ARAMA_ONBELLEK.get(anahtar)
    if kayit and (simdi - kayit["zaman"]) < ARAMA_ONBELLEK_SURE:
        return kayit["kitaplar"], kayit["kaynak"], None

    son_hata = None
    bos_basarili_kaynak = None
    kaynaklar = [
        ("Google Books", _google_books_ara),
        ("Open Library", _open_library_ara),
        ("Apple Books", _apple_books_ara),
    ]

    for kaynak_adi, ara_fn in kaynaklar:
        try:
            kitaplar, durum = ara_fn(aranan)
            if kitaplar is not None:
                if kitaplar:
                    ARAMA_ONBELLEK[anahtar] = {"kitaplar": kitaplar, "kaynak": kaynak_adi, "zaman": simdi}
                    return kitaplar, kaynak_adi, None
                if bos_basarili_kaynak is None:
                    bos_basarili_kaynak = kaynak_adi
                continue
            son_hata = durum
            print(f"[Kitap Arama] {kaynak_adi} HTTP hata kodu: {durum}")
        except requests.RequestException as exc:
            son_hata = "baglanti"
            print(f"[Kitap Arama] {kaynak_adi} bağlantı hatası: {exc}")

    if bos_basarili_kaynak is not None:
        ARAMA_ONBELLEK[anahtar] = {"kitaplar": [], "kaynak": bos_basarili_kaynak, "zaman": simdi}
        return [], bos_basarili_kaynak, None

    return [], None, son_hata

def giris_gerekli(f): # burayı çözümle
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "kullanici_id" not in session:
            flash("Bu sayfayı görmek için giriş yapmalısınız!", "giris")
            return redirect(url_for("index"))
        return f(*args, **kwargs)
    return decorated_function

# KAYIT OLMA
@app.route("/kayit", methods=["GET", "POST"])
def kayit():
    if request.method == "GET":
        return render_template("index.html", initial_auth_tab="register")

    isim = (request.form.get("isim") or "").strip()
    soyisim = (request.form.get("soyisim") or "").strip()
    mail = (request.form.get("eposta") or "").strip().lower()
    sifre = request.form.get("parola") or ""

    if not isim or not soyisim:
        flash("Lütfen isim ve soyisim alanlarını eksiksiz doldurun!", "kayit")
        return redirect(url_for("index"))

    if not re.match(r"^[\w\.-]+@[\w\.-]+\.\w+$", mail):
        flash("Lütfen geçerli bir e-posta adresi girin!", "kayit")
        return redirect(url_for("index"))

    if len(sifre) < 8:
        flash("Parola en az 8 karakter olmalıdır!", "kayit")
        return redirect(url_for("index"))

    db.vt_baglantisi_acma()

    if db.kayit_var_mi(mail):
        db.vt_baglantisi_kapama()
        flash("Bu e-posta adresi zaten kayıtlı!", "kayit")
        return redirect(url_for("index"))

    hashli_sifre = generate_password_hash(sifre)
    yeni_id = db.kayit_ekle(isim, soyisim, mail, hashli_sifre)
    db.vt_baglantisi_kapama()

    session["kullanici_id"] = yeni_id
    session["kullanici_isim"] = isim
    return redirect(url_for("anasayfa"))


# GİRİŞ YAPMA
@app.route("/giris", methods=["GET", "POST"])
def giris():
    if request.method == "GET":
        return render_template("index.html", initial_auth_tab="login")

    mail = (request.form.get("kullanici_email") or "").strip().lower()
    sifre = request.form.get("parola") or ""

    if not mail or not sifre:
        flash("Lütfen e-posta ve parola alanlarını doldurun!", "giris")
        return redirect(url_for("index"))

    db.vt_baglantisi_acma()
    kullanici = db.kayit_var_mi(mail)
    db.vt_baglantisi_kapama()

    if kullanici and check_password_hash(kullanici["kullanici_sifre"], sifre):
        session["kullanici_id"] = kullanici["kullanici_id"]
        session["kullanici_isim"] = kullanici["kullanici_isim"]
        return redirect(url_for("anasayfa"))
    else:
        flash("E-posta veya parola hatalı!", "giris")
        return redirect(url_for("index"))
  
# ÇIKIŞ YAPMA
@app.route("/cikis")
def cikis():
    session.clear()
    return redirect(url_for("index"))


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/ara')
def ara():
    q = request.args.get("q", "").strip()
    return redirect(url_for("anasayfa", q=q))

@app.route('/anasayfa')
@giris_gerekli
def anasayfa():
    aranan = request.args.get("q", "").strip()
    kitaplar = []
    kaynak = None

    if aranan:
        kitaplar, kaynak, hata = kitap_ara(aranan)
        if hata == "baglanti":
            flash("Kitap arama servisine şu an ulaşılamıyor. Lütfen tekrar deneyin.", "arama")
        elif hata is not None:
            flash(f"Kitap arama servisi geçici olarak yanıt vermedi (Hata kodu: {hata}).", "arama")

    return render_template('anasayfa.html', isim=session["kullanici_isim"], kitaplar=kitaplar, aranan=aranan, kaynak=kaynak)

@app.route("/kitap-ekle", methods=["POST"])
@giris_gerekli
def kitap_ekle():
    api_id = (request.form.get("api_id") or "").strip()
    baslik = (request.form.get("baslik") or "").strip()
    yazarlar = (request.form.get("yazar") or "Bilinmeyen Yazar").strip()
    sayfa_str = (request.form.get("sayfa") or "").strip()
    yayin_yili_str = (request.form.get("yayin_yili") or "").strip()
    kategoriler_str = (request.form.get("kategoriler") or "").strip()
    kapak = (request.form.get("kapak") or "").strip()
    aciklama = (request.form.get("aciklama") or "").strip()
    durum = (request.form.get("durum") or "").strip()
    aranan = (request.form.get("aranan") or "").strip()
    kaynak = (request.form.get("kaynak") or "anasayfa").strip()
    hedef = "sonra_okuyacaklarim" if kaynak == "sonra_okuyacaklarim" else "anasayfa"
    if not baslik or durum not in ("okundu", "sonra_okunacak"):
        flash("Geçersiz kitap ekleme isteği!", "arama")
        if hedef == "sonra_okuyacaklarim":
            return redirect(url_for("sonra_okuyacaklarim"))
        return redirect(url_for("anasayfa", q=aranan))

    sayfa = int(sayfa_str) if sayfa_str.isdigit() else None
    yayin_yili = int(yayin_yili_str) if yayin_yili_str.isdigit() else None
    ilk_yazar = yazarlar.split(",")[0].strip() or "Bilinmeyen Yazar"

    db.vt_baglantisi_acma()
    try:
        yazar_id = db.yazar_kaydet(ilk_yazar)
        kitap_id = db.kitap_kaydet(api_id, baslik, yazar_id, aciklama, kapak, yayin_yili, sayfa)

        if kategoriler_str:
            for kat in kategoriler_str.split(","):
                kat = kat.strip()
                if kat:
                    kategori_id = db.kategori_kaydet(kat)
                    db.kitaba_kategori_bagla(kitap_id, kategori_id)

        db.rafa_kitap_ekle(session["kullanici_id"], kitap_id, durum)
    finally:
        db.vt_baglantisi_kapama()
    if durum == "okundu":
        flash(f'"{baslik}" Kütüphanem rafına eklendi.', "arama_basari")
    else:
        flash(f'"{baslik}" Sonra Okuyacaklarım listesine eklendi.', "arama_basari")

    if hedef == "sonra_okuyacaklarim":
        return redirect(url_for("sonra_okuyacaklarim"))
    return redirect(url_for("anasayfa", q=aranan))




TR_AYLAR = [
    "", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"
]

def _turkce_ay_yil(tarih):
    if not tarih:
        return ""
    return f"{TR_AYLAR[tarih.month]} {tarih.year}"



@app.route('/kutuphanem')
@giris_gerekli
def kutuphanem():
    db.vt_baglantisi_acma()
    try:
        kitaplar=db.kullanici_kitaplarini_getir(session["kullanici_id"],"okundu")
    finally:
        db.vt_baglantisi_kapama()

    for kitap in kitaplar:
        kitap["okuma_tarihi_str"] = _turkce_ay_yil(kitap.get("okuma_tarihi"))

    return render_template('kutuphanem.html', kitaplar=kitaplar)
    
        
@app.route('/kitap-sil', methods=['POST'])
@giris_gerekli
def kitap_sil():
    kitap_id_str = (request.form.get("kitap_id") or "").strip()
    kaynak = (request.form.get("kaynak") or "kutuphanem").strip()
    hedef = "sonra_okuyacaklarim" if kaynak == "sonra_okuyacaklarim" else "kutuphanem"
    if not kitap_id_str.isdigit():
        flash("Geçersiz kitap silme isteği!", "raf_hata")
        return redirect(url_for(hedef))
    db.vt_baglantisi_acma()
    try:
        silinen = db.raftan_kitap_sil(session["kullanici_id"], int(kitap_id_str))
    finally:
        db.vt_baglantisi_kapama()
    if silinen > 0:
        flash("Kitap rafınızdan çıkarıldı.", "raf_basari")
    else:
        flash("Kitap rafınızda bulunamadı.", "raf_hata")
    return redirect(url_for(hedef))

@app.route('/profil')
@giris_gerekli
def profil():
    return render_template('profil.html')

@app.route('/sonra-okuyacaklarim')
@giris_gerekli
def sonra_okuyacaklarim():
    db.vt_baglantisi_acma()
    try:
        kitaplar = db.kullanici_kitaplarini_getir(session["kullanici_id"], "sonra_okunacak")
    finally:
        db.vt_baglantisi_kapama()

    for kitap in kitaplar:
        kitap["eklenme_tarihi_str"] = _turkce_ay_yil(kitap.get("eklenme_tarihi"))

    aranan = request.args.get("q", "").strip()
    arama_sonuclari = []
    kaynak = None

    if aranan:
        arama_sonuclari, kaynak, hata = kitap_ara(aranan)
        if hata == "baglanti":
            flash("Kitap arama servisine şu an ulaşılamıyor. Lütfen tekrar deneyin.", "arama")
        elif hata is not None:
            flash(f"Kitap arama servisi geçici olarak yanıt vermedi (Hata kodu: {hata}).", "arama")

    return render_template(
        'sonra-okuyacaklarim.html',
        kitaplar=kitaplar,
        aranan=aranan,
        arama_sonuclari=arama_sonuclari,
        kaynak=kaynak
    )

@app.route('/kitap-okundu', methods=['POST'])
@giris_gerekli
def kitap_okundu():
    kitap_id_str = (request.form.get("kitap_id") or "").strip()
    if not kitap_id_str.isdigit():
        flash("Geçersiz işlem!", "raf_hata")
        return redirect(url_for("sonra_okuyacaklarim"))

    db.vt_baglantisi_acma()
    try:
        guncellenen = db.kitap_durum_guncelle(session["kullanici_id"], int(kitap_id_str), "okundu")
    finally:
        db.vt_baglantisi_kapama()

    if guncellenen > 0:
        flash("Kitap Kütüphanem rafına taşındı!", "raf_basari")
    else:
        flash("Kitap listenizde bulunamadı.", "raf_hata")

    return redirect(url_for("sonra_okuyacaklarim"))





if __name__=='__main__':
    app.run(debug=True)

