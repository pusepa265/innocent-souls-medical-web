import base64
import hashlib
import hmac
import json
import os
import sqlite3
from datetime import date
from urllib import parse as urlparse
from urllib import request as urlrequest
from urllib.error import URLError, HTTPError
from flask import Flask, request, jsonify, send_from_directory, redirect, url_for, session

app = Flask(__name__)

_admin_key_for_fallback = os.environ.get("ADMIN_KEY", "dev-admin-key")
app.secret_key = (
    os.environ.get("SECRET_KEY")
    or hashlib.sha256(f"innocent-souls-session:{_admin_key_for_fallback}".encode("utf-8")).hexdigest()
)

DB_PATH = "clinic.db"
JAVA_EVALUATE_URL = "http://localhost:8080/evaluate-slot"

CLINIC_INFO = {
    "name": "Innocent Souls Medical Private Clinic Limited",
    "location": "Kasungu town opposite Kasungu stadium",
    "services": {
        "opd": "Out Patient Department",
        "in_patient": "In Patient",
        "maternity": "Maternity",
        "theater": "Theater",
        "antenatal": "Antenatal",
        "laboratory": "Laboratory",
        "scanning": "Scanning",
    },
}


def is_admin_logged_in() -> bool:
    return bool(session.get("is_admin") is True)


def normalize_phone_number(phone: str) -> str:
    cleaned = "".join(ch for ch in (phone or "").strip() if ch.isdigit() or ch == "+")
    if cleaned.startswith("+"):
        return cleaned
    if cleaned.startswith("0") and len(cleaned) >= 9:
        return "+265" + cleaned[1:]
    if cleaned.startswith("265"):
        return "+" + cleaned
    return cleaned


def send_booking_confirmed_sms(phone: str, booking_row) -> tuple[bool, str]:
    formatted_phone = normalize_phone_number(phone)
    service_name = CLINIC_INFO["services"].get(booking_row["department"], booking_row["department"])
    message = (
        f"{CLINIC_INFO['name']} ({CLINIC_INFO['location']}): "
        f"Your appointment (#{booking_row['id']}) for {service_name} is CONFIRMED. "
        f"You can come on {booking_row['preferred_date']} ({booking_row['slot_window']})."
    )

    provider = os.environ.get("SMS_PROVIDER", "africastalking").strip().lower()

    if provider == "twilio":
        account_sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
        auth_token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
        from_number = os.environ.get("TWILIO_FROM_NUMBER", "").strip()
        if not (account_sid and auth_token and from_number):
            return False, f"Confirmation ready for {formatted_phone} (Twilio env vars not set yet)."

        url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
        body = urlparse.urlencode({
            "To": formatted_phone,
            "From": from_number,
            "Body": message,
        }).encode("utf-8")
        auth_header = base64.b64encode(f"{account_sid}:{auth_token}".encode("utf-8")).decode("ascii")
        req = urlrequest.Request(
            url,
            data=body,
            headers={
                "Authorization": f"Basic {auth_header}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        try:
            with urlrequest.urlopen(req, timeout=8) as resp:
                if 200 <= resp.status < 300:
                    return True, f"Confirmation SMS sent to {formatted_phone} via Twilio."
                return False, f"Confirmation recorded (Twilio returned HTTP {resp.status})."
        except (URLError, HTTPError, TimeoutError) as exc:
            return False, f"Confirmation recorded (SMS send failed: {exc})."

    # Default: Africa's Talking
    at_username = os.environ.get("AT_USERNAME", "").strip()
    at_api_key = os.environ.get("AT_API_KEY", "").strip()
    at_sender_id = os.environ.get("AT_SENDER_ID", "").strip()

    if not (at_username and at_api_key):
        return False, f"Confirmation ready for {formatted_phone} (add AT_USERNAME & AT_API_KEY in Render to send live SMS)."

    payload_dict = {
        "username": at_username,
        "to": formatted_phone,
        "message": message,
    }
    if at_sender_id:
        payload_dict["from"] = at_sender_id

    body = urlparse.urlencode(payload_dict).encode("utf-8")
    req = urlrequest.Request(
        "https://api.sandbox.africastalking.com/version1/messaging" if at_username == "sandbox" else "https://api.africastalking.com/version1/messaging",
        data=body,
        headers={
            "apiKey": at_api_key,
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urlrequest.urlopen(req, timeout=8) as resp:
            resp.read()
            return True, f"Confirmation SMS sent to {formatted_phone}."
    except (URLError, HTTPError, TimeoutError) as exc:
        return False, f"Confirmation recorded (SMS send failed: {exc})."


def render_login_page(error_message: str = "") -> str:
    error_html = f'<p style="color: #b91c1c; font-weight: bold;">{error_message}</p>' if error_message else ""
    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <title>Clinic Admin Login</title>
        </head>
        <body style="font-family: Arial, sans-serif; max-width: 420px; margin: 60px auto; padding: 20px;">
            <h2>Innocent Souls Clinic — Admin Login</h2>
            <p>Enter your username and clinic passcode to manage appointment bookings.</p>
            {error_html}
            <form method="POST" action="/admin" autocomplete="off">
                <label for="username">Username</label><br>
                <input
                    id="username"
                    type="text"
                    name="username"
                    required
                    autofocus
                    autocomplete="off"
                    style="width: 100%; padding: 8px; margin: 8px 0 14px 0; box-sizing: border-box;"
                >
                <label for="passcode">Admin Passcode</label><br>
                <input
                    id="passcode"
                    type="password"
                    name="passcode"
                    required
                    autocomplete="new-password"
                    style="width: 100%; padding: 8px; margin: 8px 0 14px 0; box-sizing: border-box;"
                >
                <button type="submit" style="padding: 8px 16px; cursor: pointer;">Sign In</button>
            </form>
        </body>
        </html>
    """


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                department TEXT NOT NULL,
                preferred_date TEXT NOT NULL,
                slot_window TEXT NOT NULL DEFAULT '08:00 - 17:00',
                status TEXT NOT NULL DEFAULT 'pending_confirmation',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.commit()


init_db()


def count_existing_bookings(department: str, preferred_date: str) -> int:
    with get_db_connection() as conn:
        row = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM appointments
            WHERE department = ?
              AND preferred_date = ?
              AND status != 'cancelled'
            """,
            (department, preferred_date),
        ).fetchone()
    return int(row["total"]) if row else 0


def evaluate_with_java(department: str, preferred_date: str, current_bookings: int) -> dict:
    payload = json.dumps({
        "department": department,
        "preferred_date": preferred_date,
        "current_bookings": current_bookings,
    }).encode("utf-8")

    req = urlrequest.Request(
        JAVA_EVALUATE_URL,
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlrequest.urlopen(req, timeout=3) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (URLError, TimeoutError, json.JSONDecodeError):
        return {
            "accepted": True,
            "status": "pending_confirmation",
            "slot_window": "08:00 - 17:00",
            "daily_capacity": 30,
            "current_bookings": current_bookings,
            "remaining_slots": max(0, 30 - current_bookings - 1),
        }


@app.route("/clinic-info", methods=["GET"])
def clinic_info():
    return jsonify(CLINIC_INFO), 200


@app.route("/book-appointment", methods=["POST"])
def book_appointment():
    patient_name = request.form.get("patient_name", "").strip()
    phone = request.form.get("phone", "").strip()
    department = request.form.get("department", "opd").strip().lower()
    preferred_date = request.form.get("preferred_date", "").strip()

    if department not in CLINIC_INFO["services"]:
        return jsonify({"error": "Invalid service/department selected."}), 400

    if not patient_name or not phone or not preferred_date:
        return jsonify({"error": "Name, phone number, and preferred date are required."}), 400

    if preferred_date < date.today().isoformat():
        return jsonify({"error": "Appointment date cannot be in the past."}), 400

    current_bookings = count_existing_bookings(department, preferred_date)
    java_decision = evaluate_with_java(department, preferred_date, current_bookings)

    if java_decision.get("status") == "closed_sunday":
        return jsonify({
            "error": "Scheduled clinic bookings are closed on Sundays. Please pick another date.",
            "scheduling": java_decision,
        }), 400

    status = java_decision.get("status", "pending_confirmation")
    slot_window = java_decision.get("slot_window", "08:00 - 17:00")

    with get_db_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO appointments (patient_name, phone, department, preferred_date, slot_window, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (patient_name, phone, department, preferred_date, slot_window, status),
        )
        conn.commit()
        appointment_id = cursor.lastrowid

    booking = {
        "id": appointment_id,
        "patient_name": patient_name,
        "phone": phone,
        "department": department,
        "service_name": CLINIC_INFO["services"][department],
        "preferred_date": preferred_date,
        "slot_window": slot_window,
        "status": status,
    }

    reply_message = (
        f"Appointment saved for {CLINIC_INFO['name']} ({CLINIC_INFO['location']})."
        if status == "pending_confirmation"
        else f"Daily capacity reached for {CLINIC_INFO['services'][department]}; added to the waitlist."
    )

    return jsonify({
        "message": reply_message,
        "booking": booking,
        "scheduling": java_decision,
    }), 201


@app.route("/appointments", methods=["GET"])
def list_appointments():
    with get_db_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, patient_name, phone, department, preferred_date, slot_window, status, created_at
            FROM appointments
            ORDER BY preferred_date ASC, id DESC
            """
        ).fetchall()

    appointments = [dict(row) for row in rows]
    return jsonify({"count": len(appointments), "appointments": appointments}), 200


@app.route("/", methods=["GET"])
def home():
    return send_from_directory(".", "index.html")


@app.route("/admin", methods=["GET", "POST"])
def admin_bookings():
    expected_username = os.environ.get("ADMIN_USERNAME", "admin")
    admin_key = os.environ.get("ADMIN_KEY")

    if request.method == "POST":
        submitted_username = request.form.get("username", "").strip()
        submitted_passcode = request.form.get("passcode", "")
        username_ok = hmac.compare_digest(submitted_username, expected_username)
        passcode_ok = bool(admin_key) and hmac.compare_digest(submitted_passcode, admin_key)
        if username_ok and passcode_ok:
            session["is_admin"] = True
            session["admin_username"] = submitted_username
            return redirect(url_for("admin_bookings"))
        return render_login_page("Invalid username or passcode. Please try again."), 401

    if not is_admin_logged_in():
        return render_login_page(), 200

    notice = session.pop("admin_notice", "")
    notice_html = (
        f'<div style="background: #ecfdf5; border: 1px solid #10b981; color: #065f46; '
        f'padding: 10px 14px; margin: 14px 0; max-width: 1000px; border-radius: 4px;">{notice}</div>'
        if notice else ""
    )

    with get_db_connection() as conn:
        bookings = conn.execute("SELECT * FROM appointments ORDER BY id DESC").fetchall()

    rows_html = ""
    for b in bookings:
        status = b["status"]
        service_name = CLINIC_INFO["services"].get(b["department"], b["department"])
        if status == "pending_confirmation":
            action_cell = f"""
                <form method="POST" action="/admin/confirm/{b['id']}" style="display:inline;">
                    <button type="submit">Confirm</button>
                </form>
            """
        elif status == "confirmed":
            action_cell = "Confirmed"
        else:
            action_cell = status

        rows_html += f"""
            <tr>
                <td>{b['id']}</td>
                <td>{b['patient_name']}</td>
                <td>{b['phone']}</td>
                <td>{service_name}</td>
                <td>{b['preferred_date']}</td>
                <td>{b['slot_window']}</td>
                <td>{status}</td>
                <td>{action_cell}</td>
            </tr>
        """

    return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="utf-8">
            <title>Clinic Booking Confirmations</title>
        </head>
        <body style="font-family: Arial, sans-serif; padding: 20px;">
            <div style="display: flex; justify-content: space-between; align-items: center; max-width: 1000px;">
                <h2 style="margin: 0;">Innocent Souls Clinic — Booking Confirmations</h2>
                <form method="POST" action="/admin/logout" style="margin: 0;">
                    <button type="submit">Log Out</button>
                </form>
            </div>
            {notice_html}
            <br>
            <table border="1" cellpadding="8" cellspacing="0" style="border-collapse: collapse; width: 100%; max-width: 1000px;">
                <thead>
                    <tr>
                        <th>ID</th>
                        <th>Patient</th>
                        <th>Phone</th>
                        <th>Department</th>
                        <th>Date</th>
                        <th>Slot</th>
                        <th>Status</th>
                        <th>Action</th>
                    </tr>
                </thead>
                <tbody>
                    {rows_html if rows_html else "<tr><td colspan='8'>No bookings yet.</td></tr>"}
                </tbody>
            </table>
        </body>
        </html>
    """


@app.route("/admin/confirm/<int:booking_id>", methods=["POST"])
def confirm_booking(booking_id):
    if not is_admin_logged_in():
        return redirect(url_for("admin_bookings"))

    with get_db_connection() as conn:
        booking = conn.execute(
            "SELECT * FROM appointments WHERE id = ?",
            (booking_id,),
        ).fetchone()

        if not booking:
            session["admin_notice"] = f"Booking #{booking_id} was not found."
            return redirect(url_for("admin_bookings"))

        conn.execute(
            "UPDATE appointments SET status = 'confirmed' WHERE id = ?",
            (booking_id,),
        )
        conn.commit()

    _, status_detail = send_booking_confirmed_sms(booking["phone"], booking)
    session["admin_notice"] = f"Booking #{booking_id} confirmed — {status_detail}"
    return redirect(url_for("admin_bookings"))


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.pop("is_admin", None)
    session.pop("admin_username", None)
    return redirect(url_for("admin_bookings"))


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)