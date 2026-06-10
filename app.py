"""
WhatsApp Bulk Message Bot — Flask Backend
Run: python3 app.py
Then open http://localhost:5000 in your browser
"""

import time
import threading
import urllib.parse
from datetime import datetime
from flask import Flask, jsonify, request, render_template
from flask_cors import CORS

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.keys import Keys
from webdriver_manager.chrome import ChromeDriverManager

app = Flask(__name__)
CORS(app)

contacts = []
template = "Hi {name}, this is a message from us. Hope you are doing well!"
logs = []
send_status = {"running": False, "current": "", "progress": 0, "total": 0}
driver = None
driver_ready = False
next_id = 1


def ts():
    return datetime.now().strftime("%H:%M:%S")


def add_log(level, message):
    print(f"[{ts()}] [{level.upper()}] {message}")
    logs.append({"time": ts(), "level": level, "msg": str(message)[:300]})
    if len(logs) > 200:
        logs.pop(0)


# ── Google Sheets (optional) ──────────────────────────────────────────────────
def load_from_sheets(sheet_name="WhatsApp Bot", worksheet="Data"):
    try:
        import gspread
        from oauth2client.service_account import ServiceAccountCredentials
        scope = [
            "https://spreadsheets.google.com/feeds",
            "https://www.googleapis.com/auth/drive"
        ]
        creds = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", scope)
        client = gspread.authorize(creds)
        sheet = client.open(sheet_name).worksheet(worksheet)
        rows = sheet.get_all_records()
        global contacts, next_id
        contacts.clear()
        for idx, row in enumerate(rows, start=1):
            contacts.append({
                "id": idx,
                "name": str(row.get("Name", "")),
                "number": str(row.get("Number", "")).replace("+", "").replace(" ", ""),
                "status": str(row.get("Status", "pending")).lower(),
                "row": idx + 1
            })
        next_id = len(contacts) + 1
        add_log("info", f"Loaded {len(contacts)} contacts from Google Sheets")
        return True
    except Exception as e:
        add_log("error", f"Google Sheets error: {e}")
        return False


def update_sheet_status(row_index, status):
    try:
        import gspread
        from oauth2client.service_account import ServiceAccountCredentials
        scope = [
            "https://spreadsheets.google.com/feeds",
            "https://www.googleapis.com/auth/drive"
        ]
        creds = ServiceAccountCredentials.from_json_keyfile_name("credentials.json", scope)
        client = gspread.authorize(creds)
        sheet = client.open("WhatsApp Bot").worksheet("Data")
        sheet.update_cell(row_index, 4, status.capitalize())
    except Exception:
        pass


# ── Browser ───────────────────────────────────────────────────────────────────
def start_browser():
    global driver, driver_ready
    add_log("info", "Launching Chrome → WhatsApp Web")
    try:
        options = webdriver.ChromeOptions()
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)
        options.add_experimental_option("detach", True)
        driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=options
        )
        driver.maximize_window()
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        driver.get("https://web.whatsapp.com")
        add_log("info", "Browser opened — scan the QR code on your phone")
        WebDriverWait(driver, 90).until(
            EC.presence_of_element_located((By.XPATH, '//div[@aria-label="Chat list"]'))
        )
        driver_ready = True
        add_log("success", "WhatsApp Web ready!")
    except Exception as e:
        add_log("error", f"Browser error: {e}")
        driver_ready = False


# ── Send message ──────────────────────────────────────────────────────────────
def send_whatsapp_message(number, message):
    global driver

    encoded = urllib.parse.quote(message)
    url = f"https://web.whatsapp.com/send?phone={number}&text={encoded}"

    add_log("info", f"Opening chat for +{number}")
    driver.get(url)
    time.sleep(10)

    # Dismiss "invalid number" popup if present
    try:
        ok_btn = driver.find_element(By.XPATH, '//div[@role="button"][contains(.,"OK")]')
        ok_btn.click()
        add_log("error", f"Invalid number popup for +{number}")
        return False
    except Exception:
        pass

    # Wait for page to fully load
    try:
        WebDriverWait(driver, 15).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
    except Exception:
        pass

    time.sleep(3)

    # ── Strategy 1: Find message box and press Enter ──────────────────────────
    box_xpaths = [
        '//div[@contenteditable="true"][@data-tab="10"]',
        '//div[@contenteditable="true"][@data-tab="1"]',
        '//div[@contenteditable="true"][contains(@class,"copyable-text")]',
        '//footer//div[@contenteditable="true"]',
        '//div[@role="textbox"][@contenteditable="true"]',
        '//div[@contenteditable="true"]',
    ]

    msg_box = None
    for xpath in box_xpaths:
        try:
            els = driver.find_elements(By.XPATH, xpath)
            if els:
                msg_box = els[-1]  # take last one (usually the message box, not search)
                add_log("info", f"Found message box: {xpath}")
                break
        except Exception:
            continue

    if not msg_box:
        add_log("error", "Could not find message box at all")
        return False

    # Click to focus
    try:
        driver.execute_script("arguments[0].click();", msg_box)
        time.sleep(1)
    except Exception as e:
        add_log("info", f"JS click on box: {e}")

    # ── Strategy 2: JS click the send button ─────────────────────────────────
    sent = False

    # Try JS click on send button (avoids chromedriver crash)
    send_xpaths = [
        '//button[@aria-label="Send"]',
        '//span[@data-icon="send"]',
        '//button[contains(@aria-label,"Send")]',
        '//div[@aria-label="Send"]',
    ]
    for xpath in send_xpaths:
        try:
            btn = driver.find_element(By.XPATH, xpath)
            driver.execute_script("arguments[0].click();", btn)
            sent = True
            add_log("success", f"Sent via JS click on send button")
            break
        except Exception:
            continue

    # ── Strategy 3: Enter key ─────────────────────────────────────────────────
    if not sent:
        try:
            msg_box.send_keys(Keys.ENTER)
            sent = True
            add_log("success", "Sent via Enter key")
        except Exception as e:
            add_log("error", f"Enter key failed: {e}")

    # ── Strategy 4: JS simulate Enter key press ───────────────────────────────
    if not sent:
        try:
            driver.execute_script("""
                var el = arguments[0];
                var ev = new KeyboardEvent('keydown', {
                    bubbles: true, cancelable: true,
                    key: 'Enter', code: 'Enter', keyCode: 13, which: 13
                });
                el.dispatchEvent(ev);
            """, msg_box)
            sent = True
            add_log("success", "Sent via JS KeyboardEvent")
        except Exception as e:
            add_log("error", f"JS keyboard event failed: {e}")

    time.sleep(3)
    return sent


# ── Send loop ─────────────────────────────────────────────────────────────────
def run_send_loop():
    global send_status
    pending = [c for c in contacts if c["status"] == "pending"]
    send_status["total"] = len(pending)
    send_status["progress"] = 0

    for contact in pending:
        if not send_status["running"]:
            add_log("info", "Send loop stopped by user")
            break

        name = contact["name"]
        number = contact["number"]
        msg = template.replace("{name}", name)
        send_status["current"] = name

        add_log("info", f"--- Sending to {name} (+{number}) ---")
        success = send_whatsapp_message(number, msg)

        contact["status"] = "sent" if success else "failed"
        send_status["progress"] += 1

        if "row" in contact:
            update_sheet_status(contact["row"], contact["status"])

        add_log("success" if success else "error",
                f"{'✓ Sent' if success else '✗ Failed'} → {name} (+{number})")
        time.sleep(3)

    send_status["running"] = False
    send_status["current"] = ""
    add_log("info", f"Done. Sent: {sum(1 for c in contacts if c['status']=='sent')} | Failed: {sum(1 for c in contacts if c['status']=='failed')}")


# ── API Routes ────────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/contacts", methods=["GET"])
def get_contacts():
    return jsonify(contacts)

@app.route("/api/contacts", methods=["POST"])
def add_contact():
    global next_id
    data = request.json
    name = data.get("name", "").strip()
    number = str(data.get("number", "")).strip().replace("+", "").replace(" ", "").replace("-", "")
    if not name or not number:
        return jsonify({"error": "Name and number required"}), 400
    contact = {"id": next_id, "name": name, "number": number, "status": "pending"}
    contacts.append(contact)
    next_id += 1
    add_log("info", f"Added contact: {name}")
    return jsonify(contact), 201

@app.route("/api/contacts/<int:cid>", methods=["DELETE"])
def delete_contact(cid):
    global contacts
    c = next((x for x in contacts if x["id"] == cid), None)
    if c:
        contacts = [x for x in contacts if x["id"] != cid]
        add_log("info", f"Removed contact: {c['name']}")
        return jsonify({"ok": True})
    return jsonify({"error": "Not found"}), 404

@app.route("/api/contacts/<int:cid>/reset", methods=["POST"])
def reset_contact(cid):
    c = next((x for x in contacts if x["id"] == cid), None)
    if c:
        c["status"] = "pending"
        add_log("info", f"Reset status: {c['name']}")
        return jsonify(c)
    return jsonify({"error": "Not found"}), 404

@app.route("/api/contacts/import-sheets", methods=["POST"])
def import_sheets():
    data = request.json or {}
    ok = load_from_sheets(
        data.get("sheet_name", "WhatsApp Bot"),
        data.get("worksheet", "Data")
    )
    return jsonify({"ok": ok, "count": len(contacts)})

@app.route("/api/template", methods=["GET"])
def get_template():
    return jsonify({"template": template})

@app.route("/api/template", methods=["POST"])
def set_template():
    global template
    template = request.json.get("template", template)
    add_log("info", "Template updated")
    return jsonify({"template": template})

@app.route("/api/browser/start", methods=["POST"])
def api_start_browser():
    if driver_ready:
        return jsonify({"ok": True, "msg": "Browser already ready"})
    t = threading.Thread(target=start_browser, daemon=True)
    t.start()
    return jsonify({"ok": True, "msg": "Browser launching — scan QR code"})

@app.route("/api/browser/status", methods=["GET"])
def browser_status():
    return jsonify({"ready": driver_ready})

@app.route("/api/send/start", methods=["POST"])
def api_send_start():
    global send_status
    if not driver_ready:
        return jsonify({"error": "Browser not ready. Start browser first."}), 400
    if send_status["running"]:
        return jsonify({"error": "Already running"}), 400
    pending = [c for c in contacts if c["status"] == "pending"]
    if not pending:
        return jsonify({"error": "No pending contacts"}), 400
    send_status["running"] = True
    t = threading.Thread(target=run_send_loop, daemon=True)
    t.start()
    return jsonify({"ok": True, "msg": f"Started sending to {len(pending)} contacts"})

@app.route("/api/send/stop", methods=["POST"])
def api_send_stop():
    send_status["running"] = False
    add_log("info", "Send loop stop requested")
    return jsonify({"ok": True})

@app.route("/api/send/status", methods=["GET"])
def api_send_status():
    return jsonify(send_status)

@app.route("/api/logs", methods=["GET"])
def get_logs():
    return jsonify(list(reversed(logs)))

@app.route("/api/logs", methods=["DELETE"])
def clear_logs():
    logs.clear()
    return jsonify({"ok": True})

@app.route("/api/contacts/bulk", methods=["POST"])
def bulk_add():
    global next_id
    data = request.json or []
    added = 0
    for row in data:
        name = str(row.get("name", "")).strip()
        number = str(row.get("number", "")).strip().replace("+", "").replace(" ", "").replace("-", "")
        if name and number:
            contacts.append({"id": next_id, "name": name, "number": number, "status": "pending"})
            next_id += 1
            added += 1
    add_log("info", f"Bulk imported {added} contacts")
    return jsonify({"added": added})


if __name__ == "__main__":
    print("\n" + "="*50)
    print("  WhatsApp Bot Server")
    print("  Open http://localhost:5000")
    print("="*50 + "\n")
    app.run(debug=True, port=5000, use_reloader=False)
