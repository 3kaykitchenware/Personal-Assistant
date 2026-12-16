PERSONAL ASSISTANT — MODULAR PROJECT

Files:
- app.py: Streamlit interface and page navigation
- firebase_service.py: Firebase Authentication and Firestore storage
- ai_engine.py: OpenRouter, Gemini, Cloudflare AI routing
- daily_quota.py: Five-request daily quota Worker integration
- helpers.py: Session state, chat, document, speech and website helpers
- requirements.txt: Python dependencies

IMPORTANT:
1. Keep your existing Streamlit Cloud Secrets. Do not upload secrets.toml, API keys,
   Firebase credentials, Worker secrets, or passwords to GitHub.
2. Keep the existing Cloudflare Worker and Firebase project. This project only
   reorganises the Python application.
3. The existing Google sign-in flow is retained and its Firebase postBody is URL-encoded.
   If Google still reports an old/stale token, sign out of Google in the app, reset the
   Google sign-in session, then sign in again. Do not change Firebase data or delete users.
4. Upload all five .py files and requirements.txt into the same GitHub repository
   folder where the current app.py lives. Replace app.py with this new app.py.
5. Streamlit Cloud should install dependencies from requirements.txt and restart.
