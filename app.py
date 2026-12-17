import uuid
from datetime import datetime
from urllib.parse import urlparse

import streamlit as st
import streamlit.components.v1 as components

from ai_engine import route_ai_task
from firebase_service import (
    firebase_google_login,
    load_user_data,
    save_user_data,
    save_and_rerun,
    show_auth_screen,
)
from publishing_service import (
    github_connection_status,
    start_github_connection,
    publish_to_github_pages,
)
from helpers import (
    init_state,
    build_system_prompt,
    new_conversation,
    get_active_chat,
    speak_text,
    extract_document_text,
    generate_website_html,
    generate_website_plan,
)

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
div[role="radiogroup"] { gap:8px; flex-wrap:wrap; background:var(--secondary-background-color); border:1px solid color-mix(in srgb,var(--text-color) 15%,transparent); border-radius:15px; padding:9px 12px; }
div[role="radiogroup"] label { background:var(--background-color); color:var(--text-color); border-radius:10px; padding:8px 13px; }
div[role="radiogroup"] label:has(input:checked) { background:var(--primary-color); color:white; font-weight:700; }
</style>
""", unsafe_allow_html=True)


# -------------------- SESSION STATE --------------------

init_state()

# -------------------- SIGN-IN GATE --------------------
if not st.session_state.get("firebase_user"):
    # Streamlit's OIDC identity can outlive the short-lived ID token that
    # Firebase accepts. Exchange it once per active identity session.
    if getattr(st.user, "is_logged_in", False):
        exchange_error = st.session_state.get("_google_firebase_exchange_error")

        if not exchange_error:
            try:
                with st.spinner("Connecting your Google account to Firebase..."):
                    firebase_google_login()
                st.session_state.pop("_google_firebase_exchange_error", None)
                st.rerun()
            except Exception as exc:
                exchange_error = str(exc)
                st.session_state["_google_firebase_exchange_error"] = exchange_error

        if exchange_error:
            st.error(
                "Google sign-in could not be completed. "
                f"Details: {exchange_error}"
            )
            st.warning(
                "Your Google session token may have expired. "
                "Reset Google sign-in to start a fresh Google authentication."
            )
            if st.button(
                "🔄 Reset Google Sign-in",
                use_container_width=True,
                key="google_reset_from_signin_gate",
            ):
                st.session_state.pop("_google_firebase_exchange_error", None)
                try:
                    st.logout()
                except Exception as logout_exc:
                    st.error(f"Could not reset the Google session: {logout_exc}")
                    st.stop()
                st.rerun()

    show_auth_screen()
    st.stop()

if not st.session_state.get("_firebase_loaded"):
    try:
        with st.spinner("Loading your saved workspace..."):
            load_user_data()
    except Exception as exc:
        st.error(f"Could not load your saved workspace: {exc}")
        if st.button("Sign out", key="firebase_load_error_signout"):
            st.session_state.firebase_user = None
            st.session_state["_firebase_loaded"] = False
            st.rerun()
        st.stop()

save_notice = st.session_state.pop("_firebase_save_notice", None)
if save_notice:
    st.success(save_notice)

publishing_notice = st.query_params.get("publishing")
if publishing_notice:
    st.session_state.pop("github_authorization_url", None)
    if publishing_notice == "github_connected":
        st.success("GitHub authorization completed. Open Website Publishing to check the connection.")
    elif publishing_notice == "github_denied":
        st.warning("GitHub authorization was cancelled. You can connect again whenever you are ready.")
    else:
        st.warning("GitHub connection could not be completed. Please try again or check the publishing Worker setup.")
    del st.query_params["publishing"]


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

navigation_pages = [
    "Home", "AI Assistant", "Website Creator", "Website Publishing", "Website Manager",
    "Creative Studio", "My Projects", "Tools & Plugins",
    "Notes Sheets", "Payment", "Private Notes", "Settings", "About Us",
]

# Navigation changes from buttons must happen in callbacks, before the
# keyed radio widget is instantiated on the next Streamlit run.
def set_main_navigation(destination):
    st.session_state["main_navigation"] = destination

page = st.radio(
    "Open a section",
    navigation_pages,
    key="main_navigation",
    horizontal=True,
    label_visibility="collapsed",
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
            st.button(
                "Open AI Assistant",
                key="home_open_ai",
                use_container_width=True,
                on_click=set_main_navigation,
                args=("AI Assistant",),
            )
    with y:
        with st.container(border=True):
            st.subheader("🌐 Website Creator")
            st.write("Plan your website, review the design proposal, then generate and preview it.")
            st.button(
                "Open Website Creator",
                key="home_open_website",
                use_container_width=True,
                on_click=set_main_navigation,
                args=("Website Creator",),
            )


    st.button(
        "🚀 Open Website Publishing",
        key="home_open_publishing",
        use_container_width=True,
        on_click=set_main_navigation,
        args=("Website Publishing",),
    )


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
        '<p>Plan it together, review the proposal, then build and preview your website.</p></div>',
        unsafe_allow_html=True,
    )
    st.caption("Step 1: Describe your idea. Step 2: Review the plan. Step 3: Approve it to generate your website.")

    with st.form("website_builder"):
        name = st.text_input("Website name", placeholder="My Business")
        kind = st.selectbox(
            "Website category",
            ["Business Website", "Online Store", "Portfolio", "Blog",
             "Personal Website", "Educational Website"],
        )
        description = st.text_area(
            "Describe the website you want",
            placeholder="Explain what the website is for, who will use it, what it should show, and any important features.",
            height=130,
        )
        style = st.selectbox("Design style", ["Modern", "Professional", "Minimal", "Creative"])
        color = st.selectbox("Theme colour", ["Blue", "Teal", "Purple", "Dark"])
        plan_submit = st.form_submit_button("1. Create my website plan", use_container_width=True)

    if plan_submit:
        if name.strip() and description.strip():
            website = {
                "name": name.strip(), "type": kind,
                "description": description.strip(), "style": style, "color": color,
            }
            st.session_state.website_brief = website
            st.session_state.website_plan = None
            st.session_state.generated_website = None
            with st.spinner("Gemini is preparing your website plan..."):
                try:
                    st.session_state.website_plan = generate_website_plan(website)
                except Exception as exc:
                    st.error(f"I couldn't prepare the website plan: {exc}")
        else:
            st.warning("Please enter a website name and describe what you want it to do.")

    brief = st.session_state.get("website_brief")
    plan = st.session_state.get("website_plan")
    if brief and plan:
        st.divider()
        st.subheader("2. Review your website plan")
        st.markdown(plan)
        revision_request = st.text_area(
            "Want to change anything? Tell the AI what to revise.",
            key="website_revision_request",
            placeholder="For example: Add a product catalogue, make the colours warmer, and include a WhatsApp contact button.",
            height=100,
        )
        revise_col, approve_col = st.columns(2)
        with revise_col:
            if st.button("Revise my plan", use_container_width=True, key="revise_website_plan"):
                if revision_request.strip():
                    with st.spinner("Updating your website plan..."):
                        try:
                            st.session_state.website_plan = generate_website_plan(
                                brief, previous_plan=plan, revision_request=revision_request.strip()
                            )
                            st.session_state.generated_website = None
                            st.rerun()
                        except Exception as exc:
                            st.error(f"I couldn't revise the plan: {exc}")
                else:
                    st.warning("Describe the change you want before requesting a revision.")
        with approve_col:
            if st.button("3. Approve plan and build website", type="primary", use_container_width=True):
                with st.spinner("Gemini is building your website..."):
                    try:
                        website_to_build = dict(brief)
                        website_to_build["approved_plan"] = plan
                        generated = generate_website_html(website_to_build)
                        generated = generated.strip()
                        if generated.startswith("```"):
                            generated = generated.split("\n", 1)[-1]
                            if generated.endswith("```"):
                                generated = generated[:-3].strip()
                        if "<html" not in generated.lower() or "</html>" not in generated.lower():
                            raise RuntimeError("Gemini did not return a complete HTML document. Please try again.")
                        st.session_state.generated_website = {**website_to_build, "html": generated}
                        st.success("Your website has been generated. Review the preview below.")
                    except Exception as exc:
                        st.error(f"I couldn't build the website: {exc}")

    website = st.session_state.get("generated_website")
    if website and website.get("html"):
        html_code = website["html"]
        st.divider()
        st.subheader("4. Your website preview")
        st.caption("Review the preview. When you are ready, open Website Publishing to connect GitHub and publish your site.")
        components.html(html_code, height=680, scrolling=True)
        with st.expander("View generated HTML source"):
            st.code(html_code, language="html")
        st.download_button(
            "⬇️ Download website HTML",
            html_code,
            file_name="personal_assistant_website.html",
            mime="text/html",
            use_container_width=True,
        )
        st.button(
            "Continue to Website Publishing",
            key="creator_continue_to_publishing",
            use_container_width=True,
            on_click=set_main_navigation,
            args=("Website Publishing",),
        )


# -------------------- WEBSITE PUBLISHING --------------------
elif page == "Website Publishing":
    st.markdown(
        '<div class="hero"><h1>🚀 Website Publishing</h1>'
        '<p>Connect your hosting account and publish an approved website.</p></div>',
        unsafe_allow_html=True,
    )
    st.subheader("GitHub Pages")
    st.write(
        "The first publishing connection uses a dedicated GitHub App with limited repository permissions. "
        "Personal Assistant will create or update a public repository, add your website files, "
        "and enable GitHub Pages."
    )
    st.warning(
        "A published GitHub Pages website is public on the internet. Do not publish "
        "passwords, private notes, secret keys, customer records or other confidential information."
    )

    github_status = None
    try:
        with st.spinner("Checking your GitHub connection..."):
            github_status = github_connection_status()
    except Exception as exc:
        st.info(
            "The publishing service is not connected yet. The secure Worker must be deployed "
            "and its URL added to Streamlit Secrets before GitHub authorization can begin."
        )
        st.caption(f"Setup detail: {exc}")

    if github_status and github_status.get("connected"):
        st.success(f"GitHub connected: @{github_status.get('github_login', 'account')}")
        if st.button("Reconnect GitHub", key="reconnect_github_account", use_container_width=True):
            try:
                result = start_github_connection()
                st.session_state["github_authorization_url"] = result["authorization_url"]
            except Exception as exc:
                st.error(f"Could not start GitHub authorization: {exc}")
    elif github_status:
        st.info("GitHub is not connected to this Personal Assistant account yet.")
        if github_status.get("install_url"):
            st.link_button("1. Install the Personal Assistant GitHub App", github_status["install_url"], use_container_width=True)
            st.caption("Install the app on your GitHub account first, then return here to authorize it.")
        if st.button("2. Connect GitHub", key="connect_github_account", type="primary", use_container_width=True):
            try:
                result = start_github_connection()
                st.session_state["github_authorization_url"] = result["authorization_url"]
            except Exception as exc:
                st.error(f"Could not start GitHub authorization: {exc}")

    authorization_url = st.session_state.get("github_authorization_url")
    if authorization_url:
        st.link_button("Continue to GitHub to authorize", authorization_url, use_container_width=True)
        st.caption("After authorization, GitHub returns you to Personal Assistant. Then reopen this page to check the connection.")

    st.divider()
    st.subheader("Publish your approved website")
    website_to_publish = st.session_state.get("generated_website") or {}
    if not website_to_publish.get("html"):
        st.info("First create, review and approve a website in Website Creator. Your generated website will appear here ready to publish.")
    elif github_status and github_status.get("connected"):
        default_site_name = website_to_publish.get("name", "my-website")
        publish_name = st.text_input(
            "Website / repository name",
            value=default_site_name,
            help="Use a simple name. Personal Assistant converts it into a GitHub repository name.",
        )
        publish_description = st.text_area(
            "Short description (optional)",
            value=website_to_publish.get("description", ""),
            max_chars=300,
        )
        st.caption("The first release publishes a public static website using GitHub Pages. Custom domains and Cloudflare Pages are planned for the next publishing steps.")
        if st.button("🚀 Publish my website", key="publish_website_github", type="primary", use_container_width=True):
            if not publish_name.strip():
                st.warning("Enter a website name before publishing.")
            else:
                try:
                    with st.spinner("Publishing your website to GitHub Pages..."):
                        result = publish_to_github_pages(
                            publish_name.strip(),
                            website_to_publish["html"],
                            publish_description.strip(),
                        )
                    published_record = {
                        "id": str(uuid.uuid4()),
                        "name": publish_name.strip(),
                        "url": result["live_url"],
                        "platform": "GitHub Pages",
                        "notes": "Published from Personal Assistant Website Creator.",
                        "repository_url": result.get("repository_url", ""),
                        "published_at": datetime.utcnow().isoformat(),
                    }
                    st.session_state.managed_websites.append(published_record)
                    save_user_data(force=True)
                    st.session_state["last_published_website"] = result
                    st.success(result.get("message", "Your website has been sent to GitHub Pages."))
                except Exception as exc:
                    st.error(f"Website publishing failed: {exc}")

    last_published = st.session_state.get("last_published_website")
    if last_published:
        st.subheader("Latest publishing result")
        st.write(f"Repository: {last_published.get('repository', 'Created on GitHub')}")
        st.link_button("🌐 Visit published website", last_published["live_url"], use_container_width=True)
        if last_published.get("repository_url"):
            st.markdown(f"[Open the GitHub repository]({last_published['repository_url']})")

    st.divider()
    st.subheader("Coming next")
    st.write("- Cloudflare Pages direct deployment")
    st.write("- Netlify deployment")
    st.write("- Custom domain connection and verification")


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
        "- GitHub Pages publishing foundation (requires provider Worker setup)\n"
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
