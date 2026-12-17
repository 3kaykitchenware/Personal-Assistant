"""Secure client for the Personal Assistant publishing Worker.

Provider credentials are never stored in Streamlit or Firestore. The Worker
validates the signed-in Firebase user and stores provider tokens encrypted.
"""

import requests
import streamlit as st

from firebase_service import firebase_refresh_token


def _worker_url():
    try:
        value = str(st.secrets["publishing"]["worker_url"]).strip().rstrip("/")
    except Exception as exc:
        raise RuntimeError(
            "Automatic publishing is not configured yet. The publishing Worker URL "
            "must be added to the [publishing] section of Streamlit Secrets."
        ) from exc
    if not value.startswith("https://"):
        raise RuntimeError("The publishing Worker URL must start with https://.")
    return value


def _request(method, path, payload=None, retry=True):
    user = st.session_state.get("firebase_user") or {}
    token = user.get("id_token")
    if not token:
        raise RuntimeError("Your Personal Assistant session has expired. Please sign in again.")

    try:
        response = requests.request(
            method,
            f"{_worker_url()}{path}",
            headers={"Authorization": f"Bearer {token}"},
            json=payload,
            timeout=45,
        )
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not reach the publishing service: {exc}") from exc

    if response.status_code == 401 and retry:
        firebase_refresh_token()
        return _request(method, path, payload, retry=False)

    try:
        data = response.json()
    except ValueError:
        data = {}
    if not response.ok or not data.get("success", False):
        message = data.get("error") or data.get("message") or f"Publishing service returned HTTP {response.status_code}."
        raise RuntimeError(str(message))
    return data


def github_connection_status():
    return _request("GET", "/api/github/status")


def start_github_connection():
    return _request("POST", "/api/github/connect")


def publish_to_github_pages(site_name, html, description=""):
    if not isinstance(html, str) or not html.strip():
        raise ValueError("There is no generated website HTML to publish.")
    if len(html.encode("utf-8")) > 900_000:
        raise ValueError("This website is too large for the first publishing release. Please reduce its size and try again.")
    return _request(
        "POST",
        "/api/github/publish",
        {"site_name": site_name, "html": html, "description": description},
    )
