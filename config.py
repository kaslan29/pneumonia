# ============================================================
# config.py
# MERKEZİ DİZİN VE VERİTABANI YAPILANDIRMASI (C: / D: BAĞIMSIZ)
# ============================================================
import os
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"      # TensorFlow C++ INFO ve WARNING loglarını gizle
os.environ["TF_ENABLE_ONEDNN_OPTS"] = "0"     # oneDNN bilgilendirme mesajını kapat

from pathlib import Path  # noqa: E402
import psycopg2  # noqa: E402

# Bu dosyanın (config.py) bulunduğu klasörü otomatik kök dizin (chest_xray) yap
BASE_DIR = Path(__file__).resolve().parent

# Ana alt klasörler (Tüm çıktılar 'output' klasörü altında toplanır)
OUTPUT_DIR = BASE_DIR / "output"
MODELS_DIR = OUTPUT_DIR / "models"
PLOTS_DIR = OUTPUT_DIR / "plots"
SAMPLES_DIR = BASE_DIR / "chest_xray_samples"

# Klasörler yoksa otomatik oluştur
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)
PLOTS_DIR.mkdir(parents=True, exist_ok=True)

# Sık kullanılan dosya yolları
RAW_CSV = OUTPUT_DIR / "raw_file_list.csv"
CLEAN_CSV = OUTPUT_DIR / "clean_dataset.csv"
FEATURES_CSV = OUTPUT_DIR / "extracted_features.csv"

# Görüntü ve Model Sabitleri
IMG_SIZE = 224
RANDOM_SEED = 42

# PostgreSQL Veritabanı Ayarları
DB_CONFIG = dict(
    host="localhost",
    port="5432",
    dbname="chest_xray_db",
    user="postgres",
    password="12345"
)
DB_TABLE = "image_features"

def get_db_connection():
    """Tüm scriptler için tek merkezden tip-güvenli PostgreSQL bağlantısı döndürür."""
    return psycopg2.connect(
        host=DB_CONFIG["host"],
        port=DB_CONFIG["port"],
        dbname=DB_CONFIG["dbname"],
        user=DB_CONFIG["user"],
        password=DB_CONFIG["password"],
    )
