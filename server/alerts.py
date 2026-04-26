import os
import smtplib
from email.message import EmailMessage

from server.database import get_recent_states, has_alert_for_hour, record_alert


ALERT_TYPE = "stress_threshold"


def _smtp_port():
    return int(os.getenv("SDS_SMTP_PORT", "587"))


def _use_starttls():
    return os.getenv("SDS_SMTP_USE_TLS", "true").lower() != "false"


def send_email_alert(computer_id, recent_states):
    host = os.getenv("SDS_SMTP_HOST")
    username = os.getenv("SDS_SMTP_USER")
    password = os.getenv("SDS_SMTP_PASSWORD")
    sender = os.getenv("SDS_ALERT_FROM")
    recipient = os.getenv("SDS_ALERT_TO")

    if not all([host, sender, recipient]):
        return False, "SMTP settings are incomplete"

    message = EmailMessage()
    message["Subject"] = f"Stress alert for {computer_id}"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
        "Stress Detector System alert\n\n"
        f"Computer: {computer_id}\n"
        "Rule: 3 or more Stress states in the last 5 hourly entries\n\n"
        "Recent hourly states:\n"
        + "\n".join(
            f"- {entry['hour_bucket']}: {entry['dominant_state']}" for entry in recent_states
        )
    )

    with smtplib.SMTP(host, _smtp_port(), timeout=10) as smtp:
        if _use_starttls():
            smtp.starttls()
        if username and password:
            smtp.login(username, password)
        smtp.send_message(message)

    return True, "Alert sent"


def maybe_send_stress_alert(computer_id):
    recent_states = get_recent_states(computer_id, limit=5)
    stress_hits = sum(1 for entry in recent_states if entry["dominant_state"] == "Stress")

    if len(recent_states) < 5 or stress_hits < 3:
        return {"sent": False, "reason": "threshold_not_met"}

    latest_hour = recent_states[0]["hour_bucket"]
    if has_alert_for_hour(computer_id, latest_hour, ALERT_TYPE):
        return {"sent": False, "reason": "already_sent"}

    try:
        sent, reason = send_email_alert(computer_id, recent_states)
    except Exception as exc:
        return {"sent": False, "reason": str(exc)}

    if sent:
        record_alert(computer_id, latest_hour, ALERT_TYPE)

    return {"sent": sent, "reason": reason}
