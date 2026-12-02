import mysql.connector
from datetime import date

class MySqlVeriTabani:
    def __init__(self,database):
        self.__host="localhost"
        self.__user="root"
        self.__password=""
        self.__database=database
        self.__connection=None
        self.__cursor=None


    def vt_baglantisi_acma(self):
        try:
            self.__connection=mysql.connector.connect(
                 host=self.__host,
                 user=self.__user,
                 password=self.__password,
                database=self.__database
            )

            if (self.__connection.is_connected()):
                 self.__cursor = self.__connection.cursor(dictionary=True) #burayı çözümle
                 print("Veri Tabanı Bağlantısı Kuruldu")
        except mysql.connector.Error as hata: 
                 print("Veri Tabanı Bağlantısı Kurulamadı")
                 
    def vt_baglantisi_kapama(self):
         if self.__cursor:
              self.__cursor.close()
              self.__cursor = None
         if self.__connection and self.__connection.is_connected():
               self.__connection.close()
               self.__connection = None

    def kayit_ekle(self,isim,soyisim,mail,sifre):
         sql="INSERT INTO kullanici(kullanici_isim, kullanici_soyisim, kullanici_mail, kullanici_sifre) values(%s,%s,%s,%s)"
         values=(isim,soyisim,mail,sifre)
         self.__cursor.execute(sql,values)
         self.__connection.commit()
         return self.__cursor.lastrowid

    def kayit_var_mi(self,mail):
       sql="SELECT * FROM kullanici WHERE kullanici_mail=%s "
       values=(mail,)
       self.__cursor.execute(sql,values)
       return self.__cursor.fetchone()

    def yazar_kaydet(self,yazar_tam_adi):
         parcalar=yazar_tam_adi.strip().rsplit(" ",1)
         yazar_adi=parcalar[0][:100]
         yazar_soyadi=parcalar[1][:100] if(len(parcalar))>1 else ""

         sql="SELECT yazar_id FROM yazar WHERE yazar_adi= %s AND yazar_soyadi=%s"
         self.__cursor.execute(sql,(yazar_adi,yazar_soyadi))
         sonuc=self.__cursor.fetchone()

         if(sonuc):
              return sonuc["yazar_id"]

         sql_ekle = "INSERT INTO yazar (yazar_adi, yazar_soyadi) VALUES (%s, %s)"
         self.__cursor.execute(sql_ekle, (yazar_adi, yazar_soyadi))
         self.__connection.commit()
         return self.__cursor.lastrowid

    def kategori_kaydet(self,kategori_adi):
         kategori_adi = kategori_adi.strip()[:100]

         sql="SELECT kategori_id FROM kategori WHERE kategori_adi=%s"
         self.__cursor.execute(sql,(kategori_adi,))
         sonuc=self.__cursor.fetchone()

         if(sonuc):
              return sonuc["kategori_id"]

         sql_ekle="INSERT INTO kategori (kategori_adi) VALUES (%s)"
         values=(kategori_adi,)
         self.__cursor.execute(sql_ekle,values)
         self.__connection.commit()
         return self.__cursor.lastrowid

    def kitap_kaydet(self, api_id, kitap_adi, yazar_id, aciklama, kapak, yayin_yili, sayfa):
        api_id = api_id.strip() if api_id else None
        kitap_adi = kitap_adi.strip()[:255]
        kapak = kapak[:500] if kapak else ""

        if api_id:
            sql = "SELECT kitap_id FROM kitap WHERE kitap_api_id=%s"
            values = (api_id,)
            self.__cursor.execute(sql, values)
            sonuc = self.__cursor.fetchone()

            if sonuc:
                return sonuc["kitap_id"]

        sql_ekle = "INSERT INTO kitap (kitap_api_id, kitap_adi, yazar_id, kitap_aciklama, kitap_kapak, kitap_yayin_yili, kitap_sayfa) VALUES (%s, %s, %s, %s, %s, %s, %s)"
        values_ekle = (api_id, kitap_adi, yazar_id, aciklama, kapak, yayin_yili, sayfa)
        self.__cursor.execute(sql_ekle, values_ekle)
        self.__connection.commit()
        return self.__cursor.lastrowid

    def kitaba_kategori_bagla(self, kitap_id, kategori_id):
        sql = "INSERT IGNORE INTO kitap_kategori (kitap_id, kategori_id) VALUES (%s, %s)"
        self.__cursor.execute(sql, (kitap_id, kategori_id))
        self.__connection.commit()

    def rafa_kitap_ekle(self, kullanici_id, kitap_id, durum):
        okuma_tarihi = date.today() if durum == "okundu" else None
        sql = """
            INSERT INTO kullanici_kitap (kullanici_id, kitap_id, durum, okuma_tarihi)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                durum = VALUES(durum),
                okuma_tarihi = VALUES(okuma_tarihi)
        """
        self.__cursor.execute(sql, (kullanici_id, kitap_id, durum, okuma_tarihi))
        self.__connection.commit()

    def kullanici_kitaplarini_getir(self,kullanici_id,durum): 
         sql = """
            SELECT k.kitap_id,k.kitap_adi,k.kitap_aciklama,k.kitap_kapak,k.kitap_yayin_yili,k.kitap_sayfa,TRIM(CONCAT(y.yazar_adi, ' ', y.yazar_soyadi)) AS yazar_tam_adi,kk.durum,kk.okuma_tarihi,kk.notlar,kk.eklenme_tarihi,GROUP_CONCAT(DISTINCT kat.kategori_adi SEPARATOR ', ') AS kategoriler
            FROM kullanici_kitap kk
            JOIN kitap k ON kk.kitap_id = k.kitap_id
            JOIN yazar y ON k.yazar_id = y.yazar_id
            LEFT JOIN kitap_kategori kg ON k.kitap_id = kg.kitap_id
            LEFT JOIN kategori kat ON kg.kategori_id = kat.kategori_id
            WHERE kk.kullanici_id = %s AND kk.durum = %s
            GROUP BY kk.kullanici_id, kk.kitap_id
            ORDER BY kk.eklenme_tarihi DESC
        """
         self.__cursor.execute(sql, (kullanici_id, durum))
         return self.__cursor.fetchall()
         
    def raftan_kitap_sil(self,kullanici_id,kitap_id):
        sql="DELETE FROM kullanici_kitap WHERE kullanici_id=%s AND kitap_id=%s"
        values=(kullanici_id,kitap_id,)
        self.__cursor.execute(sql,values)
        self.__connection.commit()
        return self.__cursor.rowcount

    def kitap_durum_guncelle(self, kullanici_id, kitap_id, yeni_durum):
        okuma_tarihi = date.today() if yeni_durum == "okundu" else None
        sql = "UPDATE kullanici_kitap SET durum=%s, okuma_tarihi=%s WHERE kullanici_id=%s AND kitap_id=%s"
        values = (yeni_durum, okuma_tarihi, kullanici_id, kitap_id)
        self.__cursor.execute(sql, values)
        self.__connection.commit()
        return self.__cursor.rowcount
    
         



if __name__ == "__main__":
    db = MySqlVeriTabani("ekutuphane")
    db.vt_baglantisi_acma()
    db.vt_baglantisi_kapama()