from pathlib import Path
p = Path("app.py")
lines = p.read_text(encoding="utf-8").splitlines(keepends=True)
out = []
replaced = False
for line in lines:
    if not replaced and "resp.read()" in line:
        indent = line[:len(line) - len(line.lstrip())]
        out.append(f"{indent}raw_body = resp.read^(^).decode(\\"utf-8\\", errors=\\"replace\\")\\n")
        out.append(f"{indent}print(\\"AT SMS response:\\", raw_body)\\n")
        out.append(f"{indent}data = json.loads^(raw_body^)\\n")
        out.append(f"{indent}recips = data.get(\\"SMSMessageData\\", {^}).get(\\"Recipients\\", [\\])\\n")
        out.append(f"{indent}status = recips[0].get(\\"status\\") if recips else data.get(\\"SMSMessageData\\", {^}).get(\\"Message\\", \\"No status\\")\\n")
        out.append(f"{indent}return True, f\\"AT status for {{formatted_phone}}: {{status}}\\"\\n")
        replaced = True
    elif replaced and "return True, f\"Confirmation SMS sent to {formatted_phone}.\"" in line:
        continue
    else:
        out.append(line)
assert replaced, "resp.read() line not found"
p.write_text("".join(out), encoding="utf-8")
print("Updated app.py successfully.")
