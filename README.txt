PERSONAL ASSISTANT — PHASE ONE MODULAR PROJECT

Files:
- app.py: Streamlit interface, sign-in gate, direct-tap page navigation and Website Creator workflow
- firebase_service.py: Firebase Authentication and Firestore storage
- ai_engine.py: OpenRouter, Gemini and Cloudflare AI routing
- daily_quota.py: Five-request daily quota Worker integration
- helpers.py: Session state, chat, document, speech, website proposal and website generation helpers
- requirements.txt: Python dependencies, including Streamlit authentication support


PHASE ONE — HOME NAVIGATION AND WEBSITE CREATOR:
- Replaced the keyboard-opening page selectbox with a direct-tap horizontal page selector.
- Added Home shortcuts to open AI Assistant and Website Creator.
- Website Creator now creates a website proposal before generating HTML.
- Users can review the proposal, request revisions, and approve it before generation.
- The approved plan guides the generated standalone HTML website.
- The generated website can be previewed and its HTML downloaded.
- Automated GitHub, Cloudflare Pages and Netlify publishing is not connected yet;
  those provider authorisations and deployment workflows belong to a later phase.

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
   Keep README.txt for the project notes.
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
