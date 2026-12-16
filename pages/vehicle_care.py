"""Vehicle care: maintenance log, reminders, fuel fills and running costs."""

from __future__ import annotations

from datetime import date, datetime, timedelta

import pandas as pd
import streamlit as st

from modules import auth, database
from modules.ui_helpers import csv_download, empty_state, page_header

_SERVICE_TYPES = [
    "Oil change", "Brake check", "Tyre rotation", "Filter replacement",
    "Battery check", "Coolant top-up", "Other",
]


def _require_car():
    user = auth.current_user()
    if not user:
        st.warning("Please log in to track vehicle care.")
        return None, None
    car = auth.current_vehicle()
    if not car:
        st.info("Add a car in My Garage first.")
        return user, None
    return user, car


def render() -> None:
    page_header(
        "Vehicle Care",
        "Service reminders, maintenance history, fuel fills and cost per kilometre.",
        "🛠️",
    )
    user, car = _require_car()
    if not user or not car:
        return
    st.caption(f"🚙 Tracking **{auth.vehicle_label(car)}** — switch cars from the sidebar.")
    tab_service, tab_fuel = st.tabs(["🔧 Service log", "⛽ Fuel & running cost"])
    with tab_service:
        _service_tab(user, car)
    with tab_fuel:
        _fuel_tab(user, car)


def _service_tab(user: dict, car: dict) -> None:
    st.subheader("Reminders")
    services = database.get_services(user["id"], car["id"])
    today = date.today()
    upcoming = []
    if not services.empty:
        for _, row in services.iterrows():
            due_date = str(row.get("next_due_date") or "")
            due_km = row.get("next_due_km")
            reasons = []
            if due_date:
                try:
                    due = datetime.fromisoformat(due_date).date()
                    if due <= today + timedelta(days=30):
                        reasons.append(f"due {due.isoformat()}")
                except ValueError:
                    pass
            if due_km and float(due_km) <= float(car.get("mileage_km") or 0) + 2000:
                reasons.append(f"due by {int(due_km):,} km")
            if reasons:
                upcoming.append((row["service_type"], ", ".join(reasons)))
    if upcoming:
        for name, reason in upcoming:
            st.warning(f"🔔 **{name}** — {reason}")
    else:
        st.success("Nothing due soon.")

    st.subheader("Add a service record")
    with st.form("service_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            service_date = st.date_input("Service date", today)
            service_type = st.selectbox("Service type", _SERVICE_TYPES)
            odometer = st.number_input(
                "Odometer (km)", 0, 2_000_000,
                int(car.get("mileage_km") or 0), step=1000,
            )
            cost = st.number_input("Cost (₹)", 0.0, 1_000_000.0, 0.0, step=100.0)
        with c2:
            next_due_date = st.date_input("Next due date (optional)", today + timedelta(days=180))
            set_due_date = st.checkbox("Set a next due date")
            next_due_km = st.number_input(
                "Next due odometer (optional)", 0, 2_000_000, 0, step=1000
            )
            notes = st.text_area("Notes", placeholder="e.g. 5W-30 fully synthetic")
        if st.form_submit_button("➕ Save service", type="primary", width="stretch"):
            database.add_service(user["id"], car["id"], {
                "service_date": service_date.isoformat(),
                "service_type": service_type,
                "odometer_km": int(odometer),
                "cost": float(cost),
                "next_due_date": next_due_date.isoformat() if set_due_date else "",
                "next_due_km": int(next_due_km) or None,
                "notes": notes.strip(),
            })
            st.success("Service saved.")
            st.rerun()

    st.subheader("History")
    if services.empty:
        empty_state("No services recorded yet.")
        return
    display = services[[
        "id", "service_date", "service_type", "odometer_km", "cost",
        "next_due_date", "notes",
    ]]
    st.dataframe(display, width="stretch", hide_index=True)
    csv_download(services, "service_history.csv", "⬇️ Download service history")
    with st.expander("Delete a service record"):
        service_id = st.selectbox("Record", services["id"].tolist())
        if st.button("Delete selected service"):
            database.delete_service(user["id"], int(service_id))
            st.success("Service record deleted.")
            st.rerun()


def _fuel_tab(user: dict, car: dict) -> None:
    st.subheader("Add a fuel fill")
    with st.form("fuel_form", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            fill_date = st.date_input("Fill date", date.today())
            odometer = st.number_input(
                "Odometer (km)", 0, 2_000_000,
                int(car.get("mileage_km") or 0), step=1000,
            )
            litres = st.number_input("Litres", 0.0, 500.0, 30.0, step=0.5)
        with c2:
            amount = st.number_input("Amount paid (₹)", 0.0, 100_000.0, 0.0, step=100.0)
            fuel_type = st.selectbox(
                "Fuel", ["Petrol", "Diesel", "CNG", "Electric", "Other"],
                index=0 if car.get("fuel_type") not in ["Diesel", "CNG", "Electric"] else
                ["Petrol", "Diesel", "CNG", "Electric", "Other"].index(car["fuel_type"]),
            )
            station = st.text_input("Station / place", placeholder="e.g. HP Pump, Ring Road")
            notes = st.text_input("Notes (optional)")
        if st.form_submit_button("⛽ Save fill", type="primary", width="stretch"):
            database.add_fuel(user["id"], car["id"], {
                "fill_date": fill_date.isoformat(),
                "odometer_km": int(odometer),
                "litres": float(litres),
                "amount": float(amount),
                "fuel_type": fuel_type,
                "station": station.strip(),
                "notes": notes.strip(),
            })
            st.success("Fuel fill saved.")
            st.rerun()

    fills = database.get_fuel_log(user["id"], car["id"])
    st.subheader("Running cost")
    if fills.empty:
        empty_state("Add at least one fuel fill to see costs.")
        return
    ordered = fills.sort_values(["odometer_km", "fill_date"]).reset_index(drop=True)
    distances = ordered["odometer_km"].diff()
    kmpl = distances / ordered["litres"].replace(0, pd.NA)
    cost_per_km = ordered["amount"] / distances.replace(0, pd.NA)
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total spent", f"₹{float(ordered['amount'].sum()):,.0f}")
    m2.metric("Total fuel", f"{float(ordered['litres'].sum()):,.1f} L")
    m3.metric("Avg mileage", f"{float(kmpl.dropna().mean()):.1f} km/L" if kmpl.notna().any() else "n/a")
    m4.metric("Cost / km", f"₹{float(cost_per_km.dropna().mean()):.2f}" if cost_per_km.notna().any() else "n/a")

    st.subheader("Fill history")
    st.dataframe(
        fills[["id", "fill_date", "odometer_km", "litres", "amount", "fuel_type", "station"]],
        width="stretch", hide_index=True,
    )
    csv_download(fills, "fuel_history.csv", "⬇️ Download fuel history")
    with st.expander("Delete a fuel record"):
        fill_id = st.selectbox("Record", fills["id"].tolist())
        if st.button("Delete selected fill"):
            database.delete_fuel(user["id"], int(fill_id))
            st.success("Fuel record deleted.")
            st.rerun()
