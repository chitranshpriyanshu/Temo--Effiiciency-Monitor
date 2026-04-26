import os
import sys
from pathlib import Path

from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for

if __package__ in (None, ""):
    sys.path.append(str(Path(__file__).resolve().parent.parent))

from server.alerts import maybe_send_stress_alert
from server.auth import agent_token_is_valid, check_admin_credentials, is_logged_in, login_required
from server.database import (
    get_analytics_snapshot,
    get_computer_detail,
    get_system_summaries,
    initialize_database,
    store_sample,
)


def _resource_root():
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


RESOURCE_ROOT = _resource_root()
app = Flask(
    __name__,
    template_folder=str(RESOURCE_ROOT / "templates"),
    static_folder=str(RESOURCE_ROOT / "static"),
)
app.secret_key = os.getenv("SDS_SECRET_KEY", "stress-detector-secret")
initialize_database()


@app.route("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "service": "Stress Detector System",
            "host": os.getenv("SDS_HOST", "0.0.0.0"),
            "port": int(os.getenv("SDS_PORT", "5000")),
        }
    )


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if check_admin_credentials(username, password):
            session["admin_logged_in"] = True
            session["admin_username"] = username
            return redirect(url_for("home"))

        flash("Invalid login credentials.")

    if is_logged_in():
        return redirect(url_for("home"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
@login_required
def home():
    return render_template("home.html", systems=get_system_summaries())


@app.route("/computer/<computer_id>")
@login_required
def computer_detail(computer_id):
    detail = get_computer_detail(computer_id)
    if detail is None:
        return render_template("computer.html", detail=None, computer_id=computer_id), 404

    return render_template("computer.html", detail=detail, computer_id=computer_id)


@app.route("/analytics")
@login_required
def analytics():
    return render_template("analytics.html", analytics=get_analytics_snapshot())


@app.route("/api/systems")
@login_required
def systems_api():
    return jsonify(get_system_summaries())


@app.route("/api/analytics")
@login_required
def analytics_api():
    return jsonify(get_analytics_snapshot())


@app.route("/api/ingest", methods=["POST"])
def ingest():
    if not agent_token_is_valid(request.headers):
        return jsonify({"error": "agent token is invalid"}), 401

    payload = request.get_json(silent=True) or {}
    computer_id = str(payload.get("computer_id", "")).strip()
    features = payload.get("features") or {}

    if not computer_id:
        return jsonify({"error": "computer_id is required"}), 400

    required_fields = {
        "typing_speed",
        "error_rate",
        "iki_mean",
        "iki_var",
        "pause_ratio",
        "mouse_mean",
        "mouse_var",
        "click_rate",
    }

    if not required_fields.issubset(features):
        return jsonify({"error": "features payload is incomplete"}), 400

    result = store_sample(computer_id, features)
    alert_result = maybe_send_stress_alert(computer_id)

    response = {
        "computer_id": computer_id,
        "state": result["dominant_state"],
        "hour_bucket": result["hour_bucket"],
        "last_updated": result["last_updated"],
        "alert_sent": alert_result["sent"],
    }
    return jsonify(response)


if __name__ == "__main__":
    app.run(
        host=os.getenv("SDS_HOST", "0.0.0.0"),
        port=int(os.getenv("SDS_PORT", "5000")),
        debug=False,
    )
