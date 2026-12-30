# ============================================================
# app.py
# AKCİĞER RÖNTGENİ PNÖMONİ TESPİT SİSTEMİ (4 KARTLI ÜST BAR + 3 PANELLİ PACS/CAD)
# Çalıştırmak için: streamlit run app.py
# ============================================================

import base64
import io
import os
import sys
import time

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"
os.environ["TF_ENABLE_ONEDNN_OPTS"] = "0"

import cv2  # noqa: E402
import joblib  # noqa: E402
import numpy as np  # noqa: E402
import streamlit as st  # noqa: E402
from PIL import Image  # noqa: E402
from sklearn.ensemble import VotingClassifier  # noqa: E402
from sklearn.pipeline import Pipeline  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from config import BASE_DIR, IMG_SIZE, MODELS_DIR # config.py'deki BASE_DIR üzerinden \sunum\logo.png dosyasını okur

from auth_manager import render_user_toolbar, require_login
from auth_manager import render_comments_section, render_user_toolbar, require_login



THRESHOLD = 0.50  # İkili sınıflandırma için doğal ve sabit karar sınırı

@st.cache_resource
def preload_all_models():
    """Uygulama ilk başlatıldığında tüm modelleri terminalde raporlayarak RAM'e yükler."""
    t_start = time.time()
    print("\n" + "=" * 55, file=sys.stderr)
    print("PNÖMONİ TESPİT SİSTEMİ BAŞLATILIYOR...", file=sys.stderr)

    print("[1/5] Ensemble modeli yükleniyor (ensemble_soft_voting.pkl)...", file=sys.stderr)
    model: VotingClassifier = joblib.load(MODELS_DIR / "ensemble_soft_voting.pkl")

    print("[2/5] Ölçekleyici yükleniyor (scaler_ensemble.pkl)...", file=sys.stderr)
    scaler: StandardScaler = joblib.load(MODELS_DIR / "scaler_ensemble.pkl")

    print("[3/5] Röntgen doğrulayıcı yükleniyor (xray_gate.pkl)...", file=sys.stderr)
    gate_path = MODELS_DIR / "xray_gate.pkl"
    gate_model: Pipeline | None = joblib.load(gate_path) if gate_path.exists() else None
    if gate_model is None:
        print("       [UYARI] xray_gate.pkl bulunamadı, doğrulama devre dışı.", file=sys.stderr)

    print("[4/5] TensorFlow / Keras motoru hazırlanıyor...", file=sys.stderr)
    from keras.applications import DenseNet201
    from keras.applications.densenet import preprocess_input
    from keras.models import Model

    print("[5/5] DenseNet201 derin öznitelik çıkarıcı yükleniyor...", file=sys.stderr)
    base_model = DenseNet201(
        weights="imagenet",
        include_top=False,
        input_shape=(IMG_SIZE, IMG_SIZE, 3),
    )
    feature_extractor = Model(inputs=base_model.input, outputs=base_model.output)

    print(f"[HAZIR] Tüm modeller {time.time() - t_start:.2f} saniyede RAM'e yüklendi!", file=sys.stderr)
    print("=" * 55 + "\n", file=sys.stderr)
    return model, scaler, gate_model, feature_extractor, preprocess_input

MODEL, SCALER, GATE_MODEL, FEATURE_EXTRACTOR, PREPROCESS_FN = preload_all_models()


def inject_custom_css() -> None:
    """Kurumsal medikal arayüz stillerini, 4 kartlı üst kontrol barını ve PACS/CAD panellerini tanımlar."""
    st.markdown(
        '<style>'
        '.stApp{background-color:#F8FAFC;}'
        '.block-container{padding-top:0.85rem!important;padding-bottom:0.9rem!important;max-width:1460px!important;}'
        'header[data-testid="stHeader"]{background:transparent!important;height:1.1rem!important;}'
        '.stAppDeployButton,section[data-testid="stSidebar"],button[data-testid="collapsedControl"]{display:none!important;}'
        '.hero-banner{background:linear-gradient(135deg,#0F172A 0%,#1E3A8A 65%,#2563EB 100%);color:#FFF;padding:0.8rem 1.35rem;border-radius:12px;box-shadow:0 4px 14px rgba(30,58,138,.18);margin-bottom:0.75rem;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;}'
        '.hero-title{font-size:clamp(1.18rem,1.85vw,1.6rem);font-weight:700;margin:0;letter-spacing:-.01em;}'
        '.hero-sub{font-size:0.83rem;color:#DBEAFE;margin:0.12rem 0 0 0;}'
        '.hero-badge{background:rgba(255,255,255,.16);border:1px solid rgba(255,255,255,.32);padding:5px 12px;border-radius:20px;font-size:0.75rem;font-weight:600;color:#FFF;}'
        '.anim-card{background:linear-gradient(135deg,#0F172A 0%,#1E293B 100%);border:1px solid #334155;border-radius:10px;height:54px;padding:0 14px;display:flex;align-items:center;justify-content:space-between;box-shadow:0 2px 8px rgba(15,23,42,.12);overflow:hidden;}'
        '@keyframes pulseNode{0%,100%{opacity:.45;transform:scale(.95);}50%{opacity:1;transform:scale(1.08);}}'
        '@keyframes flowDash{to{stroke-dashoffset:-24;}}'
        '.net-node{animation:pulseNode 2.2s infinite ease-in-out;transform-origin:center;}'
        '.net-flow{stroke-dasharray:6 6;animation:flowDash 1.1s linear infinite;}'
        'div[data-testid="stHorizontalBlock"],div[data-testid="column"],div[data-testid="stElementContainer"],div[data-testid="stMarkdown"]{overflow:visible!important;}'
        '.dev-wrap{position:relative;width:100%;z-index:1000;}'
        '.dev-trigger{cursor:pointer;background:linear-gradient(135deg,#0F172A 0%,#1E3A8A 100%);border:1.5px solid #3B82F6;border-radius:10px;height:54px;padding:0 13px;display:flex;align-items:center;justify-content:space-between;box-shadow:0 3px 10px rgba(30,58,138,.2);transition:all .3s cubic-bezier(.16,1,.3,1);}'
        '.dev-wrap:hover .dev-trigger{border-color:#60A5FA;box-shadow:0 6px 18px rgba(37,99,235,.35);transform:translateY(-1px);}'
        '.dev-card{position:absolute;right:0;top:60px;width:290px;opacity:0;visibility:hidden;pointer-events:none;transform:translateY(-8px) scale(.96);transition:all .28s cubic-bezier(.16,1,.3,1);background:linear-gradient(155deg,#0B1120 0%,#172554 55%,#1E3A8A 100%);color:#FFF;border:1px solid #3B82F6;border-radius:12px;padding:13px 15px;box-shadow:0 16px 36px rgba(15,23,42,.42);z-index:9999;}'
        '.dev-wrap:hover .dev-card{opacity:1;visibility:visible;pointer-events:auto;transform:translateY(0) scale(1);}'
        'div[data-testid="stFileUploader"]{margin-top:0px!important;}'
        'div[data-testid="stFileUploader"] label{display:none!important;}'
        'div[data-testid="stFileUploader"] section{padding:0 14px!important;background:linear-gradient(135deg,#0F172A 0%,#1E3A8A 100%)!important;border:1.5px solid #3B82F6!important;border-radius:10px!important;height:54px!important;min-height:54px!important;max-height:54px!important;display:flex!important;flex-direction:row!important;align-items:center!important;justify-content:flex-start!important;gap:12px!important;cursor:pointer!important;box-shadow:0 3px 10px rgba(30,58,138,.2)!important;transition:all .25s ease!important;overflow:hidden!important;}'
        'div[data-testid="stFileUploader"] section:hover{border-color:#60A5FA!important;box-shadow:0 6px 18px rgba(37,99,235,.35)!important;transform:translateY(-1px)!important;}'
        'div[data-testid="stFileUploader"] section::before{content:"";width:30px;height:30px;border-radius:50%;background-color:#2563EB;background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxNiIgaGVpZ2h0PSIxNiIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9IiNGRkZGRkYiIHN0cm9rZS13aWR0aD0iMi41IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiPjxwYXRoIGQ9Ik0yMSAxNXY0YTIgMiAwIDAgMS0yIDJINWEyIDIgMCAwIDEtMi0ydi00Ii8+PHBvbHlsaW5lIHBvaW50cz0iMTcgOCAxMiAzIDcgOCIvPjxsaW5lIHgxPSIxMiIgeTE9IjMiIHgyPSIxMiIgeTI9IjE1Ii8+PC9zdmc+");background-repeat:no-repeat;background-position:center;background-size:16px 16px;border:1px solid #60A5FA;box-shadow:0 0 10px rgba(56,189,248,.45);flex-shrink:0;}'
        'div[data-testid="stFileUploader"] section > *{display:none!important;}'
        'div[data-testid="stFileUploader"] section > div{display:flex!important;flex-direction:column!important;align-items:flex-start!important;justify-content:center!important;margin:0!important;padding:0!important;line-height:1.25!important;}'
        'div[data-testid="stFileUploader"] section > div *{display:none!important;}'
        'div[data-testid="stFileUploader"] section > div::before{content:"Röntgen Görüntüsü Yükleyiniz";font-size:0.77rem;font-weight:800;color:#FFFFFF;letter-spacing:.01em;}'
        'div[data-testid="stFileUploader"] section > div::after{content:"JPG, JPEG, PNG dosyaları";font-size:0.64rem;font-weight:500;color:rgba(191,219,254,0.72);margin-top:2px;}'
        'div[data-testid="stFileUploader"]:has(section + div) section::before{background-color:#059669;background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxNiIgaGVpZ2h0PSIxNiIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9IiNGRkZGRkYiIHN0cm9rZS13aWR0aD0iMi44IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiPjxwb2x5bGluZSBwb2ludHM9IjIwIDYgOSAxNyA0IDEyIi8+PC9zdmc+");border-color:#34D399;box-shadow:0 0 10px rgba(16,185,129,.5);}'
        'div[data-testid="stFileUploader"]:has(section + div) section > div::before{content:"Görüntü Yüklendi (Değiştir)";color:#A7F3D0;}'
        'div[data-testid="stFileUploader"] section + div{display:none!important;}'
        
        'div[data-testid="stButton"] button[kind="primary"]{background:linear-gradient(135deg,#0F172A 0%,#1E3A8A 100%)!important;border:1.5px solid #3B82F6!important;color:#FFFFFF!important;font-weight:800!important;font-size:0.86rem!important;border-radius:10px!important;height:54px!important;min-height:54px!important;padding:0 14px!important;display:flex!important;align-items:center!important;justify-content:flex-start!important;gap:12px!important;box-shadow:0 3px 10px rgba(30,58,138,.2)!important;transition:all .25s ease!important;}'
        'div[data-testid="stButton"] button[kind="primary"]::before{content:"";width:30px;height:30px;border-radius:50%;background-color:#2563EB;background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHdpZHRoPSIxNyIgaGVpZ2h0PSIxNyIgdmlld0JveD0iMCAwIDI0IDI0IiBmaWxsPSJub25lIiBzdHJva2U9IiNGRkZGRkYiIHN0cm9rZS13aWR0aD0iMi44IiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiPjxjaXJjbGUgY3g9IjEwLjUiIGN5PSIxMC41IiByPSI2LjUiLz48bGluZSB4MT0iMjEiIHkxPSIyMSIgeDI9IjE1LjUiIHkyPSIxNS41Ii8+PGxpbmUgeDE9IjgiIHkxPSIxMC41IiB4Mj0iMTMiIHkyPSIxMC41Ii8+PGxpbmUgeDE9IjEwLjUiIHkxPSI4IiB4Mj0iMTAuNSIgeTI9IjEzIi8+PC9zdmc+");background-repeat:no-repeat;background-position:center;background-size:17px 17px;border:1px solid #60A5FA;box-shadow:0 0 10px rgba(56,189,248,.45);flex-shrink:0;}'
        'div[data-testid="stButton"] button[kind="primary"] *{text-align:left!important;justify-content:flex-start!important;margin:0!important;padding:0!important;flex:0 1 auto!important;}'
        'div[data-testid="stButton"] button[kind="primary"]:hover{border-color:#60A5FA!important;box-shadow:0 6px 18px rgba(37,99,235,.35)!important;transform:translateY(-1px)!important;}'
        'div[data-testid="stButton"] button[kind="primary"]:disabled{background:#CBD5E1!important;border-color:#94A3B8!important;color:#64748B!important;box-shadow:none!important;}'

        
        '.panel-header{font-size:0.93rem;font-weight:700;color:#0F172A;border-bottom:2px solid #E2E8F0;padding-bottom:0.35rem;margin-bottom:0.65rem;display:flex;justify-content:space-between;align-items:center;}'
        '.pacs-frame{background:#090D16;border:1px solid #1E293B;border-radius:10px;height:285px;width:100%;display:flex;align-items:center;justify-content:center;overflow:hidden;margin-bottom:0.4rem;}'
        '.pacs-frame img{max-height:281px;max-width:100%;width:auto;height:auto;object-fit:contain;border-radius:6px;}'
        '.diag-card{border-radius:10px;padding:0.8rem 0.95rem;margin-bottom:0.7rem;border-left:6px solid;}'
        '.diag-normal{background:#F0FDF4;border-color:#16A34A;}'
        '.diag-pneu{background:#FEF2F2;border-color:#DC2626;}'
        '.diag-label{font-size:0.67rem;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:#64748B;}'
        '.diag-value{font-size:1.2rem;font-weight:800;margin:0.12rem 0 0.18rem 0;line-height:1.2;}'
        '.diag-desc{font-size:0.8rem;color:#334155;margin:0;line-height:1.38;}'
        '.kpi-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:0.7rem;}'
        '.kpi-box{background:#FFFFFF;border:1px solid #E2E8F0;border-radius:8px;padding:0.5rem 0.35rem;text-align:center;box-shadow:0 1px 3px rgba(0,0,0,.03);}'
        '.kpi-lbl{font-size:0.65rem;font-weight:700;color:#64748B;text-transform:uppercase;}'
        '.kpi-val{font-size:1.1rem;font-weight:800;color:#0F172A;margin-top:2px;}'
        '.prog-wrap{background:#E2E8F0;border-radius:6px;height:9px;width:100%;overflow:hidden;margin-top:4px;}'
        '.prog-fill{height:100%;border-radius:6px;}'
        '.consensus-strip{margin-top:0.75rem;background:#FFFFFF;border:1px solid #E2E8F0;border-radius:8px;padding:0.5rem 0.7rem;display:flex;justify-content:space-between;align-items:center;font-size:0.76rem;color:#334155;}'
        '.sub-card{background:#FFFFFF;border:1px solid #E2E8F0;border-radius:10px;padding:0.6rem 0.75rem;box-shadow:0 1px 4px rgba(0,0,0,.03);}'
        '.sub-table{width:100%;border-collapse:collapse;font-size:0.79rem;}'
        '.sub-table th{background:#F8FAFC;color:#475569;font-weight:700;text-align:left;padding:7px 5px;border-bottom:1px solid #E2E8F0;}'
        '.sub-table td{padding:8px 5px;border-bottom:1px solid #F1F5F9;vertical-align:middle;}'
        '.sub-table tr:last-child td{border-bottom:none;}'
        '.badge-pill{display:inline-block;padding:2px 8px;border-radius:12px;font-size:0.68rem;font-weight:700;color:#FFF;}'
        '.badge-red{background:#DC2626;}'
        '.badge-green{background:#16A34A;}'
        '.badge-gray{background:#F1F5F9;color:#475569;border:1px solid #CBD5E1;}'
        '.footer-note{font-size:0.77rem;color:#475569;background:#FFFFFF;border:1px solid #E2E8F0;border-left:4px solid #1E3A8A;padding:0.6rem 0.9rem;border-radius:8px;margin-top:0.75rem;}'
        '</style>',
        unsafe_allow_html=True,
    )

# BANNER YÜKLEME
@st.cache_data
def load_banner_logo_b64() -> str:
    """logo/logo.png dosyasını base64 string olarak döndürür."""
    logo_path = BASE_DIR / "logo" / "logo.png"
    if logo_path.exists():
        return base64.b64encode(logo_path.read_bytes()).decode("utf-8")
    return ""

# ------------------------------------------------------------
# 3. YARDIMCI FONKSİYONLAR (PACS GÖRÜNTÜ KUTUSU & GRAD-CAM)
# ------------------------------------------------------------
def render_pacs_image(img_np: np.ndarray, caption_text: str) -> None:
    """Görüntüyü sabit 285px yüksekliğinde siyah medikal çerçeve içinde orantılı gösterir."""
    pil_img = Image.fromarray(img_np)
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    b64_img = base64.b64encode(buf.getvalue()).decode("utf-8")
    st.markdown(
        f'<div class="pacs-frame"><img src="data:image/png;base64,{b64_img}" alt="X-Ray"></div>'
        f'<div style="font-size:0.73rem;color:#64748B;margin-bottom:0.35rem;">{caption_text}</div>',
        unsafe_allow_html=True,
    )

def generate_weighted_cam(
    conv_outputs: np.ndarray,
    orig_img_rgb: np.ndarray,
    ensemble_model: VotingClassifier,
    scaler_obj: StandardScaler,
    pneu_prob: float = 1.0,  # <-- YENİ PARAMETRE
    alpha: float = 0.45,
) -> tuple[np.ndarray, np.ndarray]:
    """Son evrişim haritasını Logistic Regression ağırlıkları ve pnömoni olasılığıyla ölçekleyerek CAM üretir."""
    fmap = conv_outputs[0]

    if "logreg" in ensemble_model.named_estimators_ and scaler_obj.scale_ is not None:
        logreg = ensemble_model.named_estimators_["logreg"]
        weights = logreg.coef_[0] / (scaler_obj.scale_ + 1e-8)
    else:
        weights = np.mean(fmap, axis=(0, 1))

    cam = np.dot(fmap, weights)
    cam = np.maximum(cam, 0)

    if np.max(cam) > 0:
        cam = cam / np.max(cam)
    else:
        cam = np.mean(fmap, axis=-1)
        cam = np.maximum(cam, 0)
        if np.max(cam) > 0:
            cam = cam / np.max(cam)

    # <-- YENİ EKLENEN SATIR: Isı haritası şiddetini pnömoni olasılığıyla ölçekle -->
    cam = cam * float(np.clip(pneu_prob, 0.0, 1.0))

    h, w = orig_img_rgb.shape[:2]
    cam_resized = cv2.resize(cam, (w, h), interpolation=cv2.INTER_CUBIC)

    heatmap = (255 * cam_resized).astype(np.uint8)
    heatmap_colored = cv2.applyColorMap(heatmap, cv2.COLORMAP_JET)
    heatmap_colored = cv2.cvtColor(heatmap_colored, cv2.COLOR_BGR2RGB)

    # Sadece aktivasyonu 0.15'in üzerinde olan anlamlı bölgeleri röntgen üzerine bindir
    mask = np.clip((cam_resized - 0.15) / 0.85, 0.0, 1.0)[..., np.newaxis]
    effective_alpha = alpha * mask
    superimposed = (
        orig_img_rgb * (1.0 - effective_alpha) + heatmap_colored * effective_alpha
    ).astype(np.uint8)
    return superimposed, heatmap_colored


# ------------------------------------------------------------
# 4. GÖRÜNTÜ ANALİZ VE ÇIKARIM MOTORU
# ------------------------------------------------------------
def analyze_xray_image(
    orig_img_np: np.ndarray,
    show_cam: bool,
    cam_alpha: float,
) -> dict:
    """Röntgen görüntüsünden öznitelik çıkarır, topluluk olasılığını ve Grad-CAM haritasını üretir."""
    t0 = time.time()
    img = cv2.resize(orig_img_np, (IMG_SIZE, IMG_SIZE), interpolation=cv2.INTER_AREA)
    img_array = np.expand_dims(img, axis=0).astype(np.float32)
    img_array = PREPROCESS_FN(img_array)

    conv_features = FEATURE_EXTRACTOR.predict(img_array, verbose="0")
    pooled_features = np.mean(conv_features, axis=(1, 2)).astype(np.float32)
    features_scaled = SCALER.transform(pooled_features)    

    # --- YENİ EKLENEN KISIM: RÖNTGEN DOĞRULAMA KAPISI ---
    if GATE_MODEL is not None:
        gate_pred = int(GATE_MODEL.predict(features_scaled)[0])
        gate_score = float(GATE_MODEL.decision_function(features_scaled)[0])
        if gate_pred != 1:
            return {
                "is_valid": False,
                "gate_score": gate_score,
                "elapsed": time.time() - t0,
            }
    # ---------------------------------------------------

    pneu_idx = MODEL.classes_.tolist().index(1)
  
    prob = float(MODEL.predict_proba(features_scaled)[0, pneu_idx])

    cam_overlay = None
    if show_cam:
        cam_overlay, _ = generate_weighted_cam(
            conv_features, orig_img_np, MODEL, SCALER, pneu_prob=prob, alpha=cam_alpha
        )

    model_meta = {
        "logreg": ("Logistic Regression", "3x"),
        "svm": ("SVM (RBF)", "1x"),
        "xgb": ("XGBoost", "1x"),
        "mlp": ("High-Cap MLP", "3x"),
    }
    sub_results = []
    for name, est in MODEL.named_estimators_.items():
        sub_prob = float(est.predict_proba(features_scaled)[0, pneu_idx])
        label_tr, weight_tr = model_meta.get(name, (name, "-"))
        sub_results.append({
            "model": label_tr,
            "weight": weight_tr,
            "prob": sub_prob * 100,
            "is_pneu": sub_prob >= THRESHOLD,
        })

    return {
        "is_valid": True,
        "prob": prob,
        "cam_overlay": cam_overlay,
        "sub_results": sub_results,
        "elapsed": time.time() - t0,
    }

# ------------------------------------------------------------
# 5. ORTA VE SAĞ PANEL RENDER FONKSİYONLARI
# ------------------------------------------------------------
def render_center_panel(result: dict, file_name: str) -> None:
    """Orta panelde topluluk ön değerlendirme sonucunu, KPI kartlarını ve dosya bilgisi kartını gösterir."""
    prob = result["prob"]
    is_pneumonia = prob >= THRESHOLD
    card_cls = "diag-pneu" if is_pneumonia else "diag-normal"
    title_color = "#B91C1C" if is_pneumonia else "#15803D"
    bar_color = "#DC2626" if is_pneumonia else "#16A34A"
    diagnosis = "PNEUMONIA (Pnömoni Bulgusu)" if is_pneumonia else "NORMAL (Bulgu Saptanmadı)"
    desc_text = (
        "Model, akciğer parankiminde pnömoni ile uyumlu radyografik bulgular öngörmektedir."
        if is_pneumonia
        else "Model, görüntüde pnömoni lehine anlamlı bir radyografik bulgu öngörmemektedir."
    )
    confidence = (prob if is_pneumonia else (1 - prob)) * 100
    prob_pct = prob * 100

    agree_count = sum(1 for item in result["sub_results"] if item["is_pneu"] == is_pneumonia)
    total_models = len(result["sub_results"])

    html_center = (
        f'<div class="diag-card {card_cls}">'
        f'<div class="diag-label">Öngörülen Sınıf</div>'
        f'<div class="diag-value" style="color:{title_color};">{diagnosis}</div>'
        f'<p class="diag-desc">{desc_text}</p>'
        f'</div>'
        f'<div class="kpi-grid">'
        f'<div class="kpi-box"><div class="kpi-lbl">Model Güveni</div><div class="kpi-val">%{confidence:.2f}</div></div>'
        f'<div class="kpi-box"><div class="kpi-lbl">Pnömoni Olasılığı</div><div class="kpi-val">%{prob_pct:.2f}</div></div>'
        f'<div class="kpi-box"><div class="kpi-lbl">Karar Sınırı</div><div class="kpi-val">{THRESHOLD:.2f}</div></div>'
        f'</div>'
        f'<div style="display:flex;justify-content:space-between;font-size:0.78rem;font-weight:600;color:#475569;">'
        f'<span>Topluluk Pnömoni Olasılık Skoru</span><span>%{prob_pct:.2f}</span>'
        f'</div>'
        f'<div class="prog-wrap"><div class="prog-fill" style="width:{min(max(prob_pct, 2.0), 100.0):.1f}%;background:{bar_color};"></div></div>'
        f'<div class="consensus-strip">'
        f'<span><strong>Topluluk Uyumu:</strong> {agree_count}/{total_models} Alt Model</span>'
        f'<span><strong>Çıkarım Süresi:</strong> {result["elapsed"]:.2f} sn</span>'
        f'</div>'
        f'<div style="margin-top:0.55rem;background:linear-gradient(135deg,#FFFFFF 0%,#EFF6FF 100%);border:1px solid #BFDBFE;border-left:4px solid #1E3A8A;border-radius:8px;padding:0.55rem 0.75rem;font-size:0.75rem;line-height:1.45;">'
        f'<div style="color:#475569;"><strong style="color:#1E3A8A;">Yükleme Kaynağı:</strong> Yerel Dosya Sistemi (Web Yükleyici)</div>'
        f'<div style="color:#0F172A;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;" title="{file_name}"><strong style="color:#1E3A8A;">Dosya Adı:</strong> {file_name}</div>'
        f'</div>'
    )
    st.markdown(html_center, unsafe_allow_html=True)


def render_right_panel(result: dict) -> None:
    """Sağ panelde 4 alt modelin bireysel olasılık dağılımını tablo olarak gösterir."""
    rows_html = ""
    for item in result["sub_results"]:
        badge_cls = "badge-red" if item["is_pneu"] else "badge-green"
        bar_col = "#DC2626" if item["is_pneu"] else "#16A34A"
        badge_txt = "PNEUMONIA" if item["is_pneu"] else "NORMAL"
        p_val = item["prob"]
        rows_html += (
            f'<tr>'
            f'<td style="font-weight:600;color:#0F172A;">{item["model"]}</td>'
            f'<td><span class="badge-pill badge-gray">{item["weight"]}</span></td>'
            f'<td style="width:34%;">'
            f'<div style="display:flex;align-items:center;gap:6px;">'
            f'<div class="prog-wrap" style="margin:0;height:6px;"><div class="prog-fill" style="width:{min(max(p_val, 3.0), 100.0):.1f}%;background:{bar_col};"></div></div>'
            f'<span style="font-weight:700;min-width:48px;text-align:right;">%{p_val:.2f}</span>'
            f'</div></td>'
            f'<td style="text-align:right;"><span class="badge-pill {badge_cls}">{badge_txt}</span></td>'
            f'</tr>'
        )

    html_right = (
        f'<div class="sub-card">'
        f'<table class="sub-table">'
        f'<thead><tr><th>Model</th><th>Oy</th><th>Olasılık</th><th style="text-align:right;">Öngörü</th></tr></thead>'
        f'<tbody>{rows_html}</tbody>'
        f'</table>'
        f'<div style="margin-top:0.65rem;padding-top:0.5rem;border-top:1px solid #F1F5F9;font-size:0.74rem;color:#64748B;line-height:1.4;">'
        f'<strong>Omurga &amp; Oylama:</strong> DenseNet201 (1920 öznitelik) + Ağırlıklı Soft Voting (LogReg &amp; MLP: 3x, SVM &amp; XGB: 1x)'
        f'</div>'
        f'</div>'
    )
    st.markdown(html_right, unsafe_allow_html=True)


# ------------------------------------------------------------
# 6. ANA UYGULAMA AKIŞI
# ------------------------------------------------------------
def main() -> None:
    st.set_page_config(
        page_title="Pnömoni Tespit Sistemi",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    

    logo_b64 = load_banner_logo_b64()
    current_user = require_login(logo_b64)

    inject_custom_css()
    render_user_toolbar(current_user)

    logo_html = (
        f'<img src="data:image/png;base64,{logo_b64}" alt="Logo" '
        f'style="width:72px;height:72px;border-radius:50%;object-fit:cover;flex-shrink:0;display:block;">'
        if logo_b64
        else ""
    )

    st.markdown(
        '<div class="hero-banner" style="padding:1px 1.35rem 1px 1px;">'
        '<div style="display:flex;align-items:center;gap:14px;">'
        f'{logo_html}'
        '<div>'
        '<div class="hero-title" style="line-height:1.2;">Akciğer Röntgeni Pnömoni Tespit Sistemi</div>'
        '<div class="hero-sub" style="line-height:1.25;">DenseNet201 Derin Özellik Çıkarımı &amp; Topluluk Öğrenmesi Tabanlı Ön Değerlendirme Prototipi</div>'
        '</div>'
        '</div>'
        '<div class="hero-badge">Sabit Karar Sınırı: 0.50 | CAD Ön Değerlendirme</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    up_col, btn_col, anim_col, dev_col = st.columns([1.65, 0.95, 1.75, 1.05], gap="small")
    with up_col:
        uploaded_file = st.file_uploader(
            "Röntgen Yükle",
            type=["jpg", "jpeg", "png"],
            label_visibility="collapsed",
        )
    with btn_col:
        analyze_btn = st.button(
            "Görüntüyü Analiz Et",
            type="primary",
            width="stretch",
            disabled=(uploaded_file is None),
        )
    with anim_col:
        st.markdown(
            '<div class="anim-card">'
            '<div style="line-height:1.2;">'
            '<div style="font-size:0.71rem;font-weight:700;color:#93C5FD;">DERİN ÖZNİTELİK &amp; ENSEMBLE</div>'
            '<div style="font-size:0.65rem;color:#CBD5E1;">DenseNet201 &rarr; 4\'lü Soft Voting</div>'
            '</div>'
            '<svg width="130" height="40" viewBox="0 0 165 42" fill="none">'
            '<line class="net-flow" x1="18" y1="10" x2="62" y2="21" stroke="#38BDF8" stroke-width="1.6"/>'
            '<line class="net-flow" x1="18" y1="32" x2="62" y2="21" stroke="#38BDF8" stroke-width="1.6"/>'
            '<line class="net-flow" x1="62" y1="21" x2="108" y2="9" stroke="#60A5FA" stroke-width="1.6"/>'
            '<line class="net-flow" x1="62" y1="21" x2="108" y2="21" stroke="#60A5FA" stroke-width="1.6"/>'
            '<line class="net-flow" x1="62" y1="21" x2="108" y2="33" stroke="#60A5FA" stroke-width="1.6"/>'
            '<line class="net-flow" x1="108" y1="9" x2="148" y2="21" stroke="#34D399" stroke-width="1.8"/>'
            '<line class="net-flow" x1="108" y1="21" x2="148" y2="21" stroke="#34D399" stroke-width="1.8"/>'
            '<line class="net-flow" x1="108" y1="33" x2="148" y2="21" stroke="#34D399" stroke-width="1.8"/>'
            '<circle class="net-node" cx="18" cy="10" r="4.5" fill="#38BDF8"/>'
            '<circle class="net-node" cx="18" cy="32" r="4.5" fill="#38BDF8" style="animation-delay:.4s;"/>'
            '<circle class="net-node" cx="62" cy="21" r="6" fill="#2563EB" stroke="#93C5FD" stroke-width="1.5" style="animation-delay:.7s;"/>'
            '<circle class="net-node" cx="108" cy="9" r="4" fill="#60A5FA" style="animation-delay:1s;"/>'
            '<circle class="net-node" cx="108" cy="21" r="4" fill="#60A5FA" style="animation-delay:1.2s;"/>'
            '<circle class="net-node" cx="108" cy="33" r="4" fill="#60A5FA" style="animation-delay:1.4s;"/>'
            '<circle class="net-node" cx="148" cy="21" r="6.5" fill="#10B981" stroke="#A7F3D0" stroke-width="1.5" style="animation-delay:1.6s;"/>'
            '</svg>'
            '</div>',
            unsafe_allow_html=True,
        )

    with dev_col:
        st.markdown(
            '<div class="dev-wrap">'
            '<div class="dev-trigger">'
            '<div style="line-height:1.2;">'
            '<div style="font-size:0.73rem;font-weight:800;color:#FFFFFF;letter-spacing:.02em;">Geliştirici Künyesi</div>'
            '<div style="font-size:0.64rem;color:#93C5FD;">Detay için üzerine geliniz &#10024;</div>'
            '</div>'
            '<span style="background:linear-gradient(135deg,#38BDF8,#2563EB);color:#FFF;border-radius:50%;width:27px;height:27px;display:flex;align-items:center;justify-content:center;font-size:0.76rem;font-weight:800;box-shadow:0 0 10px rgba(56,189,248,.55);">KA</span>'
            '</div>'
            '<div class="dev-card">'
            '<div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid rgba(147,197,253,.22);padding-bottom:6px;margin-bottom:7px;">'
            '<span style="font-size:0.64rem;text-transform:uppercase;letter-spacing:.08em;color:#38BDF8;font-weight:800;">Doktora Seminer Çalışması</span>'
            '<span style="background:rgba(56,189,248,.16);border:1px solid rgba(56,189,248,.4);color:#BAE6FD;font-size:0.62rem;font-weight:700;padding:1px 7px;border-radius:10px;">29.12.2026</span>'
            '</div>'
            '<div style="font-size:0.9rem;font-weight:800;color:#FFFFFF;letter-spacing:.01em;">Kemalettin ASLAN</div>'
            '<div style="font-size:0.71rem;color:#93C5FD;margin-bottom:7px;">Elektrik Elektronik Mühendisliği</div>'
            '<div style="background:rgba(15,23,42,.55);border-left:3px solid #38BDF8;border-radius:6px;padding:6px 8px;font-size:0.71rem;color:#E2E8F0;line-height:1.35;">'
            '<span style="color:#94A3B8;font-size:0.63rem;text-transform:uppercase;letter-spacing:.05em;display:block;">Danışman</span>'
            '<strong>Prof. Dr. Halil İbrahim OKUMUŞ</strong>'
            '</div>'
            '</div>'
            '</div>',
            unsafe_allow_html=True,
        )


    if uploaded_file is not None:
        image = Image.open(uploaded_file).convert("RGB")
        orig_img_np = np.array(image)
        file_cap = f"Dosya: {uploaded_file.name} | Çözünürlük: {image.size[0]}×{image.size[1]} px"

        col1, col2, col3 = st.columns([1.0, 1.05, 1.15], gap="medium")

        with col1:
            st.markdown('<div class="panel-header"><span>1. Radyografik Görüntüleme</span></div>', unsafe_allow_html=True)
            img_placeholder = st.empty()
            with img_placeholder.container():
                render_pacs_image(orig_img_np, file_cap)

            cam_controls_placeholder = st.empty()
            with cam_controls_placeholder.container():
                c_tog, c_lbl, c_sld = st.columns([0.95, 0.55, 1.0])
                with c_tog:
                    show_cam = st.toggle("Grad-CAM", value=True)
                with c_lbl:
                    st.markdown('<div style="font-size:0.78rem;color:#475569;padding-top:6px;text-align:right;">Opaklık:</div>', unsafe_allow_html=True)
                with c_sld:
                    cam_alpha = st.slider("Opaklık", 0.10, 0.80, 0.45, 0.05, disabled=not show_cam, label_visibility="collapsed")

        with col2:
            st.markdown('<div class="panel-header"><span>2. Sınıflandırma Ön Değerlendirme Raporu</span></div>', unsafe_allow_html=True)
            center_placeholder = st.empty()
            center_placeholder.info("Analizi başlatmak için üstteki 'Görüntüyü Analiz Et' butonuna basınız.")

        with col3:
            st.markdown('<div class="panel-header"><span>3. Alt Modellerin Bireysel Olasılık Dağılımı</span></div>', unsafe_allow_html=True)
            right_placeholder = st.empty()
            right_placeholder.info("Alt model olasılık dağılımı analiz sonrasında burada görüntülenecektir.")

        if analyze_btn:
            with st.spinner("Görüntü doğrulanıyor ve analiz ediliyor..."):
                result = analyze_xray_image(orig_img_np, show_cam, cam_alpha)

            if not result["is_valid"]:
                cam_controls_placeholder.empty()
                with center_placeholder.container():
                    st.markdown(
                        f'<div class="diag-card diag-pneu">'
                        f'<div class="diag-label">Görüntü Doğrulama Hatası</div>'
                        f'<div class="diag-value" style="color:#B91C1C;">HATALI GÖRÜNTÜ!<br>GÖĞÜS RÖNTGEN GÖRÜNTÜSÜ<br>YÜKLEYİNİZ. </div>'
                        f'<p class="diag-desc">Yüklenen dosya (<strong>{uploaded_file.name}</strong>) göğüs röntgeni formatı ile uyuşmamaktadır. '
                        f'Lütfen geçerli bir akciğer röntgeni yükleyiniz.</p>'
                        f'</div>'
                        f'<div class="consensus-strip">'
                        f'<span><strong>Doğrulama Skoru:</strong> {result["gate_score"]:.3f}</span>'
                        f'<span><strong>İşlem Süresi:</strong> {result["elapsed"]:.2f} sn</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                right_placeholder.warning("Görüntü röntgen doğrulamasından geçemediği için alt model analizi yapılmadı.")
            else:
                if show_cam and result["cam_overlay"] is not None:
                    with img_placeholder.container():
                        tab_cam, tab_orig = st.tabs(["Grad-CAM Haritası", "Orijinal Röntgen"])
                        with tab_cam:
                            render_pacs_image(result["cam_overlay"], "Kırmızı/Sarı bölgeler model öngörüsüne en çok etki eden alanlardır.")
                        with tab_orig:
                            render_pacs_image(orig_img_np, file_cap)

                with center_placeholder.container():
                    render_center_panel(result, uploaded_file.name)

                with right_placeholder.container():
                    render_right_panel(result)


    render_comments_section(current_user)

    st.markdown(
        '<div class="footer-note">'
        '<strong>Akademik Prototip Bildirimi:</strong> Bu uygulama üniversite seminer çalışması kapsamında geliştirilmiş deneysel bir ön değerlendirme prototipidir. '
        'Üretilen çıktılar yalnızca fikir verme amaçlı olup tıbbi tanı veya klinik karar niteliği taşımamaktadır; değerlendirmeler uzman hekim tarafından yapılmalıdır.'
        '</div>',        
        unsafe_allow_html=True,
    )

if __name__ == "__main__":
    from streamlit.runtime.scriptrunner import get_script_run_ctx

    if get_script_run_ctx() is None:
        from streamlit.web import bootstrap
        bootstrap.run(
            main_script_path=os.path.abspath(__file__),
            is_hello=False,
            args=[],
            flag_options={},
        )
    else:
        main()
