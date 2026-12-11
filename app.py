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
        for r in rows:
            em = html.escape(str(r["doctor_email"] if hasattr(r, "keys") else r[0]))
            nm = html.escape(str(r["doctor_name"] if hasattr(r, "keys") else r[1]))
            ts = html.escape(str(r["logged_in_at"] if hasattr(r, "keys") else r[2]))
            user_str = f"{nm} ({em})" if nm and nm != em else em
            out.append(f"<tr><td>{ts}</td><td>{user_str}</td><td>Doctor logged in</td></tr>")
        return "".join(out)
    except Exception:
        return ""
    finally:
        c.close()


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
        for r in rows:
            em = html.escape(str(r["doctor_email"] if hasattr(r, "keys") else r[0]))
            nm = html.escape(str(r["doctor_name"] if hasattr(r, "keys") else r[1]))
            ts = html.escape(str(r["logged_in_at"] if hasattr(r, "keys") else r[2]))
            user_str = f"{nm} ({em})" if nm and nm != em else em
            out.append(f"<tr><td>{ts}</td><td>{user_str}</td><td>Doctor logged in</td></tr>")
        return "".join(out)
    except Exception:
        return ""
    finally:
        c.close()


def log_doctor_login(conn, identifier, doctor_name=None):
    from datetime import datetime
    _ensure_doctor_login_table(conn)
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ident = str(identifier or "doctor").strip()
    name = str(doctor_name or ident).strip()
    conn.execute(
        "INSERT INTO doctor_login_logs (doctor_identifier, doctor_name, logged_in_at) VALUES (?, ?, ?)",
        (ident, name, ts),
    )

def build_doctor_login_activity_rows(conn, limit=25):
    import html
    try:
        _ensure_doctor_login_table(conn)
        rows = conn.execute(
            "SELECT doctor_identifier, doctor_name, logged_in_at FROM doctor_login_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        out = []
        for r in rows:
            ident = html.escape(str(r["doctor_identifier"] if hasattr(r, "keys") else r[0]))
            name = html.escape(str(r["doctor_name"] if hasattr(r, "keys") else r[1]))
            ts = html.escape(str(r["logged_in_at"] if hasattr(r, "keys") else r[2]))
            user_label = f"{name} ({ident})" if name != ident else ident
            out.append(
                f"<tr><td>{ts}</td><td>{user_label}</td><td>Doctor logged in</td></tr>"
            )
        return "".join(out)
    except Exception:
        return ""


def _ensure_doc_login_table(conn):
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

def save_doctor_login_timestamp(email, doctor_name=None):
    from datetime import datetime
    c = _doc_db()
    try:
        _ensure_doc_login_table(c)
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

def get_doctor_login_activity_tuples(limit=20):
    c = _doc_db()
    try:
        _ensure_doc_login_table(c)
        rows = c.execute(
            "SELECT doctor_email, doctor_name, logged_in_at FROM doctor_login_logs ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        items = []
        for r in rows:
            em = str(r["doctor_email"] if hasattr(r, "keys") else r[0])
            nm = str(r["doctor_name"] if hasattr(r, "keys") else r[1])
            ts = str(r["logged_in_at"] if hasattr(r, "keys") else r[2])
            usr = f"{nm} ({em})" if nm and nm != em else em
            items.append((ts, usr, f"Doctor logged in at {ts}"))
        return items
    except Exception:
        return []
    finally:
        c.close()


def _ensure_doctor_session_log_table(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS doctor_login_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_token TEXT,
            doctor_email TEXT NOT NULL,
            doctor_name TEXT NOT NULL,
            logged_in_at TEXT NOT NULL,
            logged_out_at TEXT
        )
    """)
    cols = [
        r[1] if not hasattr(r, "keys") else r["name"]
        for r in conn.execute("PRAGMA table_info(doctor_login_logs)").fetchall()
    ]
    if "session_token" not in cols:
        conn.execute("ALTER TABLE doctor_login_logs ADD COLUMN session_token TEXT")
    if "logged_out_at" not in cols:
        conn.execute("ALTER TABLE doctor_login_logs ADD COLUMN logged_out_at TEXT")

def start_doctor_login_session_log(email, doctor_name=None):
    import uuid, sqlite3
    from datetime import datetime
    token = str(uuid.uuid4())
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    em = str(email or "doctor").strip()
    nm = str(doctor_name or em).strip()
    c = sqlite3.connect(DB_PATH)
    try:
        _ensure_doctor_session_log_table(c)
        c.execute(
            """
            INSERT INTO doctor_login_logs
                (session_token, doctor_email, doctor_name, logged_in_at, logged_out_at)
            VALUES (?, ?, ?, ?, NULL)
            """,
            (token, em, nm, now_str),
        )
        c.commit()
    finally:
        c.close()
    return token

def finish_doctor_login_session_log(token=None, email=None):
    import sqlite3
    from datetime import datetime
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c = sqlite3.connect(DB_PATH)
    try:
        _ensure_doctor_session_log_table(c)
        if token:
            cur = c.execute(
                "UPDATE doctor_login_logs SET logged_out_at = ? WHERE session_token = ? AND logged_out_at IS NULL",
                (now_str, str(token)),
            )
            if cur.rowcount == 0 and email:
                c.execute(
                    """
                    UPDATE doctor_login_logs
                    SET logged_out_at = ?
                    WHERE id = (
                        SELECT id FROM doctor_login_logs
                        WHERE doctor_email = ? AND logged_out_at IS NULL
                        ORDER BY id DESC LIMIT 1
                    )
                    """,
                    (now_str, str(email).strip()),
                )
        elif email:
            c.execute(
                """
                UPDATE doctor_login_logs
                SET logged_out_at = ?
                WHERE id = (
                    SELECT id FROM doctor_login_logs
                    WHERE doctor_email = ? AND logged_out_at IS NULL
                    ORDER BY id DESC LIMIT 1
                )
                """,
                (now_str, str(email).strip()),
            )
        c.commit()
    finally:
        c.close()

def get_doctor_session_logs(limit=100):
    import sqlite3
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        _ensure_doctor_session_log_table(c)
        rows = c.execute(
            """
            SELECT id, doctor_email, doctor_name, logged_in_at, logged_out_at
            FROM doctor_login_logs
            ORDER BY id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
        out = []
        for r in rows:
            out.append({
                "id": r["id"] if hasattr(r, "keys") else r[0],
                "doctor_email": r["doctor_email"] if hasattr(r, "keys") else r[1],
                "doctor_name": r["doctor_name"] if hasattr(r, "keys") else r[2],
                "logged_in_at": r["logged_in_at"] if hasattr(r, "keys") else r[3],
                "logged_out_at": r["logged_out_at"] if hasattr(r, "keys") else r[4],
            })
        return out
    except Exception:
        return []
    finally:
        c.close()

@app.route("/")
def home():
    cards_html = []
    for s in SERVICES:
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
                <button type="button" class="btn btn-teal" style="padding:8px 14px; font-size:0.88rem;" onclick="toggleBookingDetails('{html.escape(s['name'])}')">Book Service</button>
              </div>
            </div>
            """
        )

    body = f"""
    <div class="hero">
      <div class="container hero-grid">
        <div>
          <span class="pill">{html.escape(CLINIC_INFO['location'])}</span>
          <h1>{html.escape(CLINIC_INFO['name'])}</h1>
          <div class="mission-box">
            <strong>Our Mission:</strong> {html.escape(CLINIC_INFO['mission'])}
          </div>
          <div style="display:flex; gap:12px; flex-wrap:wrap;">
            <button type="button" class="btn btn-teal" onclick="toggleBookingDetails()">Tap to Open Booking Details</button>
            <a href="{url_for('services_index')}" class="btn btn-navy">Explore Our 7 Services</a>
            <a href="{url_for('contact_page')}" class="btn btn-outline">Contact &amp; Directions</a>
          </div>
        </div>
        <div class="hero-logo-card">
          <img src="{url_for('static', filename='logo.jpeg')}" alt="INNOCENT SOULS PRIVATE CLINIC LTD Logo">
        </div>
      </div>
    </div>

    <section>
      <div class="container">
        {render_booking_widget()}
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
    cards_html = []
    for s in SERVICES:
        bullets = "".join(f"<li>&bull; {html.escape(h)}</li>" for h in s["highlights"])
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
                <a href="{url_for('book_page', dept=s['name'], open=1)}" class="btn btn-teal" style="padding:9px 15px; font-size:0.88rem;">Book {html.escape(s['short'])}</a>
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

    bullets = "".join(
        f'<li style="padding:8px 0; border-bottom:1px solid var(--border);"><strong>&#10003;</strong> {html.escape(item)}</li>'
        for item in service["highlights"]
    )
    other_links = "".join(
        f'<a href="{url_for("service_detail", slug=s["slug"])}" class="btn btn-outline" style="padding:7px 13px; font-size:0.85rem;">{html.escape(s["name"])}</a>'
        for s in SERVICES
        if s["slug"] != slug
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
              <strong>Department <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#49b6a4" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:6px;flex-shrink:0;"><path d="M5 3h14"/><path d="M5 21h14"/><path d="M7 3v4c0 2.5 5 5 5 5s5-2.5 5-5V3"/><path d="M7 21v-4c0-2.5 5-5 5-5s5 2.5 5 5v4"/></svg>Hours:</strong> {html.escape(service['hours'])} &bull; <strong>Location:</strong> {html.escape(CLINIC_INFO['location'])}
            </p>
          </div>
          <div class="card-actions" style="margin-top:16px;">
            <button type="button" class="btn btn-teal" onclick="toggleBookingDetails('{html.escape(service['name'])}')">
              Tap to Open Booking Details for {html.escape(service['name'])}
            </button>
            <a href="{url_for('contact_page')}" class="btn btn-outline">Ask a Question</a>
          </div>
        </div>

        {render_booking_widget(selected_dept=service['name'], start_open=False)}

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
def book_page():
    error_msg = ""
    selected_dept = request.args.get("dept", "").strip()
    start_open = request.args.get("open", "").strip() == "1" or bool(selected_dept)

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        phone = request.form.get("phone", "").strip()
        department = request.form.get("department", "").strip()
        preferred_date = request.form.get("preferred_date", "").strip()
        slot_window = request.form.get("slot_window", "").strip()
        notes = request.form.get("notes", "").strip()

        if full_name and phone and department and preferred_date and slot_window:
            created_at = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")
            with get_db_connection() as conn:
                table_cols = {
                    row["name"] if isinstance(row, sqlite3.Row) else row[1]
                    for row in conn.execute("PRAGMA table_info(appointments)").fetchall()
                }
                if "patient_name" in table_cols:
                    cur = conn.execute(
                        """
                        INSERT INTO appointments
                            (patient_name, full_name, phone, department, preferred_date, slot_window, notes,
                             consultation_fee_mwk, payment_method, payment_reference, payment_status, status, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "pending_payment", ?)
                        """,
                        (
                            full_name, full_name, phone, department, preferred_date, slot_window, notes,
                            CONSULTATION_FEE_MWK, "pending_selection", None, "pending_payment", created_at,
                        ),
                    )
                else:
                    cur = conn.execute(
                        """
                        INSERT INTO appointments
                            (full_name, phone, department, preferred_date, slot_window, notes,
                             consultation_fee_mwk, payment_method, payment_reference, payment_status, status, created_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "pending_payment", ?)
                        """,
                        (
                            full_name, phone, department, preferred_date, slot_window, notes,
                            CONSULTATION_FEE_MWK, "pending_selection", None, "pending_payment", created_at,
                        ),
                    )
                booking_id = cur.lastrowid
                conn.commit()
            return redirect(url_for("pay_booking", booking_id=booking_id))
        else:
            error_msg = "Please fill in all required booking fields before continuing to payment."
            selected_dept = department or selected_dept
            start_open = True

    banner_html = ""
    if error_msg:
        banner_html = f'<div class="alert alert-error" style="margin-bottom:16px;">{html.escape(error_msg)}</div>'

    body = f"""
    <div class="hero" style="padding:36px 0;">
      <div class="container">
        <span class="pill">Step 1 of 2 &bull; Appointment Details</span>
        <h1>Book an Appointment</h1>
        <p style="color:var(--muted);">Enter your visit details first. On the next screen, you will choose your payment method, enter payment details, and authorize with your PIN/secret code.</p>
      </div>
    </div>
    <section>
      <div class="container">
        {banner_html}
        {render_booking_widget(selected_dept=selected_dept, start_open=start_open)}
      </div>
    </section>
    """
    return render_page("Book Appointment", "book", body)


@app.route("/pay/<int:booking_id>", methods=["GET", "POST"])
def pay_booking(booking_id: int):
    with get_db_connection() as conn:
        row = conn.execute("SELECT * FROM appointments WHERE id = ?", (booking_id,)).fetchone()
        if row is None:
            abort(404)

        error_msg = ""
        info_msg = ""
        payer_phone = str(row["phone"] or "")

        if request.method == "POST":
            payment_method = request.form.get("payment_method", "airtel_money").strip()
            payer_phone = request.form.get("payer_phone", "").strip()
            card_last4 = "".join(ch for ch in request.form.get("card_number", "") if ch.isdigit())[-4:]

            valid_methods = {"airtel_money", "tnm_mpamba", "card"}
            if payment_method not in valid_methods:
                payment_method = "airtel_money"

            if request.form.get("sim_action") == "approve_test" and PAYMENT_TEST_MODE:
                conn.execute(
                    "UPDATE appointments SET payment_status = ? WHERE id = ?",
                    ("paid_test_verified", booking_id),
                )
                conn.commit()
                info_msg = (
                    f"[TEST MODE] Simulated PIN approval succeeded for Booking #{booking_id} "
                    f"(Ref: {row['payment_reference'] or 'N/A'}). Ready for real gateway wiring."
                )
            elif payment_method in {"airtel_money", "tnm_mpamba"} and not payer_phone:
                error_msg = "Please enter the phone number to receive the PIN prompt."
            elif payment_method == "card" and len(card_last4) < 4:
                error_msg = "Please enter a valid card number."
            elif payment_method == "card" and not (
                3 <= len("".join(ch for ch in request.form.get("card_cvv", "") if ch.isdigit())) <= 4
            ):
                error_msg = "Please enter a valid 3 or 4 digit CVV."
            else:
                method_label = (
                    "Airtel Money"
                    if payment_method == "airtel_money"
                    else "TNM Mpamba"
                    if payment_method == "tnm_mpamba"
                    else "Card"
                )
                prompt_ref = (
                    f"PROMPT-{booking_id}-{card_last4}"
                    if payment_method == "card"
                    else f"PROMPT-{booking_id}-{datetime.utcnow().strftime('%H%M%S')}"
                )
                conn.execute(
                    """
                    UPDATE appointments
                    SET payment_method = ?, payment_reference = ?, payment_status = ?
                    WHERE id = ?
                    """,
                    (payment_method, prompt_ref, "prompt_sent_to_phone", booking_id),
                )
                conn.commit()

                booking_dict = dict(row)
                booking_dict["payment_method"] = payment_method
                booking_dict["payment_reference"] = prompt_ref
                booking_dict["payment_status"] = "prompt_sent_to_phone"
                try:
                    send_booking_admin_alert(booking_dict)
                except Exception as exc:
                    print(f"Admin email notification failed: {exc}")

                if payment_method == "card":
                    info_msg = (
                        f"Continuing with {method_label} (ending in {card_last4}) for Booking #{booking_id} "
                        f"(Ref: {prompt_ref}). Complete payment authorization on your device/bank prompt."
                    )
                else:
                    info_msg = (
                        f"Continuing with {method_label}. A PIN prompt has been sent to {payer_phone} "
                        f"for MWK {CONSULTATION_FEE_MWK:,} (Booking #{booking_id}, Ref: {prompt_ref}). "
                        f"Please enter your PIN on {payer_phone} to approve."
                    )

        row = conn.execute("SELECT * FROM appointments WHERE id = ?", (booking_id,)).fetchone()

    patient_name = html.escape(str(row["full_name"] or row["patient_name"] or ""))
    dept = html.escape(str(row["department"] or ""))
    pref_date = html.escape(str(row["preferred_date"] or ""))
    slot = html.escape(str(row["slot_window"] or ""))
    booking_phone = html.escape(str(row["phone"] or ""))
    current_method = str(row["payment_method"] or "airtel_money")
    if current_method == "pending_selection":
        current_method = "airtel_money"
    current_status = html.escape(str(row["payment_status"] or "pending_payment"))
    current_ref = html.escape(str(row["payment_reference"] or "Not sent yet"))

    alerts_html = ""
    if error_msg:
        alerts_html += f'<div class="alert alert-error" style="margin-bottom:16px;">{html.escape(error_msg)}</div>'
    if info_msg:
        alerts_html += f'<div class="alert alert-success" style="margin-bottom:16px;">{html.escape(info_msg)}</div>'

    m_airtel = 'checked="checked"' if current_method == "airtel_money" else ""
    m_mpamba = 'checked="checked"' if current_method == "tnm_mpamba" else ""
    m_card = 'checked="checked"' if current_method == "card" else ""
    phone_val = html.escape(payer_phone or str(row["phone"] or ""))

    body = f"""
    <div class="hero" style="padding:36px 0;">
      <div class="container">
        <span class="pill">Step 2 of 2 &bull; Payment Method</span>
        <h1>Complete Payment for Booking #{booking_id}</h1>
        <p style="color:var(--muted);">Select your payment method and tap Continue with Payment Method to send the PIN prompt to your phone.</p>
      </div>
    </div>
    <section>
      <div class="container">
        {alerts_html}
        <div class="card" style="padding:20px; margin-bottom:20px;">
          <h3 style="margin-top:0;">Booking Summary (#{booking_id})</h3>
          <p><strong>Patient:</strong> {patient_name} &bull; <strong>Booking Phone:</strong> {booking_phone}</p>
          <p><strong>Department:</strong> {dept} &bull; <strong>Date &amp; Time:</strong> {pref_date} ({slot})</p>
          <p><strong>Consultation Fee:</strong> MWK {CONSULTATION_FEE_MWK:,} &bull; <strong>Status:</strong> {current_status} &bull; <strong>Reference:</strong> {current_ref}</p>
        </div>

        <form method="POST" action="{url_for("pay_booking", booking_id=booking_id)}" class="card" style="padding:20px;">
          <h3 style="margin-top:0;">Choose Payment Method</h3>
          <div style="display:flex; gap:12px; flex-wrap:wrap; margin-bottom:16px;">
            <label style="display:inline-flex; align-items:center; gap:8px; padding:10px 14px; border:1px solid #cbd5e1; border-radius:8px; cursor:pointer; background:#fff;">
              <input type="radio" name="payment_method" value="airtel_money" {m_airtel} onchange="togglePayFields()" />
              <img src="/static/airtel-money.png" alt="Airtel Money" style="height:28px; width:auto; border-radius:4px; object-fit:contain;" onerror="this.style.display='none'; this.nextElementSibling.style.display='inline-flex';" />
              <span style="display:none; align-items:center; justify-content:center; width:24px; height:24px; border-radius:50%; background:#e4002b; color:#fff; font-weight:700; font-size:0.75rem;">a</span>
              <span style="font-weight:600; color:#e4002b;">Airtel Money</span>
            </label>
            <label style="display:inline-flex; align-items:center; gap:8px; padding:10px 14px; border:1px solid #cbd5e1; border-radius:8px; cursor:pointer; background:#fff;">
              <input type="radio" name="payment_method" value="tnm_mpamba" {m_mpamba} onchange="togglePayFields()" />
              <img src="/static/tnm-mpamba.jpeg" alt="TNM Mpamba" style="height:28px; width:auto; border-radius:4px; object-fit:contain;" onerror="this.style.display='none'; this.nextElementSibling.style.display='inline-flex';" />
              <span style="display:none; align-items:center; justify-content:center; width:24px; height:24px; border-radius:50%; background:#16a34a; color:#fff; font-weight:700; font-size:0.7rem;">TM</span>
              <span style="font-weight:600; color:#15803d;">TNM Mpamba</span>
            </label>
            <label style="display:inline-flex; align-items:center; gap:8px; padding:10px 14px; border:1px solid #cbd5e1; border-radius:8px; cursor:pointer; background:#fff;">
              <input type="radio" name="payment_method" value="card" {m_card} onchange="togglePayFields()" />
              <span style="display:inline-flex; align-items:center; padding:2px 6px; border-radius:4px; background:#1a1f71; color:#fff; font-weight:800; font-size:0.72rem; letter-spacing:0.5px;">VISA</span>
              <span style="font-weight:600; color:#0f172a;">Debit / Credit Card</span>
            </label>
          </div>
          <div id="mobile-pay-fields" style="margin-bottom:20px;">
            <label for="payer_phone">Phone Number for PIN Prompt *</label>
            <input type="tel" id="payer_phone" name="payer_phone" value="{phone_val}" placeholder="e.g. 0991234567" />
          </div>

          <div id="card-pay-fields" style="display:none; margin-bottom:20px;">
            <div class="form-grid">
              <div>
                <label for="card_number">Card Number *</label>
                <input type="text" id="card_number" name="card_number" inputmode="numeric" placeholder="XXXX XXXX XXXX 1234" />
              </div>
              <div>
                <label for="card_expiry">Expiry (MM/YY)</label>
                <input type="text" id="card_expiry" name="card_expiry" placeholder="MM/YY" />
              </div>
              <div>
                <label for="card_cvv">CVV *</label>
                <input type="password" id="card_cvv" name="card_cvv" inputmode="numeric" maxlength="4" placeholder="123" autocomplete="off" />
              </div>
            </div>
          </div>

          <button type="submit" class="btn btn-teal">
            Continue with Payment Method
          </button>
          {('<button type="submit" name="sim_action" value="approve_test" class="btn" style="margin-left:10px; background:#e2e8f0; color:#0f172a;">Simulate PIN Approved (Test)</button>' if PAYMENT_TEST_MODE else '')}
        </form>
      </div>
    </section>
    <script>
      function togglePayFields() {{
        const checked = document.querySelector('input[name="payment_method"]:checked');
        const isCard = checked && checked.value === "card";
        const mob = document.getElementById("mobile-pay-fields");
        const card = document.getElementById("card-pay-fields");
        if (mob) mob.style.display = isCard ? "none" : "block";
        if (card) card.style.display = isCard ? "block" : "none";
      }}
      togglePayFields();
    </script>
    """
    return render_page(f"Pay for Booking #{booking_id}", "book", body)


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


@app.route("/admin/bookings", methods=["GET", "POST"])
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
    appt_cols = {c[1] for c in conn.execute("PRAGMA table_info(appointments)").fetchall()}
    reason_cols = [c for c in ("notes", "reason_for_visit", "symptoms", "reason", "visit_reason") if c in appt_cols]

    table_rows = []
    for r in rows:
        action_cell = (
            f'<form method="POST" action="{url_for("confirm_booking", booking_id=r["id"])}">'
            f'<button type="submit" style="background:#6CC4B5;color:#1A2E5A;border:none;padding:6px 12px;border-radius:6px;font-weight:bold;cursor:pointer;">Confirm &amp; Send SMS</button>'
            f"</form>"
            if _row_val(r, "status").lower() != "confirmed"
            else '<span style="color:#2e7d32;font-weight:bold;">Confirmed</span>'
        )
        table_rows.append(
            f"<tr>"
            f"<td>#{r['id']}</td>"
            f"<td>{html.escape(_row_val(r, 'full_name', 'patient_name'))}</td>"
            f"<td>{html.escape(_row_val(r, 'phone'))}</td>"
            f"<td>{html.escape(_row_val(r, 'department'))}</td>"
            f"<td>{html.escape(_row_val(r, 'preferred_date'))} ({html.escape(_row_val(r, 'slot_window'))})</td>"
            f"<td>{html.escape(_row_val(r, 'notes', 'reason_for_visit'))}</td>"
            f"<td>{html.escape(_row_val(r, 'status'))}</td>"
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



# === DOCTOR PORTAL EXTENSION ===
from datetime import date as _date
from functools import wraps as _wraps
from werkzeug.security import check_password_hash as _check_pw, generate_password_hash as _gen_pw


def _doc_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _init_doctor_portal_db():
    conn = _doc_db()
    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS doctors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                specialty TEXT DEFAULT 'General Medicine',
                password_hash TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS doctor_prescriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doctor_id INTEGER NOT NULL,
                patient_name TEXT NOT NULL,
                phone TEXT DEFAULT '',
                medications TEXT NOT NULL,
                instructions TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (doctor_id) REFERENCES doctors(id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS doctor_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doctor_id INTEGER NOT NULL,
                patient_name TEXT NOT NULL,
                report_title TEXT NOT NULL,
                findings TEXT NOT NULL,
                recommendations TEXT DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (doctor_id) REFERENCES doctors(id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clinical_ops_notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                doctor_id INTEGER,
                note_text TEXT NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
    finally:
        conn.close()


_init_doctor_portal_db()


def _is_admin_logged_in():
    return bool(session.get("admin_logged_in") or session.get("is_admin") or session.get("admin"))


def _admin_required(view_func):
    @_wraps(view_func)
    def wrapped(*args, **kwargs):
        if not _is_admin_logged_in():
            return redirect(url_for("doctor_admin_login", next=request.path))
        return view_func(*args, **kwargs)
    return wrapped


def _doctor_required(view_func):
    @_wraps(view_func)
    def wrapped(*args, **kwargs):
        if not (session.get("doctor_id") or _is_admin_logged_in()):
            return redirect(url_for("doctor_login", next=request.path))
        return view_func(*args, **kwargs)
    return wrapped


def _portal_shell(page_title, body_html, role_label=None, dashboard_href=None, logout_href=None, flash_msg=None, flash_type="info"):
    clinic_name = CLINIC_INFO.get("name", "INNOCENT SOULS PRIVATE CLINIC LTD")
    clinic_loc = CLINIC_INFO.get("location", "Kasungu Town, opposite Kasungu Stadium")
    clinic_phone = CLINIC_INFO.get("phone_primary", "+265998789800")
    clinic_email = CLINIC_INFO.get("email", "nicksonchalira633@gmail.com")

    banner_html = ""
    if flash_msg:
        bg = "#dcfce7" if flash_type == "success" else ("#fee2e2" if flash_type == "error" else "#e0f2fe")
        fg = "#166534" if flash_type == "success" else ("#991b1b" if flash_type == "error" else "#075985")
        banner_html = (
            '<div style="background:' + bg + ';color:' + fg +
            ';padding:12px 16px;border-radius:10px;margin-bottom:18px;font-weight:600;'
            'border:1px solid rgba(15,23,42,0.08);">' + html.escape(flash_msg) + '</div>'
        )

    if role_label and dashboard_href and logout_href:
        nav_right = (
            '<span style="margin-right:10px;color:#475569;font-size:13px;font-weight:600;">'
            + html.escape(role_label) +
            '</span><a href="' + html.escape(dashboard_href) +
            '" style="background:#f1f5f9;color:#1e293b;text-decoration:none;margin-right:8px;'
            'padding:7px 12px;border-radius:8px;font-size:13px;font-weight:600;">Dashboard</a>'
            '<a href="' + html.escape(logout_href) +
            '" style="background:#dc2626;color:#fff;text-decoration:none;padding:7px 12px;'
            'border-radius:8px;font-size:13px;font-weight:600;">Logout</a>'
        )
    else:
        nav_right = (
            '<a href="/doctor/login" style="background:#f0fdfa;color:#0f766e;'
            'border:1px solid #99f6e4;text-decoration:none;margin-right:8px;'
            'padding:7px 12px;border-radius:8px;font-size:13px;font-weight:600;">Doctor Login</a>'
            '<a href="/admin/dashboard" style="background:#1e293b;color:#fff;'
            'text-decoration:none;padding:7px 12px;border-radius:8px;font-size:13px;'
            'font-weight:600;">Admin Panel</a>'
        )

    css = (
        "*{box-sizing:border-box}"
        "body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:#eef7f6;color:#1e293b}"
        "header{background:#fff;color:#1e293b;padding:12px 20px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px;border-bottom:1px solid #d9ece8;box-shadow:0 1px 6px rgba(15,23,42,0.04)}"
        ".brand-wrap{display:flex;align-items:center;gap:10px;text-decoration:none;color:#1e293b}"
        ".brand-title{font-weight:800;font-size:15px;letter-spacing:.2px;color:#1e293b;line-height:1.15}"
        ".brand-motto{font-size:11px;font-weight:700;color:#2b9e8f;letter-spacing:.5px;margin-top:2px}"
        ".brand-sub{font-size:12px;color:#64748b;margin-top:2px}"
        ".container{max-width:1120px;margin:24px auto;padding:0 16px}"
        ".card{background:#fff;border-radius:14px;padding:20px;box-shadow:0 2px 12px rgba(15,23,42,0.05);border:1px solid #e2efed;margin-bottom:20px}"
        ".grid-4{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:16px;margin-bottom:20px}"
        ".stat-card{background:#fff;border-radius:14px;padding:18px;box-shadow:0 2px 12px rgba(15,23,42,0.05);border:1px solid #e2efed;border-top:4px solid #49b6a4}"
        ".btn{display:inline-block;padding:9px 14px;border-radius:8px;text-decoration:none;font-weight:600;font-size:14px;border:none;cursor:pointer}"
        ".btn-green{background:#49b6a4;color:#fff}.btn-blue{background:#2b5b84;color:#fff}.btn-teal{background:#0d9488;color:#fff}"
        ".btn-amber{background:#d97706;color:#fff}.btn-dark{background:#1e293b;color:#fff}.btn-light{background:#e6f4f1;color:#1e293b}"
        "input,select,textarea{width:100%;padding:10px 12px;border:1px solid #cbd5e1;border-radius:8px;font-size:14px;margin-top:6px;margin-bottom:14px;font-family:inherit;background:#fff}"
        "label{font-weight:600;font-size:14px;color:#1e293b}"
        "table{width:100%;border-collapse:collapse;font-size:14px}"
        "th,td{text-align:left;padding:10px 8px;border-bottom:1px solid #e2e8f0}"
        "th{background:#f4faf9;font-weight:700;color:#1e293b}"
        "footer{background:#1e293b;color:#cbd5e1;padding:24px 20px;margin-top:40px;font-size:13px}"
    )

    return (
        '<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8" />'
        '<meta name="viewport" content="width=device-width, initial-scale=1.0" />'
        '<title>' + html.escape(page_title) + ' - ' + html.escape(clinic_name) + '</title>'
        '<style>' + css + '</style></head><body>'
        '<header><div><a class="brand-wrap" href="/"><img src="/static/logo.jpeg" alt="Logo" style="height:44px;width:44px;object-fit:contain;border-radius:8px;flex-shrink:0;" />' + '' +
        '<div><div class="brand-title">INNOCENT SOULS PRIVATE CLINIC LTD</div>'
        '<div class="brand-motto">WE CARE, GOD HEALS</div>'
        '<div class="brand-sub">' + html.escape(clinic_loc) + '</div></div></a></div>'
        '<div style="display:flex;align-items:center;flex-wrap:wrap;gap:6px;">' + nav_right + '</div></header>'
        '<div class="container">' + banner_html + body_html + '</div>'
        '<footer><div style="max-width:1120px;margin:0 auto;display:flex;flex-wrap:wrap;justify-content:space-between;gap:16px;">'
        '<div><strong>' + html.escape(clinic_name) + '</strong><br>' + html.escape(clinic_loc) + '<br><span style="font-size:12px;color:#94a3b8;">System developed by Patricio Kayira</span></div>'
        '<div style="display:flex;flex-direction:column;gap:6px;"><div style="display:flex;align-items:center;"><span><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#49b6a4" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:6px;flex-shrink:0;"><path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z"/></svg>Phone: ' + html.escape(clinic_phone) + '</span></div><div style="display:flex;align-items:center;"><span><svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="#49b6a4" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style="vertical-align:-2px;margin-right:6px;flex-shrink:0;"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/></svg>Email: ' + html.escape(clinic_email) + '</span></div></div>'
        '</div></footer></body></html>'
    )


@app.route("/admin", methods=["GET", "POST"])
@app.route("/admin/portal-login", methods=["GET", "POST"])
def doctor_admin_login():
    error = None
    if request.method == "POST":
        username = (request.form.get("username") or "").strip()
        passcode = request.form.get("passcode") or ""
        if username == ADMIN_USERNAME and passcode == ADMIN_PASSCODE:
            session["admin_logged_in"] = True
            session["is_admin"] = True
            session["admin_name"] = username
            next_url = request.args.get("next") or url_for("admin_dashboard")
            if not next_url.startswith("/"):
                next_url = url_for("admin_dashboard")
            return redirect(next_url)
        error = "Invalid admin username or passcode."

    err_html = f'<div style="background:#fee2e2;color:#991b1b;padding:10px 14px;border-radius:8px;margin-bottom:14px;">{html.escape(error)}</div>' if error else ""
    body = f"""
    <div class="card" style="max-width:420px;margin:20px auto;">
      <h2 style="margin-top:0;">Admin Login</h2>
      <p style="color:#64748b;font-size:14px;">Sign in to manage clinic operations and create doctor accounts.</p>
      {err_html}
      <form method="post">
        <label>Admin Username</label>
        <input type="text" name="username" required />
        <label>Passcode</label>
        <input type="password" name="passcode" required />
        <button type="submit" class="btn btn-dark" style="width:100%;">Sign In as Admin</button>
      </form>
    </div>
    """
    return render_template_string(_portal_shell("Admin Login", body))


@app.route("/admin/portal-logout")
def doctor_admin_logout():
    session.pop("admin_logged_in", None)
    session.pop("is_admin", None)
    session.pop("admin_name", None)
    return redirect(url_for("doctor_admin_login"))


@app.route("/admin/doctors-activity")
def admin_doctors_activity():
    import html
    if not _is_admin_logged_in():
        return redirect(url_for("admin_login"))
    logs = get_doctor_session_logs(100)
    rows_html = []
    for item in logs:
        doc_name = html.escape(str(item.get("doctor_name") or ""))
        doc_email = html.escape(str(item.get("doctor_email") or ""))
        login_dt = html.escape(str(item.get("logged_in_at") or "—"))
        raw_out = item.get("logged_out_at")
        logout_dt = html.escape(str(raw_out)) if raw_out else "<span style=\"color:#0f766e;font-weight:600;\">Still logged in</span>"
        rows_html.append(f"<tr><td>{doc_name}</td><td>{doc_email}</td><td>{login_dt}</td><td>{logout_dt}</td></tr>")
    table_body = "".join(rows_html) or "<tr><td colspan=\"4\">No doctor login or logout activity recorded yet.</td></tr>"
    page_body = f'''
    <div class="card" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
      <div>
        <h2 style="margin:0;">DOCTORS RECENT ACTIVITY</h2>
        <p style="margin:4px 0 0 0;color:#475569;">Date and time each doctor logged into their account and logged out.</p>
      </div>
      <div style="display:flex;gap:8px;flex-wrap:wrap;"><div style="display:flex;gap:8px;flex-wrap:wrap;"><a href="/admin/dashboard" class="btn">Back to Admin Dashboard</a><form method="POST" action="/admin/doctors-activity/clear" onsubmit="return confirm('Clear all doctor login/logout activity logs?');" style="margin:0;"><button type="submit" class="btn btn-amber">Clear Activity Log</button></form></div></div>
    </div>
    <div class="card">
      <div style="overflow-x:auto;">
        <table>
          <thead>
            <tr>
              <th>Doctor</th>
              <th>Email</th>
              <th>Logged In (Date &amp; Time)</th>
              <th>Logged Out (Date &amp; Time)</th>
            </tr>
          </thead>
          <tbody>{table_body}</tbody>
        </table>
      </div>
    </div>
    '''
    return render_template_string(
        _portal_shell(
            "Doctors Recent Activity",
            page_body,
            role_label="Admin: " + (str(session.get("admin_name")) or "Administrator"),
            dashboard_href="/admin/dashboard",
            logout_href="/admin/portal-logout",
        )
    )

@app.route("/admin/doctors-activity/clear", methods=["POST"])
@_admin_required
def admin_clear_doctors_activity():
    conn = sqlite3.connect(DB_PATH)
    try:
        _ensure_doctor_session_log_table(conn)
        conn.execute("DELETE FROM doctor_login_logs")
        conn.commit()
        session["admin_notice"] = "Cleared all doctor login activity history."
    finally:
        conn.close()
    return redirect(url_for("admin_doctors_activity"))


@app.route("/admin/doctors/<int:doctor_id>/delete", methods=["POST"])
@_admin_required
def admin_delete_doctor(doctor_id):
    if not _is_admin_logged_in():
        return redirect(url_for("admin_login"))
    conn = _doc_db()
    try:
        doc = conn.execute("SELECT id, full_name, email FROM doctors WHERE id = ?", (doctor_id,)).fetchone()
        if doc:
            conn.execute("DELETE FROM doctors WHERE id = ?", (doctor_id,))
            conn.commit()
            if session.get("doctor_id") == doctor_id:
                for k in ("doctor_id", "doctor_email", "doctor_name"):
                    session.pop(k, None)
            session["admin_notice"] = f"Deleted doctor account: Dr. {doc['full_name']} ({doc['email']})"
        else:
            session["admin_notice"] = "Doctor account not found."
    finally:
        conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/appointments/clean-completed", methods=["POST"])
@_admin_required
def admin_clean_completed_appointments():
    if not _is_admin_logged_in():
        return redirect(url_for("admin_login"))
    conn = _doc_db()
    try:
        cur = conn.execute(
            "DELETE FROM appointments WHERE LOWER(TRIM(COALESCE(status, ''))) = 'completed'"
        )
        conn.commit()
        deleted_count = cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else 0
        session["admin_notice"] = (
            f"Cleaned {deleted_count} completed appointment record(s) from the database."
        )
    finally:
        conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/patients/clean", methods=["POST"])
@_admin_required
def admin_clean_patients_db():
    if not _is_admin_logged_in():
        return redirect(url_for("admin_login"))
    conn = _doc_db()
    try:
        cur = conn.execute("DELETE FROM patients")
        conn.commit()
        deleted_count = cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else 0
        session["admin_notice"] = (
            f"Cleaned {deleted_count} patient record(s) from the patients database."
        )
    finally:
        conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/appointments/clean", methods=["POST"])
@_admin_required
def admin_clean_appointments():
    if not _is_admin_logged_in():
        return redirect(url_for("admin_login"))
    conn = _doc_db()
    try:
        cur = conn.execute("DELETE FROM appointments")
        conn.commit()
        deleted_count = cur.rowcount if cur.rowcount is not None and cur.rowcount >= 0 else 0
        session["admin_notice"] = (
            f"Cleaned {deleted_count} patient appointment(s) from the database."
        )
    finally:
        conn.close()
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/dashboard")
@_admin_required
def admin_dashboard():
    notice = session.pop("admin_notice", None)
    notice_html = f'<div style="background:#ecfdf5;color:#065f46;border:1px solid #a7f3d0;padding:10px 14px;border-radius:8px;margin-bottom:14px;">{html.escape(notice)}</div>' if notice else ""
    conn = _doc_db()
    try:
        total_users = conn.execute("SELECT COUNT(*) AS c FROM patients").fetchone()["c"]
        total_doctors = conn.execute("SELECT COUNT(*) AS c FROM doctors").fetchone()["c"]
        total_appts = conn.execute("SELECT COUNT(*) AS c FROM appointments").fetchone()["c"]
        total_rx = conn.execute("SELECT COUNT(*) AS c FROM doctor_prescriptions").fetchone()["c"]
        doctors = conn.execute("SELECT id, full_name, email, specialty, created_at FROM doctors ORDER BY id DESC").fetchall()

        activity = []
        for r in conn.execute("SELECT full_name, created_at FROM patients ORDER BY id DESC LIMIT 5").fetchall():
            activity.append((r["created_at"] or "", r["full_name"] or "Patient", "Registered as patient"))
        for r in conn.execute("SELECT full_name, email, created_at FROM doctors ORDER BY id DESC LIMIT 5").fetchall():
            activity.append((r["created_at"] or "", f"{r['full_name']} ({r['email']})", "Doctor account created by admin"))
        appt_cols = {c[1] for c in conn.execute("PRAGMA table_info(appointments)").fetchall()}
        has_pname = "patient_name" in appt_cols
        has_fname = "full_name" in appt_cols
        sel_cols = []
        if has_pname: sel_cols.append("patient_name")
        if has_fname: sel_cols.append("full_name")
        sel_cols.append("created_at")
        for r in conn.execute(f"SELECT {", ".join(sel_cols)} FROM appointments ORDER BY id DESC LIMIT 5").fetchall():
            p_name = (r["patient_name"] if has_pname else None) or (r["full_name"] if has_fname else None) or "Patient"
            activity.append((r["created_at"] or "", p_name, "Booked appointment"))
        for r in conn.execute("SELECT patient_name, created_at FROM doctor_prescriptions ORDER BY id DESC LIMIT 5").fetchall():
            activity.append((r["created_at"] or "", r["patient_name"] or "Patient", "Received prescription"))
        activity.sort(key=lambda item: item[0], reverse=True)
        try:
            activity.extend(get_doctor_login_activity_tuples())
            activity.sort(key=lambda item: str(item[0]), reverse=True)
        except Exception:
            pass
        activity = activity[:8]
    finally:
        conn.close()

    doc_rows = "".join(
        f'<tr><td>#{d["id"]}</td><td>Dr. {html.escape(d["full_name"])}</td><td>{html.escape(d["email"])}</td><td>{html.escape(d["specialty"] or "")}</td><td>{html.escape(d["created_at"] or "")}</td><td><form method="POST" action="/admin/doctors/{d["id"]}/delete" style="margin:0;display:inline;" onsubmit="return confirm(&quot;Delete this doctor account?&quot;);"><button type="submit" class="btn" style="background:#dc2626;color:#fff;padding:4px 10px;font-size:12px;">Delete</button></form></td></tr>'
        for d in doctors
    )
    act_rows = "".join(
        f'<tr><td>{html.escape(str(dt))}</td><td>{html.escape(str(usr))}</td><td>{html.escape(str(act))}</td></tr>'
        for dt, usr, act in activity
    )

    created_banner = "New doctor account created. Share the email and password with the doctor." if request.args.get("doctor_created") == "1" else None

    body = f"""
    <div class="card" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
      <div>
        <h2 style="margin:0 0 4px 0;">Admin Dashboard</h2>
        <div style="color:#64748b;font-size:14px;">Welcome, System Administrator &mdash; manage staff accounts, bookings, and records.</div>
      </div>
      <div style="display:flex;flex-wrap:wrap;gap:10px;">
        <a href="/doctor/create" class="btn btn-green">+ Add Doctor</a>
        <a href="/doctor/appointments" class="btn btn-blue">Appointments</a>
        <a href="/admin/reports" class="btn btn-amber">Reports</a>
      <a href="/admin/doctors-activity" class="btn" style="background:#0f766e;color:#fff;">DOCTORS RECENT ACTIVITY</a>
      </div>
    </div>

    <div class="grid-4">
      <div class="stat-card" style="border-top-color:#0284c7;">
        <div style="font-size:28px;font-weight:800;">{total_users}</div>
        <div style="color:#475569;font-size:14px;margin-top:4px;">Total Users (Patients)</div>
      </div>
      <div class="stat-card" style="border-top-color:#16a34a;">
        <div style="font-size:28px;font-weight:800;">{total_doctors}</div>
        <div style="color:#475569;font-size:14px;margin-top:4px;">Total Doctors</div>
      </div>
      <div class="stat-card" style="border-top-color:#d97706;">
        <div style="font-size:28px;font-weight:800;">{total_appts}</div>
        <div style="color:#475569;font-size:14px;margin-top:4px;">Appointments</div>
      </div>
      <div class="stat-card" style="border-top-color:#dc2626;">
        <div style="font-size:28px;font-weight:800;">{total_rx}</div>
        <div style="color:#475569;font-size:14px;margin-top:4px;">Prescriptions</div>
      </div>
    </div>

    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <h3 style="margin:0;">Doctors Directory</h3>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;"><a href="/doctor/create" class="btn btn-green">Add Doctor</a> <form method="POST" action="/admin/appointments/clean" style="margin:0;display:inline;" onsubmit="return confirm('Delete ALL patient appointments from the database? This cannot be undone.');"><button type="submit" class="btn" style="background:#b45309;color:#fff;">Clean Appointments</button></form></div>
      </div>
      <div style="overflow-x:auto;margin-top:12px;">
        <table>
          <thead><tr><th>ID</th><th>Doctor Name</th><th>Login Email</th><th>Specialty</th><th>Created</th><th>Action</th></tr></thead>
          <tbody>{doc_rows or '<tr><td colspan="6">No doctor accounts created yet.</td></tr>'}</tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Recent System Activity</h3>
      <div style="overflow-x:auto;">
        <table>
          <thead><tr><th>Date</th><th>User</th><th>Activity</th></tr></thead>
          <tbody>{act_rows or '<tr><td colspan="3">No recent activity recorded yet.</td></tr>'}</tbody>
        </table>
      </div>
    </div>
    """
    return render_template_string(
        _portal_shell(
            "Admin Dashboard",
            body,
            role_label="Admin: " + str(session.get("admin_name") or "Administrator"),
            dashboard_href="/admin/dashboard",
            logout_href="/admin/portal-logout",
            flash_msg=created_banner,
            flash_type="success",
        )
    )


@app.route("/doctor/create", methods=["GET", "POST"])
@_admin_required
def doctor_create():
    error = None
    if request.method == "POST":
        full_name = (request.form.get("full_name") or "").strip()
        email = (request.form.get("email") or "").strip().lower()
        specialty = (request.form.get("specialty") or "General Medicine").strip()
        password = request.form.get("password") or ""
        if not full_name or not email or not password:
            error = "Please enter doctor name, email, and password."
        elif len(password) < 6:
            error = "Password must be at least 6 characters."
        else:
            conn = _doc_db()
            try:
                existing = conn.execute("SELECT id FROM doctors WHERE email = ?", (email,)).fetchone()
                if existing:
                    error = "A doctor account with that email already exists."
                else:
                    conn.execute(
                        "INSERT INTO doctors (full_name, email, specialty, password_hash) VALUES (?, ?, ?, ?)",
                        (full_name, email, specialty, _gen_pw(password)),
                    )
                    conn.commit()
                    return redirect(url_for("admin_dashboard", doctor_created="1"))
            except sqlite3.IntegrityError as exc:
                error = f"Could not create doctor account: {exc}"
            finally:
                conn.close()

    err_html = f'<div style="background:#fee2e2;color:#991b1b;padding:10px 14px;border-radius:8px;margin-bottom:14px;">{html.escape(error)}</div>' if error else ""
    body = f"""
    <div class="card" style="max-width:460px;margin:20px auto;">
      <h2 style="margin-top:0;">Create Doctor</h2>
      <p style="color:#64748b;font-size:14px;">Admin account creation &mdash; share the login email and password with the doctor.</p>
      {err_html}
      <form method="post">
        <label>Doctor Name</label>
        <input type="text" name="full_name" placeholder="e.g. Maxwell" required />
        <label>Email Address</label>
        <input type="email" name="email" placeholder="doctor@clinic.org" required />
        <label>Specialty / Department</label>
        <input type="text" name="specialty" value="General Medicine" />
        <label>Password</label>
        <input type="password" name="password" placeholder="Create password" required />
        <button type="submit" class="btn btn-green" style="width:100%;">Create Doctor</button>
      </form>
      <p style="margin-top:14px;font-size:13px;text-align:center;">
        <a href="/admin/dashboard">Back to Admin Dashboard</a>
      </p>
    </div>
    """
    return render_template_string(
        _portal_shell(
            "Create Doctor",
            body,
            role_label="Admin: " + str(session.get("admin_name") or "Administrator"),
            dashboard_href="/admin/dashboard",
            logout_href="/admin/portal-logout",
        )
    )


@app.route("/doctor/register", methods=["GET", "POST"])
def doctor_register():
    if _is_admin_logged_in():
        return redirect(url_for("doctor_create"))
    return redirect(url_for("doctor_login"))


@app.route("/doctor/login", methods=["GET", "POST"])
def doctor_login():
    error = None
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        conn = _doc_db()
        try:
            doc = conn.execute("SELECT * FROM doctors WHERE email = ?", (email,)).fetchone()
        finally:
            conn.close()
        if doc and _check_pw(doc["password_hash"], password):
            session["doctor_id"] = doc["id"]
            try:
                _log_conn = get_db()
                record_doctor_login(_log_conn, request.form.get('email') or request.form.get('username') or 'doctor', session.get('doctor_name'))
                _log_conn.commit()
            except Exception:
                pass
            session["doctor_name"] = doc["full_name"]
            try:
                _de = (request.form.get("email") or email or "").strip()
                _dn = str(doc["full_name"] or _de).strip()
                session["doctor_email"] = _de
                session["doctor_login_token"] = start_doctor_login_session_log(_de, _dn)
            except Exception:
                pass
            next_url = request.args.get("next") or url_for("doctor_dashboard")
            if not next_url.startswith("/"):
                next_url = url_for("doctor_dashboard")
            try:
                _lc = get_db()
                _lid = request.form.get('email') or request.form.get('username') or session.get('doctor_email') or 'doctor'
                _lname = session.get('doctor_name') or _lid
                log_doctor_login(_lc, _lid, _lname)
                _lc.commit()
            except Exception:
                pass
            return redirect(next_url)
        error = "Invalid email or password."

    err_html = f'<div style="background:#fee2e2;color:#991b1b;padding:10px 14px;border-radius:8px;margin-bottom:14px;">{html.escape(error)}</div>' if error else ""
    body = f"""
    <div class="card" style="max-width:440px;margin:20px auto;">
      <h2 style="margin-top:0;">Doctor Portal Login</h2>
      <p style="color:#64748b;font-size:14px;">Sign in using the credentials provided by your clinic administrator.</p>
      {err_html}
      <form method="post">
        <label>Email Address</label>
        <input type="email" name="email" required />
        <label>Password</label>
        <input type="password" name="password" required />
        <button type="submit" class="btn btn-blue" style="width:100%;">Sign In</button>
      </form>
    </div>
    """
    return render_template_string(_portal_shell("Doctor Login", body))


@app.route("/doctor/logout")
def doctor_logout():
    session.pop("doctor_id", None)
    session.pop("doctor_name", None)
    try:
        finish_doctor_login_session_log(session.get('doctor_login_token'), session.get('doctor_email'))
    except Exception:
        pass
    session.pop('doctor_login_token', None)
    return redirect(url_for("doctor_login"))


@app.route("/doctor/dashboard")
@_doctor_required
def doctor_dashboard():
    today_str = _date.today().isoformat()
    conn = _doc_db()
    try:
        total_appts = conn.execute("SELECT COUNT(*) AS c FROM appointments").fetchone()["c"]
        pending_appts = conn.execute(
            "SELECT COUNT(*) AS c FROM appointments WHERE LOWER(COALESCE(status, '')) LIKE '%pend%' OR LOWER(COALESCE(payment_status, '')) = 'pending'"
        ).fetchone()["c"]
        today_appts = conn.execute(
            "SELECT COUNT(*) AS c FROM appointments WHERE preferred_date = ?",
            (today_str,),
        ).fetchone()["c"]
        patient_count = conn.execute("SELECT COUNT(*) AS c FROM patients").fetchone()["c"]
        if patient_count == 0:
            appt_cols = {c[1] for c in conn.execute("PRAGMA table_info(appointments)").fetchall()}
            if "patient_name" in appt_cols and "full_name" in appt_cols:
                expr = "COALESCE(NULLIF(TRIM(patient_name), ''), NULLIF(TRIM(full_name), ''))"
            elif "patient_name" in appt_cols:
                expr = "NULLIF(TRIM(patient_name), '')"
            elif "full_name" in appt_cols:
                expr = "NULLIF(TRIM(full_name), '')"
            else:
                expr = None
            if expr:
                patient_count = conn.execute(f"SELECT COUNT(DISTINCT {expr}) AS c FROM appointments").fetchone()["c"]
            else:
                patient_count = 0
        rx_count = conn.execute("SELECT COUNT(*) AS c FROM doctor_prescriptions").fetchone()["c"]
        report_count = conn.execute("SELECT COUNT(*) AS c FROM doctor_reports").fetchone()["c"]
        latest_ops = conn.execute("SELECT * FROM clinical_ops_notes ORDER BY id DESC LIMIT 3").fetchall()
    finally:
        conn.close()

    ops_items = ""
    for n in latest_ops:
        ops_items += f'<li style="margin-bottom:6px;"><strong>{html.escape(n["created_at"])}:</strong> {html.escape(n["note_text"])}</li>'
    if not ops_items:
        ops_items = "<li>Ensure all diagnoses, prescriptions, and clinical reports are recorded accurately.</li>"

    body = f"""
    <div class="card">
      <h2 style="margin:0 0 4px 0;">Welcome, Dr. {html.escape(session.get("doctor_name", ""))}</h2>
      <div style="color:#64748b;font-size:14px;">Clinical management control desk, patient records, and daily operations.</div>
    </div>

    <div class="grid-4">
      <div class="stat-card" style="border-top-color:#16a34a;">
        <div style="font-weight:700;font-size:16px;margin-bottom:8px;">Appointments</div>
        <div style="font-size:14px;color:#334155;">Total: <strong>{total_appts}</strong></div>
        <div style="font-size:14px;color:#334155;">Pending: <strong>{pending_appts}</strong></div>
        <div style="font-size:14px;color:#334155;margin-bottom:14px;">Today: <strong>{today_appts}</strong></div>
        <a href="/doctor/appointments" class="btn btn-green" style="display:block;text-align:center;">Open Schedule</a>
      </div>

      <div class="stat-card" style="border-top-color:#06b6d4;">
        <div style="font-weight:700;font-size:16px;margin-bottom:8px;">Patient Registry</div>
        <div style="font-size:14px;color:#334155;">Active Patients: <strong>{patient_count}</strong></div>
        <div style="font-size:13px;color:#64748b;margin-bottom:14px;">Manage patient records</div>
        <a href="/doctor/patients" class="btn btn-blue" style="display:block;text-align:center;">View Registry</a>
      </div>

      <div class="stat-card" style="border-top-color:#0ea5e9;">
        <div style="font-weight:700;font-size:16px;margin-bottom:8px;">Prescriptions</div>
        <div style="font-size:14px;color:#334155;">Total Records: <strong>{rx_count}</strong></div>
        <div style="font-size:13px;color:#64748b;margin-bottom:14px;">Medical prescriptions issued</div>
        <a href="/doctor/prescriptions" class="btn btn-teal" style="display:block;text-align:center;">Write New</a>
      </div>

      <div class="stat-card" style="border-top-color:#15803d;">
        <div style="font-weight:700;font-size:16px;margin-bottom:8px;">Reports</div>
        <div style="font-size:14px;color:#334155;">Total Reports: <strong>{report_count}</strong></div>
        <div style="font-size:13px;color:#64748b;margin-bottom:14px;">View &amp; create clinical reports</div>
        <a href="/doctor/reports" class="btn btn-green" style="display:block;text-align:center;">Open Reports</a>
      </div>
    </div>

    <div class="card">
      <h3 style="margin-top:0;">Clinical Operations Update</h3>
      <p style="color:#475569;font-size:14px;">Ensure all diagnoses, prescriptions, and clinical reports are recorded accurately. Use the quick actions below to manage consultations efficiently.</p>
      <div style="display:flex;flex-wrap:wrap;gap:10px;margin-bottom:16px;">
        <a href="/doctor/appointments" class="btn btn-light">Check Appointments</a>
        <a href="/doctor/patients" class="btn btn-light">Search Patients</a>
        <a href="/doctor/reports" class="btn btn-light">Reports</a>
      </div>
      <ul style="margin:0;padding-left:18px;color:#334155;font-size:13px;">{ops_items}</ul>
    </div>
    """
    return render_template_string(
        _portal_shell(
            "Doctor Dashboard",
            body,
            role_label="Dr. " + str(session.get("doctor_name") or ""),
            dashboard_href="/doctor/dashboard",
            logout_href="/doctor/logout",
        )
    )


def _row_val(row, *keys, default=""):
    try:
        available = set(row.keys())
    except Exception:
        available = set()
    for k in keys:
        if k in available:
            v = row[k]
            if v is not None and str(v).strip() != "":
                return str(v)
    return default

@app.route("/doctor/appointments", methods=["GET", "POST"])
@_doctor_required
def doctor_appointments():
    flash_msg = None
    conn = _doc_db()
    try:
        if request.method == "POST":
            appt_id = request.form.get("appt_id")
            new_status = (request.form.get("status") or "").strip()
            if appt_id and new_status:
                conn.execute("UPDATE appointments SET status = ? WHERE id = ?", (new_status, appt_id))
                conn.commit()
                flash_msg = f"Appointment #{appt_id} updated to {new_status}."
        rows = conn.execute("SELECT * FROM appointments ORDER BY id DESC").fetchall()
    finally:
        conn.close()

    tr_html = ""
    reason_cols = ("notes", "reason_for_visit", "symptoms", "reason", "visit_reason")
    for r in rows:
        name_val = _row_val(r, "patient_name", "full_name", default="Patient")
        reason_val = ""
        for rc in reason_cols:
            val = (r[rc] or "").strip()
            if val:
                reason_val = val
                break
        reason_display = html.escape(reason_val) if reason_val else "<span style=\"color:#64748b;\">—</span>"
        tr_html += f"""
        <tr>
          <td>#{r["id"]}</td>
          <td>{html.escape(str(name_val))}</td>
          <td>{html.escape(_row_val(r, "phone"))}</td>
          <td>{html.escape(_row_val(r, "department"))}</td>
          <td>{reason_display}</td>
          <td>{html.escape(_row_val(r, "preferred_date"))} ({html.escape(_row_val(r, "slot_window"))})</td>
          <td>{html.escape(_row_val(r, "payment_status"))}</td>
          <td>
            <form method="post" style="display:flex;gap:6px;margin:0;">
              <input type="hidden" name="appt_id" value="{r["id"]}" />
              <select name="status" style="margin:0;padding:5px;width:auto;">
                <option value="Pending" {"selected" if _row_val(r, "status") == "Pending" else ""}>Pending</option>
                <option value="Confirmed" {"selected" if _row_val(r, "status") == "Confirmed" else ""}>Confirmed</option>
                <option value="Completed" {"selected" if _row_val(r, "status") == "Completed" else ""}>Completed</option>
                <option value="Cancelled" {"selected" if _row_val(r, "status") == "Cancelled" else ""}>Cancelled</option>
              </select>
              <button type="submit" class="btn btn-blue" style="padding:5px 10px;font-size:12px;">Save</button>
            </form>
          </td>
        </tr>
        """

    body = f"""
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;">
        <h2 style="margin:0;">Appointments Schedule</h2><div id="device-clock" style="font-size:12px;color:#94a3b8;margin-top:2px;"></div>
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
    body += """<script>(function(){var el=document.getElementById('device-clock');if(!el)return;function tick(){var d=new Date();el.textContent='Device Time: '+d.toLocaleString();}tick();setInterval(tick,1000);})();</script>"""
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
    body += """<script>(function(){var el=document.getElementById('device-clock');if(!el)return;function tick(){var d=new Date();el.textContent='Device Time: '+d.toLocaleString();}tick();setInterval(tick,1000);})();</script>"""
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
