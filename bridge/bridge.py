import json
import sys
import os
import traceback
import math
from datetime import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

from modules import database, auth, prediction_model
from modules.data_processing import sensor_health, overall_health, risk_level, reading_to_model_frame, load_dataset
from modules.rule_engine import forward_chain, diagnose_symptoms
from modules.explanation_engine import build_explanation
from modules.alert_manager import evaluate_alerts, alert_summary
from modules.sensor_simulator import VehicleSimulator, SCENARIOS
from modules.obd_connector import SimulatedSensorSource, ObdIiSensorSource, source_label
from modules.config import VEHICLE_ID, SENSOR_SPECS, LIVE_SENSOR_FIELDS, FAULT_MODEL_PATH, BINARY_MODEL_PATH

# stateful simulators kept in-process per session key
_SIMULATORS = {}
_OBD = None

def _sanitize(obj):
    if obj is None or isinstance(obj, (str, bool, int)):
        return obj
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return obj
    if isinstance(obj, dict):
        return {str(k): _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_sanitize(v) for v in obj]
    if hasattr(obj, "item"):
        try:
            return _sanitize(obj.item())
        except Exception:
            pass
    try:
        import pandas as _pd
        if isinstance(obj, _pd.Timestamp):
            if _pd.isna(obj):
                return None
            return obj.isoformat(sep=" ")
    except Exception:
        pass
    try:
        if obj != obj:
            return None
    except Exception:
        pass
    return obj


def ok(data=None):
    payload = {"ok": True, "data": _sanitize(data)}
    print(json.dumps(payload, allow_nan=False, default=str))

def err(message, details=None):
    payload = {"ok": False, "error": str(message), "details": _sanitize(details)}
    print(json.dumps(payload, allow_nan=False, default=str))

def get_payload():
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    return json.loads(raw)

def cmd_health(args):
    model, meta = prediction_model.load_fault_model()
    binary = prediction_model.load_binary_model()
    db = database.database_stats()
    ok({
        "status": "ok",
        "db": db,
        "fault_model_available": model is not None,
        "binary_model_available": binary is not None,
        "model_metadata": meta,
        "vehicle_id": VEHICLE_ID,
        "sensor_specs": SENSOR_SPECS,
        "live_fields": LIVE_SENSOR_FIELDS,
    })

def _user_payload(user):
    return {
        "id": int(user["id"]),
        "name": user["name"],
        "email": user["email"],
        "username": user["username"],
        "is_admin": bool(user["is_admin"]) if "is_admin" in user.keys() else False,
    }

def cmd_auth_register(args):
    try:
        user = auth.register(
            args.get("name", ""),
            args.get("email", ""),
            args.get("password", ""),
            args.get("confirm", args.get("password", "")),
        )
        full = database.get_user(int(user["id"]))
        payload = _user_payload(full) if full else user
        ok(payload)
    except Exception as e:
        err(str(e))

def cmd_auth_login(args):
    try:
        user = auth.authenticate(args.get("identifier", ""), args.get("password", ""))
        if not user:
            return err("Invalid email/username or password.")
        full = database.get_user(int(user["id"]))
        if full:
            database.record_login(int(full["id"]))
            return ok(_user_payload(full))
        ok(user)
    except Exception as e:
        err(str(e))

def cmd_auth_recover_username(args):
    try:
        result = auth.find_username(args.get("email", ""))
        if not result:
            return err("No account found for that email.")
        ok(result)
    except Exception as e:
        err(str(e))

def cmd_auth_reset_password(args):
    try:
        result = auth.reset_password(
            args.get("email", ""),
            args.get("username", ""),
            args.get("new_password", ""),
            args.get("confirm", args.get("new_password", "")),
        )
        ok({"reset": True, **(result or {})})
    except Exception as e:
        err(str(e))

def cmd_users_list(args):
    users = database.get_users()
    ok(users.to_dict(orient="records"))

def cmd_users_delete(args):
    database.delete_user(int(args["user_id"]))
    ok({"deleted": True})

def cmd_user_get(args):
    u = database.get_user(int(args["user_id"]))
    if not u:
        return err("User not found")
    ok({"id": u["id"], "name": u["name"], "email": u["email"], "username": u["username"], "is_admin": bool(u["is_admin"]), "created_at": u["created_at"], "last_login": u["last_login"]})

def cmd_scenarios(args):
    out = []
    for k,v in SCENARIOS.items():
        out.append({"id": k, "label": v.get("label", k), "cycle": bool(v.get("cycle"))})
    ok(out)

def cmd_sim_read(args):
    key = args.get("key","default")
    scenario = args.get("scenario","normal")
    vehicle_id = args.get("vehicle_id", VEHICLE_ID)
    sim = _SIMULATORS.get(key)
    if sim is None or sim.vehicle_id != vehicle_id:
        sim = VehicleSimulator(vehicle_id=vehicle_id, scenario=scenario)
        # warm up a bit
        for _ in range(6):
            sim.step()
        _SIMULATORS[key] = sim
    else:
        sim.set_scenario(scenario)
    reading = sim.step()
    ok(reading)

def cmd_sim_reset(args):
    key = args.get("key","default")
    scenario = args.get("scenario","normal")
    vehicle_id = args.get("vehicle_id", VEHICLE_ID)
    sim = VehicleSimulator(vehicle_id=vehicle_id, scenario=scenario)
    _SIMULATORS[key] = sim
    ok({"reset": True})

def cmd_obd_status(args):
    global _OBD
    if _OBD is None:
        _OBD = ObdIiSensorSource(port=args.get("port"), baudrate=args.get("baudrate"))
    ok({
        "connected": _OBD.is_connected(),
        "status": _OBD.status(),
        "name": _OBD.name,
        "description": _OBD.description,
        "available_sensors": _OBD.available_sensors(),
        "unsupported_sensors": _OBD.unsupported_sensors(),
        "last_error": getattr(_OBD, "last_error", ""),
        "label": source_label(_OBD),
    })

def cmd_obd_connect(args):
    global _OBD
    _OBD = ObdIiSensorSource(port=args.get("port"), baudrate=args.get("baudrate"))
    connected = _OBD.connect()
    ok({"connected": connected, "status": _OBD.status(), "last_error": getattr(_OBD,"last_error",""), "label": source_label(_OBD)})

def cmd_obd_disconnect(args):
    global _OBD
    if _OBD is not None:
        _OBD.disconnect()
    ok({"connected": False, "status": "NOT CONNECTED - NO REAL VEHICLE DATA"})

def cmd_obd_read(args):
    global _OBD
    if _OBD is None or not _OBD.is_connected():
        return err("OBD adapter is not connected. No real vehicle data available.")
    reading = _OBD.read()
    if reading is None:
        return err("No reading available from OBD adapter. No fake data was generated.")
    ok(reading)

def cmd_analyze(args):
    reading = args.get("reading") or {}
    vehicle = args.get("vehicle")
    reading.setdefault("source_mode", "SIMULATION")
    reading.setdefault("vehicle_id", VEHICLE_ID)
    health = sensor_health(reading)
    pred = prediction_model.predict(reading, vehicle)
    rules = forward_chain(reading)
    explanation = build_explanation(reading, vehicle=vehicle, model_result=pred, rule_result=rules)
    bp = pred.get("breakdown_probability")
    overall = overall_health(reading, bp)
    risk = risk_level(bp) if bp is not None else explanation.get("risk_level", "HEALTHY")
    alert_result = evaluate_alerts(reading, source_mode=reading.get("source_mode","SIMULATION"))
    result = {
        "reading": reading,
        "health": {"sensor_health": health, "overall_health": overall},
        "risk_level": risk,
        "prediction": pred,
        "rule_engine": rules,
        "explanation": explanation,
        "alerts": alert_result.get("alerts", []),
        "alert_summary": alert_summary(),
    }
    if args.get("persist", False):
        rid = database.insert_reading(reading)
        primary = explanation.get("primary_fault") or pred.get("model_fault")
        conf = explanation.get("confidence") or pred.get("model_confidence") or 0
        record = {
            "timestamp": reading.get("timestamp"),
            "source_mode": reading.get("source_mode"),
            "vehicle_id": reading.get("vehicle_id"),
            "engine_temperature_c": reading.get("engine_temperature_c"),
            "engine_rpm": reading.get("engine_rpm"),
            "battery_voltage_v": reading.get("battery_voltage_v"),
            "oil_pressure": reading.get("oil_pressure"),
            "fuel_level_pct": reading.get("fuel_level_pct"),
            "vehicle_speed_kmh": reading.get("vehicle_speed_kmh"),
            "coolant_temperature_c": reading.get("coolant_temperature_c"),
            "vibration_level": reading.get("vibration_level"),
            "model_fault": pred.get("model_fault"),
            "model_confidence": pred.get("model_confidence"),
            "breakdown_probability": pred.get("breakdown_probability"),
            "primary_fault": primary,
            "risk_level": risk,
            "confidence": conf,
            "symptoms": explanation.get("symptoms", []),
            "causes": explanation.get("causes", []),
            "actions": explanation.get("actions", []),
            "rules": [r.get("rule_id") for r in rules.get("triggered_rules", [])],
            "explanation": explanation.get("reason"),
        }
        pid = database.insert_prediction(record)
        result["stored"] = {"reading_id": rid, "prediction_id": pid}
    ok(result)

def cmd_diagnose_symptoms(args):
    selected = args.get("symptoms", [])
    result = diagnose_symptoms(selected)
    primary = result.get("primary_fault")
    if isinstance(primary, dict):
        primary_name = primary.get("fault")
        confidence = primary.get("confidence")
    else:
        primary_name = primary
        confidence = result.get("confidence")
    if args.get("persist", True):
        database.insert_diagnosis({
            "timestamp": datetime.now().replace(microsecond=0).isoformat(sep=" "),
            "source": "manual",
            "symptoms": ", ".join(selected),
            "primary_fault": primary_name,
            "risk_level": result.get("risk_level"),
            "confidence": confidence,
            "result": result,
        })
    # normalize for client: provide primary_fault as object
    normalized = dict(result)
    if not isinstance(primary, dict):
        normalized["primary_fault"] = {
            "fault": primary_name,
            "confidence": confidence or 0,
            "reason": result.get("explanation") or "",
            "actions": (result.get("matched_rules") or [{}])[0].get("actions", []) if result.get("matched_rules") else [],
        }
    ok({"diagnosis": normalized})

def cmd_history_readings(args):
    limit = int(args.get("limit", 200))
    df = database.get_readings(limit=limit)
    ok(df.to_dict(orient="records"))

def cmd_history_predictions(args):
    limit = int(args.get("limit", 200))
    df = database.get_predictions(limit=limit)
    ok(df.to_dict(orient="records"))

def cmd_history_diagnoses(args):
    limit = int(args.get("limit", 200))
    df = database.get_diagnoses(limit=limit)
    ok(df.to_dict(orient="records"))

def cmd_history_sessions(args):
    limit = int(args.get("limit", 100))
    df = database.get_sessions(limit=limit)
    ok(df.to_dict(orient="records"))

def cmd_alerts_active(args):
    df = database.get_active_alerts()
    ok(df.to_dict(orient="records"))

def cmd_alerts_all(args):
    df = database.get_alerts(limit=int(args.get("limit", 300)))
    ok(df.to_dict(orient="records"))

def cmd_alerts_ack(args):
    database.acknowledge_alert(int(args["id"]))
    ok({"acknowledged": True})

def cmd_alerts_ack_all(args):
    n = database.acknowledge_all_alerts()
    ok({"acknowledged": n})

def cmd_stats(args):
    ok(database.database_stats())

def cmd_vehicles_list(args):
    # Expose the 5 reference profiles as selectable demo profiles (no fake real data)
    profiles = [
        {"id":"toyota","label":"Toyota Camry Hybrid 2021","vehicle_id":"TOYOTA-CAMRY-2021","image":"/assets/toyota.jpg"},
        {"id":"bmw","label":"BMW 320d 2020","vehicle_id":"BMW-320D-2020","image":"/assets/bmw.jpg"},
        {"id":"ford","label":"Ford F-150 2019","vehicle_id":"FORD-F150-2019","image":"/assets/ford.jpg"},
        {"id":"hyundai","label":"Hyundai Kona Electric 2022","vehicle_id":"HYUNDAI-KONA-2022","image":"/assets/hyundai.jpg"},
        {"id":"tata","label":"Tata Nexon EV 2023","vehicle_id":"TATA-NEXON-2023","image":"/assets/tesla.svg"},
    ]
    ok({"default_vehicle_id": VEHICLE_ID, "profiles": profiles})

COMMANDS = {
    "health": cmd_health,
    "auth.register": cmd_auth_register,
    "auth.login": cmd_auth_login,
    "auth.recover_username": cmd_auth_recover_username,
    "auth.reset_password": cmd_auth_reset_password,
    "users.list": cmd_users_list,
    "users.delete": cmd_users_delete,
    "users.get": cmd_user_get,
    "scenarios": cmd_scenarios,
    "sim.read": cmd_sim_read,
    "sim.reset": cmd_sim_reset,
    "obd.status": cmd_obd_status,
    "obd.connect": cmd_obd_connect,
    "obd.disconnect": cmd_obd_disconnect,
    "obd.read": cmd_obd_read,
    "analyze": cmd_analyze,
    "diagnose_symptoms": cmd_diagnose_symptoms,
    "history.readings": cmd_history_readings,
    "history.predictions": cmd_history_predictions,
    "history.diagnoses": cmd_history_diagnoses,
    "history.sessions": cmd_history_sessions,
    "alerts.active": cmd_alerts_active,
    "alerts.all": cmd_alerts_all,
    "alerts.ack": cmd_alerts_ack,
    "alerts.ack_all": cmd_alerts_ack_all,
    "stats": cmd_stats,
    "vehicles.list": cmd_vehicles_list,
}

def main():
    if len(sys.argv) < 2:
        return err("Missing command")
    cmd = sys.argv[1]
    fn = COMMANDS.get(cmd)
    if not fn:
        return err(f"Unknown command: {cmd}")
    try:
        args = get_payload()
        fn(args)
    except Exception as e:
        err(str(e), traceback.format_exc())

if __name__ == "__main__":
    main()
