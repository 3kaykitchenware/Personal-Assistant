import requests
import streamlit as st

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


