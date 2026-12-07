import html
import json
import os
import re
import smtplib
import sqlite3
from datetime import datetime
from email.message import EmailMessage
from functools import wraps
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

from flask import Flask, redirect, render_template_string, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "innocent-souls-clinic-secret-2026")

DB_PATH = os.environ.get("DB_PATH", "clinic.db")
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSCODE = os.environ.get("ADMIN_PASSCODE", "clinic1234")

CLINIC_INFO = {
    "name": "Innocent Souls Medical Private Clinic Limited",
    "short_name": "Innocent Souls Private Clinic",
    "motto": "We care, God heals",
    "location": "Kasungu Town, opposite Kasungu Stadium",
    "postal_address": "P.O. Box 182, Kasungu",
    "phone_primary": "+265998789800",
    "phone_secondary": "+265882312132",
    "email": "nicksonchalira633@gmail.com",
    "email_secondary": "innocentsoulsmedicalprivatelim@gmail.com",
    "hours": "OPD & Diagnostics: Mon – Sun, 07:30 – 20:00 | Maternity, In-Patient & Emergency: 24/7",
    "mission": (
        "Delivering compassionate, high quality care in Kasungu where dedicated hands meet "
        "faith in healing for every life we serve. With skilled clinical teams, reliable "
        "diagnostics, and sincere warmth, we stand ready every day to comfort, restore, "
        "and serve. We are saved to serve."
    ),
}

SERVICES = [
    {
        "slug": "opd",
        "name": "Out Patient Department",
        "short": "OPD",
        "tagline": "Prompt consultations, clinical triage, and personalized everyday medical care.",
        "summary": (
            "Our Out Patient Department provides accessible, walk-in and scheduled medical "
            "consultations for acute illnesses, chronic condition management, minor injuries, "
            "and routine health checkups in Kasungu."
        ),
        "highlights": [
            "General medical consultations for adults and children",
            "Rapid vital signs triage and outpatient treatment",
            "Management of malaria, respiratory infections, hypertension, and diabetes",
            "Prescription guidance, referrals, and structured follow-up reviews",
        ],
        "hours": "Daily: 07:30 – 20:00 (Urgent cases attended promptly)",
    },
    {
        "slug": "in-patient",
        "name": "In-Patient Care",
        "short": "In-Patient",
        "tagline": "24/7 monitored ward care in a calm, clean, and supportive recovery environment.",
        "summary": (
            "For patients who need close clinical observation, intravenous therapy, or post-treatment "
            "recovery, our In-Patient wards offer round-the-clock nursing and physician supervision."
        ),
        "highlights": [
            "24-hour nursing supervision and regular clinician ward rounds",
            "Clean, quiet recovery beds designed for patient comfort and dignity",
            "Continuous vital signs monitoring and scheduled medication administration",
            "Coordinated discharge planning and family care counseling",
        ],
        "hours": "24 Hours / 7 Days a Week",
    },
    {
        "slug": "maternity",
        "name": "Maternity",
        "short": "Maternity",
        "tagline": "Safe, compassionate delivery and postnatal care for mothers and newborns.",
        "summary": (
            "Our Maternity unit supports expectant mothers through safe deliveries and attentive "
            "postnatal recovery, led by experienced midwives and clinicians who prioritize both "
            "mother and baby."
        ),
        "highlights": [
            "Skilled labor and delivery monitoring in a calm, hygienic suite",
            "Immediate newborn assessment, warmth, and early breastfeeding support",
            "Postnatal mother and baby checkups and recovery care",
            "Seamless access to Theater and In-Patient support when needed",
        ],
        "hours": "24 Hours / 7 Days a Week",
    },
    {
        "slug": "theater",
        "name": "Theater",
        "short": "Theater",
        "tagline": "Sterile surgical suites and safe operative care delivered with clinical precision.",
        "summary": (
            "Our operating Theater is equipped for safe minor and major surgical procedures, "
            "combining strict infection-prevention standards with attentive pre- and post-operative care."
        ),
        "highlights": [
            "Minor and major general and obstetric surgical procedures",
            "Thorough pre-operative clinical and laboratory assessment",
            "Strict sterilization protocols and dedicated anesthesia monitoring",
            "Structured post-operative recovery and wound care follow-up",
        ],
        "hours": "Scheduled Procedures & 24/7 Emergency Surgical Support",
    },
    {
        "slug": "antenatal",
        "name": "Antenatal",
        "short": "Antenatal",
        "tagline": "Focused pregnancy care, maternal wellness tracking, and birth preparedness.",
        "summary": (
            "Our Antenatal clinic walks alongside expectant mothers throughout pregnancy, offering "
            "regular checkups, screening, nutritional guidance, and individualized birth plans."
        ),
        "highlights": [
            "Routine pregnancy assessments and blood pressure/weight tracking",
            "Maternal wellness screening, supplements, and immunization guidance",
            "Coordinated obstetric ultrasound scanning and lab checks",
            "Birth preparedness counseling and danger-sign education",
        ],
        "hours": "Monday – Saturday: 08:00 – 17:00",
    },
    {
        "slug": "laboratory",
        "name": "Laboratory",
        "short": "Laboratory",
        "tagline": "Accurate, timely diagnostic testing to guide dependable medical treatment.",
        "summary": (
            "Our clinical Laboratory delivers reliable diagnostic testing with fast turnaround times, "
            "helping our clinicians make accurate, evidence-based decisions for your care."
        ),
        "highlights": [
            "Malaria microscopy and rapid diagnostic testing",
            "Full blood count (hematology), blood grouping, and cross-matching",
            "Urinalysis, stool examination, and blood glucose testing",
            "Biochemistry, pregnancy testing, and routine clinical screenings",
        ],
        "hours": "Daily: 07:30 – 20:00 (24/7 support for In-Patient & Maternity)",
    },
    {
        "slug": "scanning",
        "name": "Scanning",
        "short": "Scanning",
        "tagline": "Clear diagnostic ultrasound imaging for confident, timely clinical answers.",
        "summary": (
            "Our Scanning unit provides non-invasive diagnostic ultrasound imaging for pregnancy "
            "monitoring and internal organ assessment with clear, prompt reporting."
        ),
        "highlights": [
            "Obstetric and antenatal pregnancy ultrasound scans",
            "Abdominal and pelvic diagnostic ultrasound examinations",
            "Soft-tissue and general clinical imaging evaluations",
            "Immediate results shared directly with your attending clinician",
        ],
        "hours": "Monday – Saturday: 08:00 – 17:00 (Urgent scans on call)",
    },
]

SERVICES_BY_SLUG = {s["slug"]: s for s in SERVICES}


# ---------------------------------------------------------------------------
# Database, Notification & SMS Helpers
# ---------------------------------------------------------------------------
def get_db_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    expected_columns = {
        "patient_id": "INTEGER",
        "full_name": "TEXT NOT NULL DEFAULT ''",
        "phone": "TEXT NOT NULL DEFAULT ''",
        "department": "TEXT NOT NULL DEFAULT ''",
        "preferred_date": "TEXT NOT NULL DEFAULT ''",
        "slot_window": "TEXT NOT NULL DEFAULT ''",
        "notes": "TEXT",
        "status": "TEXT NOT NULL DEFAULT 'pending'",
        "created_at": "TEXT NOT NULL DEFAULT ''",
    }
    with get_db_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER,
                full_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                department TEXT NOT NULL,
                preferred_date TEXT NOT NULL,
                slot_window TEXT NOT NULL,
                notes TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                phone TEXT NOT NULL UNIQUE,
                email TEXT,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        existing_cols = {
            row["name"] if isinstance(row, sqlite3.Row) else row[1]
            for row in conn.execute("PRAGMA table_info(appointments)").fetchall()
        }
        for col_name, col_def in expected_columns.items():
            if col_name not in existing_cols:
                conn.execute(
                    f"ALTER TABLE appointments ADD COLUMN {col_name} {col_def}"
                )
        conn.commit()


def normalize_mw_phone(phone: str) -> str:
    cleaned = re.sub(r"[^\d+]", "", (phone or "").strip())
    if not cleaned:
        return ""
    if cleaned.startswith("+"):
        return cleaned
    if cleaned.startswith("0") and len(cleaned) >= 9:
        return "+265" + cleaned[1:]
    if cleaned.startswith("265"):
        return "+" + cleaned
    return cleaned


def get_current_patient() -> sqlite3.Row | None:
    patient_id = session.get("patient_id")
    if not patient_id:
        return None
    with get_db_connection() as conn:
        return conn.execute(
            "SELECT id, full_name, phone, email, created_at FROM patients WHERE id = ?",
            (patient_id,),
        ).fetchone()


def patient_required(view_func):
    @wraps(view_func)
    def wrapper(*args, **kwargs):
        if not session.get("patient_id"):
            next_url = request.full_path if request.query_string else request.path
            session["patient_notice"] = (
                "Please create an account or sign in to your Innocent Souls Med account "
                "before booking an appointment."
            )
            return redirect(url_for("patient_login", next=next_url))
        return view_func(*args, **kwargs)

    return wrapper


def send_booking_admin_alert(booking_data: dict) -> None:
    smtp_email = os.environ.get("SMTP_EMAIL", "").strip()
    smtp_password = os.environ.get("SMTP_APP_PASSWORD", "").strip()
    admin_notify_email = (
        os.environ.get("ADMIN_NOTIFY_EMAIL", "").strip() or CLINIC_INFO["email"]
    )

    if not (smtp_email and smtp_password and admin_notify_email):
        print("Admin email notification skipped: SMTP_EMAIL or SMTP_APP_PASSWORD not set.")
        return

    msg = EmailMessage()
    msg["Subject"] = f"New Appointment Request #{booking_data.get('id')} - {CLINIC_INFO['short_name']}"
    msg["From"] = smtp_email
    msg["To"] = admin_notify_email
    msg.set_content(
        f"A new appointment request has been submitted:\n\n"
        f"Booking ID: #{booking_data.get('id')}\n"
        f"Patient ID: {booking_data.get('patient_id') or 'N/A'}\n"
        f"Patient Name: {booking_data.get('patient_name')}\n"
        f"Phone: {booking_data.get('phone')}\n"
        f"Department: {booking_data.get('department')}\n"
        f"Preferred Date: {booking_data.get('date')}\n"
        f"Time Slot: {booking_data.get('slot')}\n"
        f"Notes: {booking_data.get('notes') or 'None'}\n"
    )

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as server:
        server.login(smtp_email, smtp_password)
        server.send_message(msg)


def send_booking_confirmed_sms(raw_phone: str, booking: sqlite3.Row) -> tuple[bool, str]:
    formatted_phone = normalize_mw_phone(raw_phone)
    if not formatted_phone:
        return False, "No valid phone number on booking."

    message = (
        f"Innocent Souls Medical Private Clinic (Kasungu): "
        f"Booking #{booking['id']} for {booking['department']} "
        f"on {booking['preferred_date']} ({booking['slot_window']}) is CONFIRMED. "
        f"We care, God heals."
    )

    at_username = os.environ.get("AT_USERNAME", "").strip()
    at_api_key = os.environ.get("AT_API_KEY", "").strip()
    at_sender_id = os.environ.get("AT_SENDER_ID", "").strip()

    if not (at_username and at_api_key):
        return False, f"Confirmation ready for {formatted_phone} (AT credentials not configured)."

    payload_dict = {
        "username": at_username,
        "to": formatted_phone,
        "message": message,
    }
    if at_sender_id:
        payload_dict["from"] = at_sender_id

    body = urlparse.urlencode(payload_dict).encode("utf-8")
    endpoint = (
        "https://api.sandbox.africastalking.com/version1/messaging"
        if at_username == "sandbox"
        else "https://api.africastalking.com/version1/messaging"
    )
    req = urlrequest.Request(
        endpoint,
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
            raw_body = resp.read().decode("utf-8", errors="replace")
            print("AT SMS response:", raw_body)
            data = json.loads(raw_body)
            recips = data.get("SMSMessageData", {}).get("Recipients", [])
            status = (
                recips[0].get("status")
                if recips
                else data.get("SMSMessageData", {}).get("Message", "No status")
            )
            return True, f"AT status for {formatted_phone}: {status}"
    except (urlerror.URLError, urlerror.HTTPError, TimeoutError) as exc:
        return False, f"Confirmation recorded (SMS send failed: {exc})."


# ---------------------------------------------------------------------------
# Shared Base Layout (Logo-Matched Theme: Navy #1A2E5A, Teal #6CC4B5, Blue #6385C2)
# ---------------------------------------------------------------------------
BASE_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{{ page_title }} | {{ clinic.name }}</title>
  <style>
    :root {
      --navy: #1A2E5A;
      --navy-dark: #122142;
      --teal: #6CC4B5;
      --teal-dark: #4FA999;
      --blue: #6385C2;
      --mint-bg: #F3FAF8;
      --surface: #FFFFFF;
      --border: #DCEBE8;
      --text: #1F2D3D;
      --muted: #5A6B7C;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
      color: var(--text);
      background: var(--mint-bg);
      line-height: 1.6;
    }
    a { color: inherit; text-decoration: none; }
    .container { max-width: 1120px; margin: 0 auto; padding: 0 20px; }

    /* Top Bar */
    .topbar {
      background: var(--navy);
      color: #FFFFFF;
      font-size: 0.85rem;
      padding: 8px 0;
    }
    .topbar .container {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 8px;
    }
    .topbar span strong { color: var(--teal); }

    /* Header & Nav */
    header {
      background: var(--surface);
      border-bottom: 2px solid var(--border);
      position: sticky;
      top: 0;
      z-index: 50;
    }
    .nav-wrap {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 12px 0;
      flex-wrap: wrap;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 12px;
    }
    .brand img {
      height: 56px;
      width: auto;
      border-radius: 8px;
      object-fit: contain;
    }
    .brand-text .title {
      font-weight: 800;
      color: var(--navy);
      font-size: 1.05rem;
      letter-spacing: 0.4px;
      text-transform: uppercase;
    }
    .brand-text .motto {
      font-size: 0.82rem;
      font-weight: 700;
      color: var(--teal-dark);
      letter-spacing: 1px;
      text-transform: uppercase;
    }
    nav {
      display: flex;
      align-items: center;
      gap: 12px;
      flex-wrap: wrap;
    }
    nav a {
      font-weight: 600;
      font-size: 0.94rem;
      color: var(--navy);
      padding: 6px 10px;
      border-radius: 6px;
      transition: background 0.2s, color 0.2s;
    }
    nav a:hover, nav a.active {
      background: var(--mint-bg);
      color: var(--teal-dark);
    }
    .patient-chip {
      font-size: 0.85rem;
      font-weight: 700;
      color: var(--navy);
      background: #EAF7F4;
      border: 1px solid var(--teal);
      padding: 5px 10px;
      border-radius: 999px;
    }

    /* Buttons */
    .btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      padding: 12px 22px;
      border-radius: 8px;
      font-weight: 700;
      font-size: 0.95rem;
      border: none;
      cursor: pointer;
      transition: transform 0.15s, background 0.2s, box-shadow 0.2s;
    }
    .btn:hover { transform: translateY(-1px); }
    .btn-teal {
      background: var(--teal);
      color: var(--navy);
      box-shadow: 0 4px 12px rgba(108, 196, 181, 0.35);
    }
    .btn-teal:hover { background: var(--teal-dark); color: #FFFFFF; }
    .btn-navy {
      background: var(--navy);
      color: #FFFFFF;
    }
    .btn-navy:hover { background: var(--navy-dark); }
    .btn-outline {
      background: #FFFFFF;
      color: var(--navy);
      border: 2px solid var(--blue);
    }
    .btn-outline:hover { background: var(--blue); color: #FFFFFF; }

    /* Hero & Sections */
    .hero {
      background: linear-gradient(135deg, #FFFFFF 0%, #EAF7F4 60%, #E7EFFB 100%);
      border-bottom: 1px solid var(--border);
      padding: 48px 0;
    }
    .hero-grid {
      display: grid;
      grid-template-columns: 1.3fr 0.7fr;
      gap: 32px;
      align-items: center;
    }
    .pill {
      display: inline-block;
      background: rgba(99, 133, 194, 0.14);
      color: var(--navy);
      border: 1px solid rgba(99, 133, 194, 0.35);
      padding: 5px 12px;
      border-radius: 999px;
      font-size: 0.82rem;
      font-weight: 700;
      margin-bottom: 14px;
    }
    h1 {
      color: var(--navy);
      font-size: 2.15rem;
      line-height: 1.2;
      margin-bottom: 14px;
    }
    h2 {
      color: var(--navy);
      font-size: 1.6rem;
      margin-bottom: 10px;
    }
    h3 { color: var(--navy); font-size: 1.15rem; margin-bottom: 8px; }
    .mission-box {
      background: #FFFFFF;
      border-left: 5px solid var(--teal);
      padding: 16px 20px;
      border-radius: 8px;
      margin: 18px 0 24px;
      box-shadow: 0 2px 10px rgba(26, 46, 90, 0.05);
      color: var(--text);
      font-size: 1rem;
    }
    .hero-logo-card {
      background: #FFFFFF;
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 24px;
      text-align: center;
      box-shadow: 0 8px 24px rgba(26, 46, 90, 0.07);
    }
    .hero-logo-card img {
      max-width: 240px;
      width: 100%;
      height: auto;
    }

    section { padding: 44px 0; }
    .grid-3 {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
      gap: 20px;
      margin-top: 22px;
    }
    .card {
      background: #FFFFFF;
      border: 1px solid var(--border);
      border-top: 4px solid var(--blue);
      border-radius: 12px;
      padding: 22px;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      box-shadow: 0 3px 12px rgba(26, 46, 90, 0.04);
    }
    .card:nth-child(odd) { border-top-color: var(--teal); }
    .card p { color: var(--muted); font-size: 0.95rem; margin-bottom: 16px; }
    .card-actions { display: flex; gap: 10px; flex-wrap: wrap; }

    /* Tap-to-Open Booking Drawer & Auth Cards */
    .booking-box, .auth-card {
      background: #FFFFFF;
      border: 2px solid var(--teal);
      border-radius: 14px;
      padding: 26px;
      box-shadow: 0 8px 24px rgba(26, 46, 90, 0.06);
    }
    .auth-card { max-width: 540px; margin: 0 auto; }
    .booking-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      flex-wrap: wrap;
      gap: 14px;
    }
    .booking-panel {
      display: none;
      margin-top: 22px;
      padding-top: 22px;
      border-top: 1px solid var(--border);
    }
    .booking-panel.open { display: block; }
    .form-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 16px;
    }
    label {
      display: block;
      font-weight: 700;
      font-size: 0.88rem;
      color: var(--navy);
      margin-bottom: 6px;
    }
    input, select, textarea {
      width: 100%;
      padding: 10px 12px;
      border: 1px solid #C6D8D5;
      border-radius: 8px;
      font-size: 0.95rem;
      font-family: inherit;
    }
    input:focus, select:focus, textarea:focus {
      outline: none;
      border-color: var(--blue);
      box-shadow: 0 0 0 3px rgba(99, 133, 194, 0.18);
    }
    .alert-success {
      background: #E6F7F3;
      border: 1px solid var(--teal);
      color: var(--navy);
      padding: 14px 18px;
      border-radius: 10px;
      margin-bottom: 18px;
      font-weight: 600;
    }
    .alert-error {
      background: #FEF2F2;
      border: 1px solid #FCA5A5;
      color: #991B1B;
      padding: 14px 18px;
      border-radius: 10px;
      margin-bottom: 18px;
      font-weight: 600;
    }
    .history-table {
      width: 100%;
      border-collapse: collapse;
      margin-top: 14px;
      font-size: 0.9rem;
    }
    .history-table th, .history-table td {
      border: 1px solid var(--border);
      padding: 10px;
      text-align: left;
    }
    .history-table th {
      background: var(--navy);
      color: #FFFFFF;
    }

    /* Footer */
    footer {
      background: var(--navy);
      color: #E6EEF8;
      padding: 40px 0 24px;
      margin-top: 40px;
    }
    .footer-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 28px;
      margin-bottom: 24px;
    }
    footer h4 { color: var(--teal); margin-bottom: 10px; font-size: 1rem; }
    footer p, footer li { font-size: 0.9rem; color: #D4E1F5; list-style: none; margin-bottom: 6px; }
    footer a:hover { color: var(--teal); }
    .footer-bottom {
      border-top: 1px solid rgba(255,255,255,0.14);
      padding-top: 16px;
      text-align: center;
      font-size: 0.85rem;
      color: #B4C6E0;
    }

    @media (max-width: 780px) {
      .hero-grid { grid-template-columns: 1fr; }
      h1 { font-size: 1.75rem; }
    }
  </style>
</head>
<body>
  <div class="topbar">
    <div class="container">
      <span><strong>Location:</strong> {{ clinic.location }}</span>
      <span><strong>Motto:</strong> {{ clinic.motto }} | <strong>Tel:</strong> {{ clinic.phone_primary }}</span>
    </div>
  </div>

  <header>
    <div class="container nav-wrap">
      <a href="{{ url_for('home') }}" class="brand">
        <img src="{{ url_for('static', filename='logo.jpeg') }}" alt="Innocent Souls Private Clinic Logo">
        <div class="brand-text">
          <div class="title">{{ clinic.short_name }}</div>
          <div class="motto">{{ clinic.motto }}</div>
        </div>
      </a>
      <nav>
        <a href="{{ url_for('home') }}" class="{{ 'active' if active_nav == 'home' else '' }}">Home</a>
        <a href="{{ url_for('services_index') }}" class="{{ 'active' if active_nav == 'services' else '' }}">Services</a>
        <a href="{{ url_for('book_page') }}" class="{{ 'active' if active_nav == 'book' else '' }}">Book Appointment</a>
        <a href="{{ url_for('contact_page') }}" class="{{ 'active' if active_nav == 'contact' else '' }}">Contact</a>
        {% if current_patient %}
          <span class="patient-chip">{{ current_patient['full_name'] }}</span>
          <form method="POST" action="{{ url_for('patient_logout') }}" style="display:inline;margin:0;">
            <button type="submit" class="btn btn-outline" style="padding: 7px 14px; font-size: 0.88rem;">Sign Out</button>
          </form>
        {% else %}
          <a href="{{ url_for('patient_login') }}" class="{{ 'active' if active_nav == 'patient_login' else '' }}">Patient Login</a>
          <a href="{{ url_for('patient_register') }}" class="btn btn-teal" style="padding: 8px 16px;">Create Account</a>
        {% endif %}
      </nav>
    </div>
  </header>

  {{ body_content | safe }}

  <footer>
    <div class="container">
      <div class="footer-grid">
        <div>
          <h4>{{ clinic.name }}</h4>
          <p>{{ clinic.mission }}</p>
        </div>
        <div>
          <h4>Our 7 Core Services</h4>
          <ul>
            {% for s in services %}
              <li><a href="{{ url_for('service_detail', slug=s.slug) }}">{{ s.name }}</a></li>
            {% endfor %}
          </ul>
        </div>
        <div>
          <h4>Visit &amp; Contact Us</h4>
          <p><strong>Address:</strong> {{ clinic.location }}</p>
          <p><strong>Phone:</strong> {{ clinic.phone_primary }} / {{ clinic.phone_secondary }}</p>
          <p><strong>Email:</strong> {{ clinic.email }} | {{ clinic.email_secondary }}</p>
          <p><strong>Hours:</strong> {{ clinic.hours }}</p>
        </div>
      </div>
      <div class="footer-bottom">
        &copy; {{ year }} {{ clinic.name }} &bull; {{ clinic.motto }}
      </div>
    </div>
  </footer>

  <script>
    function toggleBookingDetails(preselectDept) {
      const panel = document.getElementById("booking-details-panel");
      const btn = document.getElementById("toggle-booking-btn");
      if (!panel) return;
      const willOpen = !panel.classList.contains("open") || Boolean(preselectDept);
      if (willOpen) {
        panel.classList.add("open");
        if (btn) btn.textContent = "Hide Booking Details";
        if (preselectDept) {
          const select = document.getElementById("department");
          if (select) select.value = preselectDept;
        }
        panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
      } else {
        panel.classList.remove("open");
        if (btn) btn.textContent = "Tap to Open Booking Details";
      }
    }
  </script>
</body>
</html>
"""


def render_page(page_title: str, active_nav: str, body_html: str) -> str:
    return render_template_string(
        BASE_TEMPLATE,
        page_title=page_title,
        active_nav=active_nav,
        body_content=body_html,
        clinic=CLINIC_INFO,
        services=SERVICES,
        current_patient=get_current_patient(),
        year=datetime.now().year,
    )


def render_booking_widget(
    selected_dept: str = "",
    start_open: bool = False,
    confirmation_msg: str = "",
    error_msg: str = "",
    patient: sqlite3.Row | None = None,
) -> str:
    alert_html = f'<div class="alert-success">{html.escape(confirmation_msg)}</div>' if confirmation_msg else ""
    err_html = f'<div class="alert-error">{html.escape(error_msg)}</div>' if error_msg else ""

    if not patient:
        login_target = url_for("patient_login", next=url_for("book_page", dept=selected_dept, open=1))
        register_target = url_for("patient_register", next=url_for("book_page", dept=selected_dept, open=1))
        return f"""
        <div class="booking-box" id="appointment-booking">
          {alert_html}
          {err_html}
          <div class="booking-header">
            <div>
              <h2 style="margin-bottom:4px;">Patient Account Required to Book</h2>
              <p style="color:var(--muted);">
                Please create an Innocent Souls Med account first or log in so your patient profile and appointment history are saved in our database.
              </p>
            </div>
            <div style="display:flex;gap:10px;flex-wrap:wrap;">
              <a href="{register_target}" class="btn btn-teal">Create Patient Account</a>
              <a href="{login_target}" class="btn btn-navy">Patient Login</a>
            </div>
          </div>
        </div>
        """

    options = []
    for s in SERVICES:
        sel = "selected" if s["name"] == selected_dept else ""
        options.append(f'<option value="{html.escape(s["name"])}" {sel}>{html.escape(s["name"])}</option>')

    open_cls = "open" if (start_open or confirmation_msg or error_msg or selected_dept) else ""
    btn_label = "Hide Booking Details" if open_cls else "Tap to Open Booking Details"

    return f"""
    <div class="booking-box" id="appointment-booking">
      {alert_html}
      {err_html}
      <div class="booking-header">
        <div>
          <h2 style="margin-bottom:4px;">Appointment Booking</h2>
          <p style="color:var(--muted);">
            Signed in as <strong>{html.escape(patient['full_name'])}</strong> ({html.escape(patient['phone'])}). Tap the button to schedule your visit in Kasungu.
          </p>
        </div>
        <button type="button" id="toggle-booking-btn" class="btn btn-teal" onclick="toggleBookingDetails()">
          {btn_label}
        </button>
      </div>

      <div id="booking-details-panel" class="booking-panel {open_cls}">
        <form method="POST" action="{url_for('book_page')}">
          <div class="form-grid">
            <div>
              <label for="department">Select Service / Department *</label>
              <select id="department" name="department" required>
                <option value="">-- Choose a Department --</option>
                {''.join(options)}
              </select>
            </div>
            <div>
              <label for="full_name">Patient Full Name *</label>
              <input id="full_name" name="full_name" type="text" value="{html.escape(patient['full_name'])}" required>
            </div>
            <div>
              <label for="phone">Phone Number (for SMS Confirmation) *</label>
              <input id="phone" name="phone" type="tel" value="{html.escape(patient['phone'])}" required>
            </div>
            <div>
              <label for="preferred_date">Preferred Date *</label>
              <input id="preferred_date" name="preferred_date" type="date" required>
            </div>
            <div>
              <label for="slot_window">Preferred Time Window *</label>
              <select id="slot_window" name="slot_window" required>
                <option value="08:00 - 10:00">Morning (08:00 - 10:00)</option>
                <option value="10:00 - 13:00">Mid-Day (10:00 - 13:00)</option>
                <option value="14:00 - 17:00">Afternoon (14:00 - 17:00)</option>
                <option value="17:00 - 20:00">Evening (17:00 - 20:00)</option>
              </select>
            </div>
          </div>
          <div style="margin-top:16px;">
            <label for="notes">Brief Notes or Symptoms (Optional)</label>
            <textarea id="notes" name="notes" rows="3" placeholder="Any symptoms, pregnancy week, or specific test requested..."></textarea>
          </div>
          <div style="margin-top:18px; display:flex; gap:12px; flex-wrap:wrap; align-items:center;">
            <button type="submit" class="btn btn-navy">Submit Appointment Request</button>
            <span style="font-size:0.86rem; color:var(--muted);">You will receive an SMS confirmation once our desk confirms your slot.</span>
          </div>
        </form>
      </div>
    </div>
    """


# ---------------------------------------------------------------------------
# Patient Registration & Login Routes
# ---------------------------------------------------------------------------
@app.route("/patient/register", methods=["GET", "POST"])
def patient_register():
    next_url = request.args.get("next") or request.form.get("next") or url_for("book_page", open=1)
    if not next_url.startswith("/"):
        next_url = url_for("book_page", open=1)

    notice = session.pop("patient_notice", "")
    error_msg = ""

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        raw_phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        phone = normalize_mw_phone(raw_phone)

        if not (full_name and phone and password):
            error_msg = "Please enter your full name, phone number, and password."
        elif len(password) < 6:
            error_msg = "Password must be at least 6 characters long."
        elif password != confirm_password:
            error_msg = "Passwords do not match."
        else:
            created_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            password_hash = generate_password_hash(password)
            try:
                with get_db_connection() as conn:
                    cur = conn.execute(
                        """
                        INSERT INTO patients (full_name, phone, email, password_hash, created_at)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (full_name, phone, email or None, password_hash, created_at),
                    )
                    conn.commit()
                    patient_id = cur.lastrowid
                session["patient_id"] = patient_id
                session["patient_name"] = full_name
                session["patient_notice"] = (
                    f"Welcome, {full_name}! Your Innocent Souls Med account has been created. "
                    "You can now book your appointment below."
                )
                return redirect(next_url)
            except sqlite3.IntegrityError:
                error_msg = (
                    f"An account with phone number {phone} already exists. Please sign in instead."
                )

    notice_html = f'<div class="alert-success">{html.escape(notice)}</div>' if notice else ""
    err_html = f'<div class="alert-error">{html.escape(error_msg)}</div>' if error_msg else ""
    login_link = url_for("patient_login", next=next_url)

    body = f"""
    <div class="hero" style="padding:36px 0;">
      <div class="container">
        <span class="pill">Patient Portal</span>
        <h1>Create Your Innocent Souls Med Account</h1>
        <p style="color:var(--muted);">Register once to store your patient profile in our database and book clinic appointments.</p>
      </div>
    </div>
    <section>
      <div class="container">
        <div class="auth-card">
          {notice_html}
          {err_html}
          <form method="POST" action="{url_for('patient_register')}">
            <input type="hidden" name="next" value="{html.escape(next_url)}">
            <div style="margin-bottom:14px;">
              <label for="full_name">Full Name *</label>
              <input id="full_name" name="full_name" type="text" placeholder="e.g. Chisomo Banda" required>
            </div>
            <div style="margin-bottom:14px;">
              <label for="phone">Phone Number *</label>
              <input id="phone" name="phone" type="tel" placeholder="e.g. 0999123456 or +265999123456" required>
            </div>
            <div style="margin-bottom:14px;">
              <label for="email">Email Address (Optional)</label>
              <input id="email" name="email" type="email" placeholder="e.g. patient@example.com">
            </div>
            <div style="margin-bottom:14px;">
              <label for="password">Create Password (min. 6 characters) *</label>
              <input id="password" name="password" type="password" required>
            </div>
            <div style="margin-bottom:18px;">
              <label for="confirm_password">Confirm Password *</label>
              <input id="confirm_password" name="confirm_password" type="password" required>
            </div>
            <button type="submit" class="btn btn-teal" style="width:100%;">Create Account &amp; Continue to Booking</button>
          </form>
          <p style="margin-top:16px;font-size:0.92rem;color:var(--muted);text-align:center;">
            Already have an account? <a href="{login_link}" style="color:var(--navy);font-weight:700;text-decoration:underline;">Sign in here</a>
          </p>
        </div>
      </div>
    </section>
    """
    return render_page("Create Patient Account", "patient_register", body)


@app.route("/patient/login", methods=["GET", "POST"])
def patient_login():
    next_url = request.args.get("next") or request.form.get("next") or url_for("book_page", open=1)
    if not next_url.startswith("/"):
        next_url = url_for("book_page", open=1)

    notice = session.pop("patient_notice", "")
    error_msg = ""

    if request.method == "POST":
        raw_phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        phone = normalize_mw_phone(raw_phone)

        if not (phone and password):
            error_msg = "Please enter your phone number and password."
        else:
            with get_db_connection() as conn:
                patient = conn.execute(
                    "SELECT * FROM patients WHERE phone = ?",
                    (phone,),
                ).fetchone()
            if patient and check_password_hash(patient["password_hash"], password):
                session["patient_id"] = patient["id"]
                session["patient_name"] = patient["full_name"]
                session["patient_notice"] = f"Signed in as {patient['full_name']}."
                return redirect(next_url)
            error_msg = "Invalid phone number or password."

    notice_html = f'<div class="alert-success">{html.escape(notice)}</div>' if notice else ""
    err_html = f'<div class="alert-error">{html.escape(error_msg)}</div>' if error_msg else ""
    register_link = url_for("patient_register", next=next_url)

    body = f"""
    <div class="hero" style="padding:36px 0;">
      <div class="container">
        <span class="pill">Patient Portal</span>
        <h1>Patient Login</h1>
        <p style="color:var(--muted);">Sign in to your Innocent Souls Med account to schedule and view your appointments.</p>
      </div>
    </div>
    <section>
      <div class="container">
        <div class="auth-card">
          {notice_html}
          {err_html}
          <form method="POST" action="{url_for('patient_login')}">
            <input type="hidden" name="next" value="{html.escape(next_url)}">
            <div style="margin-bottom:14px;">
              <label for="phone">Phone Number *</label>
              <input id="phone" name="phone" type="tel" placeholder="e.g. 0999123456 or +265999123456" required>
            </div>
            <div style="margin-bottom:18px;">
              <label for="password">Password *</label>
              <input id="password" name="password" type="password" required>
            </div>
            <button type="submit" class="btn btn-navy" style="width:100%;">Sign In to Book Appointment</button>
          </form>
          <p style="margin-top:16px;font-size:0.92rem;color:var(--muted);text-align:center;">
            New to Innocent Souls Med? <a href="{register_link}" style="color:var(--teal-dark);font-weight:700;text-decoration:underline;">Create a patient account first</a>
          </p>
        </div>
      </div>
    </section>
    """
    return render_page("Patient Login", "patient_login", body)


@app.route("/patient/logout", methods=["POST"])
def patient_logout():
    session.pop("patient_id", None)
    session.pop("patient_name", None)
    session["patient_notice"] = "You have been signed out of your patient account."
    return redirect(url_for("patient_login"))


# ---------------------------------------------------------------------------
# Public Website Routes
# ---------------------------------------------------------------------------
@app.route("/")
def home():
    patient = get_current_patient()
    notice = session.pop("patient_notice", "")
    notice_html = (
        f'<div class="container" style="padding-top:24px;"><div class="alert-success">{html.escape(notice)}</div></div>'
        if notice
        else ""
    )

    cards_html = []
    for s in SERVICES:
        if patient:
            book_action = (
                f'<button type="button" class="btn btn-teal" style="padding:8px 14px; font-size:0.88rem;" '
                f'onclick="toggleBookingDetails(\'{html.escape(s[\'name\'])}\')">Book Service</button>'
            )
        else:
            book_action = (
                f'<a href="{url_for("patient_register", next=url_for("book_page", dept=s["name"], open=1))}" '
                f'class="btn btn-teal" style="padding:8px 14px; font-size:0.88rem;">Create Account to Book</a>'
            )

        cards_html.append(
            f"""
            <div class="card">
              <div>
                <span class="pill">{html.escape(s['short'])}</span>
                <h3>{html.escape(s['name'])}</h3>
                <p>{html.escape(s['summary'])}</p>
              </div>
              <div class="card-actions">
                <a href="{url_for('service_detail', slug=s['slug'])}" class="btn btn-outline" style="padding:8px 14px; font-size:0.88rem;">Learn More</a>
                {book_action}
              </div>
            </div>
            """
        )

    hero_cta = (
        '<button type="button" class="btn btn-teal" onclick="toggleBookingDetails()">Tap to Open Booking Details</button>'
        if patient
        else f'<a href="{url_for("patient_register")}" class="btn btn-teal">Create Account &amp; Book</a>'
        f' <a href="{url_for("patient_login")}" class="btn btn-outline">Patient Login</a>'
    )

    body = f"""
    {notice_html}
    <div class="hero">
      <div class="container hero-grid">
        <div>
          <span class="pill">{html.escape(CLINIC_INFO['location'])}</span>
          <h1>{html.escape(CLINIC_INFO['name'])}</h1>
          <div class="mission-box">
            <strong>Our Mission:</strong> {html.escape(CLINIC_INFO['mission'])}
          </div>
          <div style="display:flex; gap:12px; flex-wrap:wrap;">
            {hero_cta}
            <a href="{url_for('services_index')}" class="btn btn-navy">Explore Our 7 Services</a>
            <a href="{url_for('contact_page')}" class="btn btn-outline">Contact &amp; Directions</a>
          </div>
        </div>
        <div class="hero-logo-card">
          <img src="{url_for('static', filename='logo.jpeg')}" alt="Innocent Souls Medical Private Clinic Logo">
        </div>
      </div>
    </div>

    <section>
      <div class="container">
        {render_booking_widget(patient=patient)}
      </div>
    </section>

    <section style="padding-top:10px;">
      <div class="container">
        <h2>Our Clinical &amp; Diagnostic Services</h2>
        <p style="color:var(--muted);">Comprehensive, patient-centered healthcare under one roof in Kasungu town.</p>
        <div class="grid-3">
          {''.join(cards_html)}
        </div>
      </div>
    </section>
    """
    return render_page("Home", "home", body)


@app.route("/services")
def services_index():
    patient = get_current_patient()
    cards_html = []
    for s in SERVICES:
        bullets = "".join(f"<li>&bull; {html.escape(h)}</li>" for h in s["highlights"])
        book_href = (
            url_for("book_page", dept=s["name"], open=1)
            if patient
            else url_for("patient_register", next=url_for("book_page", dept=s["name"], open=1))
        )
        cards_html.append(
            f"""
            <div class="card">
              <div>
                <span class="pill">{html.escape(s['short'])}</span>
                <h3>{html.escape(s['name'])}</h3>
                <p>{html.escape(s['summary'])}</p>
                <ul style="list-style:none; font-size:0.88rem; color:var(--text); margin-bottom:16px;">
                  {bullets}
                </ul>
              </div>
              <div class="card-actions">
                <a href="{url_for('service_detail', slug=s['slug'])}" class="btn btn-navy" style="padding:9px 15px; font-size:0.88rem;">Full Service Page</a>
                <a href="{book_href}" class="btn btn-teal" style="padding:9px 15px; font-size:0.88rem;">Book {html.escape(s['short'])}</a>
              </div>
            </div>
            """
        )

    body = f"""
    <div class="hero" style="padding:36px 0;">
      <div class="container">
        <span class="pill">7 Specialized Departments</span>
        <h1>Medical Services at Innocent Souls Clinic</h1>
        <p style="max-width:760px; color:var(--muted);">{html.escape(CLINIC_INFO['mission'])}</p>
      </div>
    </div>
    <section>
      <div class="container">
        <div class="grid-3">
          {''.join(cards_html)}
        </div>
      </div>
    </section>
    """
    return render_page("Our Services", "services", body)


@app.route("/services/<slug>")
def service_detail(slug: str):
    service = SERVICES_BY_SLUG.get(slug)
    if not service:
        return redirect(url_for("services_index"))

    patient = get_current_patient()
    bullets = "".join(
        f'<li style="padding:8px 0; border-bottom:1px solid var(--border);"><strong>&#10003;</strong> {html.escape(item)}</li>'
        for item in service["highlights"]
    )
    other_links = "".join(
        f'<a href="{url_for("service_detail", slug=s["slug"])}" class="btn btn-outline" style="padding:7px 13px; font-size:0.85rem;">{html.escape(s["name"])}</a>'
        for s in SERVICES
        if s["slug"] != slug
    )

    detail_book_btn = (
        f'<button type="button" class="btn btn-teal" onclick="toggleBookingDetails(\'{html.escape(service[\'name\'])}\')">'
        f'Tap to Open Booking Details for {html.escape(service[\'name\'])}</button>'
        if patient
        else f'<a href="{url_for("patient_register", next=url_for("book_page", dept=service["name"], open=1))}" class="btn btn-teal">'
        f'Create Account to Book {html.escape(service["name"])}</a>'
    )

    body = f"""
    <div class="hero" style="padding:36px 0;">
      <div class="container">
        <span class="pill">{html.escape(service['short'])} Department</span>
        <h1>{html.escape(service['name'])}</h1>
        <p style="font-size:1.1rem; color:var(--navy); font-weight:600;">{html.escape(service['tagline'])}</p>
      </div>
    </div>

    <section>
      <div class="container">
        <div class="card" style="margin-bottom:28px;">
          <div>
            <h2>About Our {html.escape(service['name'])} Service</h2>
            <p style="font-size:1.02rem; color:var(--text);">{html.escape(service['summary'])}</p>
            <h3 style="margin-top:16px;">What We Provide</h3>
            <ul style="list-style:none; margin-bottom:18px;">
              {bullets}
            </ul>
            <p style="background:var(--mint-bg); padding:12px 16px; border-radius:8px; color:var(--navy);">
              <strong>Department Hours:</strong> {html.escape(service['hours'])} &bull; <strong>Location:</strong> {html.escape(CLINIC_INFO['location'])}
            </p>
          </div>
          <div class="card-actions" style="margin-top:16px;">
            {detail_book_btn}
            <a href="{url_for('contact_page')}" class="btn btn-outline">Ask a Question</a>
          </div>
        </div>

        {render_booking_widget(selected_dept=service['name'], start_open=False, patient=patient)}

        <div style="margin-top:34px;">
          <h3>Explore Other Departments</h3>
          <div style="display:flex; gap:10px; flex-wrap:wrap; margin-top:12px;">
            {other_links}
          </div>
        </div>
      </div>
    </section>
    """
    return render_page(service["name"], "services", body)


@app.route("/book", methods=["GET", "POST"])
@patient_required
def book_page():
    patient = get_current_patient()
    confirmation_msg = session.pop("patient_notice", "")
    error_msg = ""
    selected_dept = request.args.get("dept", "").strip()
    start_open = request.args.get("open", "") == "1"

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip() or patient["full_name"]
        phone = normalize_mw_phone(request.form.get("phone", "").strip()) or patient["phone"]
        department = request.form.get("department", "").strip()
        preferred_date = request.form.get("preferred_date", "").strip()
        slot_window = request.form.get("slot_window", "").strip()
        notes = request.form.get("notes", "").strip()

        if full_name and phone and department and preferred_date and slot_window:
            created_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            with get_db_connection() as conn:
                conn.execute(
                    "UPDATE patients SET full_name = ?, phone = ? WHERE id = ?",
                    (full_name, phone, patient["id"]),
                )
                table_cols = {
                    row["name"] if isinstance(row, sqlite3.Row) else row[1]
                    for row in conn.execute("PRAGMA table_info(appointments)").fetchall()
                }
                if "patient_name" in table_cols:
                    cur = conn.execute(
                        """
                        INSERT INTO appointments
                        (patient_id, patient_name, full_name, phone, department, preferred_date, slot_window, notes, status, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                        """,
                        (patient["id"], full_name, full_name, phone, department, preferred_date, slot_window, notes, created_at),
                    )
                else:
                    cur = conn.execute(
                        """
                        INSERT INTO appointments
                        (patient_id, full_name, phone, department, preferred_date, slot_window, notes, status, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', ?)
                        """,
                        (patient["id"], full_name, phone, department, preferred_date, slot_window, notes, created_at),
                    )
                booking_id = cur.lastrowid
                conn.commit()
                patient = get_current_patient()
                try:
                    send_booking_admin_alert({
                        "id": booking_id,
                        "patient_id": patient["id"],
                        "patient_name": full_name,
                        "phone": phone,
                        "department": department,
                        "date": preferred_date,
                        "slot": slot_window,
                        "notes": notes,
                    })
                except Exception as exc:
                    print(f"Admin email notification failed: {exc}")
            confirmation_msg = (
                f"Thank you, {full_name}! Your appointment request (Booking #{booking_id}) for "
                f"{department} on {preferred_date} ({slot_window}) has been saved to your patient profile. "
                f"We will send an SMS confirmation to {phone} shortly."
            )
            selected_dept = department
            start_open = True
        else:
            error_msg = "Please fill in all required appointment fields before submitting."
            start_open = True

    with get_db_connection() as conn:
        my_bookings = conn.execute(
            "SELECT * FROM appointments WHERE patient_id = ? ORDER BY id DESC",
            (patient["id"],),
        ).fetchall()

    if my_bookings:
        history_rows = "".join(
            f"<tr>"
            f"<td>#{b['id']}</td>"
            f"<td>{html.escape(b['department'])}</td>"
            f"<td>{html.escape(b['preferred_date'])} ({html.escape(b['slot_window'])})</td>"
            f"<td>{html.escape(b['status'])}</td>"
            f"<td>{html.escape(b['notes'] or '')}</td>"
            f"</tr>"
            for b in my_bookings
        )
        history_html = f"""
        <div class="card" style="margin-top:26px;">
          <div>
            <h3>Your Saved Appointments</h3>
            <table class="history-table">
              <thead>
                <tr>
                  <th>ID</th><th>Department</th><th>Date &amp; Slot</th><th>Status</th><th>Notes</th>
                </tr>
              </thead>
              <tbody>{history_rows}</tbody>
            </table>
          </div>
        </div>
        """
    else:
        history_html = ""

    body = f"""
    <div class="hero" style="padding:36px 0;">
      <div class="container">
        <span class="pill">Patient Booking Portal</span>
        <h1>Book an Appointment</h1>
        <p style="color:var(--muted);">
          Account: <strong>{html.escape(patient['full_name'])}</strong> ({html.escape(patient['phone'])}) &bull;
          Tap below to schedule your visit in Kasungu.
        </p>
      </div>
    </div>
    <section>
      <div class="container">
        {render_booking_widget(selected_dept=selected_dept, start_open=start_open, confirmation_msg=confirmation_msg, error_msg=error_msg, patient=patient)}
        {history_html}
      </div>
    </section>
    """
    return render_page("Book Appointment", "book", body)


@app.route("/contact")
def contact_page():
    body = f"""
    <div class="hero" style="padding:36px 0;">
      <div class="container">
        <span class="pill">We Are Here to Help</span>
        <h1>Contact Information &amp; Location</h1>
        <p style="color:var(--muted);">Reach out to {html.escape(CLINIC_INFO['name'])} in Kasungu for inquiries, emergencies, or appointment support.</p>
      </div>
    </div>

    <section>
      <div class="container">
        <div class="grid-3">
          <div class="card">
            <div>
              <span class="pill">Physical Location</span>
              <h3>Where to Find Us</h3>
              <p style="color:var(--text); font-weight:600;">{html.escape(CLINIC_INFO['location'])}</p>
              <p>Conveniently located right in Kasungu town directly opposite Kasungu Stadium for easy access by patients and families.</p>
            </div>
          </div>

          <div class="card">
            <div>
              <span class="pill">Phone &amp; Email</span>
              <h3>Direct Clinic Contacts</h3>
              <p style="color:var(--text);"><strong>Primary Line:</strong> {html.escape(CLINIC_INFO['phone_primary'])}</p>
              <p style="color:var(--text);"><strong>Alternative Line:</strong> {html.escape(CLINIC_INFO['phone_secondary'])}</p>
              <p style="color:var(--text);"><strong>Primary Email:</strong> {html.escape(CLINIC_INFO['email'])}</p>
              <p style="color:var(--text);"><strong>Official Email:</strong> {html.escape(CLINIC_INFO['email_secondary'])}</p>
            </div>
          </div>

          <div class="card">
            <div>
              <span class="pill">Operating Hours</span>
              <h3>When We Are Open</h3>
              <p style="color:var(--text);">{html.escape(CLINIC_INFO['hours'])}</p>
              <p><strong>Motto:</strong> {html.escape(CLINIC_INFO['motto'])}</p>
            </div>
            <div class="card-actions">
              <a href="{url_for('book_page', open=1)}" class="btn btn-teal">Open Booking Details</a>
            </div>
          </div>
        </div>
      </div>
    </section>
    """
    return render_page("Contact Us", "contact", body)


# ---------------------------------------------------------------------------
# Admin Dashboard & Booking Confirmation Routes (Preserved)
# ---------------------------------------------------------------------------
def is_admin_logged_in() -> bool:
    return bool(session.get("is_admin"))


@app.route("/admin", methods=["GET", "POST"])
def admin_bookings():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        passcode = request.form.get("passcode", "").strip()
        if username == ADMIN_USERNAME and passcode == ADMIN_PASSCODE:
            session["is_admin"] = True
            session["admin_username"] = username
            return redirect(url_for("admin_bookings"))
        return render_login_page("Invalid username or passcode.")

    if not is_admin_logged_in():
        return render_login_page()

    notice = session.pop("admin_notice", "")
    with get_db_connection() as conn:
        rows = conn.execute("SELECT * FROM appointments ORDER BY id DESC").fetchall()
        patient_count = conn.execute("SELECT COUNT(*) AS cnt FROM patients").fetchone()["cnt"]

    table_rows = []
    for r in rows:
        action_cell = (
            f'<form method="POST" action="{url_for("confirm_booking", booking_id=r["id"])}">'
            f'<button type="submit" style="background:#6CC4B5;color:#1A2E5A;border:none;padding:6px 12px;border-radius:6px;font-weight:bold;cursor:pointer;">Confirm &amp; Send SMS</button>'
            f"</form>"
            if r["status"] != "confirmed"
            else '<span style="color:#2e7d32;font-weight:bold;">Confirmed</span>'
        )
        table_rows.append(
            f"<tr>"
            f"<td>#{r['id']}</td>"
            f"<td>{html.escape(r['full_name'])}</td>"
            f"<td>{html.escape(r['phone'])}</td>"
            f"<td>{html.escape(r['department'])}</td>"
            f"<td>{html.escape(r['preferred_date'])} ({html.escape(r['slot_window'])})</td>"
            f"<td>{html.escape(r['notes'] or '')}</td>"
            f"<td>{html.escape(r['status'])}</td>"
            f"<td>{action_cell}</td>"
            f"</tr>"
        )

    notice_html = (
        f'<div style="background:#E6F7F3;border:1px solid #6CC4B5;color:#1A2E5A;padding:12px;border-radius:8px;margin-bottom:16px;font-weight:bold;">{html.escape(notice)}</div>'
        if notice
        else ""
    )

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8">
      <title>Admin Bookings - {html.escape(CLINIC_INFO['short_name'])}</title>
    </head>
    <body style="font-family:Arial,sans-serif;max-width:1050px;margin:30px auto;padding:0 16px;">
      <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:16px;">
        <div style="display:flex;align-items:center;gap:12px;">
          <img src="/static/logo.jpeg" alt="{html.escape(CLINIC_INFO['short_name'])} Logo" style="height:64px;width:auto;object-fit:contain;border-radius:6px;">
          <h2 style="margin:0;color:#1A2E5A;">{html.escape(CLINIC_INFO['short_name'])} &ndash; Appointment Bookings</h2>
        </div>
        <div style="display:flex;align-items:center;gap:8px;">
          <span style="padding:6px 12px;background:#EAF7F4;color:#1A2E5A;border-radius:6px;font-weight:bold;">Registered Patients: {patient_count}</span>
          <a href="{url_for('home')}" style="padding:8px 14px;background:#6385C2;color:#fff;border-radius:6px;text-decoration:none;">View Website</a>
          <form method="POST" action="{url_for('admin_logout')}" style="margin:0;">
            <button type="submit" style="padding:8px 14px;background:#1A2E5A;color:#fff;border:none;border-radius:6px;cursor:pointer;">Logout</button>
          </form>
        </div>
      </div>
      {notice_html}
      <table border="1" cellpadding="10" cellspacing="0" style="width:100%;border-collapse:collapse;border-color:#DCEBE8;">
        <thead style="background:#1A2E5A;color:#fff;">
          <tr>
            <th>ID</th><th>Patient</th><th>Phone</th><th>Department</th><th>Date &amp; Slot</th><th>Notes</th><th>Status</th><th>Action</th>
          </tr>
        </thead>
        <tbody>
          {''.join(table_rows) if table_rows else '<tr><td colspan="8" style="text-align:center;">No bookings yet.</td></tr>'}
        </tbody>
      </table>
    </body>
    </html>
    """


def render_login_page(error_message: str = "") -> str:
    err = f'<p style="color:#b91c1c;font-weight:bold;">{html.escape(error_message)}</p>' if error_message else ""
    return f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="utf-8"><title>Clinic Admin Login</title></head>
    <body style="font-family:Arial,sans-serif;max-width:420px;margin:60px auto;padding:20px;">
      <div style="display:flex;align-items:center;gap:12px;margin-bottom:10px;">
        <img src="/static/logo.jpeg" alt="Innocent Souls Clinic Logo" style="height:64px;width:auto;object-fit:contain;border-radius:6px;">
        <h2 style="margin:0;color:#1A2E5A;">Innocent Souls Clinic &ndash; Admin Login</h2>
      </div>
      <p>Enter your username and clinic passcode to manage appointment bookings.</p>
      {err}
      <form method="POST" action="{url_for('admin_bookings')}" autocomplete="off">
        <label for="username">Username</label><br>
        <input id="username" type="text" name="username" required style="width:100%;padding:8px;margin:8px 0 14px;box-sizing:border-box;">
        <label for="passcode">Admin Passcode</label><br>
        <input id="passcode" type="password" name="passcode" required style="width:100%;padding:8px;margin:8px 0 16px;box-sizing:border-box;">
        <button type="submit" style="width:100%;padding:10px;background:#1A2E5A;color:#fff;border:none;border-radius:6px;font-weight:bold;cursor:pointer;">Sign In</button>
      </form>
    </body>
    </html>
    """


@app.route("/admin/confirm/<int:booking_id>", methods=["POST"])
def confirm_booking(booking_id: int):
    if not is_admin_logged_in():
        return redirect(url_for("admin_bookings"))

    with get_db_connection() as conn:
        booking = conn.execute("SELECT * FROM appointments WHERE id = ?", (booking_id,)).fetchone()
        if not booking:
            session["admin_notice"] = f"Booking #{booking_id} was not found."
            return redirect(url_for("admin_bookings"))

        conn.execute("UPDATE appointments SET status = 'confirmed' WHERE id = ?", (booking_id,))
        conn.commit()

    _, status_detail = send_booking_confirmed_sms(booking["phone"], booking)
    session["admin_notice"] = f"Booking #{booking_id} confirmed – {status_detail}"
    return redirect(url_for("admin_bookings"))


@app.route("/admin/logout", methods=["POST"])
def admin_logout():
    session.pop("is_admin", None)
    session.pop("admin_username", None)
    return redirect(url_for("admin_bookings"))


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
