"""Settings and profile management."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from modules import auth, database
from modules.config import IMAGES_DIR
from modules.ui_helpers import page_header


def _save_profile_picture(upload, user_id: int) -> str | None:
    if upload is None:
        return None
    suffix = Path(upload.name).suffix.lower() or ".png"
    if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
        st.error("Profile picture must be PNG/JPG/WEBP.")
        return None
    dest_dir = Path(IMAGES_DIR) / "profiles"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"user_{user_id}{suffix}"
    dest.write_bytes(upload.getbuffer())
    return str(dest)


def render() -> None:
    page_header("Settings & Profile", "Manage your account, preferences, alerts, and privacy.", "⚙️")
    user = auth.current_user()
    if not user:
        st.warning("Please log in.")
        return
    db_user = database.get_user(user["id"])
    if not db_user:
        st.error("User record not found.")
        return

    tab_profile, tab_security, tab_prefs, tab_notifications = st.tabs(
        ["Profile", "Security", "Preferences", "Notifications & Privacy"]
    )

    with tab_profile:
        st.subheader("Profile")
        col1, col2 = st.columns([1, 2])
        with col1:
            pic = db_user["profile_picture"] if "profile_picture" in db_user.keys() else None
            if pic and Path(pic).exists():
                st.image(pic, width=140)
            else:
                st.info("No profile picture uploaded.")
            upload = st.file_uploader("Upload profile picture", type=["png", "jpg", "jpeg", "webp"])
            if st.button("Save picture") and upload:
                saved = _save_profile_picture(upload, user["id"])
                if saved:
                    database.update_user_preferences(user["id"], profile_picture=saved)
                    st.success("Profile picture saved.")
                    st.rerun()
        with col2:
            with st.form("profile_form"):
                name = st.text_input("Name", value=db_user["name"] or "")
                email = st.text_input("Email", value=db_user["email"] or "")
                submitted = st.form_submit_button("Save profile", type="primary")
                if submitted:
                    if not name.strip() or not email.strip():
                        st.error("Name and email are required.")
                    else:
                        try:
                            database.update_user_profile(user["id"], name=name, email=email)
                            st.session_state["user"]["name"] = name.strip()
                            st.session_state["user"]["email"] = email.strip().lower()
                            st.success("Profile updated.")
                        except Exception as exc:
                            st.error(f"Could not update profile: {exc}")

        st.divider()
        st.subheader("Vehicle details / default vehicle")
        vehicles = auth.all_vehicles()
        if not vehicles:
            st.info("No vehicles yet. Add one in My Vehicles.")
        else:
            options = {int(v["id"]): f"{v.get('brand','')} {v.get('model','')} ({v.get('vehicle_number','no number')})" for v in vehicles}
            current = auth.current_vehicle()
            default_id = int(current["id"]) if current else list(options.keys())[0]
            selected = st.selectbox("Default/active vehicle", list(options.keys()), format_func=lambda x: options[x], index=list(options.keys()).index(default_id) if default_id in options else 0)
            if st.button("Set active vehicle"):
                auth.select_vehicle(selected)
                st.success("Active vehicle updated.")
                st.rerun()

    with tab_security:
        st.subheader("Password management")
        with st.form("password_form"):
            current_pw = st.text_input("Current password", type="password")
            new_pw = st.text_input("New password", type="password")
            confirm = st.text_input("Confirm new password", type="password")
            submitted = st.form_submit_button("Change password", type="primary")
            if submitted:
                row = database.get_user(user["id"])
                if not row or not auth.verify_password(current_pw, row["password_hash"]):
                    st.error("Current password is incorrect.")
                elif len(new_pw) < 8:
                    st.error("Password must be at least 8 characters.")
                elif new_pw != confirm:
                    st.error("Passwords do not match.")
                else:
                    database.update_password(user["id"], auth.hash_password(new_pw))
                    st.success("Password updated.")
        st.caption("Account security: passwords are stored as salted PBKDF2 hashes. Keep your account private.")

    with tab_prefs:
        st.subheader("App preferences")
        theme = st.selectbox("Theme preference", ["System", "Light", "Dark"], index=2)
        units = st.selectbox("Measurement units", ["Metric (C, km/h, psi)", "Imperial (F, mph, psi)"], index=0)
        interval = st.slider("Sensor update interval (seconds)", 1, 10, int(st.session_state.get("sensor_update_interval", 2)))
        if st.button("Save preferences", type="primary"):
            database.update_user_preferences(user["id"], theme_pref=theme, units_pref=units)
            st.session_state["sensor_update_interval"] = interval
            st.session_state["units_pref"] = units
            st.success("Preferences saved. Theme preference is stored; Streamlit can also follow system theme settings.")

    with tab_notifications:
        st.subheader("Alert preferences")
        settings = database.get_notification_settings(user["id"])
        with st.form("notif_prefs"):
            min_sev = st.selectbox("Minimum severity to notify", ["INFO", "WARNING", "CRITICAL", "EMERGENCY"], index=["INFO","WARNING","CRITICAL","EMERGENCY"].index(settings.get("min_severity","CRITICAL")) if settings.get("min_severity") in ["INFO","WARNING","CRITICAL","EMERGENCY"] else 2)
            st.markdown("**Channels**")
            email_enabled = st.checkbox("Email alerts enabled", value=bool(settings.get("email_enabled")))
            email_to = st.text_input("Alert email", value=settings.get("email_to") or "")
            st.caption("SMTP/Telegram/webhook delivery can be configured in Alerts & Notifications. This page stores your preference.")
            save = st.form_submit_button("Save alert preferences", type="primary")
            if save:
                database.save_notification_settings(user["id"], {**settings, "min_severity": min_sev, "email_enabled": int(email_enabled), "email_to": email_to})
                st.success("Alert preferences saved.")
        st.divider()
        st.subheader("Privacy & account security")
        st.write("- Your data is stored locally in the project's SQLite database (`data/diagnostics.db`).")
        st.write("- Passwords are hashed (PBKDF2-SHA256); plain passwords are not stored.")
        st.write("- Vehicle/sensor records are associated with your account and selected vehicle.")
        st.write("- Export your reports before deleting records. Admin access is role-based.")
