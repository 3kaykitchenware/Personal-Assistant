import copy
import html
import json
import uuid
from datetime import datetime
from urllib.parse import urlencode, urlparse

import requests
import streamlit as st
import streamlit.components.v1 as components
from pypdf import PdfReader
from docx import Document
from google import genai

try:
    from streamlit_mic_recorder import speech_to_text
except ImportError:
    speech_to_text = None


st.set_page_config(page_title="Personal Assistant", page_icon="🤖", layout="wide")


st.markdown("""
<style>
.stApp { background: var(--background-color); color: var(--text-color); }
.block-container { max-width: 1280px; padding-top: 1.3rem; padding-bottom: 3rem; }
[data-testid="stSidebar"] { display: none; }
.top-brand { display:flex; align-items:center; gap:12px; padding:8px 2px 16px; }
.brand-mark { width:44px; height:44px; border-radius:14px; background:linear-gradient(135deg,#2563eb,#0f766e); display:flex; align-items:center; justify-content:center; color:white; font-size:23px; }
.brand-name { font-size:22px; font-weight:800; color:var(--text-color); line-height:1.1; }
.brand-sub { font-size:12px; color:var(--text-color); opacity:.75; margin-top:4px; }
.hero { padding:28px 30px; border-radius:20px; color:white; background:linear-gradient(120deg,#172554,#2563eb,#0f766e); margin:12px 0 22px; box-shadow:0 12px 30px rgba(37,99,235,.12); }
.hero h1,.hero p { color:white; }
.hero h1 { margin:0 0 8px; }
.hero p { margin:0; opacity:.92; }
div[data-testid="stMetric"] { background:var(--secondary-background-color); color:var(--text-color); padding:14px; border-radius:14px; border:1px solid color-mix(in srgb,var(--text-color) 15%,transparent); }
div[data-testid="stMetricLabel"],div[data-testid="stMetricValue"] { color:var(--text-color); }
div.stButton>button,div.stDownloadButton>button { border-radius:11px; font-weight:650; min-height:42px; }
div[role="radiogroup"] { gap:8px; background:var(--secondary-background-color); border:1px solid color-mix(in srgb,var(--text-color) 15%,transparent); border-radius:15px; padding:9px 12px; }
div[role="radiogroup"] label { background:var(--background-color); color:var(--text-color); border-radius:10px; padding:8px 13px; }
div[role="radiogroup"] label:has(input:checked) { background:var(--primary-color); color:white; font-weight:700; }
</style>
""", unsafe_allow_html=True)


# -------------------- SESSION STATE --------------------
def init_state():
    defaults = {
        "projects": [],
        "appearance": "Light",
        "conversations": [],
        "active_chat_id": None,
        "managed_websites": [],
        "notes": [],
        "private_notes": [],
        "generated_website": None,
        "ai_personality": "Professional and encouraging",
        "ai_response_style": "Balanced",
        "ai_custom_instructions": "",
        "ai_voice_enabled": True,
        "ai_speed": 1.0,
        "notes_ai_answer": "",
        "website_ai_answer": "",
        "creative_ai_answer": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


init_state()


# -------------------- FIREBASE AUTHENTICATION + FIRESTORE --------------------
FIREBASE_DATA_KEYS = {
    "projects": "projects",
    "conversations": "conversations",
    "managed_websites": "websites",
    "notes": "notes",
    "private_notes": "private_notes",
    "preferences": "preferences",
}


def firebase_config():
    try:
        cfg = st.secrets["firebase"]
        api_key = str(cfg["api_key"]).strip()
        project_id = str(cfg["project_id"]).strip()
        if not api_key or not project_id:
            raise ValueError("Firebase api_key and project_id are required.")
        return api_key, project_id
    except Exception as exc:
        raise RuntimeError(
            "Firebase settings are missing. Check the [firebase] section in "
            "Streamlit Secrets and make sure api_key and project_id are present."
        ) from exc


def firebase_auth_request(action, payload):
    api_key, _ = firebase_config()
    url = f"https://identitytoolkit.googleapis.com/v1/accounts:{action}?key={api_key}"
    response = requests.post(url, json=payload, timeout=30)
    try:
        data = response.json()
    except ValueError:
        data = {}
    if not response.ok:
        message = data.get("error", {}).get("message", "Authentication request failed.")
        friendly = {
            "EMAIL_EXISTS": "That email address is already registered. Please sign in instead.",
            "INVALID_EMAIL": "Please enter a valid email address.",
            "WEAK_PASSWORD": "Choose a stronger password with at least 6 characters.",
            "EMAIL_NOT_FOUND": "No account was found for that email address.",
            "INVALID_PASSWORD": "The password is incorrect.",
            "INVALID_LOGIN_CREDENTIALS": "The email or password is incorrect.",
            "USER_DISABLED": "This account has been disabled.",
            "TOO_MANY_ATTEMPTS_TRY_LATER": "Too many attempts. Please wait and try again later.",
            "OPERATION_NOT_ALLOWED": "Email/password sign-in is not enabled in Firebase Authentication.",
        }
        raise RuntimeError(friendly.get(message, message.replace("_", " ").capitalize()))
    return data


def firebase_register(email, password):
    data = firebase_auth_request("signUp", {
        "email": email.strip(), "password": password, "returnSecureToken": True
    })
    st.session_state.firebase_user = {
        "uid": data["localId"], "email": data.get("email", email.strip()),
        "id_token": data["idToken"], "refresh_token": data["refreshToken"],
    }
    load_user_data()


def firebase_login(email, password):
    data = firebase_auth_request("signInWithPassword", {
        "email": email.strip(), "password": password, "returnSecureToken": True
    })
    st.session_state.firebase_user = {
        "uid": data["localId"], "email": data.get("email", email.strip()),
        "id_token": data["idToken"], "refresh_token": data["refreshToken"],
    }
    load_user_data()




def firebase_google_login():
    """Exchange a Google OIDC ID token for a Firebase session."""

    try:
        # Get Google authentication tokens
        token_bundle = st.user.tokens

        try:
            token_bundle = dict(token_bundle)
        except Exception:
            token_bundle = {}

        # Get Google ID token
        google_id_token = token_bundle.get("id")

        if not google_id_token:
            raise RuntimeError(
                "Google did not provide an ID token. "
                'Check expose_tokens = ["id", "access"] '
                "in Streamlit Secrets."
            )

        # Exchange Google token with Firebase
        data = firebase_auth_request(
            "signInWithIdp",
            {
                "postBody": (
                    f"id_token={google_id_token}"
                    "&providerId=google.com"
                ),
                "requestUri": (
                    "https://personal-assistant-aroma.streamlit.app"
                ),
                "returnSecureToken": True,
                "returnIdpCredential": True,
            },
        )

        # Save Firebase user session
        st.session_state.firebase_user = {
            "uid": data["localId"],
            "email": data.get("email", ""),
            "id_token": data["idToken"],
            "refresh_token": data["refreshToken"],
        }

        # Load user's saved data
        load_user_data()

    except Exception as exc:
        st.error(
            f"Google sign-in could not be completed: {exc}"
        )

        if getattr(st.user, "is_logged_in", False):
            if st.button(
                "🔄 Reset Google Sign-in",
                use_container_width=True,
                key="reset_google_signin",
            ):
                st.logout()


show_auth_screen()


    try:
        token_bundle = dict(token_bundle)
    except Exception:
        token_bundle = {}

    google_id_token = token_bundle.get("id")

    if not google_id_token:
        raise RuntimeError(
            "Google did not provide an ID token. "
            "Check expose_tokens = [\"id\", \"access\"] in Streamlit Secrets."
        )

    # Check the Google identity token's expiry.
    try:
        claims = st.user.to_dict()
        issued_at = int(claims.get("iat", 0))
        expires_at = int(claims.get("exp", 0))
        now = int(datetime.now().timestamp())

        if not issued_at or not expires_at:
            raise RuntimeError("Google token expiry information is unavailable.")

        if issued_at > now + 60 or now >= expires_at:
            raise RuntimeError(
                "Your Google sign-in token has expired. "
                "Please reset Google sign-in and try again."
            )

    except (TypeError, ValueError) as exc:
        raise RuntimeError(
            "Could not validate the Google sign-in token."
        ) from exc

    post_body = {
        "id_token": google_id_token,
        "providerId": "google.com",
    }

    data = firebase_auth_request("signInWithIdp", {
        "postBody": urlencode(post_body),
        "requestUri": "https://personal-assistant-aroma.streamlit.app",
        "returnIdpCredential": True,
        "returnSecureToken": True,
    })

    st.session_state.firebase_user = {
        "uid": data["localId"],
        "email": data.get("email") or getattr(st.user, "email", "Google user"),
        "id_token": data["idToken"],
        "refresh_token": data["refreshToken"],
        "provider": "google",
    }

    load_user_data()



def firebase_refresh_token():
    user = st.session_state.get("firebase_user")
    if not user or not user.get("refresh_token"):
        raise RuntimeError("Your session has expired. Please sign in again.")
    api_key, _ = firebase_config()
    response = requests.post(
        f"https://securetoken.googleapis.com/v1/token?key={api_key}",
        data={"grant_type": "refresh_token", "refresh_token": user["refresh_token"]},
        timeout=30,
    )
    data = response.json()
    if not response.ok:
        st.session_state.firebase_user = None
        raise RuntimeError("Your session has expired. Please sign in again.")
    user["id_token"] = data["id_token"]
    user["refresh_token"] = data.get("refresh_token", user["refresh_token"])
    st.session_state.firebase_user = user


def firestore_document_url(collection_name):
    _, project_id = firebase_config()
    uid = st.session_state.firebase_user["uid"]
    return (
        "https://firestore.googleapis.com/v1/projects/" + project_id
        + "/databases/(default)/documents/users/" + uid
        + "/appData/" + collection_name
    )


def firestore_request(method, url, body=None, retry=True):
    user = st.session_state.get("firebase_user")
    if not user:
        raise RuntimeError("Please sign in to access your saved data.")
    response = requests.request(
        method, url, headers={"Authorization": f"Bearer {user['id_token']}"},
        json=body, timeout=30,
    )
    if response.status_code == 401 and retry:
        firebase_refresh_token()
        return firestore_request(method, url, body, retry=False)
    if response.status_code == 404 and method == "GET":
        return None
    if not response.ok:
        try:
            detail = response.json().get("error", {}).get("message", response.text)
        except Exception:
            detail = response.text
        raise RuntimeError(f"Firestore error: {detail}")
    return response.json() if response.content else {}


def firestore_decode_string(document):
    if not document:
        return None
    return document.get("fields", {}).get("data_json", {}).get("stringValue")


def firestore_load_collection(key, collection_name):
    document = firestore_request("GET", firestore_document_url(collection_name))
    raw = firestore_decode_string(document)
    if raw is None:
        return [] if key != "preferences" else {}
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return [] if key != "preferences" else {}


def load_user_data():
    for key, collection_name in FIREBASE_DATA_KEYS.items():
        st.session_state[key] = firestore_load_collection(key, collection_name)
    preferences = st.session_state.get("preferences", {})
    if isinstance(preferences, dict):
        for preference_key in (
            "appearance", "ai_personality", "ai_response_style",
            "ai_custom_instructions", "ai_voice_enabled", "ai_speed",
        ):
            if preference_key in preferences:
                st.session_state[preference_key] = preferences[preference_key]
    st.session_state._firebase_loaded = True
    st.session_state._firebase_last_saved = copy.deepcopy(current_user_payload())


def current_user_payload():
    return {
        "projects": st.session_state.get("projects", []),
        "conversations": st.session_state.get("conversations", []),
        "managed_websites": st.session_state.get("managed_websites", []),
        "notes": st.session_state.get("notes", []),
        "private_notes": st.session_state.get("private_notes", []),
        "preferences": {
            "appearance": st.session_state.get("appearance", "Light"),
            "ai_personality": st.session_state.get("ai_personality", "Professional and encouraging"),
            "ai_response_style": st.session_state.get("ai_response_style", "Balanced"),
            "ai_custom_instructions": st.session_state.get("ai_custom_instructions", ""),
            "ai_voice_enabled": st.session_state.get("ai_voice_enabled", True),
            "ai_speed": st.session_state.get("ai_speed", 1.0),
        },
    }


def save_user_data(force=False):
    """
    Save the signed-in user's workspace to Firestore and verify each write.
    Never silently report success when Firebase is not ready.
    """
    user = st.session_state.get("firebase_user")
    if not user:
        raise RuntimeError("You are not signed in. Please sign in again.")
    if not st.session_state.get("_firebase_loaded"):
        raise RuntimeError(
            "Your Firebase workspace has not finished loading. "
            "Please refresh the app and sign in again."
        )

    payload = current_user_payload()
    previous = copy.deepcopy(st.session_state.get("_firebase_last_saved", {}))
    saved_items = []

    for key, collection_name in FIREBASE_DATA_KEYS.items():
        if not force and payload.get(key) == previous.get(key):
            continue

        raw = json.dumps(payload[key], ensure_ascii=False, separators=(",", ":"))
        body = {"fields": {"data_json": {"stringValue": raw}}}
        document_url = firestore_document_url(collection_name)

        # Explicitly update the data_json field, then read it back to verify.
        write_url = document_url + "?updateMask.fieldPaths=data_json"
        firestore_request("PATCH", write_url, body)

        saved_document = firestore_request("GET", document_url)
        saved_raw = firestore_decode_string(saved_document)
        if saved_raw != raw:
            raise RuntimeError(
                f"Firebase accepted the write for '{collection_name}', "
                "but the verification read did not match. Please try again."
            )
        saved_items.append(collection_name)

    st.session_state._firebase_last_saved = copy.deepcopy(payload)
    return saved_items


def save_and_rerun():
    """Save workspace changes and return to the page where Save was pressed."""
    # Remember the selected page before Streamlit reruns the entire script.
    # Explicitly restore it before the navigation selectbox is created again.
    current_page = st.session_state.get("main_navigation", "Home")
    try:
        with st.spinner("Saving and verifying your changes in Firebase..."):
            saved_items = save_user_data()
        st.session_state["_firebase_save_notice"] = (
            "Your changes were saved and verified in your private Firebase account."
            if saved_items else
            "There were no new changes to save. Your workspace is up to date."
        )
        st.session_state["_return_to_page"] = current_page
    except Exception as exc:
        st.error(f"Firebase could not save your changes: {exc}")
        st.stop()
    st.rerun()


def show_auth_screen():
    st.markdown(
        '<div class="hero"><h1>🔐 Welcome to Personal Assistant</h1>'
        '<p>Sign in or create an account to keep your projects, notes and conversations safe in your own space.</p></div>',
        unsafe_allow_html=True,
    )
    if st.button("Continue with Google", use_container_width=True, key="google_sign_in"):
        try:
            st.login("google")
        except Exception as exc:
            st.error(
                "Google sign-in could not start. Check the [auth] and [auth.google] "
                f"settings in Streamlit Secrets. Details: {exc}"
            )
    st.caption("Google sign-in uses your Google account and then connects it to Firebase so your workspace stays in your Firebase account.")
    sign_in_tab, register_tab = st.tabs(["Sign in", "Create account"])
    with sign_in_tab:
        with st.form("firebase_sign_in_form"):
            email = st.text_input("Email address", key="login_email", autocomplete="email")
            password = st.text_input("Password", type="password", key="login_password", autocomplete="current-password")
            submitted = st.form_submit_button("Sign in", use_container_width=True)
        if submitted:
            if not email.strip() or not password:
                st.warning("Enter your email address and password.")
            else:
                try:
                    with st.spinner("Signing you in..."):
                        firebase_login(email, password)
                    st.success("You are signed in.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    with register_tab:
        with st.form("firebase_register_form"):
            new_email = st.text_input("Email address", key="register_email", autocomplete="email")
            new_password = st.text_input("Create password", type="password", key="register_password", autocomplete="new-password")
            confirm_password = st.text_input("Confirm password", type="password", key="register_confirm_password", autocomplete="new-password")
            submitted = st.form_submit_button("Create account", use_container_width=True)
        if submitted:
            if not new_email.strip() or not new_password:
                st.warning("Enter an email address and password.")
            elif len(new_password) < 6:
                st.warning("Your password must contain at least 6 characters.")
            elif new_password != confirm_password:
                st.warning("The passwords do not match.")
            else:
                try:
                    with st.spinner("Creating your account..."):
                        firebase_register(new_email, new_password)
                    st.success("Your account has been created and you are signed in.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    st.caption("Email/password sign-in is handled by Firebase Authentication. Your password is not stored by this app.")



# -------------------- AI PROVIDERS --------------------
def ask_openrouter(messages):
    """Main conversational assistant."""
    try:
        api_key = st.secrets["openrouter"]["api_key"]
        response = requests.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "https://personal-assistant.streamlit.app",
                "X-Title": "Personal Assistant",
            },
            json={"model": "openrouter/free", "messages": messages},
            timeout=90,
        )
        response.raise_for_status()
        result = response.json()
        choices = result.get("choices", [])
        if not choices:
            raise RuntimeError("OpenRouter returned no answer.")
        answer = choices[0].get("message", {}).get("content", "")
        if isinstance(answer, list):
            answer = "\n".join(
                part.get("text", "") for part in answer
                if isinstance(part, dict)
            )
        if not answer or not str(answer).strip():
            raise RuntimeError("OpenRouter returned an empty answer.")
        return str(answer).strip()
    except Exception as exc:
        raise RuntimeError(f"OpenRouter connection failed: {exc}") from exc


def ask_gemini(messages, image_bytes=None, image_mime_type=None):
    """Gemini specialist for website development and creative assistance."""
    try:
        api_key = st.secrets["gemini"]["api_key"]
        model = st.secrets["gemini"].get("model", "gemini-2.5-flash")
        client = genai.Client(api_key=api_key)

        system_instruction = ""
        contents = []
        for message in messages:
            role = message.get("role", "user")
            content = str(message.get("content", ""))
            if role == "system":
                system_instruction += content + "\n\n"
            else:
                contents.append({
                    "role": "model" if role == "assistant" else "user",
                    "parts": [{"text": content}],
                })

        if not contents:
            contents = [{"role": "user", "parts": [{"text": "Please help."}]}]

        # Optional image input is for image understanding/analysis.
        if image_bytes:
            contents[-1]["parts"].append({
                "inline_data": {
                    "mime_type": image_mime_type or "image/jpeg",
                    "data": image_bytes,
                }
            })

        response = client.models.generate_content(
            model=model,
            contents=contents,
            config={"system_instruction": system_instruction.strip()} if system_instruction.strip() else None,
        )
        answer = getattr(response, "text", None)
        if not answer or not answer.strip():
            raise RuntimeError("Gemini returned an empty answer.")
        return answer.strip()
    except Exception as exc:
        raise RuntimeError(f"Gemini connection failed: {exc}") from exc


def ask_cloudflare_ai(messages):
    """Cloudflare Worker is reserved for Notes Sheets AI."""
    try:
        worker_url = st.secrets["cloudflare"]["worker_url"]
        app_secret = st.secrets["cloudflare"]["app_secret"]
        response = requests.post(
            worker_url.rstrip("/") + "/chat",
            headers={
                "Content-Type": "application/json",
                "X-App-Secret": app_secret,
            },
            json={"messages": messages},
            timeout=90,
        )
        response.raise_for_status()
        result = response.json()
        if not result.get("success"):
            raise RuntimeError(result.get("error", "Cloudflare AI failed."))
        answer = result.get("answer", "")
        if not answer or not str(answer).strip():
            raise RuntimeError("Cloudflare returned an empty answer.")
        return str(answer).strip()
    except Exception as exc:
        raise RuntimeError(f"Cloudflare connection failed: {exc}") from exc



def route_ai_task(task, messages, image_bytes=None, image_mime_type=None):
    """
    Central AI router with daily quota enforcement.

    Main chat -> OpenRouter.
    Website and creative tasks -> Gemini.
    Notes Sheets -> Cloudflare.
    """
    task = task.lower().strip()

    routing = {
        "chat": "openrouter",
        "general": "openrouter",
        "website": "gemini",
        "website_manager": "gemini",
        "creative": "gemini",
        "image_analysis": "gemini",
        "video_assistance": "gemini",
        "notes": "cloudflare",
    }

    engine = routing.get(task)

    if engine is None:
        raise ValueError(f"Unknown AI task: {task}")

    # Reserve a request before contacting an AI provider.
    request_id, user_id = reserve_ai_request()

    try:
        if engine == "openrouter":
            answer = ask_openrouter(messages)

        elif engine == "gemini":
            answer = ask_gemini(
                messages,
                image_bytes,
                image_mime_type,
            )

        elif engine == "cloudflare":
            answer = ask_cloudflare_ai(messages)

        else:
            raise ValueError("Unknown AI provider.")

    except Exception:
        # Refund the reserved request if the AI provider fails.
        try:
            finish_ai_request(user_id, request_id, False)
        except Exception:
            pass

        raise

    # The AI returned an answer, so complete the reservation.
    try:
        finish_ai_request(user_id, request_id, True)
    except Exception:
        # Do not refund a request after an AI answer was delivered.
        # The reservation remains counted, which avoids accidental extra usage.
        st.warning(
            "Your AI answer was generated, but the quota service "
            "could not confirm the completion. This request may still "
            "count toward today's allowance."
        )

    return answer


# -------------------- DAILY AI QUOTA --------------------
FREE_DAILY_LIMIT = 5


def quota_request(payload):
    """Send a private server-to-server request to the quota Worker."""
    try:
        config = st.secrets["quota"]
        worker_url = str(config["worker_url"]).strip()
        app_secret = str(config["app_secret"]).strip()

        if not worker_url or not app_secret:
            raise ValueError("Quota Worker URL or secret is missing.")

        response = requests.post(
            worker_url.rstrip("/"),
            headers={
                "Content-Type": "application/json",
                "X-App-Secret": app_secret,
            },
            json=payload,
            timeout=25,
        )

        try:
            result = response.json()
        except ValueError:
            result = {}

        if not response.ok or not result.get("success"):
            message = result.get(
                "message",
                result.get("error", "The daily quota service could not complete the request.")
            )
            raise RuntimeError(message)

        return result

    except Exception as exc:
        raise RuntimeError(f"Daily AI quota error: {exc}") from exc


def reserve_ai_request():
    """Reserve one of the signed-in user's five daily AI requests."""
    user = st.session_state.get("firebase_user")

    if not user or not user.get("uid"):
        raise RuntimeError("Please sign in before using AI.")

    result = quota_request({
        "action": "reserve",
        "user_id": user["uid"],
    })

    st.session_state["ai_quota_remaining"] = result.get("remaining")
    return result["request_id"], user["uid"]


def finish_ai_request(user_id, request_id, succeeded):
    """Complete a successful request or refund a failed request."""
    return quota_request({
        "action": "finish",
        "user_id": user_id,
        "request_id": request_id,
        "success": succeeded,
    })


# -------------------- PROMPTS / CHAT HELPERS --------------------
def build_system_prompt(personality, response_style, custom_instructions, writer_mode):
    return f"""
You are Personal Assistant, a capable, professional, friendly and encouraging AI assistant.

APPLICATION KNOWLEDGE:
- Home: overview and shortcuts.
- AI Assistant: ask questions, dictate using the microphone, attach supported documents, and receive written or spoken answers.
- Website Creator: use Gemini to generate a custom HTML website draft, preview it and download it.
- Website Manager: save website addresses, open them, preview them, and ask Gemini to review or suggest improvements. Saving a link does not grant permission to edit or publish that website.
- Creative Studio: use Gemini for image understanding, creative prompts, design guidance and video-editing assistance. Actual image editing, image generation or video rendering requires a compatible media-generation service; do not claim it has happened unless such a service is connected.
- My Projects: organise project names and descriptions.
- Tools & Plugins: see integrations that are planned; do not claim they are connected unless confirmed.
- Notes Sheets: create and manage notes. Notes AI uses Cloudflare Workers AI.
- Settings: view AI connection and storage information.
- About Us: learn the purpose and current capabilities.
Chats, notes, projects and website links are saved to the signed-in user's private Firebase workspace.

RESPONSIBILITIES:
- Answer accurately and explain uncertainty honestly.
- Create polished writing, plans, proposals, reports and content.
- Help users organise projects and complete tasks step by step.
- Do not claim to access websites, files or accounts unless tools provide that access.
- Use conversation history supplied to you.

PERSONALITY: {personality}
RESPONSE STYLE: {response_style}
WRITING MODE: {writer_mode}
ADDITIONAL USER INSTRUCTIONS: {custom_instructions}
""".strip()


def new_conversation():
    chat = {
        "id": str(uuid.uuid4()),
        "title": "New Conversation",
        "messages": [],
        "updated": datetime.now().strftime("%d %b %Y, %H:%M"),
    }
    st.session_state.conversations.insert(0, chat)
    st.session_state.active_chat_id = chat["id"]


def get_active_chat():
    return next(
        (chat for chat in st.session_state.conversations
         if chat["id"] == st.session_state.active_chat_id),
        None,
    )


def speak_text(text_to_speak, speed=1.0):
    safe_text = json.dumps(str(text_to_speak))
    safe_speed = max(0.5, min(float(speed), 2.0))
    voice_html = """
    <div style="font-family:Arial">
      <button id="speak" style="background:#1d4ed8;color:white;border:0;border-radius:8px;padding:9px 14px;font-weight:600">🔊 Speak answer</button>
      <button id="stop" style="background:#e5e7eb;color:#111827;border:0;border-radius:8px;padding:9px 14px;margin-left:6px">■ Stop</button>
      <span id="status" style="font-size:12px;color:#64748b;margin-left:8px"></span>
    </div>
    <script>
    const phrase = __PHRASE__, rate = __RATE__;
    const status = document.getElementById("status");
    document.getElementById("speak").onclick = function() {
      if (!("speechSynthesis" in window)) {
        status.textContent = "Speech is not supported in this browser.";
        return;
      }
      window.speechSynthesis.cancel();
      const utterance = new SpeechSynthesisUtterance(phrase);
      utterance.rate = rate;
      utterance.lang = "en-US";
      utterance.onstart = function() { status.textContent = "Speaking…"; };
      utterance.onend = function() { status.textContent = "Finished."; };
      utterance.onerror = function() { status.textContent = "Speech playback failed."; };
      window.speechSynthesis.speak(utterance);
    };
    document.getElementById("stop").onclick = function() {
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
      status.textContent = "Stopped.";
    };
    </script>
    """
    components.html(
        voice_html.replace("__PHRASE__", safe_text).replace("__RATE__", str(safe_speed)),
        height=55,
    )


def extract_document_text(uploaded_file):
    if uploaded_file.name.lower().endswith(".pdf"):
        reader = PdfReader(uploaded_file)
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    if uploaded_file.name.lower().endswith(".docx"):
        doc = Document(uploaded_file)
        return "\n".join(paragraph.text for paragraph in doc.paragraphs)
    return uploaded_file.getvalue().decode("utf-8", errors="replace")


def generate_website_html(website):
    """Ask Gemini to create a complete standalone HTML document."""
    prompt = f"""
Create a complete, polished, responsive, standalone HTML5 website.
Return ONLY the HTML source code, beginning with <!DOCTYPE html>.
Include all CSS inside a style element. Do not use external libraries.
Use semantic HTML, accessible contrast, mobile responsiveness and attractive layout.
Website name: {website['name']}
Category: {website['type']}
Description: {website['description']}
Design style: {website['style']}
Main colour: {website['color']}
Include navigation, hero, about, services/features, contact section and footer.
Do not invent real contact details, customer reviews, addresses or claims.
For contact details, use clearly labelled editable placeholders.
"""
    return route_ai_task(
        "website",
        [{"role": "user", "content": prompt}],
    )


# -------------------- SIGN-IN GATE --------------------
if not st.session_state.get("firebase_user"):
    # After Google redirects back, exchange its OIDC token for a Firebase session.
    try:
        if getattr(st.user, "is_logged_in", False):
            with st.spinner("Connecting your Google account to Firebase..."):
                firebase_google_login()
            st.rerun()
    except Exception as exc:
        st.error(f"Google sign-in could not be completed: {exc}")
    show_auth_screen()
    st.stop()

if not st.session_state.get("_firebase_loaded"):
    try:
        with st.spinner("Loading your saved workspace..."):
            load_user_data()
    except Exception as exc:
        st.error(f"Could not load your saved workspace: {exc}")
        if st.button("Sign out"):
            st.session_state.firebase_user = None
            st.rerun()
        st.stop()

save_notice = st.session_state.pop("_firebase_save_notice", None)
if save_notice:
    st.success(save_notice)


# -------------------- INITIAL CHAT --------------------
if not st.session_state.conversations:
    new_conversation()
if get_active_chat() is None:
    new_conversation()

st.markdown(
    '<div class="top-brand"><div class="brand-mark">✦</div><div>'
    '<div class="brand-name">Personal Assistant</div>'
    '<div class="brand-sub">Your intelligent workspace</div></div></div>',
    unsafe_allow_html=True,
)

account_col, logout_col = st.columns([4, 1])
with account_col:
    signed_in_user = st.session_state.get("firebase_user", {})
    st.caption(f"Signed in as {signed_in_user.get('email', 'your account')}")
with logout_col:
    if st.button("Sign out", use_container_width=True):
        try:
            save_user_data()
        except Exception as exc:
            st.error(f"Could not save before signing out: {exc}")
            st.stop()
        signed_out_provider = st.session_state.get("firebase_user", {}).get("provider")
        st.session_state.firebase_user = None
        st.session_state._firebase_loaded = False
        st.session_state._firebase_last_saved = {}
        if signed_out_provider == "google":
            try:
                st.logout()
            except Exception:
                pass
        st.rerun()


# Restore the page after a save-triggered rerun, rather than defaulting to Home.
return_to_page = st.session_state.pop("_return_to_page", None)
if return_to_page:
    st.session_state["main_navigation"] = return_to_page

page = st.selectbox(
    "Where would you like to go?",
    [
        "Home", "AI Assistant", "Website Creator", "Website Manager",
        "Creative Studio", "My Projects", "Tools & Plugins",
        "Notes Sheets","Payment", "Private Notes", "Settings", "About Us",
    ],
    key="main_navigation",
)
st.divider()


# -------------------- HOME --------------------
if page == "Home":
    st.markdown(
        '<div class="hero"><h1>Welcome to Personal Assistant 👋</h1>'
        '<p>Think clearly, create confidently and organise your digital work.</p></div>',
        unsafe_allow_html=True,
    )
    a, b, c = st.columns(3)
    a.metric("Conversations", len(st.session_state.conversations))
    b.metric("Projects", len(st.session_state.projects))
    c.metric("Saved websites", len(st.session_state.managed_websites))
    x, y = st.columns(2)
    with x:
        with st.container(border=True):
            st.subheader("🤖 AI Assistant")
            st.write("Ask questions, dictate by voice, create content and get practical guidance.")
            st.info("Choose AI Assistant from the menu above to begin.")
    with y:
        with st.container(border=True):
            st.subheader("🌐 Website Creator")
            st.write("Use Gemini to generate a custom website draft and preview.")
            st.info("Choose Website Creator from the menu above to begin.")


# -------------------- MAIN AI ASSISTANT --------------------
elif page == "AI Assistant":
    st.markdown(
        '<div class="hero"><h1>🤖 AI Assistant</h1>'
        '<p>Ask, speak, or share a document. I will help you one step at a time.</p></div>',
        unsafe_allow_html=True,
    )
    active_chat = get_active_chat()

    with st.expander("📚 Chat history and preferences", expanded=False):
        if st.button("＋ Start a new chat", use_container_width=True):
            new_conversation()
            save_and_rerun()
        for item in st.session_state.conversations:
            label = ("● " if item["id"] == st.session_state.active_chat_id else "○ ")
            if st.button(label + item["title"][:40], key=f"chat_{item['id']}", use_container_width=True):
                st.session_state.active_chat_id = item["id"]
                save_and_rerun()
        st.selectbox(
            "AI personality",
            ["Professional and encouraging", "Friendly and helpful", "Creative and energetic",
             "Calm and supportive", "Direct and concise"],
            key="ai_personality",
        )
        st.selectbox(
            "Answer style", ["Short", "Balanced", "Detailed", "Step-by-step"],
            key="ai_response_style",
        )
        st.text_area("Extra instructions (optional)", key="ai_custom_instructions",
                     placeholder="For example: use simple English.")
        st.checkbox("Read AI answers aloud", key="ai_voice_enabled")
        st.slider("Speaking speed", 0.5, 2.0, step=0.1, key="ai_speed")

    writer_mode = st.selectbox(
        "What do you need help with?",
        ["General Assistant", "Professional Article", "Business Plan", "Email or Letter",
         "Website Content", "Social Media Content", "Proposal or Report", "Creative Ideas"],
    )

    if not active_chat["messages"]:
        st.markdown("### Welcome! What would you like to do?")
        st.caption("Type a question, use the microphone, or attach a PDF or Word document.")
        quick_cols = st.columns(2)
        quick_prompts = [
            "Show me how to use this application",
            "Help me write a professional email",
            "Help me plan a project",
            "Help me create a website",
        ]
        for idx, quick in enumerate(quick_prompts):
            if quick_cols[idx % 2].button(quick, key=f"quick_{idx}", use_container_width=True):
                st.session_state["queued_chat_prompt"] = quick
                save_and_rerun()

    for message in active_chat["messages"]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message["role"] == "assistant" and st.session_state.ai_voice_enabled:
                speak_text(message["content"], st.session_state.ai_speed)

    uploaded_file = st.file_uploader(
        "📎 Attach a document (PDF, DOCX or TXT)",
        type=["pdf", "docx", "txt"],
    )
    attached_text = ""
    if uploaded_file is not None:
        try:
            attached_text = extract_document_text(uploaded_file)
            st.success(f"Attached: {uploaded_file.name}")
            if not attached_text.strip():
                st.warning("No readable text was found. Scanned PDFs need OCR, which is not included yet.")
        except Exception as exc:
            st.error(f"I couldn't read that file: {exc}")

    voice_prompt = None
    if speech_to_text is not None:
        st.caption("🎙️ Voice input: tap the microphone, speak, then stop. Check the transcript before sending.")
        try:
            voice_prompt = speech_to_text(
                language="en",
                start_prompt="🎙️ Start speaking",
                stop_prompt="⏹️ Stop and transcribe",
                just_once=True,
                use_container_width=True,
                key="assistant_voice_input",
            )
            if voice_prompt:
                st.info("**Your voice transcript:** " + voice_prompt)
        except Exception as exc:
            st.warning(f"Microphone input could not start. Check browser microphone permission. Details: {exc}")
    else:
        st.warning("Voice input is unavailable. Check that streamlit-mic-recorder is in requirements.txt.")

    prompt = st.chat_input("Type your message here…")
    if not prompt:
        prompt = voice_prompt or st.session_state.pop("queued_chat_prompt", None)

    if prompt:
        user_content = prompt
        if attached_text.strip():
            user_content += f"\n\n[Attached document: {uploaded_file.name}]\n{attached_text[:25000]}"
        active_chat["messages"].append({"role": "user", "content": user_content})
        if active_chat["title"] == "New Conversation":
            active_chat["title"] = prompt[:36]

        system_prompt = build_system_prompt(
            st.session_state.ai_personality,
            st.session_state.ai_response_style,
            st.session_state.ai_custom_instructions,
            writer_mode,
        )
        provider_messages = [{"role": "system", "content": system_prompt}] + active_chat["messages"]

        with st.spinner("OpenRouter is preparing your answer…"):
            try:
                reply = route_ai_task("chat", provider_messages)
                active_chat["messages"].append({"role": "assistant", "content": reply})
            except Exception as exc:
                active_chat["messages"].append({
                    "role": "assistant",
                    "content": f"I couldn't generate a reply: {exc}",
                })
        active_chat["updated"] = datetime.now().strftime("%d %b %Y, %H:%M")
        save_and_rerun()


# -------------------- WEBSITE CREATOR --------------------
elif page == "Website Creator":
    st.markdown(
        '<div class="hero"><h1>🌐 Website Creator</h1>'
        '<p>Gemini creates a custom responsive website draft for your idea.</p></div>',
        unsafe_allow_html=True,
    )
    with st.form("website_builder"):
        name = st.text_input("Website name", placeholder="My Business")
        kind = st.selectbox(
            "Website category",
            ["Business Website", "Online Store", "Portfolio", "Blog",
             "Personal Website", "Educational Website"],
        )
        description = st.text_area("Describe the website", placeholder="What does the business or website offer?")
        style = st.selectbox("Design style", ["Modern", "Professional", "Minimal", "Creative"])
        color = st.selectbox("Theme colour", ["Blue", "Teal", "Purple", "Dark"])
        generate = st.form_submit_button("✨ Generate website with Gemini", use_container_width=True)

    if generate:
        if name.strip() and description.strip():
            website = {
                "name": name.strip(),
                "type": kind,
                "description": description.strip(),
                "style": style,
                "color": color,
            }
            st.session_state.generated_website = website
            with st.spinner("Gemini is designing and writing your website..."):
                try:
                    generated = generate_website_html(website)
                    # Remove common Markdown code fences if the model adds them.
                    generated = generated.strip()
                    if generated.startswith("```"):
                        generated = generated.split("\n", 1)[-1]
                        if generated.endswith("```"):
                            generated = generated[:-3].strip()
                    if "<html" not in generated.lower() or "</html>" not in generated.lower():
                        raise RuntimeError("Gemini did not return a complete HTML document. Please try again.")
                    st.session_state.generated_website["html"] = generated
                except Exception as exc:
                    st.error(str(exc))
        else:
            st.warning("Please enter a website name and description.")

    website = st.session_state.generated_website
    if website and website.get("html"):
        html_code = website["html"]
        st.divider()
        st.subheader("👁️ Full website preview")
        st.caption("Scroll inside the preview area to view the complete page.")
        components.html(html_code, height=680, scrolling=True)
        with st.expander("View generated HTML"):
            st.code(html_code, language="html")
        st.download_button(
            "⬇️ Download website HTML",
            html_code,
            file_name="personal_assistant_website.html",
            mime="text/html",
            use_container_width=True,
        )


# -------------------- WEBSITE MANAGER --------------------
elif page == "Website Manager":
    st.markdown(
        '<div class="hero"><h1>🛠️ Website Manager</h1>'
        '<p>Organise website links and use Gemini for review and improvement suggestions.</p></div>',
        unsafe_allow_html=True,
    )
    st.info("Saving a link does not grant permission to edit or publish that website. Some sites block embedded previews.")
    with st.form("add_website_form"):
        website_name = st.text_input("Website name")
        website_url = st.text_input("Website URL", placeholder="https://example.com")
        platform = st.selectbox("Platform", ["GitHub Pages", "WordPress", "Streamlit", "Other"])
        website_notes = st.text_area("Notes")
        save = st.form_submit_button("Save website")
        if save:
            parsed = urlparse(website_url.strip())
            if website_name.strip() and parsed.scheme in ("http", "https") and parsed.netloc:
                st.session_state.managed_websites.append({
                    "name": website_name.strip(),
                    "url": website_url.strip(),
                    "platform": platform,
                    "notes": website_notes.strip(),
                })
                st.info("Saving website to your Firebase account...")
                save_and_rerun()
            else:
                st.warning("Enter a website name and a complete http:// or https:// address.")

    st.divider()
    if not st.session_state.managed_websites:
        st.info("No websites saved yet.")

    for i, site in enumerate(st.session_state.managed_websites):
        with st.expander(f"{i + 1}. {site['name']}"):
            st.write("**Address:**", site["url"])
            st.write("**Platform:**", site["platform"])
            st.write("**Notes:**", site["notes"] or "No notes added.")
            st.markdown(f"[Open website in a new tab]({site['url']})")
            if st.button("Show embedded preview", key=f"show_preview_{i}"):
                st.session_state[f"preview_{i}"] = True
            if st.session_state.get(f"preview_{i}", False):
                st.caption("If blank, this website may prevent embedding.")
                components.iframe(site["url"], height=420, scrolling=True)

            review_prompt = st.text_area(
                "Ask Gemini to review this website (describe what you want reviewed, or paste page text)",
                key=f"review_prompt_{i}",
                placeholder="For example: Review this website text for clarity and suggest improvements.",
            )
            if st.button("✨ Ask Gemini for website advice", key=f"gemini_review_{i}"):
                if review_prompt.strip():
                    with st.spinner("Gemini is reviewing your request..."):
                        try:
                            answer = route_ai_task(
                                "website_manager",
                                [{"role": "user", "content": (
                                    f"Website name: {site['name']}\n"
                                    f"Website URL: {site['url']}\n"
                                    f"Platform: {site['platform']}\n"
                                    f"User request and supplied website information:\n{review_prompt}\n\n"
                                    "Give practical recommendations. Do not claim you visited the live website."
                                )}],
                            )
                            st.session_state[f"gemini_review_answer_{i}"] = answer
                        except Exception as exc:
                            st.error(str(exc))
                else:
                    st.warning("Enter the website information or your review request first.")
            if st.session_state.get(f"gemini_review_answer_{i}"):
                st.markdown(st.session_state[f"gemini_review_answer_{i}"])

            with st.form(f"edit_website_{i}"):
                edited_name = st.text_input("Edit name", value=site["name"])
                edited_url = st.text_input("Edit URL", value=site["url"])
                platforms = ["GitHub Pages", "WordPress", "Streamlit", "Other"]
                edited_platform = st.selectbox("Edit platform", platforms, index=platforms.index(site["platform"]))
                edited_notes = st.text_area("Edit notes", value=site["notes"])
                update = st.form_submit_button("Update details")
                if update:
                    parsed = urlparse(edited_url.strip())
                    if edited_name.strip() and parsed.scheme in ("http", "https") and parsed.netloc:
                        st.session_state.managed_websites[i] = {
                            "name": edited_name.strip(),
                            "url": edited_url.strip(),
                            "platform": edited_platform,
                            "notes": edited_notes.strip(),
                        }
                        save_and_rerun()
                    else:
                        st.warning("Enter a valid name and URL.")
            if st.button("Delete website", key=f"delete_website_{i}"):
                st.session_state.managed_websites.pop(i)
                save_and_rerun()


# -------------------- CREATIVE STUDIO --------------------
elif page == "Creative Studio":
    st.markdown(
        '<div class="hero"><h1>🎨 Creative Studio</h1>'
        '<p>Use Gemini for image understanding, creative direction and video-editing assistance.</p></div>',
        unsafe_allow_html=True,
    )
    st.info(
        "Gemini can help analyse an uploaded image, write image-editing instructions, "
        "create design prompts and plan video edits. Actual image modification, image generation "
        "or video rendering needs a compatible media-generation service connected separately."
    )
    creative_task = st.selectbox(
        "Choose a creative task",
        ["Image analysis and editing instructions", "Image-generation prompt",
         "Video editing plan", "Video-generation prompt", "Creative design advice"],
    )
    creative_prompt = st.text_area(
        "Describe what you want to create or edit",
        placeholder="Describe the image, video, style, changes or result you want.",
    )
    creative_image = st.file_uploader(
        "Optional: upload an image for Gemini to analyse",
        type=["png", "jpg", "jpeg", "webp"],
        key="creative_image_upload",
    )
    if st.button("✨ Ask Gemini", use_container_width=True):
        if creative_prompt.strip():
            instruction = (
                f"Creative task: {creative_task}\n"
                f"User request: {creative_prompt}\n\n"
                "Provide a useful, detailed result. If this requires actual image editing, "
                "image generation or video rendering, clearly distinguish instructions or prompts "
                "from a completed edit. Do not claim to have modified or rendered media."
            )
            try:
                image_bytes = creative_image.getvalue() if creative_image else None
                mime_type = creative_image.type if creative_image else None
                with st.spinner("Gemini is working on your creative request..."):
                    answer = route_ai_task(
                        "creative",
                        [{"role": "user", "content": instruction}],
                        image_bytes=image_bytes,
                        image_mime_type=mime_type,
                    )
                st.session_state.creative_ai_answer = answer
            except Exception as exc:
                st.error(str(exc))
        else:
            st.warning("Please describe the creative task.")
    if st.session_state.creative_ai_answer:
        st.subheader("Gemini response")
        st.markdown(st.session_state.creative_ai_answer)
        st.download_button(
            "⬇️ Download response",
            st.session_state.creative_ai_answer,
            file_name="creative_studio_response.txt",
            mime="text/plain",
        )


# -------------------- MY PROJECTS --------------------
elif page == "My Projects":
    st.markdown(
        '<div class="hero"><h1>📁 My Projects</h1>'
        '<p>Capture ideas and keep project details together.</p></div>',
        unsafe_allow_html=True,
    )
    with st.form("add_project_form"):
        project_name = st.text_input("Project name")
        project_description = st.text_area("Project description")
        create = st.form_submit_button("Save project")
        if create:
            if project_name.strip():
                st.session_state.projects.append({
                    "name": project_name.strip(),
                    "description": project_description.strip(),
                })
                st.info("Saving project to your Firebase account...")
                save_and_rerun()
            else:
                st.warning("Please enter a project name.")
    for i, project in enumerate(st.session_state.projects):
        with st.expander(project["name"]):
            st.write(project["description"] or "No description.")
            with st.form(f"edit_project_{i}"):
                new_name = st.text_input("Project name", value=project["name"])
                new_description = st.text_area("Description", value=project["description"])
                update = st.form_submit_button("Update project")
                if update:
                    if new_name.strip():
                        st.session_state.projects[i] = {
                            "name": new_name.strip(),
                            "description": new_description.strip(),
                        }
                        save_and_rerun()
                    else:
                        st.warning("Project name cannot be empty.")
            if st.button("Delete project", key=f"delete_project_{i}"):
                st.session_state.projects.pop(i)
                save_and_rerun()


# -------------------- TOOLS & PLUGINS --------------------
elif page == "Tools & Plugins":
    st.markdown(
        '<div class="hero"><h1>🧩 Tools & Plugins</h1>'
        '<p>Explore integrations for your assistant.</p></div>',
        unsafe_allow_html=True,
    )
    st.info("Some integrations are planned and are not active connections yet.")
    categories = {
        "AI Engines": [
            "OpenRouter — Main Assistant",
            "Google Gemini — Website and Creative Specialist",
            "Cloudflare Workers AI — Notes Sheets",
        ],
        "Website Tools": ["Website Creator", "Website Manager", "Website Analytics"],
        "Creative Tools": ["Image analysis", "Image editing service (future connection)", "Video editing/rendering service (future connection)"],
        "Productivity": ["Notes Manager", "Task Manager", "Project Organiser"],
        "External Integrations": ["Google Services", "WhatsApp", "Other applications"],
    }
    for title, items in categories.items():
        with st.expander(title):
            for item in items:
                st.write(f"• {item}")


# -------------------- NOTES SHEETS --------------------
elif page == "Notes Sheets":
    st.markdown(
        '<div class="hero"><h1>📝 Notes Sheets</h1>'
        '<p>Keep ideas, reminders and useful information together.</p></div>',
        unsafe_allow_html=True,
    )
    st.subheader("✨ Notes AI Assistant")
    st.write("Cloudflare Workers AI helps develop ideas, summarise notes and improve writing.")
    notes_prompt = st.text_area(
        "What would you like Notes AI to do?",
        placeholder="For example: Help me organise my business ideas.",
    )
    if st.button("✨ Ask Notes AI", use_container_width=True):
        if notes_prompt.strip():
            with st.spinner("Notes AI is thinking..."):
                try:
                    answer = route_ai_task(
                        "notes",
                        [
                            {
                                "role": "system",
                                "content": (
                                    "You are Personal Assistant Notes AI. Help users organise notes, "
                                    "develop ideas, summarise information and write clearly. "
                                    "Use helpful headings and practical steps."
                                ),
                            },
                            {"role": "user", "content": notes_prompt},
                        ],
                    )
                    st.session_state.notes_ai_answer = answer
                except Exception as exc:
                    st.error(str(exc))
        else:
            st.warning("Please enter a task for Notes AI.")
    if st.session_state.notes_ai_answer:
        st.markdown("### Notes AI Response")
        st.markdown(st.session_state.notes_ai_answer)
        st.download_button(
            "⬇️ Download AI response",
            st.session_state.notes_ai_answer,
            file_name="notes_ai_response.txt",
            mime="text/plain",
            use_container_width=True,
        )

    st.divider()
    with st.form("create_note_form"):
        title = st.text_input("Note title")
        content = st.text_area("Your note")
        save = st.form_submit_button("Save note")
        if save:
            if title.strip() and content.strip():
                st.session_state.notes.append({
                    "title": title.strip(),
                    "content": content.strip(),
                })
                st.info("Saving note to your Firebase account...")
                save_and_rerun()
            else:
                st.warning("Enter both a title and note.")
    for i, note in enumerate(st.session_state.notes):
        with st.expander(note["title"]):
            st.write(note["content"])
            with st.form(f"edit_note_{i}"):
                edited_title = st.text_input("Title", value=note["title"])
                edited_content = st.text_area("Content", value=note["content"])
                update = st.form_submit_button("Update note")
                if update:
                    if edited_title.strip() and edited_content.strip():
                        st.session_state.notes[i] = {
                            "title": edited_title.strip(),
                            "content": edited_content.strip(),
                        }
                        save_and_rerun()
                    else:
                        st.warning("Title and content cannot be empty.")
            if st.button("Delete note", key=f"delete_note_{i}"):
                st.session_state.notes.pop(i)
                save_and_rerun()


# -------------------- PAYMENT PREVIEW --------------------
elif page == "Payment":
    st.markdown(
        '<div class="hero"><h1>💳 Plans and Payment</h1>'
        '<p>See the planned Personal Assistant subscription. Payments are not open yet.</p></div>',
        unsafe_allow_html=True,
    )
    st.subheader("Free plan")
    st.write("The planned free allowance is 5 AI requests per user each day, resetting at 00:00 UTC.")
    st.caption("The secure daily-usage enforcement is not activated in this build yet, so this screen does not claim to enforce that limit.")
    st.divider()
    st.subheader("Personal Assistant Premium")
    st.metric("Planned subscription", "$1 / 7 days")
    st.write("Premium access is intended to unlock Website Creator and Private Notes, along with the paid features described in the app.")
    st.warning(
        "Payment is currently unavailable. You can view the plan, but you cannot make a payment or activate a paid subscription yet."
    )
    st.button("Payment unavailable — coming soon", disabled=True, use_container_width=True)
    st.info(
        "No card, Mobile Money or bank details are collected here. Premium access will only be enabled after "
        "a payment provider is connected and a successful payment is securely verified."
    )

# -------------------- PRIVATE NOTES --------------------
elif page == "Private Notes":
    st.markdown(
        '<div class="hero"><h1>🔒 Private Notes</h1>'
        '<p>Your personal space for confidential notes and ideas.</p></div>',
        unsafe_allow_html=True,
    )

    # Payment is not connected yet.
    # Access remains locked until a successful payment
    # can be securely verified by the application.
    premium_access = False

    if not premium_access:
        st.warning(
            "Private Notes is a Premium feature. "
            "The planned subscription is $1 for 7 days."
        )
        st.info(
            "Payments are not enabled yet. Your private notes "
            "will become available after secure payment verification."
        )
        st.button(
            "Private Notes locked — coming soon",
            disabled=True,
            use_container_width=True,
        )

    else:
        st.subheader("Create a private note")

        with st.form("create_private_note_form"):
            private_title = st.text_input("Note title")
            private_content = st.text_area(
                "Write your private note here",
                height=200,
            )
            save_private = st.form_submit_button("Save private note")

            if save_private:
                if private_title.strip() and private_content.strip():
                    st.session_state.private_notes.append({
                        "id": str(uuid.uuid4()),
                        "title": private_title.strip(),
                        "content": private_content.strip(),
                        "created": datetime.utcnow().isoformat(),
                    })
                    save_and_rerun()
                else:
                    st.warning("Enter both a title and note.")

        st.divider()
        st.subheader("Your private notes")

        for i, note in enumerate(st.session_state.private_notes):
            with st.expander(note["title"]):
                st.write(note["content"])

                with st.form(f"edit_private_note_{i}"):
                    edited_title = st.text_input(
                        "Edit title",
                        value=note["title"],
                    )
                    edited_content = st.text_area(
                        "Edit note",
                        value=note["content"],
                    )
                    update_private = st.form_submit_button(
                        "Update private note"
                    )

                    if update_private:
                        if edited_title.strip() and edited_content.strip():
                            st.session_state.private_notes[i]["title"] = edited_title.strip()
                            st.session_state.private_notes[i]["content"] = edited_content.strip()
                            save_and_rerun()
                        else:
                            st.warning("Title and note cannot be empty.")

                if st.button(
                    "Delete private note",
                    key=f"delete_private_note_{i}",
                ):
                    st.session_state.private_notes.pop(i)
                    save_and_rerun()


# -------------------- SETTINGS --------------------
elif page == "Settings":
    st.markdown(
        '<div class="hero"><h1>⚙️ Settings</h1>'
        '<p>Manage your preferences and app information.</p></div>',
        unsafe_allow_html=True,
    )
    st.selectbox("Preferred appearance", ["Light", "Dark"], key="appearance")
    st.caption("The appearance preference is stored for this session; a full theme switch is a future improvement.")
    st.subheader("AI engine assignments")
    st.write("- Main AI Assistant: OpenRouter")
    st.write("- Website Creator and Website Manager assistance: Google Gemini")
    st.write("- Creative Studio assistance and image understanding: Google Gemini")
    st.write("- Notes Sheets AI: Cloudflare Workers AI")
    st.caption("Actual image editing/generation and video rendering require a compatible media service connection.")
    st.subheader("Data storage")
    st.info("Your app is connected to Firebase. Each save is checked against Firestore before the app confirms it.")
    st.caption("Each account uses its own Firestore user path. Email/password and Google sign-in both connect to Firebase Authentication.")


# -------------------- ABOUT --------------------
elif page == "About Us":
    st.markdown(
        '<div class="hero"><h1>About Personal Assistant</h1>'
        '<p>A digital workspace for ideas, content, websites and productivity.</p></div>',
        unsafe_allow_html=True,
    )
    st.subheader("Our mission")
    st.write(
        "To make digital work easier by bringing AI assistance, content creation, "
        "website planning, projects and notes into one accessible workspace."
    )
    st.subheader("Current capabilities")
    st.markdown(
        "- Main AI chat powered by OpenRouter\n"
        "- Gemini-powered website generation and website-development guidance\n"
        "- Gemini creative assistance and image understanding\n"
        "- Cloudflare Workers AI for Notes Sheets\n"
        "- Voice input using the microphone and spoken AI replies\n"
        "- PDF, DOCX and TXT text extraction\n"
        "- Website preview and HTML download\n"
        "- Website link organisation, projects and notes\n"
        "- Payment plan preview (checkout is disabled until a provider is connected)"
    )
    st.caption(
        "Live website editing, image generation/editing and video rendering "
        "require additional authorised integrations."
    )


# Save changed workspace data to the signed-in user's Firestore documents.
try:
    save_user_data()
except Exception as exc:
    st.error(f"Your workspace could not be saved to Firebase: {exc}")
