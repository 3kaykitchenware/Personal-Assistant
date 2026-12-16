import copy
from urllib.parse import urlencode

import requests
import streamlit as st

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
                "postBody": urlencode({
                    "id_token": google_id_token,
                    "providerId": "google.com",
                }),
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
            "provider": "google",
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
