# Twiggy Genie

Twiggy Genie is a FastAPI, SQLAlchemy, Streamlit, MCP and JWT-based AI food ordering platform using the official India AI Open Round 2 dataset.

## Windows setup

```powershell
cd C:\Users\Admin\Twiggy_Genie
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

For Razorpay test payments, replace `RAZORPAY_KEY_ID` and
`RAZORPAY_KEY_SECRET` in `.env` with the **test-mode** credentials from your
Razorpay dashboard. Never use live keys for local testing or commit `.env`.
The app loads `.env` when starting both services. `TWIGGY_APP_URL` is the
address used in shareable group-order links; update it if the Streamlit app is
served at another URL.

For multilingual speech, configure `GOOGLE_TRANSLATE_API_KEY` with a Google
Cloud Translation API key. Speech transcription is translated to English for
Genie, and the reply is translated for spoken playback; the visible UI and
Genie reply remain English or Hinglish. Google Cloud Translation must support
the selected language. Voice transcripts and response text for spoken
playback are sent to Google Cloud Translation; microphone audio is processed
by the browser's speech-recognition provider. Browser speech recognition and
synthesis availability varies by browser and installed voices.

## Run

Terminal 1:

```powershell
cd C:\Users\Admin\Twiggy_Genie\backend
..\\venv\\Scripts\\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

Terminal 2:

```powershell
cd C:\Users\Admin\Twiggy_Genie\frontend
..\\venv\\Scripts\\python.exe -m streamlit run app.py --server.port 8501
```

Open `http://127.0.0.1:8501`. API documentation is at `http://127.0.0.1:8001/docs`.

## Ordering workflow

1. Sign in, discover a restaurant, and add menu items to your cart. The cart
   supports quantity changes and removal, and shows subtotal, delivery fee,
   and total.
2. Select **Review checkout**, enter the recipient name, phone, and delivery
   address, then confirm the summary.
3. Select **Continue to secure payment** and choose UPI or card in the
   Razorpay test checkout. The backend verifies Razorpay's signature and
   captured-payment status before creating the order and clearing the
   unchanged cart. A failed or dismissed payment leaves the cart available.
4. Find verified orders and their IDs under **Orders**.

The shared **Group order** tab creates a link guests can open to add dishes.
Only the organizer can merge the group cart into their own cart and pay.
**Smart suggestions** use the signed-in user's dietary restrictions, budget,
time of day, and (when Open-Meteo is reachable) current weather for their city.
The **AI Genie** supports English/Hinglish text and speech in English plus the
22 Scheduled Indian languages. Speech uses browser recognition/synthesis and
Google Cloud Translation; the visible UI and Genie reply remain English or
Hinglish. Browser and provider language availability varies, and microphone
permission is required.

The new checkout endpoints require Razorpay test credentials. Without them,
the existing restaurant discovery, cart, preview/order, login, and history
features remain available, but a paid checkout cannot be completed.

## Authentication

- `POST /api/auth/register`
- `POST /api/auth/login`
- `GET/PUT /api/profile`
- `POST /api/eval/token`

The eval endpoint accepts:

```json
{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}
```

## MCP

Remote MCP endpoint: `http://127.0.0.1:8001/mcp`

Send `Authorization: Bearer <token>` with all MCP requests. The server exposes:

1. `search_restaurants`
2. `get_menu`
3. `add_to_cart`
4. `view_cart`
5. `preview_order`
6. `place_order`
7. `track_order`
8. `cancel_order`

Orders require the exact unexpired confirmation ID returned by `preview_order`.

## Evaluation

With the API running:

```powershell
.\venv\Scripts\python.exe eval\run_evaluation.py
```

The script tests 25 official intents and writes `eval/evaluation_results.json`.
