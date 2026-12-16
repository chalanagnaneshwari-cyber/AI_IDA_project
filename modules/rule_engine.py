"""Rule-based expert system with forward and backward chaining.

The knowledge base stores sensor conditions, symptom conditions, possible
faults, explanations and recommendations. Forward chaining starts from
sensor/symptom facts; backward chaining starts from a suspected fault and
checks whether the available evidence supports it. Both paths return a trace
of the rules that were evaluated so the reasoning can be shown in the UI.

The wording is deliberately cautious ("possible fault", "evidence suggests"):
the system never claims a confirmed mechanical failure.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .config import LIVE_SENSOR_FIELDS, SENSOR_SPECS, format_value, sensor_status
from .data_processing import numeric_value

SEVERITY_RANK = {"INFO": 0, "WARNING": 1, "CRITICAL": 2}


@dataclass(frozen=True)
class Rule:
    rule_id: str
    fault: str
    severity: str
    confidence: float
    conditions: tuple[dict[str, Any], ...]
    symptoms: tuple[str, ...]
    causes: tuple[str, ...]
    actions: tuple[str, ...]
    reason: str
    category: str = "sensor"


def _cond(field_name: str, op: str, value: Any, label: str) -> dict[str, Any]:
    return {"field": field_name, "op": op, "value": value, "label": label}


# ---------------------------------------------------------------------------
# Knowledge base — sensor rules
# ---------------------------------------------------------------------------

SENSOR_RULES: tuple[Rule, ...] = (
    Rule(
        "R-ENG-01", "Engine Overheating", "CRITICAL", 0.90,
        (_cond("engine_temperature_c", "gte", 110, "Engine temperature ≥ 110 °C"),),
        ("Engine temperature above safe limit", "Possible coolant loss"),
        ("Low coolant level", "Cooling fan or radiator fault", "Thermostat stuck closed"),
        ("Stop the vehicle safely.", "Allow the engine to cool before checking the coolant.",
         "Inspect the cooling system and thermostat."),
        "The measured engine temperature is above the defined safe operating range.",
    ),
    Rule(
        "R-ENG-02", "Engine Overheating", "WARNING", 0.58,
        (_cond("engine_temperature_c", "between", (100, 110), "Engine temperature 100–110 °C"),),
        ("Engine temperature trending high",),
        ("Low coolant level", "Heavy load or hot ambient conditions"),
        ("Monitor the temperature gauge.", "Check coolant level when the engine is cold.",
         "Avoid sustained high-load driving."),
        "The engine temperature is elevated but not yet at the critical threshold.",
    ),
    Rule(
        "R-COOL-01", "Cooling System Failure", "CRITICAL", 0.86,
        (
            _cond("coolant_level", "eq", "low", "Coolant level reported low"),
            _cond("coolant_temperature_c", "gte", 105, "Coolant temperature ≥ 105 °C"),
        ),
        ("Low coolant level", "High coolant temperature"),
        ("Coolant leak", "Faulty radiator cap", "Water pump or fan malfunction"),
        ("Stop the vehicle and let it cool.", "Inspect hoses, radiator and water pump.",
         "Do not open the radiator cap while hot."),
        "Low coolant together with high coolant temperature suggests the cooling system may not be maintaining temperature.",
    ),
    Rule(
        "R-COOL-02", "Cooling System Failure", "WARNING", 0.62,
        (_cond("coolant_temperature_c", "gte", 112, "Coolant temperature ≥ 112 °C"),),
        ("Coolant temperature unusually high",),
        ("Cooling fan fault", "Radiator restriction", "Low coolant level"),
        ("Check coolant level and fans.", "Have the cooling system pressure-tested."),
        "The coolant temperature is above the normal operating range.",
    ),
    Rule(
        "R-BAT-01", "Battery Failure", "CRITICAL", 0.88,
        (_cond("battery_voltage_v", "lte", 11.7, "Battery voltage ≤ 11.7 V"),),
        ("Battery voltage critically low", "Possible difficulty starting"),
        ("Discharged or ageing battery", "Loose or corroded terminals", "Charging system fault"),
        ("Check battery terminals and charge the battery.",
         "Test the battery under load.", "Avoid long waits with the engine off."),
        "Battery voltage is below the normal range, which may prevent reliable starting.",
    ),
    Rule(
        "R-BAT-02", "Battery Failure", "WARNING", 0.55,
        (_cond("battery_voltage_v", "between", (11.7, 12.0), "Battery voltage 11.7–12.0 V"),),
        ("Battery voltage slightly low",),
        ("Ageing battery", "Short trips", "Parasitic electrical drain"),
        ("Monitor voltage.", "Have the battery tested at the next service."),
        "The battery voltage is lower than usual and may need attention.",
    ),
    Rule(
        "R-ALT-01", "Alternator Problem", "CRITICAL", 0.82,
        (_cond("battery_voltage_v", "gte", 15.5, "Charging voltage ≥ 15.5 V"),),
        ("Charging voltage unusually high",),
        ("Faulty voltage regulator", "Alternator fault", "Incorrect sensor reading"),
        ("Avoid electrical damage: switch off nonessential loads.",
         "Have the charging system tested with a multimeter."),
        "A charging voltage this high may indicate a regulator or alternator problem.",
    ),
    Rule(
        "R-ALT-02", "Alternator Problem", "WARNING", 0.65,
        (_cond("battery_voltage_v", "between", (14.8, 15.5), "Charging voltage 14.8–15.5 V"),),
        ("Charging voltage above normal range",),
        ("Voltage regulator drift", "Alternator fault"),
        ("Check charging voltage with a multimeter.", "Inspect the alternator and regulator."),
        "The charging voltage is above the typical range for a healthy charging system.",
    ),
    Rule(
        "R-OIL-01", "Low Oil Pressure", "CRITICAL", 0.92,
        (_cond("oil_pressure", "lte", 25, "Oil pressure ≤ 25 psi"),),
        ("Oil pressure critically low",),
        ("Low engine oil level", "Oil pump fault", "Oil leak or wrong oil grade"),
        ("Stop the engine as soon as it is safe.", "Check oil level on level ground.",
         "Do not continue driving until oil pressure is verified."),
        "Oil pressure is below the safe limit, so engine lubrication may be inadequate.",
    ),
    Rule(
        "R-OIL-02", "Low Oil Pressure", "WARNING", 0.62,
        (_cond("oil_pressure", "between", (25, 30), "Oil pressure 25–30 psi"),),
        ("Oil pressure below normal range",),
        ("Slightly low oil level", "Worn oil pump", "Oil thinning at high temperature"),
        ("Check oil level.", "Monitor the oil pressure warning light."),
        "Oil pressure is low enough to warrant an inspection.",
    ),
    Rule(
        "R-OIL-03", "Low Oil Pressure", "WARNING", 0.60,
        (
            _cond("oil_pressure", "lt", 35, "Oil pressure < 35 psi"),
            _cond("engine_rpm", "gte", 3000, "Engine speed ≥ 3000 rpm"),
        ),
        ("Low oil pressure at higher engine speed",),
        ("Low oil level", "Oil pump wear", "Blocked oil pickup"),
        ("Check oil level immediately.", "Have oil pressure tested mechanically."),
        "Oil pressure should rise with engine speed; the observed pressure is low for the current RPM.",
    ),
    Rule(
        "R-FUEL-01", "Fuel System Problem", "CRITICAL", 0.85,
        (_cond("fuel_level_pct", "lte", 7, "Fuel level ≤ 7%"),),
        ("Very low fuel level",),
        ("Vehicle nearly out of fuel", "Fuel gauge or sender fault"),
        ("Refuel as soon as possible.", "If the gauge is inaccurate, inspect the fuel sender."),
        "The fuel level is critically low and may cause the engine to stop.",
    ),
    Rule(
        "R-FUEL-02", "Fuel System Problem", "WARNING", 0.58,
        (_cond("fuel_level_pct", "between", (7, 15), "Fuel level 7–15%"),),
        ("Low fuel level",),
        ("Low fuel", "Fuel gauge calibration"),
        ("Plan a refuelling stop.", "Check the fuel gauge reading."),
        "The remaining fuel is low.",
    ),
    Rule(
        "R-MIS-01", "Engine Misfire", "WARNING", 0.70,
        (
            _cond("vibration_level", "gte", 4.0, "Vibration ≥ 4.0 mm/s"),
            _cond("rpm_speed_mismatch", "gte", 500, "RPM inconsistent with vehicle speed"),
        ),
        ("Rough running", "Irregular engine speed", "Vibration"),
        ("Worn or fouled spark plugs", "Ignition coil fault", "Injector problem"),
        ("Have the ignition system checked.", "Scan for stored OBD-II misfire codes."),
        "Vibration together with an RPM/speed mismatch may indicate combustion irregularity (misfire).",
    ),
    Rule(
        "R-VIB-01", "Abnormal Vibration", "CRITICAL", 0.84,
        (_cond("vibration_level", "gte", 5.0, "Vibration ≥ 5.0 mm/s"),),
        ("Abnormal engine vibration",),
        ("Loose engine mount", "Unbalanced components", "Misfire or accessory fault"),
        ("Inspect engine mounts and accessories.",
         "Avoid high speed until the source of vibration is identified."),
        "Vibration is above the defined threshold and may indicate a mechanical issue.",
    ),
    Rule(
        "R-VIB-02", "Abnormal Vibration", "WARNING", 0.58,
        (_cond("vibration_level", "between", (4.0, 5.0), "Vibration 4.0–5.0 mm/s"),),
        ("Vibration slightly above normal",),
        ("Road surface", "Engine mount wear", "Accessory imbalance"),
        ("Monitor vibration.", "Inspect engine mounts at the next service."),
        "Vibration is elevated but not yet at the critical threshold.",
    ),
    Rule(
        "R-RPM-01", "Abnormal Vibration", "WARNING", 0.55,
        (_cond("engine_rpm", "gte", 4500, "Engine speed >= 4500 rpm"),),
        ("Sustained high engine speed",),
        ("High load driving", "Automatic transmission downshift"),
        ("Ease off the accelerator.", "Check that engine speed returns to normal."),
        "High engine speed increases mechanical stress and vibration.",
    ),
    Rule(
        "R-TIRE-01", "Tire Pressure Abnormality", "CRITICAL", 0.88,
        (_cond("tire_pressure_psi", "lte", 24, "Tire pressure <= 24 psi"),),
        ("Tire pressure critically low", "Risk of tire damage or loss of control"),
        ("Puncture or leak", "Valve fault", "Temperature-related pressure drop"),
        ("Slow down and stop safely.", "Inspect the tire for puncture or damage.", "Inflate/replace before driving further."),
        "Measured tire pressure is below the safe operating threshold.",
    ),
    Rule(
        "R-TIRE-02", "Tire Pressure Abnormality", "WARNING", 0.62,
        (_cond("tire_pressure_psi", "between", (24, 28), "Tire pressure 24-28 psi"),),
        ("Tire pressure below normal range",),
        ("Slow leak", "Under-inflation", "Temperature change"),
        ("Check and inflate tires to recommended pressure.", "Inspect for leaks."),
        "Tire pressure is lower than normal and should be corrected.",
    ),
    Rule(
        "R-TIRE-03", "Tire Pressure Abnormality", "WARNING", 0.60,
        (_cond("tire_pressure_psi", "gte", 40, "Tire pressure >= 40 psi"),),
        ("Tire pressure above normal range",),
        ("Over-inflation", "Heat buildup"),
        ("Reduce pressure to manufacturer recommendation when tires are cold.",),
        "Over-inflated tires can reduce grip and wear unevenly.",
    ),
    Rule(
        "R-BRAKE-01", "Brake Overheat / Brake Issue", "CRITICAL", 0.90,
        (_cond("brake_temperature_c", "gte", 350, "Brake temperature >= 350 C"),),
        ("Brake temperature critically high", "Possible brake fade"),
        ("Excessive braking", "Sticking caliper", "Overloaded vehicle"),
        ("Stop safely and allow brakes to cool.", "Avoid riding brakes downhill.", "Inspect pads/calipers before continuing."),
        "Brake temperature is in a dangerous range where braking performance may drop.",
    ),
    Rule(
        "R-BRAKE-02", "Brake Overheat / Brake Issue", "WARNING", 0.64,
        (_cond("brake_temperature_c", "between", (260, 350), "Brake temperature 260-350 C"),),
        ("Brake temperature elevated",),
        ("Heavy braking", "Dragging brake pad"),
        ("Reduce speed and allow cooling.", "Have brakes inspected if recurring."),
        "Brake temperature is above normal operating range.",
    ),
    Rule(
        "R-EV-01", "EV Battery Health Degradation", "CRITICAL", 0.84,
        (_cond("ev_battery_health_pct", "lte", 55, "EV battery health <= 55%"),),
        ("EV battery health critically low",),
        ("Battery aging", "Thermal stress", "Charge/discharge degradation"),
        ("Plan EV battery service.", "Avoid fast charging until inspected.", "Limit deep discharge."),
        "EV battery health is below the safe service threshold.",
    ),
    Rule(
        "R-EV-02", "EV Battery Health Degradation", "WARNING", 0.60,
        (_cond("ev_battery_health_pct", "between", (55, 70), "EV battery health 55-70%"),),
        ("EV battery health reduced",),
        ("Normal aging", "High temperature exposure"),
        ("Schedule battery diagnostics.", "Monitor range and charging behavior."),
        "EV battery health is below the recommended range.",
    ),
    Rule(
        "R-EV-03", "Motor Overheating (EV)", "CRITICAL", 0.86,
        (_cond("motor_temperature_c", "gte", 120, "Motor temperature >= 120 C"),),
        ("Motor temperature critically high",),
        ("High load", "Cooling system fault", "Inverter/motor issue"),
        ("Stop safely and let motor cool.", "Reduce load.", "Inspect EV cooling system."),
        "Motor temperature exceeds safe operating limit.",
    ),
    Rule(
        "R-EV-04", "Motor Overheating (EV)", "WARNING", 0.60,
        (_cond("motor_temperature_c", "between", (100, 120), "Motor temperature 100-120 C"),),
        ("Motor temperature elevated",),
        ("Sustained high load", "Poor airflow/cooling"),
        ("Reduce speed/load.", "Monitor motor temperature."),
        "Motor temperature is above normal range.",
    ),
)

# ---------------------------------------------------------------------------
# Knowledge base — manual symptom rules
# ---------------------------------------------------------------------------

SYMPTOM_CATALOG: tuple[tuple[str, str], ...] = (
    ("not_starting", "Car not starting"),
    ("unusual_noise", "Engine making unusual noise"),
    ("smoke_exhaust", "Smoke from exhaust"),
    ("overheating", "Engine overheating"),
    ("battery_light", "Battery warning light"),
    ("low_performance", "Low engine performance"),
    ("excessive_vibration", "Excessive vibration"),
    ("oil_light", "Oil pressure warning light"),
    ("rough_idle", "Rough idle / unstable RPM"),
    ("coolant_leak", "Coolant leak visible"),
    ("fuel_smell", "Fuel smell or suspected leak"),
    ("slow_crank", "Slow cranking when starting"),
)

SYMPTOM_LABELS = dict(SYMPTOM_CATALOG)


def _sym(symptom_id: str, fault: str, severity: str, confidence: float,
         causes: tuple[str, ...], actions: tuple[str, ...], reason: str,
         rule_id: str) -> Rule:
    return Rule(
        rule_id, fault, severity, confidence,
        (_cond("symptoms", "has", symptom_id, SYMPTOM_LABELS[symptom_id]),),
        (SYMPTOM_LABELS[symptom_id],), causes, actions, reason, category="symptom",
    )


SYMPTOM_RULES: tuple[Rule, ...] = (
    _sym("not_starting", "Battery Failure", "CRITICAL", 0.75,
         ("Discharged battery", "Loose battery terminals", "Starter motor fault"),
         ("Try a jump start only if safe.", "Test battery voltage and terminals."),
         "A car that does not start often has insufficient battery power.", "R-SYM-01"),
    _sym("not_starting", "Fuel System Problem", "WARNING", 0.50,
         ("Empty tank", "Fuel pump fault", "Blocked fuel filter"),
         ("Check fuel level.", "Listen for the fuel pump priming sound."),
         "Starting can also fail when fuel is not reaching the engine.", "R-SYM-02"),
    _sym("slow_crank", "Battery Failure", "CRITICAL", 0.78,
         ("Weak battery", "Corroded terminals", "Starter draw too high"),
         ("Measure battery voltage.", "Clean and tighten battery terminals."),
         "Slow cranking usually points to limited electrical power.", "R-SYM-03"),
    _sym("battery_light", "Battery Failure", "WARNING", 0.68,
         ("Battery not holding charge", "Loose alternator belt"),
         ("Check battery and charging system.", "Test the battery under load."),
         "A battery warning light indicates the charging system needs attention.", "R-SYM-04"),
    _sym("battery_light", "Alternator Problem", "WARNING", 0.70,
         ("Alternator not charging", "Faulty voltage regulator", "Slipped drive belt"),
         ("Measure charging voltage with the engine running.", "Inspect the alternator belt."),
         "The warning light may mean the alternator is not maintaining system voltage.", "R-SYM-05"),
    _sym("overheating", "Engine Overheating", "CRITICAL", 0.88,
         ("Low coolant", "Cooling fan fault", "Thermostat fault"),
         ("Stop safely and switch off the engine.", "Allow the engine to cool before inspection."),
         "Reported overheating directly matches the overheating rule.", "R-SYM-06"),
    _sym("overheating", "Cooling System Failure", "WARNING", 0.66,
         ("Coolant leak", "Radiator blockage", "Water pump fault"),
         ("Check coolant level when cold.", "Inspect hoses and radiator."),
         "Overheating is commonly caused by a cooling system fault.", "R-SYM-07"),
    _sym("coolant_leak", "Cooling System Failure", "CRITICAL", 0.84,
         ("Leaking hose", "Damaged radiator", "Faulty water pump"),
         ("Stop the vehicle and check coolant level.", "Do not drive while coolant is leaking."),
         "Visible coolant loss directly supports a cooling system fault.", "R-SYM-08"),
    _sym("oil_light", "Low Oil Pressure", "CRITICAL", 0.88,
         ("Low oil level", "Oil leak", "Oil pump fault"),
         ("Stop the engine immediately.", "Check oil level and look for leaks."),
         "The oil warning light indicates potentially damaging lubrication pressure.", "R-SYM-09"),
    _sym("unusual_noise", "Low Oil Pressure", "WARNING", 0.52,
         ("Low oil level", "Worn bearings", "Timing components"),
         ("Check oil level.", "Have the source of the noise inspected."),
         "Unusual mechanical noise can be associated with poor lubrication.", "R-SYM-10"),
    _sym("unusual_noise", "Abnormal Vibration", "WARNING", 0.50,
         ("Loose mount", "Accessory failure", "Unbalanced rotating part"),
         ("Inspect mounts and accessories.", "Avoid high speeds until checked."),
         "Mechanical noise with vibration suggests a loose or unbalanced component.", "R-SYM-11"),
    _sym("smoke_exhaust", "Engine Misfire", "WARNING", 0.62,
         ("Unburnt fuel", "Worn spark plugs", "Injector fault"),
         ("Scan for OBD-II fault codes.", "Inspect plugs and ignition coils."),
         "Exhaust smoke can accompany incomplete combustion.", "R-SYM-12"),
    _sym("smoke_exhaust", "Low Oil Pressure", "WARNING", 0.48,
         ("Oil entering combustion chamber", "Worn piston rings"),
         ("Check oil consumption.", "Have the engine inspected."),
         "Blue smoke may indicate oil-related engine wear.", "R-SYM-13"),
    _sym("rough_idle", "Engine Misfire", "WARNING", 0.72,
         ("Fouled spark plugs", "Ignition coil fault", "Vacuum leak"),
         ("Scan OBD-II codes.", "Inspect plugs, coils and intake hoses."),
         "Rough idle is a classic sign of combustion irregularity.", "R-SYM-14"),
    _sym("low_performance", "Fuel System Problem", "WARNING", 0.58,
         ("Blocked fuel filter", "Weak fuel pump", "Dirty injectors"),
         ("Check fuel filter.", "Inspect fuel pressure."),
         "Reduced performance can result from insufficient fuel delivery.", "R-SYM-15"),
    _sym("low_performance", "Engine Misfire", "WARNING", 0.55,
         ("Ignition fault", "Air filter restriction", "Sensor fault"),
         ("Scan for fault codes.", "Inspect air and ignition systems."),
         "Poor performance may also be caused by a misfire.", "R-SYM-16"),
    _sym("excessive_vibration", "Abnormal Vibration", "WARNING", 0.82,
         ("Loose engine mount", "Wheel or tyre imbalance", "Accessory fault"),
         ("Inspect mounts and rotating components.", "Avoid high speeds until checked."),
         "Reported excessive vibration directly matches the vibration rule.", "R-SYM-17"),
    _sym("excessive_vibration", "Engine Misfire", "WARNING", 0.55,
         ("Cylinder imbalance", "Faulty plug or coil"),
         ("Scan for misfire codes.", "Inspect ignition components."),
         "Vibration from the engine itself can be caused by a misfire.", "R-SYM-18"),
    _sym("fuel_smell", "Fuel System Problem", "CRITICAL", 0.80,
         ("Fuel leak", "Faulty filler cap", "Damaged fuel line"),
         ("Stop the vehicle and check for leaks.", "Do not smoke or use flames nearby."),
         "A fuel smell suggests a possible leak in the fuel system.", "R-SYM-19"),
)

ALL_RULES = SENSOR_RULES + SYMPTOM_RULES


# ---------------------------------------------------------------------------
# Fact preparation and rule evaluation
# ---------------------------------------------------------------------------

def prepare_facts(reading: dict[str, Any] | None = None,
                  symptoms: list[str] | set[str] | None = None) -> dict[str, Any]:
    """Coerce readings into facts and derive coupled/contextual values."""
    source = reading or {}
    facts: dict[str, Any] = {field: numeric_value(source, field, 0.0) for field in LIVE_SENSOR_FIELDS}
    speed = facts["vehicle_speed_kmh"]
    rpm = facts["engine_rpm"]
    facts["rpm_speed_mismatch"] = abs(rpm - (700.0 + speed * 18.0))
    coolant_level = str(source.get("coolant_level", "") or "").strip().lower()
    if coolant_level in {"low", "normal"}:
        facts["coolant_level"] = coolant_level
    else:
        facts["coolant_level"] = "low" if facts["coolant_temperature_c"] > 112 else "normal"
    facts["symptoms"] = set(symptoms or [])
    return facts


def _compare(actual: Any, op: str, expected: Any) -> bool:
    if op == "has":
        return expected in (actual if isinstance(actual, (set, list, tuple)) else set())
    if actual is None:
        return False
    if op == "between":
        low, high = expected
        actual = numeric_value({"v": actual}, "v", float("-inf"))
        return low < actual <= high
    try:
        actual_number = float(actual)
    except (TypeError, ValueError):
        return str(actual).strip().lower() == str(expected).strip().lower()
    if op == "eq":
        return actual_number == float(expected)
    if op == "gte":
        return actual_number >= float(expected)
    if op == "gt":
        return actual_number > float(expected)
    if op == "lte":
        return actual_number <= float(expected)
    if op == "lt":
        return actual_number < float(expected)
    return False


def _actual_text(condition: dict[str, Any], facts: dict[str, Any]) -> str:
    field = condition["field"]
    value = facts.get(field)
    if field == "symptoms":
        return "yes" if condition["value"] in facts.get("symptoms", set()) else "no"
    if field in SENSOR_SPECS:
        return format_value(field, value)
    if value is None:
        return "not available"
    return str(value)


def evaluate_rule(rule: Rule, facts: dict[str, Any]) -> dict[str, Any]:
    """Evaluate one rule and return a detailed trace entry."""
    details: list[dict[str, Any]] = []
    for condition in rule.conditions:
        value = facts.get(condition["field"])
        passed = _compare(value, condition["op"], condition["value"])
        details.append({
            "label": condition["label"],
            "actual": _actual_text(condition, facts),
            "passed": bool(passed),
        })
    triggered = all(item["passed"] for item in details)
    return {
        "rule_id": rule.rule_id,
        "fault": rule.fault,
        "category": rule.category,
        "severity": rule.severity,
        "triggered": triggered,
        "confidence": rule.confidence if triggered else 0.0,
        "conditions": details,
        "reason": rule.reason,
        "symptoms": list(rule.symptoms),
        "causes": list(rule.causes),
        "actions": list(rule.actions),
    }


def evaluate_rules(rules: tuple[Rule, ...], facts: dict[str, Any]) -> list[dict[str, Any]]:
    return [evaluate_rule(rule, facts) for rule in rules]


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for item in items:
        if item not in seen:
            seen.add(item)
            result.append(item)
    return result


def _aggregate(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Combine triggered rules into a cautious diagnostic result."""
    triggered = [item for item in results if item["triggered"]]
    if not triggered:
        return {
            "primary_fault": "No Fault Detected",
            "risk_level": "HEALTHY",
            "confidence": 0.0,
            "faults": [],
            "symptoms": ["No diagnostic rule was triggered by the available evidence."],
            "causes": [],
            "actions": ["Continue routine monitoring and maintenance."],
            "rules_triggered": [],
            "trace": results,
            "reason": "None of the knowledge-base conditions were satisfied by the current evidence.",
        }

    by_fault: dict[str, list[dict[str, Any]]] = {}
    for item in triggered:
        by_fault.setdefault(item["fault"], []).append(item)

    scored: list[tuple[float, str, list[dict[str, Any]]]] = []
    for fault, matches in by_fault.items():
        top_confidence = max(match["confidence"] for match in matches)
        top_severity = max(SEVERITY_RANK[m["severity"]] for m in matches)
        # Corroborating rules add a small bonus, capped to avoid false certainty.
        bonus = min(0.07 * (len(matches) - 1), 0.10)
        score = top_severity * 10 + top_confidence + bonus
        scored.append((score, fault, matches))
    scored.sort(key=lambda item: item[0], reverse=True)

    primary_score, primary_fault, primary_matches = scored[0]
    worst_severity = max(SEVERITY_RANK[m["severity"]] for m in triggered)
    severity_text = "CRITICAL" if worst_severity == 2 else "WARNING"
    if len(triggered) >= 3 and worst_severity == 2:
        severity_text = "CRITICAL"

    top_confidence = max(m["confidence"] for m in primary_matches)
    confidence = min(0.95, top_confidence + 0.04 * (len(primary_matches) - 1))

    faults = [
        {
            "fault": fault,
            "severity": max((m["severity"] for m in matches),
                            key=lambda s: SEVERITY_RANK[s]),
            "confidence": round(min(0.95, max(m["confidence"] for m in matches)
                                    + 0.04 * (len(matches) - 1)), 2),
            "rules": [m["rule_id"] for m in matches],
        }
        for _, fault, matches in scored
    ]

    reasons = _unique([m["reason"] for m in primary_matches])
    return {
        "primary_fault": primary_fault,
        "risk_level": severity_text,
        "confidence": round(confidence, 2),
        "faults": faults,
        "symptoms": _unique([symptom for m in primary_matches for symptom in m["symptoms"]]),
        "causes": _unique([cause for m in primary_matches for cause in m["causes"]]),
        "actions": _unique([action for m in primary_matches for action in m["actions"]]),
        "rules_triggered": [m["rule_id"] for m in triggered],
        "trace": triggered,
        "reason": " ".join(reasons),
        "score": round(primary_score, 3),
    }


def forward_chain(reading: dict[str, Any] | None = None,
                  symptoms: list[str] | set[str] | None = None,
                  include_symptom_rules: bool = True) -> dict[str, Any]:
    """Forward chain from facts to all matching faults."""
    facts = prepare_facts(reading, symptoms)
    rules = list(SENSOR_RULES)
    if include_symptom_rules:
        rules.extend(SYMPTOM_RULES)
    return _aggregate(evaluate_rules(tuple(rules), facts))


def backward_chain(reading: dict[str, Any] | None = None,
                   goal: str = "Engine Overheating",
                   symptoms: list[str] | set[str] | None = None) -> dict[str, Any]:
    """Check whether evidence supports one suspected fault."""
    facts = prepare_facts(reading, symptoms)
    candidates = [rule for rule in ALL_RULES if rule.fault == goal]
    if not candidates:
        return {
            "goal": goal,
            "confirmed": False,
            "message": f"'{goal}' is not present in the knowledge base.",
            "evidence": [],
            "missing": [],
            "trace": [],
        }
    traces = [evaluate_rule(rule, facts) for rule in candidates]
    supporting = [trace for trace in traces if trace["triggered"]]
    if supporting:
        best = max(supporting, key=lambda item: item["confidence"])
        evidence = [c["label"] + ": " + c["actual"] for c in best["conditions"] if c["passed"]]
        return {
            "goal": goal,
            "confirmed": True,
            "message": f"Evidence supports a possible {goal.lower()} ({best['rule_id']}).",
            "evidence": evidence,
            "missing": [],
            "confidence": best["confidence"],
            "trace": traces,
            "causes": best["causes"],
            "actions": best["actions"],
        }
    best_attempt = max(traces, key=lambda t: sum(c["passed"] for c in t["conditions"]))
    matched = [c["label"] for c in best_attempt["conditions"] if c["passed"]]
    missing = [c["label"] for c in best_attempt["conditions"] if not c["passed"]]
    return {
        "goal": goal,
        "confirmed": False,
        "message": "Available evidence does not confirm this suspected fault.",
        "evidence": matched,
        "missing": missing,
        "confidence": 0.0,
        "trace": traces,
        "causes": [],
        "actions": best_attempt["actions"],
    }


def diagnose_symptoms(symptom_ids: list[str],
                      reading: dict[str, Any] | None = None) -> dict[str, Any]:
    """Rank possible faults from manually selected symptoms.

    If live/simulated readings are also available they are used as supporting
    evidence via the sensor rules, but symptoms remain the primary input.
    """
    facts = prepare_facts(reading, symptom_ids)
    symptom_results = evaluate_rules(SYMPTOM_RULES, facts)
    sensor_results = evaluate_rules(SENSOR_RULES, facts)

    scores: dict[str, dict[str, Any]] = {}
    for result in symptom_results:
        if not result["triggered"]:
            continue
        entry = scores.setdefault(result["fault"], {
            "fault": result["fault"], "probability": 0.0, "rules": [],
            "causes": [], "actions": [], "symptoms": [], "reasons": [],
            "severity": result["severity"],
        })
        entry["probability"] = 1 - (1 - entry["probability"]) * (1 - result["confidence"])
        entry["rules"].append(result["rule_id"])
        entry["causes"].extend(result["causes"])
        entry["actions"].extend(result["actions"])
        entry["symptoms"].extend(result["symptoms"])
        entry["reasons"].append(result["reason"])
        if SEVERITY_RANK[result["severity"]] > SEVERITY_RANK[entry["severity"]]:
            entry["severity"] = result["severity"]

    # Sensor evidence can support or weaken the symptom-based hypothesis.
    for result in sensor_results:
        if not result["triggered"] or result["fault"] not in scores:
            continue
        entry = scores[result["fault"]]
        entry["probability"] = min(0.95, entry["probability"] + 0.10)
        entry["rules"].append(result["rule_id"])
        entry["reasons"].append(
            "Sensor evidence also supports this fault: " + result["reason"]
        )
        if SEVERITY_RANK[result["severity"]] > SEVERITY_RANK[entry["severity"]]:
            entry["severity"] = result["severity"]

    ranked = sorted(scores.values(), key=lambda item: item["probability"], reverse=True)
    for entry in ranked:
        entry["probability"] = round(min(0.95, entry["probability"]), 2)
        entry["causes"] = _unique(entry["causes"])
        entry["actions"] = _unique(entry["actions"])
        entry["symptoms"] = _unique(entry["symptoms"])
        entry["rules"] = _unique(entry["rules"])
        entry["reasons"] = _unique(entry["reasons"])

    if not ranked:
        return {
            "possible_faults": [],
            "primary_fault": "No Fault Detected",
            "risk_level": "HEALTHY",
            "confidence": 0.0,
            "explanation": "No symptom rule matched the selected symptoms.",
            "trace": symptom_results,
        }

    top = ranked[0]
    return {
        "possible_faults": ranked,
        "primary_fault": top["fault"],
        "risk_level": "CRITICAL" if top["severity"] == "CRITICAL" and top["probability"] >= 0.65
                      else top["severity"],
        "confidence": top["probability"],
        "explanation": " ".join(top["reasons"]),
        "trace": symptom_results,
        "symptoms_used": [SYMPTOM_LABELS[s] for s in symptom_ids if s in SYMPTOM_LABELS],
    }
