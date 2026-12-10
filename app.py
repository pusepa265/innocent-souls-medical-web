import html
import json
import os
import re
import smtplib
import sqlite3
from datetime import datetime
from email.message import EmailMessage
from urllib import error as urlerror
from urllib import parse as urlparse
from urllib import request as urlrequest

from flask import Flask, redirect, render_template_string, request, session, url_for

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "innocent-souls-clinic-secret-2026")

DB_PATH = os.environ.get("DB_PATH", "clinic.db")
_db_parent = os.path.dirname(os.path.abspath(DB_PATH))
if _db_parent:
    os.makedirs(_db_parent, exist_ok=True)
ADMIN_USERNAME = os.environ.get("ADMIN_USERNAME", "admin")
ADMIN_PASSCODE = os.environ.get("ADMIN_PASSCODE", "clinic1234")

CLINIC_INFO = {
    "name": "INNOCENT SOULS PRIVATE CLINIC LTD",
    "short_name": "INNOCENT SOULS PRIVATE CLINIC LTD",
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
CONSULTATION_FEE_MWK = int(os.environ.get("CONSULTATION_FEE_MWK", "3000"))

PAYMENT_TEST_MODE = os.environ.get("PAYMENT_TEST_MODE", "1").strip().lower() in {"1", "true", "yes"}

PAYMENT_CHANNELS = {
    "airtel_money": {
        "label": "Airtel Money",
        "code_info": os.environ.get(
            "AIRTEL_MONEY_MERCHANT_INFO",
            "Pay MWK 3,000 via Airtel Money (or set AIRTEL_MONEY_MERCHANT_INFO)",
        ),
    },
    "tnm_mpamba": {
        "label": "TNM Mpamba",
        "code_info": os.environ.get(
            "TNM_MPAMBA_MERCHANT_INFO",
            "Pay MWK 3,000 via TNM Mpamba (or set TNM_MPAMBA_MERCHANT_INFO)",
        ),
    },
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
        "full_name": "TEXT NOT NULL DEFAULT ''",
        "phone": "TEXT NOT NULL DEFAULT ''",
        "department": "TEXT NOT NULL DEFAULT ''",
        "preferred_date": "TEXT NOT NULL DEFAULT ''",
        "slot_window": "TEXT NOT NULL DEFAULT ''",
        "notes": "TEXT",
        "status": "TEXT NOT NULL DEFAULT 'pending'",
        "created_at": "TEXT NOT NULL DEFAULT ''",
        "consultation_fee_mwk": f"INTEGER NOT NULL DEFAULT {CONSULTATION_FEE_MWK}",
        "payment_method": "TEXT NOT NULL DEFAULT 'airtel_money'",
        "payment_reference": "TEXT",
        "payment_status": "TEXT NOT NULL DEFAULT 'pending_payment'",
    }
    with get_db_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS appointments (
            consultation_fee_mwk INTEGER NOT NULL DEFAULT 3000,
                payment_method TEXT NOT NULL DEFAULT 'airtel_money',
                payment_reference TEXT,
                payment_status TEXT NOT NULL DEFAULT 'pending_payment',
                id INTEGER PRIMARY KEY AUTOINCREMENT,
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
    raw_method = (booking_data.get("payment_method") or "airtel_money").strip()
    channel_label = PAYMENT_CHANNELS.get(raw_method, {}).get("label", raw_method)
    fee_amount = booking_data.get("consultation_fee_mwk", CONSULTATION_FEE_MWK)
    payment_ref = booking_data.get("payment_reference") or "Not provided"
    payment_state = booking_data.get("payment_status") or "pending_payment"
    msg.set_content(
        f"A new appointment request has been submitted:\n\n"
        f"Booking ID: #{booking_data.get('id')}\n"
        f"Patient Name: {booking_data.get('patient_name')}\n"
        f"Phone: {booking_data.get('phone')}\n"
        f"Department: {booking_data.get('department')}\n"
        f"Preferred Date: {booking_data.get('date')}\n"
        f"Time Slot: {booking_data.get('slot')}\n"
        f"Notes: {booking_data.get('notes') or 'None'}\n"
        f"Consultation Fee: MWK {fee_amount:,}\n"
        f"Payment Method: {channel_label}\n"
        f"Payment Reference: {payment_ref}\n"
        f"Payment Status: {payment_state}\n"
    )

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10) as server:
        server.login(smtp_email, smtp_password)
        server.send_message(msg)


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


def send_booking_confirmed_sms(raw_phone: str, booking: sqlite3.Row) -> tuple[bool, str]:
    formatted_phone = normalize_mw_phone(raw_phone)
    if not formatted_phone:
        return False, "No valid phone number on booking."

    message = (
        f"INNOCENT SOULS PRIVATE CLINIC LTD (Kasungu): "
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
      gap: 16px;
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

    /* Tap-to-Open Booking Drawer */
    .booking-box {
      background: #FFFFFF;
      border: 2px solid var(--teal);
      border-radius: 14px;
      padding: 26px;
      box-shadow: 0 8px 24px rgba(26, 46, 90, 0.06);
    }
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
      <span><strong><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#49b6a4" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:5px;flex-shrink:0;"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>Location:</strong> {{ clinic.location }}</span>
      <span><strong>Motto:</strong> {{ clinic.motto }} | <strong><svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="#49b6a4" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:5px;flex-shrink:0;"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/></svg>Tel:</strong> {{ clinic.phone_primary }}</span>
    </div>
  </div>

  <header>
    <div class="container nav-wrap">
      <a href="{{ url_for('home') }}" class="brand">
        <img src="{{ url_for('static', filename='logo.jpeg') }}" alt="INNOCENT SOULS PRIVATE CLINIC LTD Logo">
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
        <a href="{{ url_for('book_page', open=1) }}" class="btn btn-teal" style="padding: 8px 16px;">Book Now</a>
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
<p><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#49b6a4" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:6px;flex-shrink:0;"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg><strong>Address:</strong> Kasungu Town, opposite Kasungu Stadium</p>
<p><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#49b6a4" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:6px;flex-shrink:0;"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/></svg><strong>Phone:</strong> <a href="tel:+265998789800" style="color:inherit;text-decoration:underline;">+265998789800</a> / <a href="tel:+265882312132" style="color:inherit;text-decoration:underline;">+265882312132</a></p>
<p><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#49b6a4" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:6px;flex-shrink:0;"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/></svg><strong>Email:</strong> <a href="mailto:nicksonchalira633@gmail.com" style="color:inherit;text-decoration:underline;">nicksonchalira633@gmail.com</a> | <a href="mailto:innocentsoulsmedicalprivatelim@gmail.com" style="color:inherit;text-decoration:underline;">innocentsoulsmedicalprivatelim@gmail.com</a></p>
<p><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#49b6a4" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:6px;flex-shrink:0;"><path d="M5 3h14"/><path d="M5 21h14"/><path d="M7 3v4c0 2.5 5 5 5 5s5-2.5 5-5V3"/><path d="M7 21v-4c0-2.5 5-5 5-5s5 2.5 5 5v4"/></svg><strong>Hours:</strong> OPD &amp; Diagnostics: Mon &ndash; Sun, 07:30 &ndash; 20:00 | Maternity, In-Patient &amp; Emergency: 24/7</p>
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
        year=datetime.now().year,
    )


def render_booking_widget(selected_dept: str = "", start_open: bool = False, confirmation_msg: str = "") -> str:
    open_cls = " open" if start_open else ""
    btn_label = "Hide Booking Details" if start_open else "Book Appointment"
    dept_options = []
    dept_source = globals().get("DEPARTMENTS") or globals().get("DEPARTMENT_OPTIONS") or globals().get("SERVICES")
    if isinstance(dept_source, dict):
        dept_items = [
            (v.get("name") if isinstance(v, dict) else str(v))
            for v in dept_source.values()
        ]
    elif isinstance(dept_source, (list, tuple)):
        dept_items = [
            (item.get("name") if isinstance(item, dict) else str(item))
            for item in dept_source
        ]
    else:
        dept_items = [
            "General Outpatient Consultation",
            "Maternal & Antenatal Care",
            "Laboratory & Diagnostic Services",
            "Pharmacy & Medication Dispensing",
            "Minor Procedures & Wound Care",
        ]
    for dept in dept_items:
        sel = ' selected="selected"' if dept == selected_dept else ""
        dept_options.append(f'<option value="{html.escape(dept)}"{sel}>{html.escape(dept)}</option>')
    dept_options_html = "\n".join(dept_options)

    confirm_html = ""
    if confirmation_msg:
        confirm_html = (
            f'<div class="alert alert-success" style="margin-bottom:16px;">'
            f'{html.escape(confirmation_msg)}</div>'
        )

    return f"""
    <div id="booking-widget" class="booking-widget">
      {confirm_html}
      <div class="booking-toggle-row">
        <button type="button" id="toggle-booking-btn" class="btn btn-teal" onclick="toggleBookingDetails()">
          {btn_label}
        </button>
      </div>
      <div id="booking-details-panel" class="booking-panel{open_cls}">
        <form method="POST" action="{url_for("book_page")}">
          <div class="form-grid">
            <div>
              <label for="department">Select Service / Department *</label>
              <select id="department" name="department" required>
                <option value="">-- Choose a service --</option>
                {dept_options_html}
              </select>
            </div>
            <div>
              <label for="full_name">Patient Full Name *</label>
              <input type="text" id="full_name" name="full_name" placeholder="e.g. Chisomo Banda" required />
            </div>
            <div>
              <label for="phone">Phone Number (SMS / WhatsApp) *</label>
              <input type="tel" id="phone" name="phone" placeholder="e.g. 0991234567 or +265991234567" required />
            </div>
            <div>
              <label for="preferred_date">Preferred Date *</label>
              <input type="date" id="preferred_date" name="preferred_date" required />
            </div>
            <div>
              <label for="slot_window">Preferred Time Window *</label>
              <select id="slot_window" name="slot_window" required>
                <option value="">-- Choose time window --</option>
                <option value="Morning (08:00 - 11:30)">Morning (08:00 - 11:30)</option>
                <option value="Midday (11:30 - 14:00)">Midday (11:30 - 14:00)</option>
                <option value="Afternoon (14:00 - 17:00)">Afternoon (14:00 - 17:00)</option>
              </select>
            </div>
            <div style="grid-column: 1 / -1;">
              <label for="notes">Symptoms / Reason for Visit (Optional)</label>
              <textarea id="notes" name="notes" rows="3" placeholder="Briefly describe your visit or symptoms..."></textarea>
            </div>
          </div>
          <div style="margin-top:14px; padding:10px 14px; border-radius:8px; background:#f0fdfa; border:1px solid #99f6e4; color:#0f766e; font-size:0.92rem;"><strong>Consultation Fee Notice:</strong> You are booking a paid clinic consultation. The applicable consultation fee is confirmed and paid on the next payment &amp; PIN step.</div>
            <div style="margin-top:16px; display:flex; gap:12px; flex-wrap:wrap; align-items:center;">
            <button type="submit" class="btn btn-teal">Continue to Payment &rarr;</button>
            <span style="font-size:0.9rem; color:var(--muted);">
              Step 1 of 2: Save booking details first, then complete payment &amp; PIN authorization.
            </span>
          </div>
        </form>
      </div>
    </div>
    <script>
      function toggleBookingDetails(preselectDept) {{
        const panel = document.getElementById("booking-details-panel");
        const btn = document.getElementById("toggle-booking-btn");
        if (!panel) return;
        const willOpen = !panel.classList.contains("open") || Boolean(preselectDept);
        if (willOpen) {{
          panel.classList.add("open");
          if (btn) btn.textContent = "Hide Booking Details";
          if (preselectDept) {{
            const sel = document.getElementById("department");
            if (sel) sel.value = preselectDept;
          }}
        }} else {{
          panel.classList.remove("open");
          if (btn) btn.textContent = "Book Appointment";
        }}
      }}
    </script>
    """



# ---------------------------------------------------------------------------
# Public Website Routes
# ---------------------------------------------------------------------------

def record_doctor_login(conn, identifier, doctor_name=None):
    from datetime import datetime
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute(
        "INSERT INTO doctor_login_logs (doctor_identifier, doctor_name, logged_in_at) VALUES (?, ?, ?)",
        (str(identifier), doctor_name or str(identifier), now_str),
    )

def get_recent_doctor_logins(conn, limit=25):
    try:
        rows = conn.execute(
            "SELECT id, doctor_identifier, doctor_name, logged_in_at FROM doctor_login_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) if hasattr(r, "keys") else {
            "id": r[0],
            "doctor_identifier": r[1],
            "doctor_name": r[2],
            "logged_in_at": r[3],
        } for r in rows]
    except Exception:
        return []


def _ensure_doctor_login_table(conn):
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS doctor_login_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            doctor_email TEXT NOT NULL,
            doctor_name TEXT NOT NULL,
            logged_in_at TEXT NOT NULL
        )
        """
    )

def record_doctor_login_event(email, doctor_name=None):
    from datetime import datetime
    c = _doc_db()
    try:
        _ensure_doctor_login_table(c)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        em = str(email or "doctor").strip()
        nm = str(doctor_name or em).strip()
        c.execute(
            "INSERT INTO doctor_login_logs (doctor_email, doctor_name, logged_in_at) VALUES (?, ?, ?)",
            (em, nm, ts),
        )
        c.commit()
    finally:
        c.close()

def get_doctor_login_activity_html(limit=25):
    import html
    c = _doc_db()
    try:
        _ensure_doctor_login_table(c)
        rows = c.execute(
            "SELECT doctor_email, doctor_name, logged_in_at FROM doctor_login_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        out = []
        row_keys = set(rows[0].keys()) if rows else set()
        reason_cols = [c for c in ("notes", "reason_for_visit", "symptoms", "reason", "visit_reason") if c in row_keys]
        def _val(row, *cols, default=""):
            for col in cols:
                if col in row_keys:
                    v = row[col]
                    if v is not None and str(v).strip() != "":
                        return str(v).strip()
            return default

        for r in rows:
            appt_id_val = _val(r, "id", default="")
            name_val = _val(r, "patient_name", "full_name", default="Patient")
            phone_val = _val(r, "phone", default="")
            dept_val = _val(r, "department", default="")
            date_val = _val(r, "preferred_date", default="")
            slot_val = _val(r, "slot_window", default="")
            pay_val = _val(r, "payment_status", default="")
            status_val = _val(r, "status", default="Pending")
            reason_val = _val(r, *reason_cols, default="")
            reason_display = html.escape(reason_val) if reason_val else "<span style=\"color:#64748b;\">—</span>"
        tr_html += f"""
        <tr>
          <td>#{html.escape(appt_id_val)}</td>
          <td>{html.escape(str(name_val))}</td>
          <td>{html.escape(phone_val)}</td>
          <td>{html.escape(dept_val)}</td>
          <td>{reason_display}</td>
          <td>{html.escape(str(r["preferred_date"] or ""))} ({html.escape(str(r["slot_window"] or ""))})</td>
          <td>{html.escape(pay_val)}</td>
          <td>
            <form method="post" style="display:flex;gap:6px;margin:0;">
              <input type="hidden" name="appt_id" value="{html.escape(appt_id_val)}" />
              <select name="status" style="margin:0;padding:5px;width:auto;">
                <option value="Pending" {"selected" if status_val == "Pending" else ""}>Pending</option>
                <option value="Confirmed" {"selected" if status_val == "Confirmed" else ""}>Confirmed</option>
                <option value="Completed" {"selected" if status_val == "Completed" else ""}>Completed</option>
                <option value="Cancelled" {"selected" if status_val == "Cancelled" else ""}>Cancelled</option>
              </select>
              <button type="submit" class="btn btn-blue" style="padding:5px 10px;font-size:12px;">Save</button>
            </form>
          </td>
        </tr>
        """

    finally:
        c.close()

    body = f"""
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <h2 style="margin:0;">Appointments Schedule</h2>
        <a href="{"/admin/dashboard" if is_admin_logged_in() else "/doctor/dashboard"}" class="btn btn-light">Back to Dashboard</a>
      </div>
      <div style="overflow-x:auto;margin-top:16px;">
        <table>
          <thead>
            <tr><th>ID</th><th>Patient</th><th>Phone</th><th>Department</th><th>Reason for Visit</th><th>Date &amp; Slot</th><th>Payment</th><th>Status</th></tr>
          </thead>
          <tbody>{tr_html or '<tr><td colspan="8">No appointments found.</td></tr>'}</tbody>
        </table>
      </div>
    </div>
    """
    return render_template_string(
        _portal_shell(
            "Appointments",
            body,
            role_label="Dr. " + str(session.get("doctor_name") or ""),
            dashboard_href="/admin/dashboard" if is_admin_logged_in() else "/doctor/dashboard",
            logout_href="/doctor/logout",
            flash_msg=flash_msg,
            flash_type="success",
        )
    )


@app.route("/doctor/patients")
@_doctor_required
def doctor_patients():
    q = (request.args.get("q") or "").strip()
    conn = _doc_db()
    try:
        if q:
            like = f"%{q}%"
            rows = conn.execute(
                "SELECT id, full_name, phone, email, created_at FROM patients WHERE full_name LIKE ? OR phone LIKE ? OR email LIKE ? ORDER BY id DESC",
                (like, like, like),
            ).fetchall()
        else:
            rows = conn.execute("SELECT id, full_name, phone, email, created_at FROM patients ORDER BY id DESC").fetchall()
    finally:
        conn.close()

    tr_html = "".join(
        f'<tr><td>{r["id"]}</td><td>{html.escape(r["full_name"] or "")}</td><td>{html.escape(r["phone"] or "")}</td><td>{html.escape(r["email"] or "")}</td><td>{html.escape(r["created_at"] or "")}</td></tr>'
        for r in rows
    )

    body = f"""
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <h2 style="margin:0;">Patient Registry</h2>
        <a href="/doctor/dashboard" class="btn btn-light">Back to Dashboard</a>
      </div>
      <form method="get" style="display:flex;gap:10px;margin-top:14px;">
        <input type="text" name="q" value="{html.escape(q)}" placeholder="Search by name, phone, or email..." style="margin:0;" />
        <button type="submit" class="btn btn-blue">Search</button>
      </form>
      <div style="overflow-x:auto;margin-top:16px;">
        <table>
          <thead><tr><th>ID</th><th>Full Name</th><th>Phone</th><th>Email</th><th>Registered</th></tr></thead>
          <tbody>{tr_html or '<tr><td colspan="5">No matching patients found.</td></tr>'}</tbody>
        </table>
      </div>
    </div>
    """
    return render_template_string(
        _portal_shell(
            "Patient Registry",
            body,
            role_label="Dr. " + str(session.get("doctor_name") or ""),
            dashboard_href="/doctor/dashboard",
            logout_href="/doctor/logout",
        )
    )


@app.route("/doctor/prescriptions", methods=["GET", "POST"])
@_doctor_required
def doctor_prescriptions():
    flash_msg = None
    conn = _doc_db()
    try:
        if request.method == "POST":
            patient_name = (request.form.get("patient_name") or "").strip()
            phone = (request.form.get("phone") or "").strip()
            medications = (request.form.get("medications") or "").strip()
            instructions = (request.form.get("instructions") or "").strip()
            if patient_name and medications and instructions:
                conn.execute(
                    "INSERT INTO doctor_prescriptions (doctor_id, patient_name, phone, medications, instructions) VALUES (?, ?, ?, ?, ?)",
                    (session["doctor_id"], patient_name, phone, medications, instructions),
                )
                conn.commit()
                flash_msg = f"Prescription saved for {patient_name}."
        rows = conn.execute("SELECT * FROM doctor_prescriptions ORDER BY id DESC").fetchall()
    finally:
        conn.close()

    tr_html = "".join(
        f'<tr><td>#{r["id"]}</td><td>{html.escape(r["patient_name"])}</td><td>{html.escape(r["medications"])}</td><td>{html.escape(r["instructions"])}</td><td>{html.escape(r["created_at"])}</td></tr>'
        for r in rows
    )

    body = f"""
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <h2 style="margin:0;">Prescriptions</h2>
        <a href="/doctor/dashboard" class="btn btn-light">Back to Dashboard</a>
      </div>
      <form method="post" style="margin-top:14px;">
        <label>Patient Name</label>
        <input type="text" name="patient_name" required />
        <label>Phone (Optional)</label>
        <input type="text" name="phone" />
        <label>Medications</label>
        <textarea name="medications" rows="2" placeholder="e.g. Amoxicillin 500mg, Paracetamol 500mg" required></textarea>
        <label>Dosage &amp; Instructions</label>
        <textarea name="instructions" rows="2" placeholder="e.g. 1 capsule every 8 hours for 5 days after meals" required></textarea>
        <button type="submit" class="btn btn-teal">Save Prescription</button>
      </form>
    </div>
    <div class="card">
      <h3 style="margin-top:0;">Issued Prescriptions</h3>
      <div style="overflow-x:auto;">
        <table>
          <thead><tr><th>ID</th><th>Patient</th><th>Medications</th><th>Instructions</th><th>Date</th></tr></thead>
          <tbody>{tr_html or '<tr><td colspan="5">No prescriptions issued yet.</td></tr>'}</tbody>
        </table>
      </div>
    </div>
    """
    return render_template_string(
        _portal_shell(
            "Prescriptions",
            body,
            role_label="Dr. " + str(session.get("doctor_name") or ""),
            dashboard_href="/doctor/dashboard",
            logout_href="/doctor/logout",
            flash_msg=flash_msg,
            flash_type="success",
        )
    )


@app.route("/doctor/reports", methods=["GET", "POST"])
@_doctor_required
def doctor_reports():
    flash_msg = None
    conn = _doc_db()
    try:
        if request.method == "POST":
            patient_name = (request.form.get("patient_name") or "").strip()
            report_title = (request.form.get("report_title") or "").strip()
            findings = (request.form.get("findings") or "").strip()
            recommendations = (request.form.get("recommendations") or "").strip()
            ops_note = (request.form.get("ops_note") or "").strip()
            if patient_name and report_title and findings:
                conn.execute(
                    "INSERT INTO doctor_reports (doctor_id, patient_name, report_title, findings, recommendations) VALUES (?, ?, ?, ?, ?)",
                    (session["doctor_id"], patient_name, report_title, findings, recommendations),
                )
                if ops_note:
                    conn.execute(
                        "INSERT INTO clinical_ops_notes (doctor_id, note_text) VALUES (?, ?)",
                        (session["doctor_id"], ops_note),
                    )
                conn.commit()
                flash_msg = f"Clinical report '{report_title}' created for {patient_name}."
        reports = conn.execute("SELECT * FROM doctor_reports ORDER BY id DESC").fetchall()
    finally:
        conn.close()

    tr_html = "".join(
        f'<tr><td>#{r["id"]}</td><td>{html.escape(r["patient_name"])}</td><td><strong>{html.escape(r["report_title"])}</strong></td><td>{html.escape(r["findings"])}</td><td>{html.escape(r["recommendations"])}</td><td>{html.escape(r["created_at"])}</td></tr>'
        for r in reports
    )

    body = f"""
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <h2 style="margin:0;">Create &amp; View Clinical Reports</h2>
        <a href="/doctor/dashboard" class="btn btn-light">Back to Dashboard</a>
      </div>
      <form method="post" style="margin-top:14px;">
        <label>Patient Name</label>
        <input type="text" name="patient_name" required />
        <label>Report Title</label>
        <input type="text" name="report_title" placeholder="e.g. Outpatient Consultation Summary" required />
        <label>Clinical Findings / Diagnosis</label>
        <textarea name="findings" rows="3" required></textarea>
        <label>Recommendations / Follow-up</label>
        <textarea name="recommendations" rows="2"></textarea>
        <label>Clinical Operations Update Note (Optional)</label>
        <input type="text" name="ops_note" placeholder="e.g. Lab queue cleared for OPD afternoon session" />
        <button type="submit" class="btn btn-green">Create Report</button>
      </form>
    </div>
    <div class="card">
      <h3 style="margin-top:0;">Clinical Reports Archive</h3>
      <div style="overflow-x:auto;">
        <table>
          <thead><tr><th>ID</th><th>Patient</th><th>Title</th><th>Findings</th><th>Recommendations</th><th>Created</th></tr></thead>
          <tbody>{tr_html or '<tr><td colspan="6">No clinical reports created yet.</td></tr>'}</tbody>
        </table>
      </div>
    </div>
    """
    return render_template_string(
        _portal_shell(
            "Clinical Reports",
            body,
            role_label="Dr. " + str(session.get("doctor_name") or ""),
            dashboard_href="/doctor/dashboard",
            logout_href="/doctor/logout",
            flash_msg=flash_msg,
            flash_type="success",
        )
    )



@app.route("/admin/reports")
@_admin_required
def admin_reports():
    conn = _doc_db()
    try:
        doctor_count = conn.execute("SELECT COUNT(*) AS c FROM doctors").fetchone()["c"]
        patient_count = conn.execute("SELECT COUNT(*) AS c FROM patients").fetchone()["c"]
        if patient_count == 0:
            patient_count = conn.execute(
                "SELECT COUNT(DISTINCT COALESCE(NULLIF(TRIM(patient_name), ''), TRIM(full_name))) AS c FROM appointments"
            ).fetchone()["c"]
        appt_count = conn.execute("SELECT COUNT(*) AS c FROM appointments").fetchone()["c"]
        rx_count = conn.execute("SELECT COUNT(*) AS c FROM doctor_prescriptions").fetchone()["c"]
        admin_count = 1
        total_users = admin_count + doctor_count + patient_count

        month_labels = ["Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        month_nums = ["07", "08", "09", "10", "11", "12"]
        trend_counts = []
        appt_rows = conn.execute("SELECT created_at, preferred_date FROM appointments").fetchall()
        for m in month_nums:
            cnt = 0
            for r in appt_rows:
                dt_val = str(r["created_at"] or r["preferred_date"] or "")
                parts = dt_val.split("-")
                if len(parts) >= 2 and parts[1].zfill(2) == m:
                    cnt += 1
            trend_counts.append(cnt)
    finally:
        conn.close()

    labels_js = "[" + ", ".join(f'"' + lbl + '"' for lbl in month_labels) + "]"
    trend_js = "[" + ", ".join(str(n) for n in trend_counts) + "]"
    dist_js = f"[{admin_count}, {doctor_count}, {patient_count}]"

    body = f"""
    <div class="card" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
      <div>
        <h2 style="margin:0 0 4px 0;">System Reports &amp; Analytics</h2>
        <div style="color:#64748b;font-size:14px;">Welcome, System Administrator &mdash; INNOCENT SOULS PRIVATE CLINIC LTD</div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px;">
        <a href="/admin/dashboard" class="btn btn-light">Back to Admin Dashboard</a>
        <a href="/doctor/create" class="btn btn-green">+ Add Doctor</a>
      </div>
    </div>

    <div class="grid-4">
      <div class="stat-card" style="border-top-color:#2b5b84;text-align:center;">
        <div style="font-size:28px;font-weight:800;color:#1e293b;">{total_users}</div>
        <div style="color:#64748b;font-size:13px;margin-top:4px;">Total Users</div>
      </div>
      <div class="stat-card" style="border-top-color:#16a34a;text-align:center;">
        <div style="font-size:28px;font-weight:800;color:#1e293b;">{doctor_count}</div>
        <div style="color:#64748b;font-size:13px;margin-top:4px;">Doctors</div>
      </div>
      <div class="stat-card" style="border-top-color:#d97706;text-align:center;">
        <div style="font-size:28px;font-weight:800;color:#1e293b;">{appt_count}</div>
        <div style="color:#64748b;font-size:13px;margin-top:4px;">Appointments</div>
      </div>
      <div class="stat-card" style="border-top-color:#dc2626;text-align:center;">
        <div style="font-size:28px;font-weight:800;color:#1e293b;">{rx_count}</div>
        <div style="color:#64748b;font-size:13px;margin-top:4px;">Prescriptions</div>
      </div>
    </div>

    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:16px;margin-bottom:20px;">
      <div class="card" style="margin-bottom:0;">
        <h3 style="margin-top:0;">Appointments Trend</h3>
        <canvas id="apptTrendChart" height="200"></canvas>
      </div>
      <div class="card" style="margin-bottom:0;">
        <h3 style="margin-top:0;">User Distribution</h3>
        <canvas id="userDistChart" height="200"></canvas>
      </div>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">System Summary Report</h3>
      <div style="overflow-x:auto;">
        <table>
          <tbody>
            <tr><td>Total Users</td><td><strong>{total_users}</strong></td></tr>
            <tr><td>Total Doctors</td><td><strong>{doctor_count}</strong></td></tr>
            <tr><td>Total Patients</td><td><strong>{patient_count}</strong></td></tr>
            <tr><td>Total Appointments</td><td><strong>{appt_count}</strong></td></tr>
            <tr><td>Total Prescriptions</td><td><strong>{rx_count}</strong></td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <script>
      (function() {{
        const trendLabels = {labels_js};
        const trendData = {trend_js};
        const distData = {dist_js};

        if (window.Chart) {{
          new Chart(document.getElementById("apptTrendChart"), {{
            type: "line",
            data: {{
              labels: trendLabels,
              datasets: [{{
                label: "Appointments",
                data: trendData,
                borderColor: "#2b5b84",
                backgroundColor: "rgba(43, 91, 132, 0.15)",
                tension: 0.2,
                fill: false
              }}]
            }},
            options: {{ responsive: true, scales: {{ y: {{ beginAtZero: true }} }} }}
          }});

          new Chart(document.getElementById("userDistChart"), {{
            type: "pie",
            data: {{
              labels: ["Admin", "Doctor", "Patient"],
              datasets: [{{
                data: distData,
                backgroundColor: ["#2b5b84", "#22c55e", "#06b6d4"]
              }}]
            }},
            options: {{ responsive: true }}
          }});
        }}
      }})();
    </script>
    """
    return render_template_string(
        _portal_shell(
            "System Reports & Analytics",
            body,
            role_label="Admin: " + str(session.get("admin_name") or "Administrator"),
            dashboard_href="/admin/dashboard",
            logout_href="/admin/portal-logout",
        )
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
