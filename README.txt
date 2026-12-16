PERSONAL ASSISTANT — REPAIRED MODULAR PROJECT

Files:
- app.py: Streamlit interface, sign-in gate and page navigation
- firebase_service.py: Firebase Authentication and Firestore storage
- ai_engine.py: OpenRouter, Gemini and Cloudflare AI routing
- daily_quota.py: Five-request daily quota Worker integration
- helpers.py: Session state, chat, document, speech and website helpers
- requirements.txt: Python dependencies

AUTHENTICATION REPAIR:
- Firebase Google exchange errors are raised to the sign-in gate rather than
  creating a second Reset button inside the Firebase service.
- The sign-in gate renders exactly one uniquely keyed Google Reset button.
- A failed Google-to-Firebase exchange is not retried on every Streamlit rerun.
- Reset signs out of the Streamlit Google identity session; the user can then
  start a fresh Google sign-in.
- Email sign-in and account registration remain available.
- Firebase user data and existing Firestore collections are not deleted.

DEPLOYMENT:
1. Keep the existing Streamlit Cloud Secrets unchanged.
2. Do not upload secrets.toml, API keys, Firebase credentials, Worker secrets,
   passwords or tokens to GitHub.
3. Upload all five .py files and requirements.txt into the same repository
   folder where the current app.py lives, replacing the corresponding files.
4. Keep the existing Firebase project, Firestore data and Cloudflare Worker.
5. Wait for Streamlit Cloud to restart, then test email sign-in and Google sign-in.
6. If Google reports a stale token, use the single Reset Google Sign-in button,
   then press Continue with Google to complete a fresh authentication.

NOTE:
The source code can prevent duplicate reset controls and repeated exchange
attempts, but a stale Google token can also depend on the Streamlit OIDC
session and Google/Firebase configuration. If a fresh Google sign-in still
produces a stale-token error, inspect Streamlit [auth] settings and Google
provider configuration rather than deleting Firebase data.
