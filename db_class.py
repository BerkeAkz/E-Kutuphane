import mysql.connector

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
         
         
     
         



if __name__ == "__main__":
    db = MySqlVeriTabani("ekutuphane")
    db.vt_baglantisi_acma()
    db.vt_baglantisi_kapama()