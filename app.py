"""Streamlit entry point for the Explainable Car Breakdown Prediction System.

Run with:  streamlit run app.py
"""

from __future__ import annotations

import base64
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from modules import auth, database
from modules.config import SIMULATION_MODE
from modules.ui_helpers import PAGE_REGISTRY, apply_theme

_ADMIN_LOGO_COMPONENT = components.declare_component(
    "admin_car_logo",
    path=str(Path(__file__).resolve().parent / "components" / "admin_car_logo"),
)
from pages import about, admin, alerts, analytics, dashboard, diagnosis, explainable_ai, settings as settings_page
from pages import history as history_page
from pages import live_monitoring, my_vehicle, prediction, trips, vehicle_care

# (registry name, sidebar title, icon, render function)
# (registry name, sidebar title, icon, render function)
PAGE_DEFINITIONS = [
    ("1 - Home Dashboard", "Overview", "🏠", dashboard.render),
    ("2 - My Garage", "My Vehicles", "🚗", my_vehicle.render),
    ("3 - Vehicle Care", "Maintenance", "🛠️", vehicle_care.render),
    ("4 - Live Monitoring", "Live Monitoring", "📡", live_monitoring.render),
    ("5 - AI Breakdown Prediction", "AI Diagnosis", "🤖", prediction.render),
    ("6 - Explainable AI", "Explainable AI", "🔎", explainable_ai.render),
    ("7 - Manual Vehicle Diagnosis", "Manual Diagnosis", "📝", diagnosis.render),
    ("8 - Data Analytics", "IDA Analytics", "📊", analytics.render),
    ("9 - Alerts & Notifications", "Notifications", "🔔", alerts.render),
    ("10 - Vehicle Health", "Vehicle Health", "❤️", trips.render),
    ("11 - Prediction History", "History", "🕘", history_page.render),
    ("12 - Settings", "Settings", "⚙️", settings_page.render),
]

ADMIN_PAGE = ("13 - Admin Panel", "Admin Portal", "🛡️", admin.render)


def _sidebar_header() -> None:
    st.sidebar.markdown(
        """
        <div style="text-align:center; padding: 10px 0 14px 0;">
            <div style="font-size:2.35rem;filter:drop-shadow(0 0 12px rgba(89,216,255,.65));">🚘</div>
            <div style="font-size:1.02rem; font-weight:800; color:#eaf8ff;letter-spacing:-.02em;">
                VEHICLE INTEL<br>COMMAND CENTER
            </div>
            <div style="font-size:0.68rem; color:#75dff8; margin-top:7px;letter-spacing:.12em;">
                AI · TELEMETRY · XAI
            </div>
            <div style="font-size:.64rem;color:#63e6bd;margin-top:8px;">● SYSTEM ONLINE</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.sidebar.divider()

    user = auth.current_user() or {}
    if user:
        # Apply a switch requested from the Garage page before the selector is
        # created, so the widget cannot overwrite it with its previous value.
        pending = st.session_state.pop("pending_active_vehicle", None)
        if pending is not None:
            auth.select_vehicle(int(pending))
            # Keep the keyed widget in sync so it cannot restore the old car.
            st.session_state["active_car_select"] = int(pending)
        st.sidebar.caption(f"Signed in as **{user.get('name', 'driver')}** · @{user.get('username', 'driver')}")
        vehicles = auth.all_vehicles()
        active = auth.current_vehicle()
        if vehicles and active:
            options = [int(car["id"]) for car in vehicles]
            labels = {int(car["id"]): auth.vehicle_label(car) for car in vehicles}
            selected = st.sidebar.selectbox(
                "Active car", options,
                format_func=lambda car_id: labels.get(car_id, "Car"),
                index=options.index(int(active["id"])) if int(active["id"]) in options else 0,
                key="active_car_select",
            )
            if int(selected) in options and int(selected) != int(active["id"]):
                auth.select_vehicle(int(selected))
                st.rerun()
        else:
            st.sidebar.caption("🚙 No car added yet — add one in My Garage")

    source = st.session_state.get("sensor_source")
    if source is not None and source.is_connected():
        from modules.obd_connector import source_label
        st.sidebar.success(source_label(source))
        if source.mode == SIMULATION_MODE:
            st.sidebar.caption(f"Scenario: {getattr(source.simulator, 'scenario', 'n/a')}")
    else:
        st.sidebar.info("NO DATA SOURCE CONNECTED")

    stats = database.database_stats()
    st.sidebar.caption(
        f"Stored: {stats['readings']} readings · {stats['predictions']} predictions · "
        f"{stats['alerts']} alerts"
    )
    st.sidebar.caption("Academic prototype · not a certified diagnostic device")
    if st.sidebar.button("Log out", use_container_width=True):
        auth.end_session()
        st.rerun()



def _notice(kind: str, message: str) -> None:
    """Store a message, then rerun so it survives the form submission."""
    st.session_state["auth_notice"] = (kind, message)
    st.rerun()


def _show_notice() -> None:
    note = st.session_state.pop("auth_notice", None)
    if note:
        kind, message = note
        if kind in {"success", "error", "warning", "info"}:
            getattr(st, kind)(message)


def _registration_form() -> None:
    with st.form("car_breakdown_register", clear_on_submit=True):
        name = st.text_input("Full name", placeholder="e.g. Ananya Rao")
        email = st.text_input("Email id", placeholder="you@example.com")
        password = st.text_input("Password", type="password", placeholder="At least 8 characters")
        confirm = st.text_input("Confirm password", type="password", placeholder="Repeat your password")
        submitted = st.form_submit_button("Create account  →", use_container_width=True, type="primary")
        if submitted:
            try:
                user = auth.register(name, email, password, confirm)
            except auth.AuthError as exc:
                _notice("error", str(exc))
            _notice(
                "success",
                f"Account created, {user['name'].split()[0]}! Your username is "
                f"**{user['username']}**. Choose the Log in tab above to continue.",
            )


def _login_form() -> None:
    with st.form("car_breakdown_login", clear_on_submit=True):
        identifier = st.text_input("Email id or username", placeholder="you@example.com")
        password = st.text_input("Password", type="password", placeholder="Enter your password")
        submitted = st.form_submit_button("Sign in  →", use_container_width=True, type="primary")
        if submitted:
            user = auth.authenticate(identifier, password)
            if user is None:
                _notice("error", "We couldn't sign you in. Check your email id / username and password.")
            auth.start_session(user)
            st.rerun()


def _recovery_forms() -> None:
    st.caption(
        "No mail server in this demo — your registered email id and username are enough "
        "to recover access."
    )
    st.markdown("**Forgot your username?**")
    with st.form("car_breakdown_username", clear_on_submit=True):
        email = st.text_input("Registered email id", placeholder="you@example.com", key="recover_email")
        if st.form_submit_button("Find my username", use_container_width=True):
            found = auth.find_username(email)
            if found is None:
                _notice("error", "No account found for that email id.")
            _notice("success", f"Hello {found['name']}! Your username is **{found['username']}**.")

    st.markdown("**Forgot your password?**")
    with st.form("car_breakdown_password", clear_on_submit=True):
        email = st.text_input("Registered email id", placeholder="you@example.com", key="reset_email")
        username = st.text_input("Username", placeholder="Your username", key="reset_username")
        new_password = st.text_input("New password", type="password", key="reset_password")
        confirm = st.text_input("Confirm new password", type="password", key="reset_confirm")
        if st.form_submit_button("Create new password", use_container_width=True, type="primary"):
            try:
                changed = auth.reset_password(email, username, new_password, confirm)
            except auth.AuthError as exc:
                _notice("error", str(exc))
            _notice("success", f"Password updated for @{changed['username']}. Choose the Log in tab above to sign in.")



def inject_css() -> None:
    """Login-specific styling (kept separate from the dashboard theme)."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap');
        .login-shell { max-width:1180px; margin:0 auto; padding:18px 10px 10px; }
        .login-hero { position:relative; overflow:hidden; padding:34px 36px; border-radius:26px;
          border:1px solid rgba(89,216,255,.22);
          background:linear-gradient(140deg,rgba(12,28,52,.96),rgba(7,16,32,.94));
          box-shadow:0 24px 70px rgba(0,0,0,.3); }
        .login-hero:after { content:""; position:absolute; right:-90px; top:-120px; width:360px; height:360px;
          border-radius:50%; background:radial-gradient(circle,rgba(89,216,255,.18),transparent 68%); }
        .login-kicker { color:#74e8c5; font:600 .72rem 'DM Mono',monospace; letter-spacing:.14em;
          text-transform:uppercase; }
        .login-heading { font-size:2.4rem; font-weight:800; line-height:1.14; margin-top:12px; color:#f2faff;
          letter-spacing:-.03em; }
        .login-heading span { color:#59d8ff; }
        .login-copy { color:#b2c9e0; font-size:.98rem; line-height:1.7; max-width:520px; margin-top:12px; }
        .login-chip-row { display:flex; flex-wrap:wrap; gap:9px; margin-top:22px; position:relative; z-index:2; }
        .login-chip { border:1px solid rgba(119,218,255,.25); border-radius:99px; padding:8px 12px;
          color:#d9f6ff; background:rgba(7,20,39,.4); font-size:.76rem; font-weight:700; }
        .login-signal { margin-top:26px; color:#74e8c5; font:600 .75rem 'DM Mono',monospace; letter-spacing:.08em; }
        .status-dot { display:inline-block; width:8px; height:8px; border-radius:50%; background:#39e6b0;
          box-shadow:0 0 10px #39e6b0; margin-right:7px; }
        .login-panel { padding:24px 25px; border:1px solid rgba(89,216,255,.26); border-radius:22px;
          background:linear-gradient(150deg,rgba(14,31,55,.96),rgba(7,16,32,.96));
          box-shadow:0 20px 55px rgba(0,0,0,.3); }
        .login-panel-title { font-size:1.55rem; font-weight:800; color:#f2faff; }
        .login-panel-sub { color:#9eb6d0; font-size:.84rem; margin:5px 0 18px; }
        .login-foot { text-align:center; color:#819bb8; font-size:.72rem; margin-top:18px; }
        .tech-eyebrow { color:#74e8c5; font:600 .72rem 'DM Mono',monospace; letter-spacing:.12em;
          text-transform:uppercase; }
        .card { padding:18px; border-radius:16px; border:1px solid rgba(89,216,255,.2);
          background:rgba(9,20,39,.7); }
        .small { color:#8aa5c2; font-size:.78rem; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def login_banner() -> None:
    st.markdown(
        """
        <div class="login-shell" style="padding-bottom:0">
          <div class="login-kicker">Vehicle intelligence platform · v2.0</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _admin_portal_login() -> None:
    inject_css()
    login_banner()
    st.markdown("""
    <div class="login-shell"><div class="login-hero" style="min-height:180px;padding:28px 32px">
      <div class="login-kicker">Restricted access</div>
      <div class="login-heading" style="font-size:2rem">Admin Portal</div>
      <div class="login-copy">Sign in with an administrator account. Admin accounts are role-protected.</div>
    </div></div>
    """, unsafe_allow_html=True)
    col1, col2, col3 = st.columns([1,1.2,1])
    with col2:
        st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        with st.form("admin_login_form", clear_on_submit=False):
            identifier = st.text_input("Admin email or username")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Enter Admin Portal", use_container_width=True, type="primary")
            if submitted:
                user = auth.authenticate(identifier, password, source="admin_portal")
                if user is None:
                    st.error("Invalid credentials.")
                elif not user.get("is_admin"):
                    st.error("This account does not have admin access.")
                else:
                    auth.start_session(user)
                    st.session_state["show_admin_portal"] = False
                    st.session_state["admin_portal_active"] = True
                    st.query_params.clear()
                    st.rerun()
        if st.button("Back to user login", use_container_width=True):
            st.session_state["show_admin_portal"] = False
            st.query_params.clear()
            st.rerun()


def _admin_portal_view() -> None:
    """Hidden admin screen; never added to the normal user navigation."""
    if st.sidebar.button("Exit Admin Portal", use_container_width=True):
        st.session_state["admin_portal_active"] = False
        st.rerun()
    admin.render()


def _login_page() -> None:
    """Dedicated sign-in page: the only view when the user is not authenticated."""
    inject_css()
    login_banner()

    # Hidden admin portal trigger: query param or double-click car logo button.
    qp = st.query_params
    if str(qp.get("admin_portal", "")) == "1":
        st.session_state["show_admin_portal"] = True

    hero_left, hero_right = st.columns([1.2, 0.8], gap="large")
    with hero_left:
        st.markdown(
            """
            <div class="login-shell">
              <div class="login-hero">
                <div class="login-kicker">Vehicle intelligence platform · v2.0</div>
                <div class="login-heading">Welcome to Car_Safety<br><span>Precaution</span></div>
                <div class="login-copy">Create a free account, add your car, and get sensor insights,
                  AI-powered risk prediction and explanations you can actually understand — all in one place.</div>
                <div class="login-chip-row">
                  <span class="login-chip">✦ Predictive AI</span>
                  <span class="login-chip">⌁ Live sensor telemetry</span>
                  <span class="login-chip">◈ Explainable diagnostics</span>
                  <span class="login-chip">⚡ Smart alerts</span>
                </div>
                <div class="login-signal"><span class="status-dot"></span> SYSTEM GATEWAY · ACCOUNT REQUIRED</div>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with hero_right:
        car_img = Path(__file__).resolve().parent / "images" / "car.png"
        if car_img.exists():
            encoded = base64.b64encode(car_img.read_bytes()).decode("ascii")
            src = f"data:image/png;base64,{encoded}"
        else:
            src = ""
        trigger = _ADMIN_LOGO_COMPONENT(image=src, key="admin_car_logo")
        last = st.session_state.get("admin_logo_last")
        if trigger and trigger != last:
            st.session_state["admin_logo_last"] = trigger
            st.session_state["show_admin_portal"] = True
            st.query_params["admin_portal"] = "1"
            st.rerun()

    left, right = st.columns([1.1, 0.9], gap="large")
    with left:
        st.markdown(
            """
            <div style="padding:10px 10px 12px 8px">
              <div class="tech-eyebrow">Your command center</div>
              <h2 style="margin-top:10px">One dashboard.<br>Complete vehicle awareness.</h2>
              <p style="color:#9eb6d0;line-height:1.8">Register once with your name and email id, sign in,
              add your car details, then monitor signals, inspect risk levels, explore AI reasoning,
              review past predictions and manage alerts.</p>
              <div class="card" style="margin-top:22px">
                <div class="small">GETTING STARTED</div>
                <div style="font-size:1.05rem;font-weight:800;color:#eaf8ff;margin-top:8px">3 simple steps</div>
                <div class="small" style="margin-top:6px">1 · Create account &nbsp; 2 · Sign in &nbsp; 3 · Add your car</div>
              </div>
              <div class="small">Academic prototype · Simulated readings are clearly identified.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with right:
        st.markdown(
            """
            <div class="login-panel">
              <div class="tech-eyebrow">Vehicle intelligence gateway</div>
              <div class="login-panel-title">Welcome</div>
              <div class="login-panel-sub">Register first, then sign in to launch your dashboard.</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        mode = st.radio(
            "Account action",
            ["Log in", "Create account", "Forgot credentials"],
            horizontal=True,
            label_visibility="collapsed",
            key="auth_mode",
        )
        st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)
        _show_notice()
        if mode == "Create account":
            _registration_form()
        elif mode == "Forgot credentials":
            _recovery_forms()
        else:
            _login_form()
        st.markdown(
            '<div class="login-foot">Your account and car details are stored locally in this project.\n'
            'Forgot something? Use recovery above to find your username or set a new password.</div>',
            unsafe_allow_html=True,
        )
    st.markdown(
        '<div style="text-align:center;color:#68839f;font-size:.72rem;margin:30px 0 12px;letter-spacing:.12em">EXPLAINABLE CAR BREAKDOWN SYSTEM · AI + SENSOR INTELLIGENCE</div>',
        unsafe_allow_html=True,
    )


def main() -> None:
    st.set_page_config(
        page_title="Explainable Car Breakdown System",
        page_icon="🚗",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    apply_theme()
    database.init_db()

    # The hidden car-image double-click reloads with this query param.
    if str(st.query_params.get("admin_portal", "")) == "1":
        st.session_state["show_admin_portal"] = True

    # Hidden admin portal entry (opened by double-clicking the car image on login)
    if st.session_state.get("show_admin_portal") and not st.session_state.get("authenticated", False):
        admin_login = st.Page(_admin_portal_login, title="Admin Portal", icon="🛡️", url_path="admin-portal")
        st.navigation([admin_login], position="sidebar", expanded=True).run()
        return

    if not st.session_state.get("authenticated", False) or not auth.current_user():
        # Explicit navigation keeps Streamlit from auto-exposing the pages/
        # folder to visitors who have not registered and signed in.
        login_only = st.Page(_login_page, title="Sign in", icon="🔐", url_path="sign-in")
        st.navigation([login_only], position="sidebar", expanded=True).run()
        return

    user = auth.current_user() or {}
    is_admin = user.get("role") == "admin" or bool(user.get("is_admin"))
    if st.session_state.get("admin_portal_active") and is_admin:
        hidden_admin = st.Page(_admin_portal_view, title="Admin Portal", icon="🛡️", url_path="admin-portal")
        st.navigation([hidden_admin], position="hidden").run()
        return

    # Admin Portal is intentionally NOT listed in the user navigation.
    defs = list(PAGE_DEFINITIONS)

    page_objects = []
    for name, title, icon, render in defs:
        # supports "1 - Home Dashboard" and legacy separator formats
        if " - " in name:
            slug = name.split(" - ", 1)[1]
        elif " · " in name:
            slug = name.split(" · ", 1)[1]
        elif " A� " in name:
            slug = name.split(" A� ", 1)[1]
        else:
            slug = name
        url_path = slug.strip().lower().replace(" ", "-").replace("&", "and").replace("/", "-")
        if not url_path:
            url_path = f"page-{len(page_objects)+1}"
        page_objects.append(st.Page(render, title=title, icon=icon, url_path=url_path))
    PAGE_REGISTRY.clear()
    for (name, _, _, _), page in zip(defs, page_objects):
        PAGE_REGISTRY[name] = page

    current = st.navigation(page_objects, position="sidebar", expanded=True)
    _sidebar_header()
    current.run()


if __name__ == "__main__":
    main()
