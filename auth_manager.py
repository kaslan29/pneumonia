import base64
import io
from datetime import datetime, timedelta, timezone
import pandas as pd
import qrcode
import streamlit as st
from supabase import Client, ClientOptions, create_client

TR_TZ = timezone(timedelta(hours=3))

@st.cache_resource
def get_verifier_store() -> dict:
    return {}

@st.cache_data
def generate_qr_b64(target_url: str) -> str:
    qr = qrcode.QRCode(version=1, box_size=8, border=2)
    qr.add_data(target_url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#0F172A", back_color="#FFFFFF").get_image()
    buf = io.BytesIO()
    img.save(buf, format="PNG")

    return base64.b64encode(buf.getvalue()).decode("utf-8")

def get_authed_supabase() -> Client:
    client = create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_KEY"],
        options=ClientOptions(flow_type="pkce"),
    )
    access_token = st.session_state.get("sb_access_token")
    refresh_token = st.session_state.get("sb_refresh_token")
    if access_token and refresh_token:
        try:
            client.auth.set_session(access_token, refresh_token)
        except Exception:
            pass
    return client

def log_user_login(supabase: Client, user) -> None:
    if st.session_state.get("logged_this_session"):
        return
    meta = user.user_metadata or {}
    app_meta = user.app_metadata or {}
    full_name = meta.get("full_name") or meta.get("name") or user.email.split("@")[0]
    provider = app_meta.get("provider", "email")

    try:
        supabase.table("login_logs").insert({
            "user_id": user.id,
            "email": user.email,
            "full_name": full_name,
            "provider": provider,
            "login_at": datetime.now(TR_TZ).isoformat(),
        }).execute()
        st.session_state["logged_this_session"] = True
    except Exception as err:
        st.session_state["last_log_error"] = str(err)
def render_login_page(supabase: Client, logo_b64: str = "") -> None:
    st.markdown(
        '<style>'
        '.stApp{background-color:#F8FAFC;}'
        '.block-container{padding-top:1.4rem!important;max-width:860px!important;}'
        'header[data-testid="stHeader"],div[data-testid="stToolbar"],.stAppDeployButton,section[data-testid="stSidebar"]{display:none!important;}'
        '.auth-hero{background:linear-gradient(135deg,#0F172A 0%,#1E3A8A 65%,#2563EB 100%);color:#FFF;'
        'padding:0.95rem 1.35rem;border-radius:12px;box-shadow:0 4px 14px rgba(30,58,138,.18);'
        'margin-bottom:1.1rem;display:flex;align-items:center;gap:14px;}'
        '.google-social-btn{display:flex;align-items:center;justify-content:center;gap:10px;width:100%;'
        'background:#FFFFFF;color:#1E293B!important;text-decoration:none!important;font-weight:600;'
        'font-size:0.9rem;padding:0.62rem 1rem;border-radius:6px;border:1px solid #CBD5E1;'
        'box-shadow:0 1px 2px rgba(15,23,42,.05);transition:all .18s ease;margin-top:0.35rem;}'
        '.google-social-btn:hover{border-color:#2563EB;background:#F8FAFC;box-shadow:0 2px 6px rgba(37,99,235,.12);}'
        'div[data-testid="stForm"] button[kind="primary"]{background-color:#155EEF!important;border-color:#155EEF!important;border-radius:6px!important;font-weight:700!important;}'
        'div[data-testid="stForm"] button[kind="primary"]:hover{background-color:#0B46C4!important;}'
        '</style>',
        unsafe_allow_html=True,
    )

    logo_html = (
        f'<img src="data:image/png;base64,{logo_b64}" alt="Logo" '
        f'style="width:58px;height:58px;border-radius:50%;object-fit:cover;flex-shrink:0;">'
        if logo_b64
        else ""
    )

    st.markdown(
        f'<div class="auth-hero">{logo_html}'
        '<div>'
        '<div style="font-size:1.22rem;font-weight:700;line-height:1.2;">Akciğer Röntgeni Pnömoni Tespit Sistemi</div>'
        '<div style="font-size:0.8rem;color:#DBEAFE;margin-top:2px;">Klinik Ön Değerlendirme Prototipi — Güvenli Kullanıcı Girişi</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )

    oauth_res = supabase.auth.sign_in_with_oauth({
        "provider": "google",
        "options": {"redirect_to": st.secrets["APP_URL"]},
    })
    try:
        raw_store = getattr(supabase.auth._storage, "storage", {})
        for k, v in raw_store.items():
            if "verifier" in k and v:
                st.session_state["pkce_code_verifier"] = v
                get_verifier_store()["latest"] = v
                break
    except Exception:
        pass

    auth_mode = st.session_state.get("auth_mode", "login")

    with st.container(border=True):
        col_left, col_sep, col_right = st.columns([1.25, 0.06, 1.0], gap="medium")

        with col_left:
            if auth_mode == "login":
                st.markdown('<h3 style="text-align:center;margin:0 0 0.6rem 0;color:#0F172A;font-size:1.45rem;">Giriş yap</h3>', unsafe_allow_html=True)
                with st.form("email_login_form", border=False):
                    email = st.text_input("E-posta", placeholder="ornek@kurum.edu.tr")
                    password = st.text_input("Şifre", type="password", placeholder="••••••••••••")
                    c_rem, c_fgt = st.columns([1.1, 1.0])
                    with c_rem:
                        st.checkbox("Oturum açık kalsın", value=True)
                    with c_fgt:
                        forgot_clicked = st.form_submit_button("Şifremi unuttum", type="tertiary", use_container_width=True)

                    login_clicked = st.form_submit_button("E-posta ile giriş yap", type="primary", use_container_width=True)

                    if forgot_clicked:
                        if not email.strip():
                            st.warning("Şifre sıfırlama bağlantısı için önce E-posta kutusuna adresinizi yazın.")
                        else:
                            try:
                                supabase.auth.reset_password_email(email.strip(), {"redirect_to": st.secrets["APP_URL"]})
                                st.success("Şifre sıfırlama bağlantısı e-posta adresinize gönderildi.")
                            except Exception as err:
                                st.error(f"Sıfırlama e-postası gönderilemedi: {err}")

                    if login_clicked:
                        try:
                            res = supabase.auth.sign_in_with_password({"email": email.strip(), "password": password})
                            st.session_state["sb_user"] = res.user
                            if res.session:
                                st.session_state["sb_access_token"] = res.session.access_token
                                st.session_state["sb_refresh_token"] = res.session.refresh_token
                            log_user_login(supabase, res.user)
                            st.rerun()
                        except Exception:
                            st.error("E-posta veya şifre hatalı (ya da e-posta doğrulaması tamamlanmamış).")

                st.markdown(
                    f'<a class="google-social-btn" href="{oauth_res.url}" target="_self">'
                    '<span>🔵</span><span>Google ile giriş yap</span></a>',
                    unsafe_allow_html=True,
                )

                st.markdown(
                    '<div style="text-align:center;font-weight:700;color:#1E293B;font-size:0.95rem;margin:1.1rem 0 0.5rem 0;">Henüz hesabın yok mu?</div>',
                    unsafe_allow_html=True,
                )
                if st.button("Hesap aç", use_container_width=True, key="switch_to_signup"):
                    st.session_state["auth_mode"] = "signup"
                    st.rerun()

            else:
                st.markdown('<h3 style="text-align:center;margin:0 0 0.6rem 0;color:#0F172A;font-size:1.45rem;">Hesap aç</h3>', unsafe_allow_html=True)
                with st.form("email_signup_form", border=False):
                    new_name = st.text_input("Ad Soyad", placeholder="Dr. Ad Soyad")
                    new_email = st.text_input("E-posta", placeholder="ornek@gmail.com")
                    new_password = st.text_input("Şifre (En az 6 karakter)", type="password")
                    if st.form_submit_button("Hesap oluştur", type="primary", use_container_width=True):
                        if len(new_password) < 6:
                            st.warning("Şifreniz en az 6 karakter olmalıdır.")
                        else:
                            try:
                                res = supabase.auth.sign_up({
                                    "email": new_email.strip(),
                                    "password": new_password,
                                    "options": {"data": {"full_name": new_name.strip()}},
                                })
                                if res.session:
                                    st.session_state["sb_user"] = res.user
                                    st.session_state["sb_access_token"] = res.session.access_token
                                    st.session_state["sb_refresh_token"] = res.session.refresh_token
                                    log_user_login(supabase, res.user)
                                    st.rerun()
                                else:
                                    st.success("Hesabınız oluşturuldu! E-postanıza gelen onay bağlantısına tıkladıktan sonra giriş yapabilirsiniz.")
                            except Exception as err:
                                st.error(f"Kayıt sırasında hata oluştu: {err}")

                st.markdown(
                    '<div style="text-align:center;font-weight:700;color:#1E293B;font-size:0.95rem;margin:1.1rem 0 0.5rem 0;">Zaten hesabın var mı?</div>',
                    unsafe_allow_html=True,
                )
                if st.button("Giriş yap ekranına dön", use_container_width=True, key="switch_to_login"):
                    st.session_state["auth_mode"] = "login"
                    st.rerun()

        with col_sep:
            st.markdown('<div style="border-left:1px solid #E2E8F0;height:390px;margin:0 auto;"></div>', unsafe_allow_html=True)

        with col_right:
            qr_b64 = generate_qr_b64(st.secrets["APP_URL"])
            st.markdown(
                '<div style="display:flex;flex-direction:column;align-items:center;justify-content:center;height:390px;text-align:center;padding:0.5rem;">'
                f'<div style="border:1px solid #E2E8F0;border-radius:10px;padding:12px;background:#FFF;box-shadow:0 2px 8px rgba(15,23,42,.05);">'
                f'<img src="data:image/png;base64,{qr_b64}" width="165" height="165" alt="QR Code"></div>'
                '<div style="font-size:1.25rem;font-weight:700;color:#0F172A;margin-top:1.1rem;">QR ile hızlı erişim</div>'
                '<div style="font-size:0.86rem;color:#475569;margin-top:0.45rem;line-height:1.45;max-width:240px;">'
                'Telefonunuzun kamerasıyla QR kodu tarayarak mobil cihazınızdan hemen giriş yapın.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
def require_login(logo_b64: str = ""):
    supabase = get_authed_supabase()

    if "code" in st.query_params and "sb_user" not in st.session_state:
        try:
            verifier = st.session_state.get("pkce_code_verifier") or get_verifier_store().get("latest", "")
               
            params = {"auth_code": str(st.query_params["code"]), "code_verifier": str(verifier)}
            res = supabase.auth.exchange_code_for_session(params)  # type: ignore[arg-type]
           
            st.session_state["sb_user"] = res.user
            if res.session:
                st.session_state["sb_access_token"] = res.session.access_token
                st.session_state["sb_refresh_token"] = res.session.refresh_token
            st.query_params.clear()
            log_user_login(supabase, res.user)
            st.rerun()
        except Exception as err:
            st.query_params.clear()
            st.error(f"Google oturum doğrulaması başarısız oldu: {err}")

    if "sb_user" not in st.session_state:
        render_login_page(supabase, logo_b64)
        st.stop()

    return st.session_state["sb_user"]

def render_user_toolbar(user) -> None:
    st.markdown(
        '<style>'
        'header[data-testid="stHeader"],div[data-testid="stToolbar"],.stAppDeployButton{display:none!important;}'
        '</style>',
        unsafe_allow_html=True,
    )
    supabase = get_authed_supabase()
    is_admin = user.email in st.secrets.get("ADMIN_EMAILS", [])

    if is_admin:
        c_info, c_logs, c_out = st.columns([3.4, 1.1, 0.8], gap="small")
    else:
        c_info, c_out = st.columns([4.5, 0.8], gap="small")
        c_logs = None

    with c_info:
        role_badge = " | Yönetici" if is_admin else ""
        st.markdown(
            f'<div style="background:#EFF6FF;border:1px solid #BFDBFE;border-radius:8px;padding:6px 12px;'
            f'font-size:0.78rem;color:#1E3A8A;font-weight:600;">'
            f'👤 Aktif Kullanıcı: <strong>{user.email}</strong>{role_badge}</div>',
            unsafe_allow_html=True,
        )

    if is_admin and c_logs is not None:
        with c_logs:
            show_logs = st.toggle("📊 Giriş Logları", value=False, key="admin_logs_toggle")
    else:
        show_logs = False

    with c_out:
        if st.button("Çıkış Yap", use_container_width=True, key="logout_btn"):
            try:
                supabase.auth.sign_out()
            except Exception:
                pass
            st.session_state.clear()
            st.rerun()

    if is_admin and show_logs:
        with st.container(border=True):
            st.markdown("#### 📋 Sistem Kullanıcı ve Giriş Log Kayıtları")
            if st.session_state.get("last_log_error"):
                st.warning(f"Log yazma uyarısı: {st.session_state['last_log_error']}")
            try:
                logs = supabase.table("login_logs").select("*").order("login_at", desc=True).limit(500).execute()
                df_logs = pd.DataFrame(logs.data)
                if df_logs.empty:
                    st.info("Henüz kaydedilmiş giriş logu bulunmuyor.")
                else:
                    df_logs["login_at"] = pd.to_datetime(df_logs["login_at"]).dt.tz_convert("Europe/Istanbul").dt.strftime("%d.%m.%Y %H:%M:%S")
                    df_view = df_logs[["email", "full_name", "provider", "login_at"]].rename(columns={
                        "email": "E-Posta",
                        "full_name": "Ad Soyad",
                        "provider": "Giriş Yöntemi",
                        "login_at": "Giriş Zamanı (TR)",
                    })
                    st.dataframe(df_view, use_container_width=True, hide_index=True)
                    st.download_button(
                        "📥 Log Kayıtlarını CSV Olarak İndir",
                        df_view.to_csv(index=False).encode("utf-8-sig"),
                        file_name="ktu_pneumonia_giris_loglari.csv",
                        mime="text/csv",
                    )
            except Exception as err:
                st.error(f"Log tablosu okunurken hata oluştu: {err}")
