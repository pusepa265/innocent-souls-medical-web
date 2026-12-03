import json
import os
import sqlite3
from datetime import date
from urllib import request as urlrequest
from urllib.error import URLError
from flask import Flask, request, jsonify, send_from_directory, redirect, url_for

app = Flask(__name__)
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


def is_authorized():
    admin_key = os.environ.get("ADMIN_KEY")
    provided = request.args.get("key") or request.form.get("key")
    return bool(admin_key and provided == admin_key)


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


@app.route("/admin")
def admin_bookings():
    if not is_authorized():
        return "Unauthorized: missing or invalid admin key.", 401

    key = request.args.get("key") or request.form.get("key")
    with get_db_connection() as conn:
        bookings = conn.execute("SELECT * FROM appointments ORDER BY id DESC").fetchall()

    rows_html = ""
    for b in bookings:
        status = b["status"]
        service_name = CLINIC_INFO["services"].get(b["department"], b["department"])
        if status == "pending_confirmation":
            action_cell = f"""
                <form method="POST" action="/admin/confirm/{b['id']}" style="display:inline;">
                    <input type="hidden" name="key" value="{key}">
                    <button type="submit">Confirm</button>
                </form>
            """
        else:
            action_cell = "Confirmed"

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
        <h2>Innocent Souls Clinic — Booking Confirmations</h2>
        <table border="1" cellpadding="8" cellspacing="0">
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
    """


@app.route("/admin/confirm/<int:booking_id>", methods=["POST"])
def confirm_booking(booking_id):
    if not is_authorized():
        return "Unauthorized: missing or invalid admin key.", 401

    key = request.form.get("key") or request.args.get("key")
    with get_db_connection() as conn:
        conn.execute(
            "UPDATE appointments SET status = 'confirmed' WHERE id = ?",
            (booking_id,),
        )
        conn.commit()

    return redirect(url_for("admin_bookings", key=key))


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)