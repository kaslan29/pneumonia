import base64
import io
import time
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, cast
import pandas as pd
import qrcode
import streamlit as st
from supabase import Client, ClientOptions, create_client

TR_TZ = timezone(timedelta(hours=3))

@st.cache_resource
def get_verifier_store() -> dict[str, str]:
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

def log_user_login(supabase: Client, user: Any, provider_override: str | None = None) -> None:
    if st.session_state.get("logged_this_session"):
        return
    meta: dict[str, Any] = user.user_metadata or {}
    app_meta: dict[str, Any] = user.app_metadata or {}
    email_str = str(user.email or "")
    full_name = str(meta.get("full_name") or meta.get("name") or email_str.split("@")[0])
    provider = str(provider_override or app_meta.get("provider", "email"))

    try:
        supabase.table("login_logs").insert({
            "user_id": str(user.id),
            "email": email_str,
            "full_name": full_name,
            "provider": provider,
            "login_at": datetime.now(TR_TZ).isoformat(),
        }).execute()
        st.session_state["logged_this_session"] = True
    except Exception as err:
        st.session_state["last_log_error"] = str(err)
def render_mobile_qr_approve(supabase: Client, qr_code_id: str) -> None:
    st.markdown("### 📱 Web Oturumu QR Onayı")
    row = supabase.table("qr_sessions").select("*").eq("session_code", qr_code_id).execute()
    rows = cast(list[dict[str, Any]], row.data or [])
    if not rows:
        st.error("Geçersiz veya süresi dolmuş QR kodu. Bilgisayardan 'Kodu Yenile'ye basın.")
        st.stop()

    record = rows[0]
    exp = datetime.fromisoformat(str(record["expires_at"]).replace("Z", "+00:00"))
    if datetime.now(timezone.utc) > exp:
        st.warning("Bu QR kodunun 2 dakikalık süresi dolmuş. Bilgisayardan kodu yenileyin.")
        st.stop()

    if "sb_user" in st.session_state:
        user = st.session_state["sb_user"]
        st.info(f"Mobil cihazda **{user.email}** ile oturum açtınız.")
        if st.button("✅ Bilgisayardaki Web Oturumunu Onayla", type="primary", use_container_width=True):
            supabase.table("qr_sessions").update({
                "status": "approved",
                "user_email": str(user.email or ""),
                "access_token": str(st.session_state.get("sb_access_token", "")),
                "refresh_token": str(st.session_state.get("sb_refresh_token", "")),
            }).eq("session_code", qr_code_id).execute()
            st.success("Onaylandı! Bilgisayar ekranınız otomatik olarak açılacaktır.")
        st.stop()
    else:
        st.info("Bilgisayar oturumunu onaylamak için önce telefonunuzdan giriş yapın:")

@st.fragment(run_every="2s")
def render_qr_panel(supabase: Client) -> None:
    if "qr_code_id" not in st.session_state or "qr_expires_ts" not in st.session_state:
        code_id = uuid.uuid4().hex
        exp_dt = datetime.now(timezone.utc) + timedelta(minutes=2)
        st.session_state["qr_code_id"] = code_id
        st.session_state["qr_expires_ts"] = exp_dt.timestamp()
        try:
            supabase.table("qr_sessions").insert({
                "session_code": code_id,
                "status": "pending",
                "expires_at": exp_dt.isoformat(),
            }).execute()
        except Exception:
            pass

    code_id = str(st.session_state["qr_code_id"])
    remaining = int(float(st.session_state["qr_expires_ts"]) - time.time())

    if remaining > 0:
        try:
            res = supabase.table("qr_sessions").select("*").eq("session_code", code_id).execute()
            rows = cast(list[dict[str, Any]], res.data or [])
            if rows and rows[0].get("status") == "approved":
                rec = rows[0]
                acc_tok = str(rec.get("access_token", ""))
                ref_tok = str(rec.get("refresh_token", ""))
                auth_res = supabase.auth.set_session(acc_tok, ref_tok)
                st.session_state["sb_user"] = auth_res.user
                st.session_state["sb_access_token"] = acc_tok
                st.session_state["sb_refresh_token"] = ref_tok
                log_user_login(supabase, auth_res.user, provider_override="qr_mobile")
                st.rerun(scope="app")
        except Exception:
            pass

    qr_target = f"{st.secrets['APP_URL'].rstrip('/')}/?qr_login={code_id}"
    qr_b64 = generate_qr_b64(qr_target)

    mins, secs = divmod(max(remaining, 0), 60)
    timer_text = f"{mins}:{secs:02d}"
    opacity_style = "opacity:0.25;filter:grayscale(100%);" if remaining <= 0 else ""

    st.markdown(
        '<div style="text-align:center;padding:0.2rem 0.5rem;">'
        '<div style="font-size:1.15rem;font-weight:700;color:#0F172A;margin-bottom:0.65rem;">QR ile giriş yap</div>'
        f'<div style="display:inline-block;border:1px solid #E2E8F0;border-radius:10px;padding:10px;background:#FFF;{opacity_style}">'
        f'<img src="data:image/png;base64,{qr_b64}" width="160" height="160" alt="QR Code"></div>'
        f'<div style="font-size:0.84rem;color:#475569;margin-top:0.55rem;">Kalan Zaman: <strong style="color:#0F172A;">{timer_text}</strong></div>'
        '</div>',
        unsafe_allow_html=True,
    )

    if st.button("🔄 Kodu Yenile", use_container_width=True, key="refresh_qr_btn"):
        st.session_state.pop("qr_code_id", None)
        st.session_state.pop("qr_expires_ts", None)
        st.rerun()

    st.markdown(
        '<div style="text-align:center;font-size:0.8rem;color:#475569;margin-top:0.45rem;line-height:1.45;">'
        'Telefonunuzun kamerasıyla QR kodu okutun ve mobil ekrandan <strong>Web Oturumunu Onayla</strong> butonuna basın.'
        '</div>',
        unsafe_allow_html=True,
    )



def render_login_page(supabase: Client, logo_b64: str = "", mobile_qr_id: str | None = None) -> None:
    st.markdown(
        '<style>'
        '.stApp{background-color:#F8FAFC;}'
        '.block-container{padding-top:1.4rem!important;max-width:860px!important;}'
        'header[data-testid="stHeader"],div[data-testid="stToolbar"],.stAppDeployButton,section[data-testid="stSidebar"]{display:none!important;}'
        '.auth-hero{background:linear-gradient(135deg,#0F172A 0%,#1E3A8A 65%,#2563EB 100%);color:#FFF;'
        'padding:0.95rem 1.35rem;border-radius:12px;box-shadow:0 4px 14px rgba(30,58,138,.18);'
        'margin-bottom:1.1rem;display:flex;align-items:center;gap:14px;}'
        'div[data-testid="stForm"] button[kind="primary"]{background-color:#155EEF!important;border-color:#155EEF!important;border-radius:6px!important;font-weight:700!important;}'
        'div[data-testid="stLinkButton"] a::before{'
        'content:"";display:inline-block;width:18px;height:18px;margin-right:10px;flex-shrink:0;'
        'background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA0OCA0OCI+PHBhdGggZmlsbD0iI0VBNDMzNSIgZD0iTTI0IDkuNWMzLjU0IDAgNi43MSAxLjIyIDkuMjEgMy42bDYuODUtNi44NUMzNS45IDIuMzggMzAuNDcgMCAyNCAwIDE0LjYyIDAgNi41MSA1LjM4IDIuNTYgMTMuMjJsNy45OCA2LjE5QzEyLjQzIDEzLjcyIDE3Ljc0IDkuNSAyNCA5LjV6Ii8+PHBhdGggZmlsbD0iIzQyODVGNCIgZD0iTTQ2Ljk4IDI0LjU1YzAtMS41Ny0uMTUtMy4wOS0uMzgtNC41NUgyNHY5LjAyaDEyLjk0Yy0uNTggMi45Ni0yLjI2IDUuNDgtNC43OCA3LjE4bDcuNzMgNmM0LjUxLTQuMTggNy4wOS0xMC4zNiA3LjA5LTE3LjY1eiIvPjxwYXRoIGZpbGw9IiNGQkJDMDUiIGQ9Ik0xMC41MyAyOC41OWMtLjQ4LTEuNDUtLjc2LTIuOTktLjc2LTQuNTlzLjI3LTMuMTQuNzYtNC41OWwtNy45OC02LjE5Qy45MiAxNi40NiAwIDIwLjEyIDAgMjRjMCAzLjg4LjkyIDcuNTQgMi41NiAxMC43OGw3Ljk3LTYuMTl6Ii8+PHBhdGggZmlsbD0iIzM0QTg1MyIgZD0iTTI0IDQ4YzYuNDggMCAxMS45My0yLjEzIDE1Ljg5LTUuODFsLTcuNzMtNmMtMi4xNSAxLjQ1LTQuOTIgMi4zLTguMTYgMi4zLTYuMjYgMC0xMS41Ny00LjIyLTEzLjQ3LTkuOTFsLTcuOTggNi4xOUM2LjUxIDQyLjYyIDE0LjYyIDQ4IDI0IDQ4eiIvPjwvc3ZnPg==");'
        'background-size:contain;background-repeat:no-repeat;background-position:center;}'
       
        'content:"";display:inline-block;width:18px;height:18px;margin-right:10px;vertical-align:-3px;'
        'background-image:url("data:image/svg+xml,%3Csvg xmlns=\'http://w3.org\' viewBox=\'0 0 48 48\'%3E%3Cpath fill=\'%23EA4335\' d=\'M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z\'/%3E%3Cpath fill=\'%234285F4\' d=\'M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z\'/%3E%3Cpath fill=\'%23FBBC05\' d=\'M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z\'/%3E%3Cpath fill=\'%2334A853\' d=\'M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z\'/%3E%3C/svg%3E");'
        'background-size:contain;background-repeat:no-repeat;}'
        '</style>',
        unsafe_allow_html=True,
    )

    logo_html = (
        f'<img src="data:image/png;base64,{logo_b64}" alt="Logo" '
        f'style="width:58px;height:58px;border-radius:50%;object-fit:cover;flex-shrink:0;">'
        if logo_b64 else ""
    )

    st.markdown(
        f'<div class="auth-hero">{logo_html}'
        '<div>'
        '<div style="font-size:1.22rem;font-weight:700;line-height:1.2;">Akciğer Röntgeni Pnömoni Tespit Sistemi</div>'
        '<div style="font-size:0.8rem;color:#DBEAFE;margin-top:2px;">Klinik Ön Değerlendirme Prototipi — Güvenli Kullanıcı Girişi</div>'
        '</div></div>',
        unsafe_allow_html=True,
    )

    base_url = st.secrets["APP_URL"].rstrip("/")
    redirect_target = f"{base_url}/?qr_login={mobile_qr_id}" if mobile_qr_id else base_url

    oauth_res = supabase.auth.sign_in_with_oauth({
        "provider": "google",
        "options": {"redirect_to": redirect_target},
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
                    email = st.text_input("E-posta adresi", placeholder="ornek@kurum.edu.tr")
                    password = st.text_input("Şifre", type="password", placeholder="••••••••••••")
                    c_rem, c_fgt = st.columns([1.1, 1.0])
                    with c_rem:
                        st.checkbox("Oturum açık kalsın", value=True)
                    with c_fgt:
                        forgot_clicked = st.form_submit_button("Şifremi unuttum", type="tertiary", use_container_width=True)

                    login_clicked = st.form_submit_button("E-posta ile giriş yap", type="primary", use_container_width=True)

                    if forgot_clicked:
                        if not email.strip():
                            st.warning("Önce E-posta adresi kutusuna adresinizi yazın.")
                        else:
                            try:
                                supabase.auth.reset_password_email(email.strip(), {"redirect_to": base_url})
                                st.success("Şifre sıfırlama bağlantısı e-posta adresinize gönderildi.")
                            except Exception as err:
                                st.error(f"Hata: {err}")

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
                    '<div style="text-align:center;color:#94A3B8;font-size:0.75rem;font-weight:700;margin:0.45rem 0;">VEYA</div>',
                    unsafe_allow_html=True,
                )
                st.link_button(
                    "Google ile giriş yap",
                    oauth_res.url,
                    use_container_width=True,
                )

                st.markdown(
                    '<div style="text-align:center;font-weight:700;color:#1E293B;font-size:0.95rem;margin:1rem 0 0.45rem 0;">Henüz hesabın yok mu?</div>',
                    unsafe_allow_html=True,
                )
                if st.button("Hesap aç", use_container_width=True, key="switch_to_signup"):
                    st.session_state["auth_mode"] = "signup"
                    st.rerun()
            else:
                st.markdown('<h3 style="text-align:center;margin:0 0 0.6rem 0;color:#0F172A;font-size:1.45rem;">Hesap aç</h3>', unsafe_allow_html=True)
                with st.form("email_signup_form", border=False):
                    new_name = st.text_input("Ad Soyad", placeholder="Dr. Ad Soyad")
                    new_email = st.text_input("E-posta adresi", placeholder="ornek@gmail.com")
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

                if st.button("Giriş yap ekranına dön", use_container_width=True, key="switch_to_login"):
                    st.session_state["auth_mode"] = "login"
                    st.rerun()

        with col_sep:
            st.markdown('<div style="border-left:1px solid #E2E8F0;height:390px;margin:0 auto;"></div>', unsafe_allow_html=True)

        with col_right:
            render_qr_panel(supabase)



def require_login(logo_b64: str = ""):
    supabase = get_authed_supabase()
    mobile_qr_id = str(st.query_params["qr_login"]) if "qr_login" in st.query_params else None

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
            if mobile_qr_id:
                st.query_params["qr_login"] = mobile_qr_id
            log_user_login(supabase, res.user)
            st.rerun()
        except Exception as err:
            st.query_params.clear()
            st.error(f"Google oturum doğrulaması başarısız oldu: {err}")

    if mobile_qr_id:
        if "sb_user" in st.session_state:
            # Telefonda giriş yapıldıysa bilgisayardaki QR oturumunu otomatik onayla!
            user = st.session_state["sb_user"]
            try:
                supabase.table("qr_sessions").update({
                    "status": "approved",
                    "user_email": str(user.email or ""),
                    "access_token": str(st.session_state.get("sb_access_token", "")),
                    "refresh_token": str(st.session_state.get("sb_refresh_token", "")),
                }).eq("session_code", mobile_qr_id).execute()
                st.success("✅ Bilgisayardaki web oturumunuz otomatik olarak onaylandı! Bilgisayar ekranına bakabilirsiniz.")
                st.stop()
            except Exception as err:
                st.error(f"QR onay hatası: {err}")
                st.stop()
        else:
            render_login_page(supabase, logo_b64, mobile_qr_id=mobile_qr_id)
            st.stop()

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
                rows = cast(list[dict[str, Any]], logs.data or [])
                if not rows:
                    st.info("Henüz kaydedilmiş giriş logu bulunmuyor.")
                else:
                    df_logs = pd.DataFrame(rows)
                    df_logs["login_at"] = (
                        pd.to_datetime(df_logs["login_at"])
                        .dt.tz_convert("Europe/Istanbul")
                        .dt.strftime("%d.%m.%Y %H:%M:%S")
                    )
                    df_view = df_logs[["id", "email", "full_name", "provider", "login_at"]].rename(columns={
                        "id": "Kayıt No",
                        "email": "E-Posta",
                        "full_name": "Ad Soyad",
                        "provider": "Giriş Yöntemi",
                        "login_at": "Giriş Zamanı (TR)",
                    })
                    st.dataframe(df_view, use_container_width=True, hide_index=True)

                    col_dl, col_sel, col_del_sel = st.columns([1.2, 1.8, 1.0], gap="small")
                    with col_dl:
                        st.download_button(
                            "📥 CSV İndir",
                            df_view.to_csv(index=False).encode("utf-8-sig"),
                            file_name="ktu_pneumonia_giris_loglari.csv",
                            mime="text/csv",
                            use_container_width=True,
                        )
                    with col_sel:
                        selected_ids = st.multiselect(
                            "Silinecek Kayıt No seçin",
                            options=df_view["Kayıt No"].tolist(),
                            placeholder="Tekil silmek için Kayıt No seçiniz...",
                            label_visibility="collapsed",
                        )
                    with col_del_sel:
                        if st.button("🗑️ Seçilenleri Sil", disabled=(len(selected_ids) == 0), use_container_width=True):
                            supabase.table("login_logs").delete().in_("id", selected_ids).execute()
                            st.success(f"{len(selected_ids)} adet log kaydı silindi.")
                            st.rerun()

                    with st.expander("⚠️ Toplu Log Temizleme (Test Verilerini Sıfırla)"):
                        confirm_all = st.checkbox(
                            "Tüm giriş log kayıtlarının kalıcı olarak silineceğini onaylıyorum.",
                            key="confirm_delete_all_logs",
                        )
                        if st.button("Tüm Logları Kalıcı Olarak Sil", type="primary", disabled=not confirm_all):
                            supabase.table("login_logs").delete().neq("id", 0).execute()
                            st.success("Tüm log kayıtları temizlendi.")
                            st.rerun()
            except Exception as err:
                st.error(f"Log tablosu işlenirken hata oluştu: {err}")

def render_comments_section(user: Any) -> None:
    """Ana sayfanın altında kullanıcıların yorum/puan bırakabildiği ve okuyabildiği paneli gösterir."""
    supabase = get_authed_supabase()
    is_admin = user.email in st.secrets.get("ADMIN_EMAILS", [])
    meta: dict[str, Any] = user.user_metadata or {}
    email_str = str(user.email or "")
    default_name = str(meta.get("full_name") or meta.get("name") or email_str.split("@")[0])

    with st.expander("💬 Kullanıcı Yorumları ve Sistem Değerlendirmeleri", expanded=False):
        c_form, c_list = st.columns([1.0, 1.35], gap="large")

        with c_form:
            st.markdown("##### ✍️ Görüş veya Değerlendirme Yazın")
            with st.form("user_comment_form", clear_on_submit=True):
                display_name = st.text_input("Görünen Adınız / Unvanınız", value=default_name)
                rating = st.select_slider(
                    "Sistem Değerlendirme Puanı",
                    options=[1, 2, 3, 4, 5],
                    value=5,
                    format_func=lambda x: "⭐" * x,
                )
                comment_body = st.text_area(
                    "Yorumunuz",
                    placeholder="Arayüz kullanımı, Grad-CAM görselleştirmesi veya analiz hızı hakkındaki görüşlerinizi paylaşabilirsiniz...",
                    height=110,
                )
                submitted = st.form_submit_button("Yorumu Gönder", type="primary", use_container_width=True)

                if submitted:
                    if len(comment_body.strip()) < 3:
                        st.warning("Lütfen en az 3 karakterlik bir yorum yazınız.")
                    else:
                        try:
                            supabase.table("user_comments").insert({
                                "user_id": str(user.id),
                                "email": email_str,
                                "full_name": display_name.strip() or default_name,
                                "rating": int(rating),
                                "comment_text": comment_body.strip(),
                                "created_at": datetime.now(TR_TZ).isoformat(),
                            }).execute()
                            st.success("Değerli yorumunuz kaydedildi!")
                            st.rerun()
                        except Exception as err:
                            st.error(f"Yorum kaydedilirken hata oluştu: {err}")

        with c_list:
            st.markdown("##### 📋 Paylaşılan Yorumlar")
            try:
                res = supabase.table("user_comments").select("*").order("created_at", desc=True).limit(100).execute()
                comments = cast(list[dict[str, Any]], res.data or [])
                if not comments:
                    st.info("Henüz yorum yapılmamış. İlk değerlendirmeyi siz yazabilirsiniz!")
                else:
                    for item in comments:
                        c_id = item.get("id")
                        author = str(item.get("full_name") or "Kullanıcı")
                        c_email = str(item.get("email") or "")
                        stars = "⭐" * int(item.get("rating") or 5)
                        text = str(item.get("comment_text") or "")
                        dt_str = (
                            pd.to_datetime(item["created_at"])
                            .tz_convert("Europe/Istanbul")
                            .strftime("%d.%m.%Y %H:%M")
                        )

                        with st.container(border=True):
                            h_col, d_col = st.columns([4.2, 0.8])
                            with h_col:
                                st.markdown(
                                    f"**{author}** &nbsp; {stars} &nbsp; "
                                    f"<span style='color:#64748B;font-size:0.75rem;'>({dt_str})</span>",
                                    unsafe_allow_html=True,
                                )
                                st.write(text)
                            with d_col:
                                if is_admin or c_email == email_str:
                                    if st.button("🗑️", key=f"del_comment_{c_id}", help="Yorumu Sil"):
                                        supabase.table("user_comments").delete().eq("id", c_id).execute()
                                        st.rerun()
            except Exception as err:
                st.error(f"Yorumlar yüklenirken hata oluştu: {err}")
