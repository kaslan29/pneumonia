from datetime import datetime, timedelta, timezone
import pandas as pd
import streamlit as st
from supabase import Client, ClientOptions, create_client

TR_TZ = timezone(timedelta(hours=3))

def get_authed_supabase() -> Client:
    """Aktif kullanıcı oturumu varsa access_token ile yetkilendirilmiş Supabase istemcisi döndürür."""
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
    """Her başarılı oturum açılışında Supabase login_logs tablosuna kayıt yazar."""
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
    """Kurumsal medikal temaya uyumlu Google + E-posta giriş ve kayıt ekranı."""
    st.markdown(
        '<style>'
        '.stApp{background-color:#F8FAFC;}'
        '.block-container{padding-top:1.4rem!important;max-width:720px!important;}'
        'header[data-testid="stHeader"],.stAppDeployButton,section[data-testid="stSidebar"]{display:none!important;}'
        '.auth-hero{background:linear-gradient(135deg,#0F172A 0%,#1E3A8A 65%,#2563EB 100%);color:#FFF;'
        'padding:1.1rem 1.4rem;border-radius:12px;box-shadow:0 4px 14px rgba(30,58,138,.18);'
        'margin-bottom:1rem;display:flex;align-items:center;gap:14px;}'
        '</style>',
        unsafe_allow_html=True,
    )

    logo_html = (
        f'<img src="data:image/png;base64,{logo_b64}" alt="Logo" '
        f'style="width:64px;height:64px;border-radius:50%;object-fit:cover;flex-shrink:0;">'
        if logo_b64
        else ""
    )

    st.markdown(
        f'<div class="auth-hero">{logo_html}'
        '<div>'
        '<div style="font-size:1.3rem;font-weight:700;line-height:1.2;">Akciğer Röntgeni Pnömoni Tespit Sistemi</div>'
        '<div style="font-size:0.82rem;color:#DBEAFE;margin-top:3px;">Sisteme erişmek için Google hesabınızla veya e-posta adresinizle oturum açınız</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )

    oauth_res = supabase.auth.sign_in_with_oauth({
        "provider": "google",
        "options": {"redirect_to": st.secrets["APP_URL"]},
    })
    try:
        storage = supabase.auth._storage
        verifier_key = f"{supabase.auth._storage_key}-code-verifier"
        verifier = storage.get_item(verifier_key)
        if verifier:
            st.session_state["pkce_code_verifier"] = verifier
    except Exception:
        pass

    st.link_button(
        "🔵 Google Hesabı ile Devam Et (Giriş Yap / Kayıt Ol)",
        oauth_res.url,
        use_container_width=True,
    )

    st.markdown(
        '<div style="text-align:center;color:#64748B;font-size:0.78rem;margin:0.65rem 0;">— veya e-posta adresinizle —</div>',
        unsafe_allow_html=True,
    )

    tab_login, tab_signup = st.tabs(["🔑 E-Posta ile Giriş Yap", "📝 Yeni Hesap Oluştur"])

    with tab_login:
        with st.form("email_login_form"):
            email = st.text_input("E-Posta Adresi", placeholder="ornek@kurum.edu.tr")
            password = st.text_input("Şifre", type="password")
            if st.form_submit_button("Giriş Yap", type="primary", use_container_width=True):
                try:
                    res = supabase.auth.sign_in_with_password({"email": email.strip(), "password": password})
                    st.session_state["sb_user"] = res.user
                    if res.session:
                        st.session_state["sb_access_token"] = res.session.access_token
                        st.session_state["sb_refresh_token"] = res.session.refresh_token
                    log_user_login(supabase, res.user)
                    st.rerun()
                except Exception:
                    st.error("E-posta adresi veya şifre hatalı (ya da e-posta doğrulaması henüz tamamlanmamış).")

    with tab_signup:
        with st.form("email_signup_form"):
            new_name = st.text_input("Ad Soyad", placeholder="Dr. Ad Soyad")
            new_email = st.text_input("E-Posta Adresi", placeholder="ornek@gmail.com")
            new_password = st.text_input("Şifre (En az 6 karakter)", type="password")
            if st.form_submit_button("Kayıt Ol", type="primary", use_container_width=True):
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
                            st.success("Kayıt oluşturuldu! E-postanıza gelen onay bağlantısına tıkladıktan sonra giriş yapabilirsiniz.")
                    except Exception as err:
                        st.error(f"Kayıt sırasında hata oluştu: {err}")
def require_login(logo_b64: str = ""):
    """Oturum kontrolü yapar; giriş yoksa giriş sayfasını açar, varsa kullanıcı nesnesini döndürür."""
    supabase = get_authed_supabase()

    if "code" in st.query_params:
        try:
            params = {"auth_code": st.query_params["code"]}
            if st.session_state.get("pkce_code_verifier"):
                params["code_verifier"] = st.session_state["pkce_code_verifier"]
            res = supabase.auth.exchange_code_for_session(params)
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
    """Ana ekranın üstünde aktif kullanıcıyı, çıkış butonunu ve admin ise giriş loglarını gösterir."""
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
