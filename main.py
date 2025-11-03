import streamlit as st
import sqlite3
import datetime
import os
import time
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from bs4 import BeautifulSoup
import requests
import random
import string
import bcrypt
import re

st.set_page_config(page_title="Fiyat Takip Botu - Trendyol & Amazon", layout="wide")

# 🔐 Şifre ve Doğrulama Fonksiyonları
def hash_sifre(sifre):
    """Şifreyi hash'le - Bcrypt 72 byte limiti var"""
    sifre_bytes = sifre.encode('utf-8')
    # Bcrypt 72 byte limiti - kısalt
    if len(sifre_bytes) > 72:
        sifre_bytes = sifre_bytes[:72]
    
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(sifre_bytes, salt)
    return hashed.decode('utf-8')

def kontrol_sifre(sifre, hashed_password):
    """Şifreyi kontrol et"""
    sifre_bytes = sifre.encode('utf-8')
    # Bcrypt 72 byte limiti - kısalt
    if len(sifre_bytes) > 72:
        sifre_bytes = sifre_bytes[:72]
    
    return bcrypt.checkpw(sifre_bytes, hashed_password.encode('utf-8'))

def dogrulama_kodu_olustur():
    """6 haneli rastgele doğrulama kodu oluştur"""
    return ''.join(random.choices(string.digits, k=6))

def davetiye_kodu_olustur():
    """8 karakterli rastgele davetiye kodu oluştur (büyük harf + rakam)"""
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))

def session_token_olustur():
    """32 karakterli güvenli session token oluştur"""
    return ''.join(random.choices(string.ascii_letters + string.digits, k=32))

def session_token_kaydet(user_id, gun_sayisi=30):
    """Session token oluştur ve veritabanına kaydet"""
    token = session_token_olustur()
    expires_at = (datetime.datetime.now() + datetime.timedelta(days=gun_sayisi)).isoformat()
    
    cursor.execute(
        "INSERT INTO session_tokens (user_id, token, expires_at) VALUES (?, ?, ?)",
        (user_id, token, expires_at)
    )
    conn.commit()
    return token

def session_token_dogrula(token):
    """Token'ı doğrula ve kullanıcı bilgilerini döndür"""
    result = cursor.execute("""
        SELECT st.user_id, u.email, u.is_admin
        FROM session_tokens st
        JOIN users u ON st.user_id = u.id
        WHERE st.token = ? AND st.is_active = 1 AND st.expires_at > ?
    """, (token, datetime.datetime.now().isoformat())).fetchone()
    
    return result

def email_gonder(alici_email, konu, mesaj, gonderen_email, gonderen_sifre):
    try:
        msg = MIMEMultipart()
        msg['From'] = gonderen_email
        msg['To'] = alici_email
        msg['Subject'] = konu
        msg.attach(MIMEText(mesaj, 'html'))
        
        server = smtplib.SMTP('smtp.gmail.com', 587)
        server.starttls()
        server.login(gonderen_email, gonderen_sifre)
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        st.error(f"Email gönderme hatası: {str(e)}")
        return False

def telegram_gonder(bot_token, chat_id, mesaj):
    try:
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        data = {
            "chat_id": chat_id,
            "text": mesaj,
            "parse_mode": "HTML"
        }
        response = requests.post(url, data=data)
        return response.status_code == 200
    except Exception as e:
        st.error(f"Telegram gönderme hatası: {str(e)}")
        return False

def bildirim_gonder(urun_adi, guncel_fiyat, hedef_fiyat, urun_url, ayarlar, bildirim_tipi="fiyat"):
    mesajlar = []
    
    # Bildirim mesajlarını oluştur
    if bildirim_tipi == "stok":
        email_baslik = f"📦 {urun_adi} - Stoğa Girdi!"
        email_mesaj = f"""
        <h2>📦 Ürün Stoğa Girdi!</h2>
        <p><strong>Ürün:</strong> {urun_adi}</p>
        <p><strong>Durum:</strong> Şimdi stokta var! 🎉</p>
        <p><a href="{urun_url}" style="padding: 10px 20px; background-color: #4CAF50; color: white; text-decoration: none; border-radius: 5px;">Hemen Satın Al</a></p>
        """
        telegram_mesaj = f"""
📦 <b>Ürün Stoğa Girdi!</b>

<b>Ürün:</b> {urun_adi}
<b>Durum:</b> Şimdi stokta var! 🎉

<a href="{urun_url}">Hemen Satın Al 🛒</a>
        """
    else:
        email_baslik = f"🎆 {urun_adi} - Hedef Fiyata Ulaşıldı!"
        email_mesaj = f"""
        <h2>🎆 Hedef Fiyata Ulaşıldı!</h2>
        <p><strong>Ürün:</strong> {urun_adi}</p>
        <p><strong>Güncel Fiyat:</strong> {guncel_fiyat}₺</p>
        <p><strong>Hedef Fiyat:</strong> {hedef_fiyat}₺</p>
        <p><a href="{urun_url}" style="padding: 10px 20px; background-color: #4CAF50; color: white; text-decoration: none; border-radius: 5px;">Ürüne Git</a></p>
        """
        telegram_mesaj = f"""
🎆 <b>Hedef Fiyata Ulaşıldı!</b>

<b>Ürün:</b> {urun_adi}
<b>Güncel Fiyat:</b> {guncel_fiyat}₺
<b>Hedef Fiyat:</b> {hedef_fiyat}₺

<a href="{urun_url}">Ürüne Git 🛒</a>
        """
    
    # Email bildirimi - Birden fazla alıcıya gönder
    if ayarlar.get('email_aktif') and ayarlar.get('gonderen_email') and ayarlar.get('alici_emails'):
        basarili_email = 0
        for alici in ayarlar['alici_emails']:
            if email_gonder(alici, email_baslik, email_mesaj, ayarlar['gonderen_email'], ayarlar['gonderen_sifre']):
                basarili_email += 1
        
        if basarili_email > 0:
            mesajlar.append(f"✅ Email gönderildi ({basarili_email} alıcı)")
    
    # Telegram bildirimi - Birden fazla chat'e gönder
    if ayarlar.get('telegram_aktif') and ayarlar.get('telegram_token') and ayarlar.get('telegram_chat_ids'):
        basarili_telegram = 0
        for chat_id in ayarlar['telegram_chat_ids']:
            if telegram_gonder(ayarlar['telegram_token'], chat_id, telegram_mesaj):
                basarili_telegram += 1
        
        if basarili_telegram > 0:
            mesajlar.append(f"✅ Telegram gönderildi ({basarili_telegram} alıcı)")
    
    return mesajlar

def stok_kontrol(url):
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7"
        }
        response = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(response.text, "html.parser")
        
        # Stokta yok işaretleri (her site için)
        stokta_yok_metinler = [
            "stokta yok", "tükendi", "stoğa gelince haber ver", "şu anda satın alınamıyor",
            "out of stock", "sold out", "temporarily unavailable", "ürün bulunamadı",
            "geçici olarak temin edilemiyor", "ürün temin edilemiyor"
        ]
        
        sayfa_metni = soup.get_text().lower()
        
        # Stokta yok metinlerini ara
        for metin in stokta_yok_metinler:
            if metin in sayfa_metni:
                return False  # Stokta yok
        
        return True  # Stokta var
    except Exception as e:
        return None  # Kontrol edilemedi

def fiyat_cek(url):
    try:
        # Cloudflare korumasını aşmak için gelişmiş tarayıcı başlıkları
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Cache-Control": "max-age=0",
        }
        response = requests.get(url, headers=headers, timeout=15, allow_redirects=True)
        soup = BeautifulSoup(response.text, "html.parser")
        
        # Site-specific ve genel selector'lar
        site_selectors = {
            "amazon.com.tr": [
                ("span", {"class": "a-offscreen"}),
                ("span", {"class": "a-price-whole"}),
                ("span", {"id": "priceblock_ourprice"}),
                ("span", {"id": "priceblock_dealprice"}),
                ("span", {"class": "a-price"}),
                ("span", {"class": "a-color-price"}),
            ],
            "trendyol.com": [
                ("div", {"class": "campaign-price-wrapper"}),
                ("div", {"class": "campaign-price-content"}),
                ("span", {"class": "prc-dsc"}),
                ("span", {"class": "prc-slg"}),
                ("div", {"class": "product-price"}),
                ("span", {"data-testid": "price-current-price"}),
                ("div", {"class": "pr-bx-w"}),
            ],
            "hepsiburada.com": [
                ("div", {"data-test-id": "price-current-price"}),
                ("span", {"itemprop": "price"}),
                ("div", {"id": "offering-price"}),
                ("span", {"data-bind": "text: currentPriceBeforePoint"}),
                ("div", {"class": "product-price"}),
            ],
            "n11.com": [
                ("div", {"class": "unf-p-summary-price"}),
                ("div", {"class": "price-cover"}),
                ("ins", {"class": ""}),
                ("div", {"class": "newPrice"}),
                ("span", {"class": "newPrice"}),
                ("ins", {}),
            ],
            "teknosa.com.tr": [
                # Önce sayıları içeren tüm text'leri dene
                ("div", {"class": "pdp-prc2"}),
                ("span", {"class": "prc prc-third"}),
                ("span", {"class": "prc"}),
                ("div", {"class": "product-price"}),
                ("span", {"class": "price-tag"}),
                ("span", {"class": "price"}),
            ],
            "vatanbilgisayar.com": [
                ("div", {"class": "product-detail-price-big"}),
                ("span", {"class": "product-list__price"}),
                ("div", {"class": "product-list__cost-price"}),
                ("span", {"id": "pm-price"}),
                ("div", {"class": "product-price"}),
            ],
            "mediamarkt.com.tr": [
                ("div", {"class": "product-wrapper"}),
                ("span", {"class": "price"}),
                ("div", {"class": "price-box"}),
                ("meta", {"property": "product:price:amount"}),
            ],
            "idefix.com": [
                ("span", {"class": "price"}),
                ("div", {"class": "current-price"}),
                ("span", {"id": "price"}),
            ],
            "pttavm.com": [
                ("div", {"class": "text-eGreen-700"}),
                ("div", {"class": "font-semibold"}),
                ("span", {"class": "price"}),
                ("div", {"class": "product-price"}),
                ("span", {"id": "priceArea"}),
            ],
            "pt.com.tr": [
                ("span", {"class": "price"}),
                ("div", {"class": "product-price"}),
            ],
            "itopya.com": [
                ("span", {"class": "product-price"}),
                ("div", {"id": "urunFiyat"}),
                ("span", {"class": "price"}),
            ],
        }
        
        # Genel selector'lar (tüm siteler için fallback)
        genel_selectors = [
            ("span", {"itemprop": "price"}),
            ("div", {"itemprop": "price"}),
            ("span", {"class": "price"}),
            ("div", {"class": "price"}),
            ("span", {"class": "product-price"}),
            ("div", {"class": "product-price"}),
            ("span", {"class": "amount"}),
            ("meta", {"property": "product:price:amount"}),
            ("meta", {"property": "og:price:amount"}),
        ]
        
        # İTOPYA için özel kontrol (hem normal fiyat hem sepet fiyatı - hangisi ucuzsa)
        if "itopya.com" in url:
            fiyatlar = []
            
            # Normal fiyat - birden fazla selector dene
            normal_selectors = [
                ("strong", {"class": "product-details__sidebar_newprice"}),
                ("div", {"class": "product-price"}),
                ("span", {"class": "price"}),
            ]
            
            for tag, attrs in normal_selectors:
                element = soup.find(tag, attrs)
                if element:
                    fiyat_text = element.get_text().replace(".", "").replace(",", ".").replace("TL", "").replace("₺", "").strip()
                    fiyat_match = re.search(r'(\d+(?:[\.,]\d+)?)', fiyat_text)
                    if fiyat_match:
                        try:
                            fiyatlar.append(float(fiyat_match.group(1).replace(",", ".")))
                            break
                        except:
                            continue
            
            # Sepet fiyatı - "Sepette X TL" formatı
            sepet_selectors = [
                ("span", {"class": "product-price-warning-detail"}),
                ("div", {"class": "product-price-warning"}),
            ]
            
            for tag, attrs in sepet_selectors:
                element = soup.find(tag, attrs)
                if element:
                    fiyat_text = element.get_text().replace("Sepette", "").replace(".", "").replace(",", ".").replace("TL", "").replace("₺", "").strip()
                    fiyat_match = re.search(r'(\d+(?:[\.,]\d+)?)', fiyat_text)
                    if fiyat_match:
                        try:
                            fiyatlar.append(float(fiyat_match.group(1).replace(",", ".")))
                            break
                        except:
                            continue
            
            # En ucuz fiyatı döndür
            if fiyatlar:
                return min(fiyatlar)
        
        # Hangi sitenin selector'unu kullanacağını belirle
        fiyat_selectors = genel_selectors
        for site_url, selectors in site_selectors.items():
            if site_url in url:
                fiyat_selectors = selectors + genel_selectors
                break
        
        # Selector'ları dene
        fiyat_element = None
        for tag, attrs in fiyat_selectors:
            try:
                if "id" in attrs:
                    fiyat_element = soup.find(tag, id=attrs["id"])
                elif "property" in attrs:
                    fiyat_element = soup.find(tag, attrs={"property": attrs["property"]})
                    if fiyat_element:
                        content = fiyat_element.get("content")
                        if content and isinstance(content, str):
                            fiyat_match = re.search(r'(\d+[\.,]?\d*)', content.replace(".", "").replace(",", "."))
                            if fiyat_match:
                                return float(fiyat_match.group(1).replace(",", "."))
                else:
                    fiyat_element = soup.find(tag, attrs)
                
                if fiyat_element and fiyat_element.text:
                    break
            except:
                continue
        
        if fiyat_element:
            fiyat_text = fiyat_element.text.replace(".", "").replace(",", ".").replace("TL", "").replace("₺", "").strip()
            fiyat_match = re.search(r'(\d+[\.,]?\d*)', fiyat_text)
            if fiyat_match:
                return float(fiyat_match.group(1).replace(",", "."))
        
        return None
    except Exception as e:
        return None

# 🔧 'data' klasörünü oluştur (yoksa hata veriyor)
os.makedirs("data", exist_ok=True)

# Veritabanına bağlan
conn = sqlite3.connect("data/urunler.db", check_same_thread=False)
cursor = conn.cursor()

# 🗄️ Veritabanı tablolarını oluştur
# Kullanıcılar tablosu
cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        is_verified INTEGER DEFAULT 0,
        is_admin INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        last_login TEXT
    )
""")

# Email doğrulama kodları tablosu
cursor.execute("""
    CREATE TABLE IF NOT EXISTS email_verification_codes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        code TEXT NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        expires_at TEXT NOT NULL,
        is_used INTEGER DEFAULT 0,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
""")

# Davetiye kodları tablosu
cursor.execute("""
    CREATE TABLE IF NOT EXISTS invitation_codes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        created_by INTEGER NOT NULL,
        max_uses INTEGER DEFAULT 1,
        current_uses INTEGER DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        expires_at TEXT,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (created_by) REFERENCES users(id)
    )
""")

# Session token tablosu (browser refresh'te oturum açık kalsın)
cursor.execute("""
    CREATE TABLE IF NOT EXISTS session_tokens (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        token TEXT UNIQUE NOT NULL,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        expires_at TEXT NOT NULL,
        is_active INTEGER DEFAULT 1,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
""")

# Ürünler tablosu
cursor.execute("""
    CREATE TABLE IF NOT EXISTS urunler (
        id INTEGER PRIMARY KEY AUTOINCREMENT, 
        user_id INTEGER,
        isim TEXT, 
        url TEXT, 
        hedef_fiyat REAL,
        stok_takip INTEGER DEFAULT 0,
        son_stok_durumu INTEGER DEFAULT 1,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
""")

# Eski tabloya user_id ekle (eğer yoksa)
try:
    cursor.execute("ALTER TABLE urunler ADD COLUMN user_id INTEGER")
except:
    pass

# Eski tabloya stok kolonları ekle (eğer yoksa)
try:
    cursor.execute("ALTER TABLE urunler ADD COLUMN stok_takip INTEGER DEFAULT 0")
except:
    pass
try:
    cursor.execute("ALTER TABLE urunler ADD COLUMN son_stok_durumu INTEGER DEFAULT 1")
except:
    pass

conn.commit()

# 🔐 Session State Başlat
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if "user_id" not in st.session_state:
    st.session_state.user_id = None
if "user_email" not in st.session_state:
    st.session_state.user_email = None
if "is_admin" not in st.session_state:
    st.session_state.is_admin = False
if "page" not in st.session_state:
    st.session_state.page = "login"

# 🔄 Otomatik Giriş (Session Token ile)
if not st.session_state.logged_in:
    query_params = st.query_params
    if "session" in query_params:
        token = query_params["session"]
        user_data = session_token_dogrula(token)
        if user_data:
            st.session_state.logged_in = True
            st.session_state.user_id = user_data[0]
            st.session_state.user_email = user_data[1]
            st.session_state.is_admin = user_data[2] == 1
            
            # Son giriş zamanını güncelle
            cursor.execute(
                "UPDATE users SET last_login = ? WHERE id = ?",
                (datetime.datetime.now().isoformat(), user_data[0])
            )
            conn.commit()
            
            # Admin ise eski ürünleri bağla
            if st.session_state.is_admin:
                cursor.execute(
                    "UPDATE urunler SET user_id = ? WHERE user_id IS NULL",
                    (st.session_state.user_id,)
                )
                conn.commit()

# 🚪 GİRİŞ/KAYIT SAYFASI
if not st.session_state.logged_in:
    # Hepsiburada tarzı minimalist tasarım
    st.markdown("""
        <style>
        .brand-text {
            font-size: 22px;
            font-weight: 500;
            color: #333;
            text-align: center;
            margin: 15px 0 5px 0;
        }
        .price-text {
            font-size: 48px;
            font-weight: 700;
            text-align: center;
            background: linear-gradient(90deg, #1e3a8a 0%, #3b82f6 50%, #ec4899 100%);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
            background-clip: text;
            letter-spacing: 5px;
            margin-bottom: 30px;
        }
        </style>
    """, unsafe_allow_html=True)
    
    # Logo ve başlık
    col1, col2, col3 = st.columns([1, 2, 1])
    with col2:
        st.image("attached_assets/www.teknolojimahsulleriofisi.com_1762010074475.png", use_container_width=True)
        st.markdown('<div class="brand-text">www.teknolojimahsulleriofisi.com</div>', unsafe_allow_html=True)
        st.markdown('<div class="price-text">FİYAT TAKİP</div>', unsafe_allow_html=True)
    
    st.markdown("<br>", unsafe_allow_html=True)
    
    # Merkezi ve temiz tab tasarımı (Hepsiburada gibi)
    tab1, tab2 = st.tabs(["Giriş yap", "Üye ol"])
    
    with tab1:
        # Merkezi form düzeni
        col_left, col_center, col_right = st.columns([1, 3, 1])
        with col_center:
            login_email = st.text_input("Email", key="login_email", placeholder="komerzafer@gmail.com")
            login_password = st.text_input("Şifre", type="password", key="login_password", placeholder="••••••••")
            remember_me = st.checkbox("Beni Hatırla", value=True, key="remember_me")
            
            st.markdown("<br>", unsafe_allow_html=True)
            login_btn = st.button("Giriş yap", use_container_width=True, type="primary")
            
            st.markdown("<br>", unsafe_allow_html=True)
            forgot_password_btn = st.button("Şifremi unuttum", use_container_width=True)
        
        if forgot_password_btn:
            st.session_state.page = "forgot_password"
            st.rerun()
        
        if login_btn:
            if login_email and login_password:
                user = cursor.execute("SELECT * FROM users WHERE email = ?", (login_email,)).fetchone()
                if user:
                    if user[3] == 0:  # is_verified
                        st.error("❌ Email adresiniz henüz doğrulanmamış! Lütfen emailinizdeki doğrulama kodunu girin.")
                        st.session_state.page = "verify"
                        st.session_state.temp_user_id = user[0]
                        st.session_state.temp_email = user[1]  # Email'i de kaydet!
                        st.rerun()
                    elif kontrol_sifre(login_password, user[2]):
                        st.session_state.logged_in = True
                        st.session_state.user_id = user[0]
                        st.session_state.user_email = user[1]
                        st.session_state.is_admin = user[4] == 1
                        
                        # Session token oluştur (Beni Hatırla seçiliyse 30 gün, değilse 1 gün)
                        session_days = 30 if remember_me else 1
                        token = session_token_kaydet(user[0], gun_sayisi=session_days)
                        st.query_params["session"] = token
                        
                        cursor.execute("UPDATE users SET last_login = ? WHERE id = ?", (datetime.datetime.now().isoformat(), user[0]))
                        conn.commit()
                        
                        # Admin ise eski ürünleri bağla
                        if st.session_state.is_admin:
                            cursor.execute("UPDATE urunler SET user_id = ? WHERE user_id IS NULL", (user[0],))
                            conn.commit()
                        
                        st.success("✅ Giriş başarılı! Sayfa artık tarayıcı yenilendiğinde bile açık kalacak.")
                        st.rerun()
                    else:
                        st.error("❌ Şifre hatalı!")
                else:
                    st.error("❌ Bu email ile kayıtlı kullanıcı bulunamadı!")
            else:
                st.warning("⚠️ Lütfen tüm alanları doldurun!")
    
    with tab2:
        # Merkezi form düzeni
        col_left, col_center, col_right = st.columns([1, 3, 1])
        with col_center:
            register_email = st.text_input("Email", key="register_email", placeholder="ornek@gmail.com")
            register_password = st.text_input("Şifre (6-50 karakter)", type="password", key="register_password", max_chars=50, placeholder="••••••••")
            register_password2 = st.text_input("Şifre Tekrar", type="password", key="register_password2", max_chars=50, placeholder="••••••••")
            
            # Davetiye kodu (ilk kullanıcı hariç)
            user_count = cursor.execute("SELECT COUNT(*) FROM users").fetchone()[0]
            if user_count == 0:
                st.info("💡 İlk kullanıcı olarak kayıt oluyorsunuz, otomatik olarak yönetici olacaksınız!")
                register_invitation_code = None  # İlk kullanıcıya davetiye gerekmez
            else:
                st.warning("🎟️ Kayıt olmak için yöneticiden aldığınız davetiye kodunu girin")
                register_invitation_code = st.text_input("Davetiye Kodu", key="register_invitation_code", 
                                                         placeholder="ÖRN: A1B2C3D4", max_chars=8)
            
            st.markdown("<br>", unsafe_allow_html=True)
            register_btn = st.button("Üye ol", use_container_width=True, type="primary")
        
        if register_btn:
            # İlk kullanıcı değilse davetiye kodu kontrolü yap
            if user_count > 0 and not register_invitation_code:
                st.error("❌ Davetiye kodu gerekli!")
            elif register_email and register_password and register_password2:
                if register_password != register_password2:
                    st.error("❌ Şifreler eşleşmiyor!")
                elif len(register_password) < 6:
                    st.error("❌ Şifre en az 6 karakter olmalı!")
                else:
                    # Email zaten kayıtlı mı kontrol et
                    existing = cursor.execute("SELECT id FROM users WHERE email = ?", (register_email,)).fetchone()
                    if existing:
                        st.error("❌ Bu email zaten kayıtlı!")
                    # Davetiye kodu kontrolü (ilk kullanıcı hariç)
                    elif user_count > 0 and register_invitation_code:
                        # Davetiye kodunu kontrol et
                        invitation = cursor.execute(
                            """SELECT * FROM invitation_codes 
                               WHERE code = ? AND is_active = 1""",
                            (register_invitation_code.upper(),)
                        ).fetchone()
                        
                        if not invitation:
                            st.error("❌ Geçersiz davetiye kodu!")
                        elif invitation[7]:  # expires_at varsa kontrol et
                            expires_at = datetime.datetime.fromisoformat(invitation[7])
                            if datetime.datetime.now() > expires_at:
                                st.error("❌ Bu davetiye kodunun süresi dolmuş!")
                            elif invitation[5] >= invitation[4]:  # current_uses >= max_uses
                                st.error("❌ Bu davetiye kodu kullanım sınırına ulaşmış!")
                            else:
                                # Davetiye kodu geçerli
                                hashed_pw = hash_sifre(register_password)
                                cursor.execute(
                                    "INSERT INTO users (email, password_hash, is_verified, is_admin) VALUES (?, ?, 0, 0)",
                                    (register_email, hashed_pw)
                                )
                                conn.commit()
                                user_id = cursor.lastrowid
                                
                                # Davetiye kodunu kullan (kullanım sayısını artır)
                                cursor.execute(
                                    "UPDATE invitation_codes SET current_uses = current_uses + 1 WHERE id = ?",
                                    (invitation[0],)
                                )
                                conn.commit()
                                
                                # Doğrulama kodu oluştur
                                verification_code = dogrulama_kodu_olustur()
                                expires_at_ver = (datetime.datetime.now() + datetime.timedelta(minutes=30)).isoformat()
                                cursor.execute(
                                    "INSERT INTO email_verification_codes (user_id, code, expires_at) VALUES (?, ?, ?)",
                                    (user_id, verification_code, expires_at_ver)
                                )
                                conn.commit()
                                
                                # Email gönderimi ZORUNLU
                                st.session_state.page = "send_verification"
                                st.session_state.temp_user_id = user_id
                                st.session_state.temp_email = register_email
                                st.success("✅ Kayıt başarılı! Şimdi email adresinize doğrulama kodu göndermemiz gerekiyor.")
                                st.rerun()
                        elif invitation[5] >= invitation[4]:  # current_uses >= max_uses (süre sınırı yok)
                            st.error("❌ Bu davetiye kodu kullanım sınırına ulaşmış!")
                        else:
                            # Davetiye kodu geçerli
                            hashed_pw = hash_sifre(register_password)
                            cursor.execute(
                                "INSERT INTO users (email, password_hash, is_verified, is_admin) VALUES (?, ?, 0, 0)",
                                (register_email, hashed_pw)
                            )
                            conn.commit()
                            user_id = cursor.lastrowid
                            
                            # Davetiye kodunu kullan (kullanım sayısını artır)
                            cursor.execute(
                                "UPDATE invitation_codes SET current_uses = current_uses + 1 WHERE id = ?",
                                (invitation[0],)
                            )
                            conn.commit()
                            
                            # Doğrulama kodu oluştur
                            verification_code = dogrulama_kodu_olustur()
                            expires_at_ver = (datetime.datetime.now() + datetime.timedelta(minutes=30)).isoformat()
                            cursor.execute(
                                "INSERT INTO email_verification_codes (user_id, code, expires_at) VALUES (?, ?, ?)",
                                (user_id, verification_code, expires_at_ver)
                            )
                            conn.commit()
                            
                            # Email gönderimi ZORUNLU
                            st.session_state.page = "send_verification"
                            st.session_state.temp_user_id = user_id
                            st.session_state.temp_email = register_email
                            st.success("✅ Kayıt başarılı! Şimdi email adresinize doğrulama kodu göndermemiz gerekiyor.")
                            st.rerun()
                    else:
                        # Kullanıcıyı oluştur
                        hashed_pw = hash_sifre(register_password)
                        is_admin = 1 if user_count == 0 else 0
                        cursor.execute(
                            "INSERT INTO users (email, password_hash, is_verified, is_admin) VALUES (?, ?, 0, ?)",
                            (register_email, hashed_pw, is_admin)
                        )
                        conn.commit()
                        user_id = cursor.lastrowid
                        
                        # Doğrulama kodu oluştur ve gönder
                        verification_code = dogrulama_kodu_olustur()
                        expires_at = (datetime.datetime.now() + datetime.timedelta(minutes=30)).isoformat()
                        cursor.execute(
                            "INSERT INTO email_verification_codes (user_id, code, expires_at) VALUES (?, ?, ?)",
                            (user_id, verification_code, expires_at)
                        )
                        conn.commit()
                        
                        # Email gönderimi ZORUNLU
                        st.session_state.page = "send_verification"
                        st.session_state.temp_user_id = user_id
                        st.session_state.temp_email = register_email
                        st.success("✅ Kayıt başarılı! Şimdi email adresinize doğrulama kodu göndermemiz gerekiyor.")
                        st.rerun()
            else:
                st.warning("⚠️ Lütfen tüm alanları doldurun!")
    
    # Email Gönderme Ayarları (kayıt sonrası) - GÜVENLİ VERSİYON
    if st.session_state.page == "send_verification":
        st.divider()
        st.subheader("📧 Email Doğrulama Kodu Gönderimi")
        st.warning("⚠️ Devam etmek için email adresinize doğrulama kodu göndermemiz gerekiyor.")
        
        st.write("**Email göndermek için bir Gmail adresi ve App Password girin:**")
        st.caption("Gmail App Password nasıl alınır: Google Hesabı → Güvenlik → 2 Adımlı Doğrulama → Uygulama şifreleri")
        
        sender_email = st.text_input("Gönderen Email (Gmail)", key="sender_email", 
                                     placeholder="ornek@gmail.com")
        sender_password = st.text_input("Gmail App Password", type="password", key="sender_password", 
                                       help="Gmail App Password kullanın (normal şifre ÇALIŞMAZ)")
        
        if st.button("📧 Doğrulama Kodu Gönder", use_container_width=True):
            if sender_email and sender_password:
                # Doğrulama kodunu veritabanından al (GÜVENLİ)
                code_record = cursor.execute(
                    """SELECT code FROM email_verification_codes 
                       WHERE user_id = ? AND is_used = 0 
                       ORDER BY created_at DESC LIMIT 1""",
                    (st.session_state.temp_user_id,)
                ).fetchone()
                
                if code_record:
                    verification_code = code_record[0]
                    email_mesaj = f"""
                    <h2>📧 Email Doğrulama</h2>
                    <p>Fiyat Takip Botu'na hoş geldiniz!</p>
                    <p>Doğrulama kodunuz: <strong style="font-size: 24px; color: #4CAF50;">{verification_code}</strong></p>
                    <p>Bu kod 30 dakika geçerlidir.</p>
                    """
                    if email_gonder(st.session_state.temp_email, "Fiyat Takip Botu - Email Doğrulama", email_mesaj, sender_email, sender_password):
                        st.success("✅ Doğrulama kodu email adresinize gönderildi! Lütfen emailinizi kontrol edin.")
                        st.session_state.page = "verify"
                        time.sleep(2)
                        st.rerun()
                    else:
                        st.error("❌ Email gönderilemedi! Gmail App Password kullandığınızdan emin olun.")
                else:
                    st.error("❌ Doğrulama kodu bulunamadı!")
            else:
                st.warning("⚠️ Lütfen email ve App Password girin!")
    
    # Email Doğrulama
    if st.session_state.page == "verify":
        st.divider()
        st.subheader("📧 Email Doğrulama")
        st.info(f"Emailinize ({st.session_state.temp_email}) gönderilen 6 haneli doğrulama kodunu girin")
        
        verify_code = st.text_input("Doğrulama Kodu", max_chars=6, key="verify_code")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("✅ Doğrula", use_container_width=True):
                if verify_code:
                    # Doğrulama kodunu kontrol et
                    code_record = cursor.execute(
                        """SELECT * FROM email_verification_codes 
                           WHERE user_id = ? AND code = ? AND is_used = 0 
                           ORDER BY created_at DESC LIMIT 1""",
                        (st.session_state.temp_user_id, verify_code)
                    ).fetchone()
                    
                    if code_record:
                        # Kodun süresini kontrol et
                        expires_at = datetime.datetime.fromisoformat(code_record[4])
                        if datetime.datetime.now() > expires_at:
                            st.error("❌ Doğrulama kodu süresi dolmuş! Lütfen 'Yeniden Gönder' butonuna basın.")
                        else:
                            # Kullanıcıyı doğrula
                            cursor.execute("UPDATE users SET is_verified = 1 WHERE id = ?", (st.session_state.temp_user_id,))
                            cursor.execute("UPDATE email_verification_codes SET is_used = 1 WHERE id = ?", (code_record[0],))
                            conn.commit()
                            
                            st.success("✅ Email doğrulandı! Şimdi giriş yapabilirsiniz.")
                            st.session_state.page = "login"
                            time.sleep(2)
                            st.rerun()
                    else:
                        st.error("❌ Geçersiz doğrulama kodu!")
                else:
                    st.warning("⚠️ Doğrulama kodunu girin!")
        
        with col2:
            if st.button("🔄 Yeniden Gönder", use_container_width=True):
                # Yeni doğrulama kodu oluştur
                new_code = dogrulama_kodu_olustur()
                expires_at = (datetime.datetime.now() + datetime.timedelta(minutes=30)).isoformat()
                cursor.execute(
                    "INSERT INTO email_verification_codes (user_id, code, expires_at) VALUES (?, ?, ?)",
                    (st.session_state.temp_user_id, new_code, expires_at)
                )
                conn.commit()
                
                # Gönderme sayfasına yönlendir
                st.session_state.page = "send_verification"
                st.info("📧 Yeni doğrulama kodu oluşturuldu. Email gönderme sayfasına yönlendiriliyorsunuz...")
                time.sleep(1)
                st.rerun()
    
    # 🔑 ŞİFRE SIFIRLAMA SAYFASI
    if st.session_state.page == "forgot_password":
        st.divider()
        st.subheader("🔑 Şifremi Unuttum")
        st.info("Email adresinizi girin, size şifre sıfırlama kodu gönderelim.")
        
        reset_email = st.text_input("Email Adresiniz", key="reset_email")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("📧 Kod Gönder", use_container_width=True):
                if reset_email:
                    # Kullanıcı var mı kontrol et
                    user = cursor.execute("SELECT id, email, is_verified FROM users WHERE email = ?", (reset_email,)).fetchone()
                    if user:
                        if user[2] == 0:  # is_verified
                            st.error("❌ Bu hesap henüz doğrulanmamış! Önce email doğrulaması yapmalısınız.")
                        else:
                            # Şifre sıfırlama kodu oluştur (doğrulama kodu tablosunu kullan)
                            reset_code = dogrulama_kodu_olustur()
                            expires_at = (datetime.datetime.now() + datetime.timedelta(minutes=30)).isoformat()
                            cursor.execute(
                                "INSERT INTO email_verification_codes (user_id, code, expires_at) VALUES (?, ?, ?)",
                                (user[0], reset_code, expires_at)
                            )
                            conn.commit()
                            
                            # Temp bilgileri kaydet
                            st.session_state.temp_user_id = user[0]
                            st.session_state.temp_email = user[1]
                            st.session_state.page = "send_password_reset"
                            st.rerun()
                    else:
                        st.error("❌ Bu email ile kayıtlı kullanıcı bulunamadı!")
                else:
                    st.warning("⚠️ Email adresinizi girin!")
        
        with col2:
            if st.button("◀️ Geri Dön", use_container_width=True):
                st.session_state.page = "login"
                st.rerun()
    
    # 📧 ŞİFRE SIFIRLAMA KODU GÖNDERME
    if st.session_state.page == "send_password_reset":
        st.divider()
        st.subheader("📧 Şifre Sıfırlama Kodu Gönderimi")
        st.info(f"Email adresinize ({st.session_state.temp_email}) şifre sıfırlama kodu göndereceğiz.")
        
        st.write("**Email göndermek için bir Gmail adresi ve App Password girin:**")
        st.caption("Gmail App Password nasıl alınır: Google Hesabı → Güvenlik → 2 Adımlı Doğrulama → Uygulama şifreleri")
        
        sender_email = st.text_input("Gönderen Email (Gmail)", key="sender_email_reset", 
                                     placeholder="ornek@gmail.com")
        sender_password = st.text_input("Gmail App Password", type="password", key="sender_password_reset", 
                                       help="Gmail App Password kullanın (normal şifre ÇALIŞMAZ)")
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("📧 Kodu Gönder", use_container_width=True):
                if sender_email and sender_password:
                    # Şifre sıfırlama kodunu al
                    code_record = cursor.execute(
                        """SELECT code FROM email_verification_codes 
                           WHERE user_id = ? AND is_used = 0 
                           ORDER BY created_at DESC LIMIT 1""",
                        (st.session_state.temp_user_id,)
                    ).fetchone()
                    
                    if code_record:
                        reset_code = code_record[0]
                        email_mesaj = f"""
                        <h2>🔑 Şifre Sıfırlama</h2>
                        <p>Fiyat Takip Botu için şifre sıfırlama talebinde bulundunuz.</p>
                        <p>Şifre sıfırlama kodunuz: <strong style="font-size: 24px; color: #FF5722;">{reset_code}</strong></p>
                        <p>Bu kod 30 dakika geçerlidir.</p>
                        <p>Eğer bu talebi siz yapmadıysanız, bu emaili görmezden gelin.</p>
                        """
                        if email_gonder(st.session_state.temp_email, "Fiyat Takip Botu - Şifre Sıfırlama", email_mesaj, sender_email, sender_password):
                            st.success("✅ Şifre sıfırlama kodu email adresinize gönderildi!")
                            st.session_state.page = "reset_password_verify"
                            time.sleep(2)
                            st.rerun()
                        else:
                            st.error("❌ Email gönderilemedi! Gmail App Password kullandığınızdan emin olun.")
                    else:
                        st.error("❌ Sıfırlama kodu bulunamadı!")
                else:
                    st.warning("⚠️ Lütfen email ve App Password girin!")
        
        with col2:
            if st.button("◀️ Geri Dön", use_container_width=True):
                st.session_state.page = "login"
                st.rerun()
    
    # ✅ ŞİFRE SIFIRLAMA KOD DOĞRULAMA VE YENİ ŞİFRE
    if st.session_state.page == "reset_password_verify":
        st.divider()
        st.subheader("🔑 Yeni Şifre Belirleme")
        st.info(f"Emailinize ({st.session_state.temp_email}) gönderilen 6 haneli kodu girin ve yeni şifrenizi belirleyin")
        
        verify_code = st.text_input("Doğrulama Kodu", max_chars=6, key="reset_verify_code")
        new_password = st.text_input("Yeni Şifre (6-50 karakter)", type="password", key="new_password", max_chars=50)
        new_password2 = st.text_input("Yeni Şifre Tekrar", type="password", key="new_password2", max_chars=50)
        
        col1, col2 = st.columns(2)
        with col1:
            if st.button("✅ Şifremi Değiştir", use_container_width=True):
                if verify_code and new_password and new_password2:
                    if new_password != new_password2:
                        st.error("❌ Şifreler eşleşmiyor!")
                    elif len(new_password) < 6:
                        st.error("❌ Şifre en az 6 karakter olmalı!")
                    else:
                        # Doğrulama kodunu kontrol et
                        code_record = cursor.execute(
                            """SELECT * FROM email_verification_codes 
                               WHERE user_id = ? AND code = ? AND is_used = 0 
                               ORDER BY created_at DESC LIMIT 1""",
                            (st.session_state.temp_user_id, verify_code)
                        ).fetchone()
                        
                        if code_record:
                            # Kodun süresini kontrol et
                            expires_at = datetime.datetime.fromisoformat(code_record[4])
                            if datetime.datetime.now() > expires_at:
                                st.error("❌ Kod süresi dolmuş! Lütfen tekrar deneyin.")
                            else:
                                # Şifreyi güncelle
                                new_password_hash = hash_sifre(new_password)
                                cursor.execute("UPDATE users SET password_hash = ? WHERE id = ?", 
                                             (new_password_hash, st.session_state.temp_user_id))
                                cursor.execute("UPDATE email_verification_codes SET is_used = 1 WHERE id = ?", 
                                             (code_record[0],))
                                conn.commit()
                                
                                st.success("✅ Şifreniz başarıyla değiştirildi! Şimdi giriş yapabilirsiniz.")
                                st.session_state.page = "login"
                                time.sleep(2)
                                st.rerun()
                        else:
                            st.error("❌ Geçersiz doğrulama kodu!")
                else:
                    st.warning("⚠️ Lütfen tüm alanları doldurun!")
        
        with col2:
            if st.button("🔄 Yeni Kod Gönder", use_container_width=True):
                # Yeni kod oluştur
                new_code = dogrulama_kodu_olustur()
                expires_at = (datetime.datetime.now() + datetime.timedelta(minutes=30)).isoformat()
                cursor.execute(
                    "INSERT INTO email_verification_codes (user_id, code, expires_at) VALUES (?, ?, ?)",
                    (st.session_state.temp_user_id, new_code, expires_at)
                )
                conn.commit()
                
                st.session_state.page = "send_password_reset"
                st.info("📧 Yeni kod oluşturuldu. Email gönderme sayfasına yönlendiriliyorsunuz...")
                time.sleep(1)
                st.rerun()
    
    st.stop()

# 🏠 ANA SAYFA (Giriş yapmış kullanıcılar için)

# 📦 MIGRATION: Mevcut ürünleri admin kullanıcısına ata (sadece bir kez)
if st.session_state.is_admin:
    orphan_products = cursor.execute("SELECT COUNT(*) FROM urunler WHERE user_id IS NULL").fetchone()[0]
    if orphan_products > 0:
        cursor.execute("UPDATE urunler SET user_id = ? WHERE user_id IS NULL", (st.session_state.user_id,))
        conn.commit()
        st.success(f"✅ {orphan_products} adet eski ürün hesabınıza aktarıldı!")

st.title("🛍️ Fiyat Takip Botu")
st.caption(f"Hoş geldiniz, {st.session_state.user_email}!")

# Çıkış butonu
col1, col2 = st.columns([6, 1])
with col2:
    if st.button("🚪 Çıkış"):
        # Session token'ı deaktive et
        query_params = st.query_params
        if "session" in query_params:
            cursor.execute(
                "UPDATE session_tokens SET is_active = 0 WHERE token = ?",
                (query_params["session"],)
            )
            conn.commit()
            del st.query_params["session"]
        
        st.session_state.logged_in = False
        st.session_state.user_id = None
        st.session_state.user_email = None
        st.session_state.is_admin = False
        st.rerun()

# Admin Badge
if st.session_state.is_admin:
    st.info("👑 Yönetici olarak giriş yaptınız")

# Bildirim ayarları için varsayılan değerler (daha sonra sidebar'dan güncellenecek)
bildirim_ayarlari = {
    'email_aktif': False,
    'gonderen_email': None,
    'gonderen_sifre': None,
    'alici_emails': None,
    'telegram_aktif': False,
    'telegram_token': None,
    'telegram_chat_ids': None
}

# ➕ YENİ ÜRÜN EKLE FORMU (ÜSTTE)
st.header("➕ Yeni Ürün Ekle")
with st.form("urun_ekle_form"):
    isim = st.text_input("Ürün İsmi")
    url = st.text_input("Ürün URL'si")
    hedef_fiyat = st.number_input("Hedef Fiyat (₺)", min_value=0.0, step=1.0)
    stok_takip = st.checkbox("📦 Stok takibi yap (Stoğa girince bildir)", value=False)
    submitted = st.form_submit_button("Ekle")
    if submitted and isim and url and hedef_fiyat > 0:
        cursor.execute(
            "INSERT INTO urunler (user_id, isim, url, hedef_fiyat, stok_takip) VALUES (?, ?, ?, ?, ?)", 
            (st.session_state.user_id, isim, url, hedef_fiyat, 1 if stok_takip else 0)
        )
        conn.commit()
        st.success("✅ Ürün başarıyla eklendi!")
        st.balloons()
        time.sleep(0.5)
        st.rerun()

st.divider()

# 📋 ÜRÜN LİSTESİ (ALTTA)
st.header("📋 Ürünlerim")
urunler = cursor.execute("SELECT * FROM urunler WHERE user_id = ?", (st.session_state.user_id,)).fetchall()
if urunler:
    for urun in urunler:
        urun_id = urun[0]
        urun_isim = urun[1]
        urun_url = urun[2]
        hedef_fiyat = urun[3]
        stok_takip_aktif = urun[4] if len(urun) > 4 else 0
        son_stok = urun[5] if len(urun) > 5 else 1
        
        # Başlık için stok durumu ekle
        baslik = f"{urun_isim} - Hedef: {hedef_fiyat}₺"
        if stok_takip_aktif:
            stok_emoji = "✅" if son_stok else "❌"
            baslik += f" | 📦{stok_emoji}"
        
        col1, col2 = st.columns([4, 1])
        with col1:
            with st.expander(baslik):
                st.write("🔗 URL:", urun_url)
                if stok_takip_aktif:
                    stok_durum_text = "Stokta var" if son_stok else "Stokta yok"
                    st.write(f"📦 Stok Takibi: Aktif - {stok_durum_text}")
                col_a, col_b = st.columns(2)
                with col_a:
                    if st.button(f"Fiyat Kontrol Et", key=f"check_{urun_id}"):
                        with st.spinner("Fiyat kontrol ediliyor..."):
                            guncel_fiyat = fiyat_cek(urun_url)
                            if guncel_fiyat:
                                st.success(f"💰 Güncel Fiyat: {guncel_fiyat}₺")
                                if guncel_fiyat <= hedef_fiyat:
                                    st.snow()
                                    st.success(f"🎆 HEDEF FİYATA ULAŞILDI! Şimdi {guncel_fiyat}₺")
                                    
                                    # Bildirim gönder
                                    bildirim_mesajlari = bildirim_gonder(
                                        urun_isim, guncel_fiyat, hedef_fiyat, urun_url, bildirim_ayarlari
                                    )
                                    for msg in bildirim_mesajlari:
                                        st.info(msg)
                                else:
                                    st.info(f"📊 Hedef fiyata {guncel_fiyat - hedef_fiyat}₺ kaldı")
                            else:
                                st.error("Fiyat bulunamadı. URL'yi kontrol edin.")
                            
                            # Stok kontrolü de yap (eğer aktifse)
                            if stok_takip_aktif:
                                stokta_var = stok_kontrol(urun_url)
                                if stokta_var is not None:
                                    if stokta_var:
                                        st.success("📦 Stokta VAR ✅")
                                    else:
                                        st.warning("📦 Stokta YOK ❌")
                                    
                                    # Stok durumunu güncelle
                                    cursor.execute(
                                        "UPDATE urunler SET son_stok_durumu = ? WHERE id = ?",
                                        (1 if stokta_var else 0, urun_id)
                                    )
                                    conn.commit()
                with col_b:
                    if st.button(f"🔍 Debug", key=f"debug_{urun_id}"):
                        with st.spinner("Sayfa analiz ediliyor..."):
                            try:
                                headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
                                response = requests.get(urun_url, headers=headers, timeout=10)
                                soup = BeautifulSoup(response.text, "html.parser")
                                
                                # Fiyat içeren tüm elementleri bul
                                def has_price(text: str | None) -> bool:
                                    if text is None:
                                        return False
                                    text_str = str(text)
                                    return "TL" in text_str or "₺" in text_str
                                price_elements = soup.find_all(string=has_price)
                                if price_elements:
                                    st.write("Fiyat içeren elementler:")
                                    for elem in price_elements[:10]:
                                        parent_name = elem.parent.name if elem.parent else "None"
                                        parent_class = elem.parent.get('class') if elem.parent else []
                                        st.code(f"{elem.strip()} | Parent: {parent_name} | Class: {parent_class}")
                                else:
                                    st.warning("Fiyat içeren element bulunamadı")
                            except Exception as e:
                                st.error(f"Hata: {str(e)}")
        with col2:
            if st.button("🗑️", key=f"del_{urun_id}"):
                cursor.execute("DELETE FROM urunler WHERE id = ?", (urun_id,))
                conn.commit()
                st.rerun()
else:
    st.info("Henüz ürün eklenmemiş.")

# 👑 ADMIN PANELİ
if st.session_state.is_admin:
    st.divider()
    st.header("👑 Yönetici Paneli")
    
    admin_tab1, admin_tab2, admin_tab3 = st.tabs(["👥 Kullanıcılar", "📦 Tüm Ürünler", "🎟️ Davetiye Kodları"])
    
    with admin_tab1:
        st.subheader("Kayıtlı Kullanıcılar")
        users = cursor.execute("SELECT id, email, is_verified, is_admin, created_at, last_login FROM users ORDER BY created_at DESC").fetchall()
        
        if users:
            for user in users:
                with st.expander(f"{'👑' if user[3] else '👤'} {user[1]} {'✅' if user[2] else '❌'}"):
                    st.write(f"**ID:** {user[0]}")
                    st.write(f"**Email:** {user[1]}")
                    st.write(f"**Doğrulandı:** {'✅ Evet' if user[2] else '❌ Hayır'}")
                    st.write(f"**Yönetici:** {'👑 Evet' if user[3] else '👤 Hayır'}")
                    st.write(f"**Kayıt Tarihi:** {user[4]}")
                    st.write(f"**Son Giriş:** {user[5] if user[5] else 'Hiç giriş yapmadı'}")
                    
                    # Kullanıcının ürün sayısı
                    urun_sayisi = cursor.execute("SELECT COUNT(*) FROM urunler WHERE user_id = ?", (user[0],)).fetchone()[0]
                    st.write(f"**Ürün Sayısı:** {urun_sayisi}")
        else:
            st.info("Henüz kullanıcı yok")
    
    with admin_tab2:
        st.subheader("Tüm Kullanıcıların Ürünleri")
        tum_urunler = cursor.execute("""
            SELECT u.id, u.isim, u.hedef_fiyat, u.stok_takip, users.email 
            FROM urunler u 
            LEFT JOIN users ON u.user_id = users.id 
            ORDER BY users.email
        """).fetchall()
        
        if tum_urunler:
            for urun in tum_urunler:
                st.write(f"📦 **{urun[1]}** - Hedef: {urun[2]}₺ | Kullanıcı: {urun[4] if urun[4] else 'Bilinmiyor'}")
        else:
            st.info("Henüz ürün yok")
    
    with admin_tab3:
        st.subheader("🎟️ Davetiye Kodları Yönetimi")
        
        # Yeni davetiye kodu oluşturma formu
        with st.form("davetiye_kodu_olustur"):
            st.write("**Yeni Davetiye Kodu Oluştur:**")
            col1, col2 = st.columns(2)
            with col1:
                max_uses = st.number_input("Maksimum Kullanım Sayısı", min_value=1, max_value=1000, value=1, 
                                           help="Bu kod kaç kere kullanılabilir?")
            with col2:
                days_valid = st.number_input("Geçerlilik Süresi (Gün, 0=Sınırsız)", min_value=0, max_value=365, value=30,
                                             help="0 seçerseniz süre sınırı olmaz")
            
            if st.form_submit_button("🎟️ Davetiye Kodu Oluştur", use_container_width=True):
                new_code = davetiye_kodu_olustur()
                expires_at = None if days_valid == 0 else (datetime.datetime.now() + datetime.timedelta(days=days_valid)).isoformat()
                
                cursor.execute(
                    """INSERT INTO invitation_codes (code, created_by, max_uses, expires_at) 
                       VALUES (?, ?, ?, ?)""",
                    (new_code, st.session_state.user_id, max_uses, expires_at)
                )
                conn.commit()
                
                st.success(f"✅ Davetiye kodu oluşturuldu: **{new_code}**")
                st.info(f"📋 Bu kodu kopyalayıp davet etmek istediğiniz kişilere gönderin!")
        
        st.divider()
        
        # Aktif davetiye kodlarını listele
        st.subheader("Aktif Davetiye Kodları")
        invitations = cursor.execute("""
            SELECT id, code, max_uses, current_uses, created_at, expires_at, is_active
            FROM invitation_codes
            WHERE created_by = ?
            ORDER BY created_at DESC
        """, (st.session_state.user_id,)).fetchall()
        
        if invitations:
            for inv in invitations:
                inv_id, code, max_uses, current_uses, created_at, expires_at, is_active = inv
                
                # Durum kontrolü
                if not is_active:
                    status = "🔴 Devre Dışı"
                elif expires_at:
                    expires = datetime.datetime.fromisoformat(expires_at)
                    if datetime.datetime.now() > expires:
                        status = "⏰ Süresi Dolmuş"
                    elif current_uses >= max_uses:
                        status = "✅ Tamamlandı"
                    else:
                        status = "🟢 Aktif"
                elif current_uses >= max_uses:
                    status = "✅ Tamamlandı"
                else:
                    status = "🟢 Aktif"
                
                with st.expander(f"**{code}** - {status}"):
                    col1, col2 = st.columns([3, 1])
                    with col1:
                        st.write(f"**Kod:** `{code}`")
                        st.write(f"**Kullanım:** {current_uses}/{max_uses}")
                        st.write(f"**Oluşturulma:** {created_at}")
                        if expires_at:
                            st.write(f"**Son Geçerlilik:** {expires_at}")
                        else:
                            st.write(f"**Son Geçerlilik:** Sınırsız")
                    with col2:
                        if is_active and current_uses < max_uses:
                            if st.button("🔴 Devre Dışı Bırak", key=f"deactivate_{inv_id}"):
                                cursor.execute("UPDATE invitation_codes SET is_active = 0 WHERE id = ?", (inv_id,))
                                conn.commit()
                                st.rerun()
        else:
            st.info("Henüz davetiye kodu oluşturmadınız")

st.sidebar.info("""💡 **Desteklenen Siteler:**
- 🇹🇷 Trendyol
- 📦 Amazon.com.tr
- 🛒 Hepsiburada
- 🔢 N11
- 💻 Teknosa
- 🖥️ Vatan Bilgisayar
- 📺 MediaMarkt
- 📚 Idefix
- 📮 PTT AVM
- 🏪 PT.com.tr
- 🎮 Itopya
""")

st.sidebar.header("📬 Bildirim Ayarları")

# Email ayarları
email_aktif = st.sidebar.checkbox("📧 Email bildirimi aktif", value=False)
if email_aktif:
    gonderen_email = st.sidebar.text_input("Gönderici Email", placeholder="ornek@gmail.com")
    gonderen_sifre = st.sidebar.text_input("Email Şifresi (Uygulama Şifresi)", type="password", 
                                           help="Gmail için uygulama şifresi kullanın")
    alici_emails_text = st.sidebar.text_area(
        "Alıcı Email Adresleri (Her satıra bir adres)", 
        placeholder="alici1@gmail.com\nalici2@gmail.com\nalici3@gmail.com",
        help="Her satıra bir email adresi yazın"
    )
    alici_emails = [email.strip() for email in alici_emails_text.split('\n') if email.strip()]
else:
    gonderen_email = gonderen_sifre = alici_emails = None

# Telegram ayarları
telegram_aktif = st.sidebar.checkbox("📱 Telegram bildirimi aktif", value=False)
if telegram_aktif:
    telegram_token = st.sidebar.text_input("Telegram Bot Token", type="password",
                                           help="@BotFather'dan alın")
    telegram_chat_ids_text = st.sidebar.text_area(
        "Telegram Chat ID'leri (Her satıra bir ID)", 
        placeholder="123456789\n987654321",
        help="Her satıra bir Chat ID yazın (@userinfobot'tan alın)"
    )
    telegram_chat_ids = [chat_id.strip() for chat_id in telegram_chat_ids_text.split('\n') if chat_id.strip()]
else:
    telegram_token = telegram_chat_ids = None

# Bildirim ayarlarını kaydet
bildirim_ayarlari = {
    'email_aktif': email_aktif,
    'gonderen_email': gonderen_email,
    'gonderen_sifre': gonderen_sifre,
    'alici_emails': alici_emails,
    'telegram_aktif': telegram_aktif,
    'telegram_token': telegram_token,
    'telegram_chat_ids': telegram_chat_ids
}

st.sidebar.divider()

st.sidebar.header("⚙️ Otomatik Kontrol Ayarları")

# Session state ile otomatik kontrol durumunu yönet
if "otomatik_aktif" not in st.session_state:
    st.session_state.otomatik_aktif = False

col_baslat, col_durdur = st.sidebar.columns(2)
with col_baslat:
    if st.button("▶️ Başlat", use_container_width=True):
        st.session_state.otomatik_aktif = True
with col_durdur:
    if st.button("⏸️ Durdur", use_container_width=True):
        st.session_state.otomatik_aktif = False

if st.session_state.otomatik_aktif:
    kontrol_suresi = int(st.sidebar.number_input(
        "Kontrol süresi (saniye)", 
        min_value=10, 
        max_value=3600, 
        value=60,
        step=10,
        help="En az 10 saniye olmalıdır"
    ))
    
    st.sidebar.success("✅ Otomatik kontrol çalışıyor!")
    st.sidebar.info(f"⏰ Her {kontrol_suresi} saniyede bir kontrol edilecek")
    
    # Session state ile son kontrol zamanını takip et
    if "son_kontrol" not in st.session_state:
        st.session_state.son_kontrol = time.time()
    
    # Geçen süreyi hesapla
    gecen_sure = time.time() - st.session_state.son_kontrol
    
    if gecen_sure >= kontrol_suresi:
        st.session_state.son_kontrol = time.time()
        
        # Tüm ürünleri kontrol et
        st.info("🔄 Otomatik fiyat & stok kontrolü yapılıyor...")
        urunler_kontrol = cursor.execute("SELECT * FROM urunler").fetchall()
        
        hedef_ulasildi = []
        stok_girdi = []
        
        for urun in urunler_kontrol:
            urun_id = urun[0]
            urun_isim = urun[1]
            urun_url = urun[2]
            hedef_fiyat = urun[3]
            stok_takip_aktif = urun[4] if len(urun) > 4 else 0
            son_stok = urun[5] if len(urun) > 5 else 1
            
            # Fiyat kontrolü
            guncel_fiyat = fiyat_cek(urun_url)
            if guncel_fiyat and guncel_fiyat <= hedef_fiyat:
                hedef_ulasildi.append(f"🎉 {urun_isim}: {guncel_fiyat}₺ (Hedef: {hedef_fiyat}₺)")
                
                # Fiyat bildirimi gönder
                bildirim_mesajlari = bildirim_gonder(
                    urun_isim, guncel_fiyat, hedef_fiyat, urun_url, bildirim_ayarlari, "fiyat"
                )
                for msg in bildirim_mesajlari:
                    st.sidebar.write(msg)
            
            # Stok kontrolü (eğer aktifse)
            if stok_takip_aktif:
                stokta_var = stok_kontrol(urun_url)
                if stokta_var is not None:
                    # Eğer önceden stokta yoktu ve şimdi var ise
                    if son_stok == 0 and stokta_var == True:
                        stok_girdi.append(f"📦 {urun_isim}: Stoğa girdi!")
                        
                        # Stok bildirimi gönder
                        bildirim_mesajlari = bildirim_gonder(
                            urun_isim, 0, 0, urun_url, bildirim_ayarlari, "stok"
                        )
                        for msg in bildirim_mesajlari:
                            st.sidebar.write(msg)
                    
                    # Stok durumunu güncelle
                    cursor.execute(
                        "UPDATE urunler SET son_stok_durumu = ? WHERE id = ?",
                        (1 if stokta_var else 0, urun_id)
                    )
                    conn.commit()
        
        if hedef_ulasildi or stok_girdi:
            st.snow()
            if hedef_ulasildi:
                st.sidebar.success("✅ Hedef fiyata ulaşan ürünler:")
                for mesaj in hedef_ulasildi:
                    st.sidebar.write(mesaj)
            if stok_girdi:
                st.sidebar.success("✅ Stoğa giren ürünler:")
                for mesaj in stok_girdi:
                    st.sidebar.write(mesaj)
    else:
        kalan_sure = int(kontrol_suresi - gecen_sure)
        st.sidebar.write(f"⏳ Sonraki kontrol: {kalan_sure} saniye")
    
    # Sayfayı otomatik yenile
    time.sleep(1)
    st.rerun()
else:
    st.sidebar.success("Ürün URL'sini ekleyin ve fiyat takibine başlayın!")