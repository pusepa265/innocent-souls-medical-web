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
    msg.set_content(
        f"A new appointment request has been submitted:\n\n"
        f"Booking ID: #{booking_data.get('id')}\n"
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
    .brand-text .motto
