# AI + IDA Explainable Car Breakdown Prediction System

Upgraded Streamlit-based vehicle diagnostic platform (academic prototype). It combines live/simulated sensor monitoring, rule-based expert reasoning (forward + backward chaining), a trained ML model, explainable outputs, and per-user/per-vehicle history.

## What was preserved
- Existing Python + Streamlit modular architecture.
- Existing datasets and trained models (`data/`, `models/`, `app/car_breakdown_model.pkl`).
- **Forward chaining and backward chaining** in `modules/rule_engine.py` (`forward_chain()`, `backward_chain()`).

## Key features
- **Authentication**: register, login, forgot-password (self-service reset by registered email+username), logout, PBKDF2-hashed passwords, role-based access.
- **Admin Portal (hidden)**: the Admin Portal is not listed in the normal user navigation. On the login page, double-click the car image to open the role-protected admin sign-in.
- **Multi-vehicle garage**: Sedan, SUV, Hatchback, EV, Hybrid, Sports Car, Pickup, Luxury Car. Add/edit/delete/select active vehicle. Dashboard/monitoring/alerts/history/analytics are scoped to active vehicle.
- **Live monitoring**: engine temp, RPM, battery voltage, oil pressure, coolant temp, fuel, speed, vibration, tire pressure, brake temp, EV battery health, motor temp, engine load. Shows status/ranges/timestamps and simulated-vs-real source labels.
- **OBD-II**: modular real-adapter interface (`modules/obd_connector.py`). Unsupported values are shown unavailable (never fabricated). Use simulation when hardware is unavailable.
- **IDA analytics**: mean/median/std/min/max, z-score anomaly table, correlation heatmap, time-series trends, daily/weekly/monthly aggregation, component/fault stats, CSV exports.
- **AI diagnosis**: trained ML model + rule-based expert system + forward/backward chaining. Explains symptoms, triggered rules, likely causes, confidence/risk factors, and recommendations. No fabricated confidence scores.
- **Alerts & health**: warning/critical alerts, per-vehicle alert history, component-wise health scores, health-decrease reasons.
- **Manual diagnosis**: symptom selection, rule-based analysis, save/download report.
- **History/exports**: prediction/diagnosis/sensor/session history, CSV exports, JSON report download.
- **Settings**: profile, profile picture, password change, default vehicle, theme preference, sensor interval, units, alert preferences, privacy/security notes.
- **Admin portal**: users, vehicles, alerts/readings/predictions/sessions/trips overview, rule list view, CSV exports. Login history covers all accounts (user and admin), with role/account filters, CSV export, single-entry delete and clear-all (admin only). SMTP host, sender email, app password and STARTTLS are admin-only; normal users only enter their own recipient address on the Alerts page.

## Project structure
- `app.py` - Streamlit entry/auth/navigation.
- `pages/` - UI pages (dashboard, live monitoring, AI diagnosis, explainable AI, manual diagnosis, analytics, alerts, history, garage, maintenance, trips/health, settings, admin).
- `components/admin_car_logo/` - custom Streamlit component that provides the real double-click car-image trigger.
- `modules/` - config, auth, database, simulator, OBD connector, rule engine, prediction model, explanation engine, alerts, UI helpers.
- `data/` - CSV datasets and SQLite DB (`diagnostics.db`).
- `models/` - trained model artifacts.
- `tests/` - pytest tests.

## Setup (VS Code / Windows PowerShell)
```powershell
cd C:\Users\Lenovo\OneDrive\Desktop\Car_Breakdown
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Run
```powershell
streamlit run app.py
```
Open: http://localhost:8501

## Tests
```powershell
python -m pytest -q
```

## Database
- SQLite file: `data/diagnostics.db` (auto-created/migrated on startup).
- Startup migrations also repair older databases whose maintenance/fuel foreign keys were left pointing at `vehicles_old`.
- Monitoring sessions are scoped to the account that started them; legacy sessions without an owner remain visible so they can still be saved as trip reports.
- Stores users, vehicles, readings, predictions, diagnoses, alerts, sessions, trips, maintenance/fuel, notification settings.

## Simulation vs real OBD-II
- **Simulation (default/demo):** generates realistic readings locally and labels them as SIMULATION.
- **Real OBD-II:** connect a supported ELM327-compatible adapter in Live Monitoring. Only available real values are shown; unsupported sensor fields remain unavailable.

## Notes / safety
- Academic prototype, not a certified diagnostic device.
- Predictions are evidence-based/rule-based suggestions; confirm with a qualified mechanic.
- Do not expose the local DB publicly; use strong passwords.

## Quick demo flow
1. Create account / login (or double-click the car image on the login page for Admin Portal).
2. Add a vehicle in My Vehicles and set active.
3. Open Live Monitoring, connect simulator, start monitoring.
4. Check Overview, AI Diagnosis, Explainable AI, IDA Analytics, Alerts, History.
5. Run Manual Diagnosis and export/save report.
6. Review Settings/Admin Portal.
