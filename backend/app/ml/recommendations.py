"""Deterministic rule-based preventive QA recommendation engine.
All recommendations are review suggestions requiring QA approval — never autonomous release decisions.
"""
from __future__ import annotations

from typing import Any

CATEGORY_RULES: dict[str, dict[str, str]] = {
    "Packaging": {
        "type": "Seal & Packaging Inspection",
        "check": "Inspect seal integrity, review heat-sealing temperature/pressure settings, and verify packaging lot with QA.",
    },
    "Weight / quantity": {
        "type": "Calibration & Fill Check",
        "check": "Check calibrated weighing/filling equipment, verify net-weight control charts, and audit recent line adjustments.",
    },
    "Sensory characteristics": {
        "type": "Process & Sensory Review",
        "check": "Review thermal/process limits, inspect storage duration logs, and repeat approved QA sensory evaluation.",
    },
    "Contamination / foreign matter": {
        "type": "Contamination Escalation",
        "check": "Escalate to QA immediately, isolate affected lot, and investigate foreign-matter pathways per approved SOP.",
    },
    "Infestation": {
        "type": "Storage & Pest Control Audit",
        "check": "Quarantine suspect lot, inspect storage environment and pest-control logs, and escalate to QA.",
    },
    "Quality deviation": {
        "type": "Release Criteria & Spec Check",
        "check": "Review batch QA test records against approved product specification and repeat quality verification.",
    },
    "Physical defect": {
        "type": "Handling & Physical Inspection",
        "check": "Inspect affected pallets/containers for handling or transit damage and review line transfer points.",
    },
    "Process defect": {
        "type": "Process Control Drift Check",
        "check": "Review SPC control charts for moisture/temperature drift and verify operator shift handover logs.",
    },
    "Customer-specific concern": {
        "type": "Customer Spec Verification",
        "check": "Confirm customer-specific release criteria and COA requirements with QA before dispatch.",
    },
}


def generate_recommendations(
    features: dict[str, Any],
    prediction_result: dict[str, Any],
) -> list[dict[str, str]]:
    """Generate deterministic QA review suggestions from pre-dispatch deviations and conditional categories."""
    recs: list[dict[str, str]] = []

    seal = float(features.get("seal_defect_pct", 0) or 0)
    weight = float(features.get("weight_deviation_pct", 0) or 0)
    temp = abs(float(features.get("temp_deviation_z", 0) or 0))
    moisture = abs(float(features.get("moisture_deviation_z", 0) or 0))
    storage = int(features.get("storage_days", 0) or 0)
    test_res = str(features.get("test_result", "PASS"))

    if seal >= 1.5:
        recs.append(
            {
                "trigger": f"Elevated seal defect rate ({seal:.2f}%)",
                "type": "Seal Integrity Inspection",
                "recommendation": CATEGORY_RULES["Packaging"]["check"],
                "limitation": "Review suggestion only; not an automatic hold or release decision.",
            }
        )
    if weight >= 1.5:
        recs.append(
            {
                "trigger": f"Elevated weight deviation ({weight:.2f}%)",
                "type": "Weighing & Filling Check",
                "recommendation": CATEGORY_RULES["Weight / quantity"]["check"],
                "limitation": "Review suggestion only; verify against calibrated QA tolerances.",
            }
        )
    if temp >= 1.5 or moisture >= 1.5:
        recs.append(
            {
                "trigger": f"Process deviation (|temp_z|={temp:.2f}, |moisture_z|={moisture:.2f})",
                "type": "Process Limit Review",
                "recommendation": "Review process limits, environmental logs, and repeat approved QA quality checks.",
                "limitation": "Z-scores reflect historical statistical spread, not verified physical limits.",
            }
        )
    if storage >= 14:
        recs.append(
            {
                "trigger": f"Extended pre-dispatch storage ({storage} days)",
                "type": "Storage & Shelf-Life Check",
                "recommendation": "Inspect storage conditions, FIFO rotation, and pest-control records with QA.",
                "limitation": "Review suggestion only; requires QA inspection.",
            }
        )
    if test_res == "REVIEW":
        recs.append(
            {
                "trigger": "Pre-dispatch QA test flagged REVIEW",
                "type": "QA Release Review",
                "recommendation": "Complete pending QA disposition review before authorizing dispatch.",
                "limitation": "System cannot authorize product release.",
            }
        )

    # Also include top conditional category suggestion if not already covered
    cond_cats = prediction_result.get("conditional_categories") or []
    if cond_cats:
        top_cat = cond_cats[0]["category"]
        rule = CATEGORY_RULES.get(top_cat)
        if rule and not any(r["type"] == rule["type"] for r in recs):
            recs.append(
                {
                    "trigger": f"Top conditional category given complaint: {top_cat}",
                    "type": rule["type"],
                    "recommendation": rule["check"],
                    "limitation": "Conditional on a complaint occurring; requires QA verification.",
                }
            )

    if not recs:
        recs.append(
            {
                "trigger": "Standard pre-dispatch profile",
                "type": "Routine QA Verification",
                "recommendation": "Proceed with standard pre-dispatch QA checklist; monitor post-dispatch 30-day follow-up.",
                "limitation": "No automated guarantee of zero complaints.",
            }
        )

    return recs
