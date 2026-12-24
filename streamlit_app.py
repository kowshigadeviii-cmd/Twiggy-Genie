import os
from pathlib import Path

import requests
import streamlit as st
import streamlit.components.v1 as components
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

API_URL = os.getenv("TWIGGY_API_URL", "https://twiggy-genie-3.onrender.com").rstrip("/")
APP_URL = os.getenv("TWIGGY_APP_URL", "http://127.0.0.1:8501").rstrip("/")
SPEECH_LANGUAGES = {
    "English": {"tag": "en-IN", "code": "en"},
    "Hinglish": {"tag": "hi-IN", "code": "hi"},
    "Assamese": {"tag": "as-IN", "code": "as"},
    "Bengali": {"tag": "bn-IN", "code": "bn"},
    "Bodo": {"tag": "brx-IN", "code": "brx"},
    "Dogri": {"tag": "doi-IN", "code": "doi"},
    "Gujarati": {"tag": "gu-IN", "code": "gu"},
    "Hindi": {"tag": "hi-IN", "code": "hi"},
    "Kannada": {"tag": "kn-IN", "code": "kn"},
    "Kashmiri": {"tag": "ks-IN", "code": "ks"},
    "Konkani": {"tag": "kok-IN", "code": "kok"},
    "Maithili": {"tag": "mai-IN", "code": "mai"},
    "Malayalam": {"tag": "ml-IN", "code": "ml"},
    "Manipuri": {"tag": "mni-IN", "code": "mni"},
    "Marathi": {"tag": "mr-IN", "code": "mr"},
    "Nepali": {"tag": "ne-NP", "code": "ne"},
    "Odia": {"tag": "or-IN", "code": "or"},
    "Punjabi": {"tag": "pa-IN", "code": "pa"},
    "Sanskrit": {"tag": "sa-IN", "code": "sa"},
    "Santali": {"tag": "sat-IN", "code": "sat"},
    "Sindhi": {"tag": "sd-IN", "code": "sd"},
    "Tamil": {"tag": "ta-IN", "code": "ta"},
    "Telugu": {"tag": "te-IN", "code": "te"},
    "Urdu": {"tag": "ur-IN", "code": "ur"},
}
INTERACTION = components.declare_component(
    "twiggy_interactions",
    path=str(Path(__file__).resolve().parent / "components" / "commerce"),
)

st.set_page_config(page_title="Twiggy Genie", page_icon="TG", layout="wide")
st.markdown("""
<style>
.stApp { background: #fffaf4; }
h1, h2, h3 { color: #e85d04; }
[data-testid="stSidebar"] { background: #1f2937; }
[data-testid="stSidebar"] * { color: #ffffff; }
.tg-card { background: white; border: 1px solid #eee3d4; border-radius: 16px; padding: 18px; }
</style>
""", unsafe_allow_html=True)

if "token" not in st.session_state:
    st.session_state.token = None

def headers():
    return {"Authorization": f"Bearer {st.session_state.token}"} if st.session_state.token else {}


def api(method, path, **kwargs):
    response = requests.request(method, f"{API_URL}{path}", headers=headers(), timeout=20, **kwargs)
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise RuntimeError(detail)
    return response.json()


def translate_text(text, source_language, target_language):
    result = api(
        "POST",
        "/api/genie/translate",
        json={
            "text": text,
            "source_language": source_language,
            "target_language": target_language,
        },
    )
    return result["translated_text"]


def show_dishes(dishes, key_prefix, group_token=None):
    columns = st.columns(3)
    for index, dish in enumerate(dishes):
        with columns[index % 3], st.container(border=True):
            st.write(f"**{dish['name']}**")
            st.write(f"₹{float(dish['price']):.2f} | Spice {dish.get('spice_level', '—')} | Rating {dish.get('rating', '—')}")
            add_label = "Add to cart" if language == "English" else "Cart mein add karein"
            if st.button(add_label, key=f"{key_prefix}_cart_{dish['id']}", disabled=not st.session_state.token):
                try:
                    api("POST", "/api/cart", json={"dish_id": str(dish["id"]), "quantity": 1})
                    st.success(f"{dish['name']} added to cart")
                except Exception as exc:
                    st.error(str(exc))
            if group_token:
                if st.button("Add to group order", key=f"{key_prefix}_group_{dish['id']}"):
                    try:
                        api(
                            "POST",
                            f"/api/group-orders/{group_token}/items",
                            json={"dish_id": str(dish["id"]), "quantity": 1, "added_by": "Guest"},
                        )
                        st.success(f"{dish['name']} added to the shared order")
                    except Exception as exc:
                        st.error(str(exc))


st.title("Twiggy Genie")
st.caption("AI-powered food discovery and safe ordering")

language = "English"
with st.sidebar:
    language = st.radio("Genie reply text", ["English", "Hinglish"], horizontal=True, key="language")
    speech_language = st.selectbox("Speech language / Bhasha", list(SPEECH_LANGUAGES), key="speech_language")
    st.header("Account")
    if st.session_state.token:
        st.success("Signed in")
        if st.button("Sign out"):
            st.session_state.token = None
            st.session_state.profile = None
            st.rerun()
    else:
        tab_login, tab_register, tab_eval = st.tabs(["Login", "Register", "Eval"])
        with tab_login:
            email = st.text_input("Email", key="login_email")
            password = st.text_input("Password", type="password", key="login_password")
            if st.button("Login"):
                try:
                    result = api("POST", "/api/auth/login", json={"email": email, "password": password})
                    st.session_state.token = result["token"]
                    st.session_state.profile = result["user"]
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
        with tab_register:
            name = st.text_input("Name")
            email = st.text_input("Email", key="reg_email")
            password = st.text_input("Password", type="password", key="reg_password")
            diet = st.selectbox("Diet", ["veg", "jain", "eggetarian", "nonveg"])
            city = st.text_input("City", "Bengaluru")
            budget = st.number_input("Budget", 100, 10000, 500)
            allergens = st.text_input("Allergens (comma-separated)", "")
            if st.button("Create account"):
                try:
                    result = api("POST", "/api/auth/register", json={
                        "name": name,
                        "email": email,
                        "password": password,
                        "diet": diet,
                        "city": city,
                        "budget": budget,
                        "allergens": [value.strip() for value in allergens.split(",") if value.strip()],
                    })
                    st.session_state.token = result["token"]
                    st.session_state.profile = result["user"]
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
        with tab_eval:
            if st.button("Create evaluation token"):
                try:
                    result = api("POST", "/api/eval/token", json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})
                    st.session_state.token = result["token"]
                    st.session_state.profile = {"name": "Evaluation user", "city": "Bengaluru", "address": ""}
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

group_token = st.query_params.get("group", "")
tab_labels = ["Discover", "AI Genie", "Cart", "Group order", "Orders"]
tabs = st.tabs(tab_labels)

with tabs[0]:
    st.subheader("Discover food")
    c1, c2, c3 = st.columns(3)
    with c1:
        city = st.text_input("City", "Bengaluru", key="discover_city")
    with c2:
        cuisine = st.text_input("Cuisine", key="discover_cuisine")
    with c3:
        max_price = st.number_input("Max dish price", 0, 5000, 500, key="discover_max_price")
    try:
        restaurants = api("GET", "/api/restaurants", params={"city": city, "cuisine": cuisine or None, "open_only": True})
        st.write(f"**{len(restaurants)} open restaurants**")
        cols = st.columns(3)
        for index, restaurant in enumerate(restaurants[:12]):
            with cols[index % 3], st.container(border=True):
                st.subheader(restaurant["name"])
                st.write(f"{restaurant['cuisine']} | {restaurant['city']}")
                st.write(f"Rating: {restaurant['rating']} | Price band: {restaurant['price_band']}")
                if st.button("View menu", key=f"menu_{restaurant['id']}"):
                    st.session_state.selected_restaurant = restaurant["id"]
        selected = st.session_state.get("selected_restaurant")
        if selected:
            dishes = api("GET", f"/api/restaurants/{selected}/menu", params={"max_price": max_price})
            st.subheader("Menu")
            show_dishes(dishes[:30], f"menu_{selected}", group_token if group_token else None)
    except Exception as exc:
        st.error(str(exc))

    st.divider()
    st.subheader("Smart suggestions")
    if st.button("Suggest for the time and weather", disabled=not st.session_state.token):
        try:
            st.session_state.smart_suggestions = api(
                "GET",
                "/api/recommendations/smart",
                params={"city": city},
            )
        except Exception as exc:
            st.error(str(exc))
    suggestions = st.session_state.get("smart_suggestions")
    if suggestions:
        st.write(f"Based on **{suggestions['time_period']}** in **{suggestions['city'] or 'your area'}** · weather: **{suggestions['weather']}**")
        if suggestions["weather_status"] != "current":
            st.info("Current weather could not be fetched; these suggestions use the time of day and your food preferences.")
        show_dishes(suggestions["recommendations"], "smart")

with tabs[1]:
    st.subheader("AI Genie")
    hinglish = language == "Hinglish"
    speech_config = SPEECH_LANGUAGES[speech_language]
    voice_event = INTERACTION(
        mode="voice",
        language_tag=speech_config["tag"],
        source_language=speech_config["code"],
        key="voice_input",
        default=None,
    )
    if (
        isinstance(voice_event, dict)
        and voice_event.get("type") == "voice"
        and voice_event.get("event_id") != st.session_state.get("last_voice_event_id")
    ):
        st.session_state.last_voice_event_id = voice_event["event_id"]
        st.session_state.genie_question = voice_event["text"]
        st.session_state.speech_source_language = voice_event.get("source_language", speech_config["code"])
        st.session_state.voice_pending = True
        st.rerun()

    question = st.text_input(
        "Aap kya khana chahenge?" if hinglish else "What would you like?",
        placeholder="Mujhe veg spicy food 300 ke andar chahiye" if hinglish else "Spicy vegetarian under ₹300, no peanuts",
        key="genie_question",
    )
    asked_genie = False
    if st.button("Ask Genie" if not hinglish else "Genie se poochhein") and question:
        if not st.session_state.token:
            st.warning("Sign in or create an evaluation token first.")
        else:
            try:
                prompt = question
                response_language = "hinglish" if hinglish else "english"
                if st.session_state.get("voice_pending"):
                    source_language = st.session_state.get("speech_source_language", "en")
                    if source_language != "en":
                        prompt = translate_text(prompt, source_language, "en")
                    response_language = "english"
                result = api("POST", "/api/genie/chat", json={
                    "text": prompt,
                    "language": response_language,
                })
                st.session_state.genie_result = result
                asked_genie = True
            except Exception as exc:
                st.error(str(exc))
    result = st.session_state.get("genie_result")
    if result:
        st.write(result["message"])
        if result.get("clarifying_question"):
            st.info(result["message"])
        if result.get("recommendations"):
            show_dishes(result["recommendations"][:10], "genie")
        if result.get("tool_trace"):
            with st.expander("Tool trace"):
                st.json(result["tool_trace"])
        spoken_text = result["message"]
        if result.get("recommendations"):
            spoken_items = result["recommendations"][:3]
            spoken_text += ". " + ". ".join(
                f"{item['name']}, {item['price']} rupees" for item in spoken_items
            )
        reply_language = "hi" if hinglish else "en"
        target_language = speech_config["code"]
        try:
            if reply_language != target_language:
                spoken_text = translate_text(spoken_text, reply_language, target_language)
            auto_speak = st.session_state.pop("voice_pending", False) if asked_genie else False
            INTERACTION(
                mode="speech",
                text=spoken_text,
                language_tag=speech_config["tag"],
                autoplay=auto_speak,
                key="speech_reply",
                default=None,
            )
        except Exception as exc:
            st.warning(f"Speech translation is unavailable: {exc}")

with tabs[2]:
    st.subheader("Your cart")
    payment = st.session_state.get("payment_data")
    if payment:
        payment_event = INTERACTION(
            mode="payment",
            payment=payment,
            api_url=API_URL,
            token=st.session_state.token,
            key=f"payment_{payment['payment_record_id']}",
            default=None,
        )
        if (
            isinstance(payment_event, dict)
            and payment_event.get("event_id") != st.session_state.get("last_payment_event_id")
        ):
            st.session_state.last_payment_event_id = payment_event["event_id"]
            if payment_event.get("type") == "payment_success":
                st.session_state.last_payment_order_id = payment_event["order_id"]
                st.session_state.payment_data = None
                st.session_state.preview = None
            elif payment_event.get("type") == "payment_failed":
                detail = payment_event.get("reason", "Payment was not completed")
                if not payment_event.get("recorded"):
                    detail += " (payment status could not be saved; contact support if you were charged)"
                st.session_state.payment_problem = detail
                st.session_state.payment_data = None
                st.session_state.preview = None

    if st.session_state.get("last_payment_order_id"):
        st.success(f"Payment verified. Your order ID is {st.session_state.pop('last_payment_order_id')}.")
    if not st.session_state.token:
        st.info("Sign in to manage a cart.")
    else:
        try:
            cart = api("GET", "/api/cart")
            if not cart["items"]:
                st.info("Your cart is empty.")
                st.session_state.preview = None
            else:
                for item in cart["items"]:
                    c1, c2, c3, c4, c5 = st.columns([3, 1, 1, 1, 1])
                    c1.write(f"**{item['name']}**")
                    c1.caption(f"₹{item['price']:.2f} each")
                    if c2.button("−", key=f"minus_{item['dish_id']}"):
                        api("PUT", f"/api/cart/{item['dish_id']}", json={"quantity": item["quantity"] - 1})
                        st.session_state.preview = None
                        st.session_state.payment_data = None
                        st.rerun()
                    c3.write(f"× {item['quantity']}")
                    if c4.button("+", key=f"plus_{item['dish_id']}"):
                        api("PUT", f"/api/cart/{item['dish_id']}", json={"quantity": item["quantity"] + 1})
                        st.session_state.preview = None
                        st.session_state.payment_data = None
                        st.rerun()
                    c5.write(f"₹{item['subtotal']:.2f}")
                    if st.button("Remove", key=f"remove_{item['dish_id']}"):
                        api("DELETE", f"/api/cart/{item['dish_id']}")
                        st.session_state.preview = None
                        st.session_state.payment_data = None
                        st.rerun()

                st.metric("Subtotal", f"₹{cart['subtotal']:.2f}")
                st.metric("Delivery fee", f"₹{cart['delivery_fee']:.2f}")
                st.metric("Total", f"₹{cart['total']:.2f}")
                if st.button("Review checkout"):
                    try:
                        st.session_state.preview = api("POST", "/api/orders/preview")
                        st.session_state.payment_data = None
                        st.session_state.payment_problem = None
                    except Exception as exc:
                        st.error(str(exc))

                preview = st.session_state.get("preview")
                if preview:
                    st.subheader("Order summary")
                    for item in preview["items"]:
                        st.write(f"{item['quantity']} × {item['name']} — ₹{item['subtotal']:.2f}")
                    st.write(f"Subtotal ₹{preview['subtotal']:.2f} + delivery ₹{preview['delivery_fee']:.2f}")
                    st.write(f"**Final payable: ₹{preview['total']:.2f}**")
                    if preview["requires_extra_confirmation"]:
                        st.warning("This order exceeds ₹2,000 and requires extra confirmation.")
                    with st.form("checkout_details"):
                        profile = st.session_state.get("profile") or {}
                        customer_name = st.text_input("Customer name", value=profile.get("name", ""))
                        contact_phone = st.text_input("Contact phone")
                        delivery_address = st.text_area("Delivery address", value=profile.get("address", ""))
                        confirmed = st.checkbox("I confirm this order and delivery address")
                        submit_payment = st.form_submit_button("Continue to secure payment")
                    if submit_payment:
                        if not confirmed:
                            st.error("Please confirm the order details before continuing.")
                        else:
                            try:
                                st.session_state.payment_data = api(
                                    "POST",
                                    "/api/payments/create",
                                    json={
                                        "confirmation_id": preview["confirmation_id"],
                                        "customer_name": customer_name,
                                        "contact_phone": contact_phone,
                                        "delivery_address": delivery_address,
                                    },
                                )
                                st.session_state.payment_problem = None
                                st.rerun()
                            except Exception as exc:
                                st.error(str(exc))
                if st.session_state.get("payment_problem"):
                    st.error(st.session_state.pop("payment_problem"))
        except Exception as exc:
            st.error(str(exc))

with tabs[3]:
    st.subheader("Group order")
    if group_token:
        try:
            group = api("GET", f"/api/group-orders/{group_token}")
            st.write(f"Shared order status: **{group['status']}**")
            if group["items"]:
                for item in group["items"]:
                    st.write(f"{item['quantity']} × {item['name']} — ₹{item['subtotal']:.2f} · added by {item['added_by']}")
                st.write(f"Subtotal ₹{group['subtotal']:.2f} · delivery ₹40.00")
                st.write(f"**Group total: ₹{group['total']:.2f}**")
            else:
                st.info("The shared cart is empty. Choose a restaurant and add dishes below.")
            if st.session_state.token:
                if st.button("Merge group items into my cart", disabled=group["status"] != "OPEN"):
                    try:
                        api("POST", f"/api/group-orders/{group_token}/merge")
                        st.success("Shared dishes added to your cart.")
                    except Exception as exc:
                        st.error(str(exc))
            group_city = st.text_input("Group restaurant city", value=(st.session_state.get("profile") or {}).get("city", "Bengaluru"))
            city_rows = api("GET", "/api/restaurants", params={"city": group_city, "open_only": True})
            if city_rows:
                group_restaurant = st.selectbox(
                    "Restaurant for group dishes",
                    city_rows,
                    format_func=lambda restaurant: restaurant["name"],
                    key="group_restaurant",
                )
                group_menu = api("GET", f"/api/restaurants/{group_restaurant['id']}/menu")
                show_dishes(group_menu[:30], f"group_menu_{group_restaurant['id']}", group_token)
        except Exception as exc:
            st.error(str(exc))
    else:
        st.write("Create a shareable cart so friends can add dishes. The organizer checks out and pays once.")
        if not st.session_state.token:
            st.info("Sign in to create a group order.")
        elif st.button("Create group order link"):
            try:
                group = api("POST", "/api/group-orders")
                st.session_state.group_link = f"{APP_URL}/?group={group['token']}"
            except Exception as exc:
                st.error(str(exc))
        if st.session_state.get("group_link"):
            st.success("Share this link with friends:")
            st.code(st.session_state.group_link)
            st.link_button("Open shared order", st.session_state.group_link)

with tabs[4]:
    st.subheader("Order history")
    if st.session_state.token:
        try:
            payments = api("GET", "/api/payments")
            if payments:
                st.subheader("Payment attempts")
                for payment in payments[:10]:
                    details = f"₹{payment['amount']:.2f} · {payment['status']}"
                    if payment.get("payment_method"):
                        details += f" · {payment['payment_method']}"
                    if payment.get("order_id"):
                        details += f" · Order {payment['order_id']}"
                    st.write(details)
                    if payment.get("failure_reason"):
                        st.caption(payment["failure_reason"])
            orders = api("GET", "/api/orders")
            if not orders:
                st.info("No orders yet.")
            for order in orders:
                with st.container(border=True):
                    st.write(f"**{order['order_id']}** — {order['status']}")
                    st.write(f"₹{order['total']:.2f} | ETA {order['eta_minutes']} minutes")
                    if order.get("items"):
                        st.caption(", ".join(f"{item['quantity']} × {item['name']}" for item in order["items"]))
                    if order.get("delivery_address"):
                        st.caption(f"Deliver to {order['customer_name']} · {order['contact_phone']} · {order['delivery_address']}")
                    if order["status"] in {"PLACED", "ACCEPTED"} and st.button("Cancel", key=f"cancel_{order['order_id']}"):
                        api("POST", f"/api/orders/{order['order_id']}/cancel")
                        st.rerun()
        except Exception as exc:
            st.error(str(exc))
    else:
        st.info("Sign in to view orders.")
