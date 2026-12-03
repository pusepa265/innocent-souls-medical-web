import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request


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


def send_booking_confirmed_sms(booking: dict) -> dict:
    provider = (os.getenv("SMS_PROVIDER") or "africastalking").strip().lower()
    raw_phone = str(booking.get("phone") or "").strip()
    to_phone = normalize_mw_phone(raw_phone)

    if not to_phone:
        return {"ok": False, "detail": "No valid phone number on booking."}

    message = (
        f"Innocent Souls Medical Private Clinic (Kasungu): "
        f"Booking #{booking.get('id')} for {booking.get('department', 'Clinic')} "
        f"on {booking.get('preferred_date', '')} ({booking.get('slot_window', '')}) is CONFIRMED."
    )

    if provider != "africastalking":
        return {"ok": False, "detail": f"Unsupported SMS provider '{provider}'."}

    username = (os.getenv("AT_USERNAME") or "").strip()
    api_key = (os.getenv("AT_API_KEY") or "").strip()
    sender_id = (os.getenv("AT_SENDER_ID") or "").strip()

    if not username or not api_key:
        return {
            "ok": False,
            "detail": f"Confirmation ready for {to_phone} (AT credentials not set).",
        }

    url = (
        "https://api.sandbox.africastalking.com/version1/messaging"
        if username == "sandbox"
        else "https://api.africastalking.com/version1/messaging"
    )

    payload_data = {
        "username": username,
        "to": to_phone,
        "message": message,
    }
    if sender_id:
        payload_data["from"] = sender_id

    encoded_body = urllib.parse.urlencode(payload_data).encode("utf-8")
    request = urllib.request.Request(
        url=url,
        data=encoded_body,
        headers={
            "apiKey": api_key,
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            raw_response = response.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw_response)
                recipients = (
                    parsed.get("SMSMessageData", {}).get("Recipients", [])
                    if isinstance(parsed, dict)
                    else []
                )
                if recipients:
                    status = recipients[0].get("status", "Sent")
                    return {
                        "ok": True,
                        "detail": f"SMS status ({status}) for {to_phone}.",
                    }
            except ValueError:
                pass
            return {"ok": True, "detail": f"Confirmation SMS sent to {to_phone}."}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        return {
            "ok": False,
            "detail": f"SMS send failed: HTTP Error {exc.code}: {exc.reason} ({err_body[:120]}).",
        }
    except urllib.error.URLError as exc:
        return {"ok": False, "detail": f"SMS send failed: {exc.reason}."}
    except Exception as exc:
        return {"ok": False, "detail": f"SMS send failed: {exc}."}