# WhatsApp Bulk Message Bot

A Python + Flask web app to send personalized WhatsApp messages in bulk via WhatsApp Web automation.

---

## Quick Start

### 1. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the server

```bash
python app.py
```

### 3. Open the dashboard

Go to **http://localhost:5000** in your browser.

### 4. Start the browser

Click **"Start Browser"** in the top bar. A Chrome window will open with WhatsApp Web.
Scan the QR code with your phone (WhatsApp → Linked Devices → Link a Device).

### 5. Add contacts

Use the dashboard to:
- Add contacts manually (name + phone number with country code, no `+`)
- Paste a CSV list (Name,Number format)
- Import from Google Sheets (see below)

### 6. Write your message

Go to the **Template** tab. Use `{name}` for personalization, e.g.:

```
Hi {name}, your order is ready for pickup! 🎉
```

### 7. Send

Go to **Send Queue** and click **Send all pending**.
The bot opens each chat, pastes the message, and clicks send.
Status updates live in the dashboard and in Google Sheets (if connected).

---

## Google Sheets Integration (optional)

### Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project → Enable **Google Sheets API** and **Google Drive API**
3. Create a **Service Account** → Download the JSON key → rename it `credentials.json`
4. Place `credentials.json` in the same folder as `app.py`
5. Share your Google Sheet with the service account email

### Sheet format

Your sheet must have these columns (row 1 = headers):

| Name         | Number        | Message | Status |
|--------------|---------------|---------|--------|
| Priya Sharma | 919876543210  |         | pending |
| Rahul Mehta  | 918765432109  |         | sent    |

- **Number**: country code + number, no `+` or spaces
- **Status**: the bot writes `Sent` or `Failed` here automatically

### Import

In the dashboard → Contacts → **Google Sheets** button → enter your sheet name → click Import.

---

## Phone number format

Always use the full number with country code, no `+`, no spaces, no dashes.

| Country | Example |
|---------|---------|
| India   | `919876543210` (91 + number) |
| USA     | `12025550123` (1 + area code + number) |
| UK      | `447911123456` (44 + number without leading 0) |

---

## File structure

```
whatsapp-bot/
├── app.py              ← Flask backend (run this)
├── requirements.txt    ← Python dependencies
├── credentials.json    ← Google Sheets key (optional, add yourself)
├── README.md
└── templates/
    └── index.html      ← Web dashboard
```

---

## Notes

- WhatsApp Web must stay logged in. Don't close the Chrome window while sending.
- WhatsApp may occasionally show a "Phone number not on WhatsApp" error for invalid numbers — the bot marks those as Failed.
- Add a delay between messages if you're sending to many contacts to avoid being flagged.
- The `send_status` and contacts live in memory — they reset when you restart `app.py`. Use Google Sheets to persist data.
