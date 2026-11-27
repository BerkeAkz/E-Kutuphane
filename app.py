from flask import Flask, request, render_template, redirect, url_for, flash, session
from db_class import MySqlVeriTabani
from werkzeug.security import generate_password_hash, check_password_hash
import re
import requests
from functools import wraps


app=Flask(__name__)
app.secret_key="ekutuphane_gizli_anahtar"
db = MySqlVeriTabani("ekutuphane")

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

    if aranan:
        url = "https://www.googleapis.com/books/v1/volumes"
        params = {"q": aranan, "maxResults": 12}
        try:
            cevap = requests.get(url, params=params, timeout=5)
            if cevap.status_code == 200:
                veri = cevap.json()
                for item in veri.get("items", []):
                    bilgi = item.get("volumeInfo", {})
                    gorseller = bilgi.get("imageLinks", {})
                    kitaplar.append({
                        "api_id": item.get("id"),
                        "baslik": bilgi.get("title", "İsimsiz Kitap"),
                        "yazarlar": ", ".join(bilgi.get("authors", ["Bilinmeyen Yazar"])),
                        "sayfa": bilgi.get("pageCount", "-"),
                        "kapak": gorseller.get("thumbnail", ""),
                        "aciklama": bilgi.get("description", "Açıklama bulunmuyor.")
                    })
        except requests.RequestException:
            flash("Kitap arama servisine şu an ulaşılamıyor. Lütfen tekrar deneyin.", "arama")

    return render_template('anasayfa.html', isim=session["kullanici_isim"], kitaplar=kitaplar, aranan=aranan)

@app.route('/kutuphanem')
@giris_gerekli
def kutuphanem():
    return render_template('kutuphanem.html')

@app.route('/profil')
@giris_gerekli
def profil():
    return render_template('profil.html')

@app.route('/sonra-okuyacaklarim')
@giris_gerekli
def sonra_okuyacaklarim():
    return render_template('sonra-okuyacaklarim.html')



if __name__=='__main__':
    app.run(debug=True)

