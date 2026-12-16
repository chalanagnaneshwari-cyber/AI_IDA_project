"""Garage page: add, edit and switch between the user's vehicles."""

from __future__ import annotations

from datetime import datetime
import html

import streamlit as st

from modules import auth, database
from modules.ui_helpers import page_header

from modules.config import VEHICLE_TYPES
_FUEL_TYPES = ["Petrol", "Diesel", "CNG", "Electric", "Hybrid", "Other"]
_TRANSMISSIONS = ["Manual", "Automatic", "AMT", "CVT", "Other"]


def _field(saved: dict, key: str, default=""):
    return saved.get(key) if saved.get(key) not in (None, "") else default


def _car_name(car) -> str:
    return " ".join(filter(None, [car["brand"], car["model"]])) or "Untitled car"


def render() -> None:
    page_header(
        "My Garage",
        "Add as many cars as you like — the active one drives your readings and predictions.",
        "🚙",
    )

    user = auth.current_user()
    if not user:
        st.warning("Please log in to manage your vehicles.")
        return

    cars = auth.all_vehicles()
    this_year = datetime.now().year
    editing_id = st.session_state.get("editing_vehicle_id")
    editing = next((car for car in cars if car["id"] == editing_id), None)

    st.markdown(
        """
        <div class="card">
          <div class="small">YOUR GARAGE</div>
          <div style="font-size:1.05rem;font-weight:800;color:#eaf8ff;margin-top:8px">
            One place for all your cars.
          </div>
          <div style="color:#9eb6d0;margin-top:6px;line-height:1.7">
            Pick the active car in the sidebar or below. New readings, predictions,
            service reminders and fuel records follow that car.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.subheader("Saved vehicles")
    if not cars:
        st.info("No cars yet. Use the form below to add your first one.")
    else:
        for car in cars:
            label = _car_name(car)
            number = car["vehicle_number"] or "No number"
            badge = "**ACTIVE**" if car["is_active"] else "inactive"
            left, mid, right = st.columns([4, 1, 2])
            with left:
                st.markdown(f"🚙 **{label}** · {number} · {badge}")
            with mid:
                if st.button("Use this car", key=f"activate_{car['id']}", width="stretch"):
                    st.session_state["pending_active_vehicle"] = int(car["id"])
                    st.rerun()
            with right:
                if st.button("Edit", key=f"edit_{car['id']}"):
                    st.session_state["editing_vehicle_id"] = car["id"]
                    st.rerun()
                if st.button("Delete", key=f"delete_{car['id']}"):
                    database.delete_vehicle(user["id"], car["id"])
                    if editing_id == car["id"]:
                        st.session_state.pop("editing_vehicle_id", None)
                    st.success("Car removed.")
                    st.rerun()

    st.divider()
    st.subheader("Edit car" if editing else "Add a car")
    if editing:
        st.caption(f"Editing: {_car_name(editing)} ({editing['vehicle_number'] or 'no number'})")
        if st.button("Cancel edit"):
            st.session_state.pop("editing_vehicle_id", None)
            st.rerun()
    saved = editing or {}

    with st.form(f"vehicle_form_{editing_id or 'new'}", clear_on_submit=False):
        left, right = st.columns(2)
        with left:
            brand = st.text_input(
                "Car brand name *", value=str(_field(saved, "brand")),
                placeholder="e.g. Maruti Suzuki, Toyota, Hyundai",
            )
            model = st.text_input(
                "Model / variant", value=str(_field(saved, "model")),
                placeholder="e.g. Baleno, Swift Dzire VXI",
            )
            vehicle_number = st.text_input(
                "Vehicle number", value=str(_field(saved, "vehicle_number")),
                placeholder="e.g. KA53GV3618",
            ).upper()
            vehicle_type = st.selectbox(
                "Vehicle type", VEHICLE_TYPES,
                index=VEHICLE_TYPES.index(_field(saved, "vehicle_type", "Sedan"))
                if _field(saved, "vehicle_type", "Sedan") in VEHICLE_TYPES else 0,
            )
            fuel_type = st.selectbox(
                "Fuel type", _FUEL_TYPES,
                index=_FUEL_TYPES.index(_field(saved, "fuel_type", "Petrol"))
                if _field(saved, "fuel_type", "Petrol") in _FUEL_TYPES else 0,
            )
        with right:
            year_value = int(_field(saved, "manufacture_year", min(2020, this_year)))
            manufacture_year = st.number_input(
                "Manufacturing year", 1980, this_year + 1, year_value
            )
            mileage_value = int(_field(saved, "mileage_km", 50000))
            mileage_km = st.number_input(
                "Current mileage (km)", 0, 1_000_000, mileage_value, step=1000
            )
            transmission = st.selectbox(
                "Transmission", _TRANSMISSIONS,
                index=_TRANSMISSIONS.index(_field(saved, "transmission", "Manual"))
                if _field(saved, "transmission", "Manual") in _TRANSMISSIONS else 0,
            )
            color = st.text_input(
                "Colour", value=str(_field(saved, "color")), placeholder="e.g. Navy Blue"
            )
            engine_number = st.text_input(
                "Engine / chassis number (optional)",
                value=str(_field(saved, "engine_number")),
            ).upper()

        values = {
            "brand": brand.strip(), "model": model.strip(),
            "vehicle_number": vehicle_number.strip(),
            "vehicle_type": vehicle_type,
            "manufacture_year": int(manufacture_year), "fuel_type": fuel_type,
            "transmission": transmission, "color": color.strip(),
            "mileage_km": int(mileage_km), "engine_number": engine_number.strip(),
        }
        submitted = st.form_submit_button(
            "💾 Update car" if editing else "➕ Add car",
            use_container_width=True, type="primary",
        )
        if submitted:
            if not values["brand"]:
                st.error("Please enter the car brand name.")
            else:
                relabelled = 0
                if editing:
                    old_number = str(editing["vehicle_number"] or "").strip()
                    database.update_vehicle(user["id"], editing["id"], values)
                    if editing["is_active"] and old_number != values["vehicle_number"]:
                        relabelled = database.relabel_vehicle(old_number, values["vehicle_number"])
                    st.session_state.pop("editing_vehicle_id", None)
                else:
                    vehicle_id = database.add_vehicle(user["id"], values)
                    if database.get_active_vehicle(user["id"])["id"] == vehicle_id:
                        relabelled = database.relabel_demo_vehicle(values["vehicle_number"])
                st.success(
                    "Saved. "
                    + (f"Updated {relabelled} older records to match. " if relabelled else "")
                    + "Switch cars from the sidebar any time."
                )
                st.rerun()

    st.divider()
    st.subheader("Active car snapshot")
    current = auth.current_vehicle()
    if not current:
        st.info("No active car yet.")
        return
    snapshot = " · ".join(
        html.escape(str(value or "—"))
        for value in (
            current["manufacture_year"], current["fuel_type"],
            current["transmission"], current["color"],
        )
    )
    c1, c2, c3 = st.columns(3)
    c1.metric("Car", _car_name(current))
    c2.metric("Vehicle number", current["vehicle_number"] or "Not provided")
    c3.metric("Mileage", f"{int(current['mileage_km'] or 0):,} km" if current["mileage_km"] else "n/a")
    st.markdown(
        f"""
        <div class="card" style="margin-top:14px">
          <div class="small">PROFILE SNAPSHOT</div>
          <div style="color:#d9eaf7;line-height:1.9;margin-top:8px">{snapshot}</div>
          <div class="small" style="margin-top:8px">
            Last updated: {html.escape(str(current['updated_at']))}
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
