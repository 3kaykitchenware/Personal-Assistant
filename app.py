import html
import json
import uuid
from datetime import datetime
from urllib.parse import urlparse

import requests
import streamlit as st
import streamlit.components.v1 as components
from pypdf import PdfReader
from docx import Document
try:
    from streamlit_mic_recorder import speech_to_text
except ImportError:
    speech_to_text = None

st.set_page_config(page_title="Personal Assistant", page_icon="🤖", layout="wide")


st.markdown("""
<style>
/* GLOBAL THEME */
.stApp {
    background: var(--background-color);
    color: var(--text-color);
}

.block-container {
    max-width: 1280px;
    padding-top: 1.3rem;
    padding-bottom: 3rem;
}

/* HIDE SIDEBAR */
[data-testid="stSidebar"] {
    display: none;
}

/* BRAND */
.top-brand {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 8px 2px 16px;
}

.brand-mark {
    width: 44px;
    height: 44px;
    border-radius: 14px;
    background: linear-gradient(135deg,#2563eb,#0f766e);
    display: flex;
    align-items: center;
    justify-content: center;
    color: white;
    font-size: 23px;
}

.brand-name {
    font-size: 22px;
    font-weight: 800;
    color: var(--text-color);
    line-height: 1.1;
}

.brand-sub {
    font-size: 12px;
    color: var(--text-color);
    opacity: .75;
    margin-top: 4px;
}

/* HERO */
.hero {
    padding: 28px 30px;
    border-radius: 20px;
    color: white;
    background: linear-gradient(120deg,#172554,#2563eb,#0f766e);
    margin: 12px 0 22px;
    box-shadow: 0 12px 30px rgba(37,99,235,.12);
}

.hero h1 {
    margin: 0 0 8px;
    color: white;
}

.hero p {
    margin: 0;
    color: white;
    opacity: .92;
}

/* DASHBOARD METRICS */
div[data-testid="stMetric"] {
    background: var(--secondary-background-color);
    color: var(--text-color);
    padding: 14px;
    border-radius: 14px;
    border: 1px solid color-mix(in srgb, var(--text-color) 15%, transparent);
}

div[data-testid="stMetricLabel"],
div[data-testid="stMetricValue"] {
    color: var(--text-color);
}

/* BUTTONS */
div.stButton > button,
div.stDownloadButton > button {
    border-radius: 11px;
    font-weight: 650;
    min-height: 42px;
}

/* NAVIGATION RADIO GROUPS */
div[role="radiogroup"] {
    gap: 8px;
    background: var(--secondary-background-color);
    border: 1px solid color-mix(in srgb, var(--text-color) 15%, transparent);
    border-radius: 15px;
    padding: 9px 12px;
}

div[role="radiogroup"] label {
    background: var(--background-color);
    color: var(--text-color);
    border-radius: 10px;
    padding: 8px 13px;
}

div[role="radiogroup"] label:has(input:checked) {
    background: var(--primary-color);
    color: white;
    font-weight: 700;
}

</style>
""", unsafe_allow_html=True)



def init_state():
    defaults = {
        "projects": [], "appearance": "Light", "conversations": [],
        "active_chat_id": None, "managed_websites": [], "notes": [],
        "generated_website": None, "ai_personality": "Professional and encouraging",
        "ai_response_style": "Balanced", "ai_custom_instructions": "",
        "ai_voice_enabled": True, "ai_speed": 1.0,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


init_state()


def ask_openrouter(messages):
    try:
        api_key = st.secrets["openrouter"]["api_key"]
    except Exception as exc:
        raise RuntimeError(
            "OpenRouter API key not found. Add it in Streamlit App settings → Secrets "
            "as openrouter.api_key."
        ) from exc
    
def ask_cloudflare_ai(messages):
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

        return result["answer"]

    except Exception as exc:
        raise RuntimeError(
            f"Cloudflare AI connection failed: {exc}"
        ) from exc
    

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
        raise RuntimeError("The AI provider returned no answer.")
    return choices[0]["message"].get("content", "")


def build_system_prompt(personality, response_style, custom_instructions, writer_mode):
    return f"""
You are Personal Assistant, a capable, professional, friendly and encouraging AI assistant.

APPLICATION KNOWLEDGE — HOW THIS APP WORKS:
Personal Assistant is a simple digital workspace with these sections:
- Home: overview and shortcuts.
- AI Assistant: ask questions, dictate by microphone, attach supported documents, and receive written or spoken answers.
- Website Creator: create and preview a basic multi-section HTML website draft and download it.
- Website Manager: save website addresses, open them, and try embedded previews. Saving a link does not grant permission to edit or publish that website.
- My Projects: organise project names and descriptions.
- Tools & Plugins: see integrations that are planned; do not claim they are connected unless the app confirms it.
- Notes Sheets: create and manage notes.
- Settings: view AI connection and storage information.
- About Us: learn the purpose and current capabilities of the app.
When a user asks how to use the app, give simple numbered steps and guide them to the correct section. Explain that chats, notes, projects and website links currently use temporary session storage and may reset. Be honest about features that are not yet available.

RESPONSIBILITIES:
- Answer questions accurately and explain uncertainty honestly.
- Create polished articles, business plans, proposals, emails, reports and documents.
- Help create website and social-media content.
- Generate practical ideas, recommendations and solutions.
- Help users organise projects and complete tasks step by step.
- Explain difficult subjects in clear, accessible language.

WRITING QUALITY:
- Use natural, confident, professional language.
- Structure longer answers with useful headings and lists.
- Avoid robotic, repetitive and generic wording.
- Be persuasive when appropriate, but never invent facts.
- Be encouraging without making unrealistic promises.
- Ask concise clarifying questions when essential information is missing.

CONVERSATION:
- Use the conversation history supplied to you.
- Never claim to have performed an action you did not perform.
- Do not claim to access websites, files or accounts unless tools provide that access.

PERSONALITY: {personality}
RESPONSE STYLE: {response_style}
WRITING MODE: {writer_mode}
ADDITIONAL USER INSTRUCTIONS: {custom_instructions}
""".strip()


def new_conversation():
    chat = {
        "id": str(uuid.uuid4()), "title": "New Conversation",
        "messages": [], "updated": datetime.now().strftime("%d %b %Y, %H:%M"),
    }
    st.session_state.conversations.insert(0, chat)
    st.session_state.active_chat_id = chat["id"]


def get_active_chat():
    return next(
        (c for c in st.session_state.conversations
         if c["id"] == st.session_state.active_chat_id),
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
    voice_html = voice_html.replace("__PHRASE__", safe_text).replace("__RATE__", str(safe_speed))
    components.html(voice_html, height=55)


if not st.session_state.conversations:
    new_conversation()
if get_active_chat() is None:
    new_conversation()

st.markdown('''<div class="top-brand"><div class="brand-mark">✦</div><div><div class="brand-name">Personal Assistant</div><div class="brand-sub">Your intelligent workspace</div></div></div>''', unsafe_allow_html=True)
page = st.selectbox("Where would you like to go?", [
    "Home", "AI Assistant", "Website Creator", "Website Manager",
    "My Projects", "Tools & Plugins", "Notes Sheets", "Settings", "About Us"
], key="main_navigation")
st.divider()


# HOME
if page == "Home":
    st.markdown('<div class="hero"><h1>Welcome to Personal Assistant 👋</h1><p>Think clearly, create confidently and organise your digital work.</p></div>', unsafe_allow_html=True)
    a, b, c = st.columns(3)
    a.metric("Conversations", len(st.session_state.conversations))
    b.metric("Projects", len(st.session_state.projects))
    c.metric("Saved websites", len(st.session_state.managed_websites))
    x, y = st.columns(2)
    with x:
        with st.container(border=True):
            st.subheader("🤖 AI Assistant")
            st.write("Ask questions, create content and get practical guidance.")
            st.info("Choose AI Assistant from the menu above to begin.")
    with y:
        with st.container(border=True):
            st.subheader("🌐 Website Creator")
            st.write("Generate a multi-section website draft with a scrollable preview.")
            st.info("Choose Website Creator from the menu above to begin.")


# AI ASSISTANT
elif page == "AI Assistant":
    st.markdown('<div class="hero"><h1>🤖 AI Assistant</h1><p>Ask, speak, or share a document. I will help you one step at a time.</p></div>', unsafe_allow_html=True)

    active_chat = get_active_chat()
    with st.expander("📚 Chat history and preferences", expanded=False):
        if st.button("＋ Start a new chat", use_container_width=True):
            new_conversation()
            st.rerun()
        for item in st.session_state.conversations:
            if st.button(("● " if item["id"] == st.session_state.active_chat_id else "○ ") + item["title"][:40], key=f"chat_{item['id']}", use_container_width=True):
                st.session_state.active_chat_id = item["id"]
                st.rerun()
        st.selectbox("AI personality", ["Professional and encouraging", "Friendly and helpful", "Creative and energetic", "Calm and supportive", "Direct and concise"], key="ai_personality")
        st.selectbox("Answer style", ["Short", "Balanced", "Detailed", "Step-by-step"], key="ai_response_style")
        st.text_area("Extra instructions (optional)", key="ai_custom_instructions", placeholder="For example: use simple English.")
        st.checkbox("Read AI answers aloud", key="ai_voice_enabled")
        st.slider("Speaking speed", 0.5, 2.0, step=0.1, key="ai_speed")

    writer_mode = st.selectbox("What do you need help with?", [
        "General Assistant", "Professional Article", "Business Plan", "Email or Letter",
        "Website Content", "Social Media Content", "Proposal or Report", "Creative Ideas"
    ])

    if not active_chat["messages"]:
        st.markdown("### Welcome! What would you like to do?")
        st.caption("You can type a question, speak using the microphone, or attach a PDF or Word document.")
        quick_cols = st.columns(2)
        quick_prompts = ["Show me how to use this application", "Help me write a professional email", "Help me plan a project", "Help me create a website"]
        for idx, quick in enumerate(quick_prompts):
            if quick_cols[idx % 2].button(quick, key=f"quick_{idx}", use_container_width=True):
                st.session_state["queued_chat_prompt"] = quick
                st.rerun()

    for message in active_chat["messages"]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if message["role"] == "assistant" and st.session_state.ai_voice_enabled:
                speak_text(message["content"], st.session_state.ai_speed)

    uploaded_file = st.file_uploader("📎 Attach a document (PDF, DOCX or TXT)", type=["pdf", "docx", "txt"], help="The assistant can read the text in these document types.")
    attached_text = ""
    if uploaded_file is not None:
        try:
            if uploaded_file.name.lower().endswith(".pdf"):
                reader = PdfReader(uploaded_file)
                attached_text = "\n".join((page.extract_text() or "") for page in reader.pages)
            elif uploaded_file.name.lower().endswith(".docx"):
                doc = Document(uploaded_file)
                attached_text = "\n".join(paragraph.text for paragraph in doc.paragraphs)
            else:
                attached_text = uploaded_file.getvalue().decode("utf-8", errors="replace")
            st.success(f"Attached: {uploaded_file.name}")
            if not attached_text.strip():
                st.warning("No readable text was found. Scanned PDFs may need OCR, which is not included yet.")
        except Exception as exc:
            st.error(f"I couldn't read that file: {exc}")

    voice_prompt = None
    if speech_to_text is not None:
        st.caption("🎙️ Voice input: tap the microphone, speak, then stop. Check the transcript before sending.")
        try:
            voice_prompt = speech_to_text(
                language="en", start_prompt="🎙️ Start speaking",
                stop_prompt="⏹️ Stop and transcribe", just_once=True,
                use_container_width=True, key="assistant_voice_input"
            )
            if voice_prompt:
                st.info("**Your voice transcript:** " + voice_prompt)
        except Exception as exc:
            st.warning(f"Microphone input could not start. Check Chrome microphone permission. Details: {exc}")
    else:
        st.warning("Microphone input is unavailable because streamlit-mic-recorder did not load. Check requirements.txt and wait for Streamlit to finish redeploying.")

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
            st.session_state.ai_personality, st.session_state.ai_response_style,
            st.session_state.ai_custom_instructions, writer_mode,
        )
        provider_messages = [{"role": "system", "content": system_prompt}] + active_chat["messages"]
        with st.spinner("Personal Assistant is preparing your answer…"):
            try:
                reply = ask_openrouter(provider_messages)
                if not reply or not reply.strip():
                    raise RuntimeError("The AI returned an empty response.")
                active_chat["messages"].append({"role": "assistant", "content": reply.strip()})
            except requests.exceptions.HTTPError as exc:
                active_chat["messages"].append({"role": "assistant", "content": f"The AI service returned an error: {exc}"})
            except Exception as exc:
                active_chat["messages"].append({"role": "assistant", "content": f"I couldn't generate a reply: {exc}"})
        active_chat["updated"] = datetime.now().strftime("%d %b %Y, %H:%M")
        st.rerun()


# WEBSITE CREATOR
elif page == "Website Creator":
    st.markdown('<div class="hero"><h1>🌐 Website Creator</h1><p>Create a responsive website draft and preview the full page.</p></div>', unsafe_allow_html=True)
    with st.form("website_builder"):
        name = st.text_input("Website name", placeholder="My Business")
        kind = st.selectbox("Website category", ["Business Website", "Online Store", "Portfolio", "Blog", "Personal Website", "Educational Website"])
        description = st.text_area("Describe the website", placeholder="What does the business or website offer?")
        style = st.selectbox("Design style", ["Modern", "Professional", "Minimal", "Creative"])
        color = st.selectbox("Theme colour", ["Blue", "Teal", "Purple", "Dark"])
        generate = st.form_submit_button("✨ Generate website preview", use_container_width=True)
    if generate:
        if name.strip() and description.strip():
            st.session_state.generated_website = {"name": name.strip(), "type": kind, "description": description.strip(), "style": style, "color": color}
        else:
            st.warning("Please enter a website name and description.")

    website = st.session_state.generated_website
    if website:
        safe_name = html.escape(website["name"])
        safe_type = html.escape(website["type"])
        safe_desc = html.escape(website["description"])
        palettes = {"Blue": ("#1d4ed8", "#eff6ff"), "Teal": ("#0f766e", "#f0fdfa"), "Purple": ("#6d28d9", "#f5f3ff"), "Dark": ("#111827", "#e5e7eb")}
        accent, pale = palettes[website["color"]]
        html_code = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>{safe_name}</title>
<style>
*{{box-sizing:border-box}}body{{margin:0;font-family:Arial,sans-serif;color:#172033;background:#f8fafc;line-height:1.6}}
nav{{display:flex;justify-content:space-between;align-items:center;padding:18px 7%;background:white;border-bottom:1px solid #e5e7eb}}
nav strong{{font-size:1.2rem;color:{accent}}}nav a{{margin-left:18px;color:#334155;text-decoration:none}}
.hero{{padding:85px 8%;text-align:center;background:linear-gradient(135deg,{pale},white)}}
.hero h1{{font-size:clamp(2rem,5vw,3.5rem);margin:0 0 15px}}.hero p{{max-width:720px;margin:0 auto 25px;color:#475569}}
.btn{{display:inline-block;background:{accent};color:white;padding:12px 22px;border-radius:8px;text-decoration:none;font-weight:bold}}
section{{padding:60px 8%;text-align:center}}.cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:18px;margin-top:25px}}
.card{{background:white;padding:25px;border:1px solid #e5e7eb;border-radius:14px;text-align:left}}.contact{{background:{pale}}}
footer{{background:#111827;color:white;text-align:center;padding:25px}}
@media(max-width:600px){{nav{{padding:15px 5%;flex-wrap:wrap}}nav a{{margin-left:8px}}.hero{{padding:60px 6%}}section{{padding:45px 6%}}}}
</style></head><body>
<nav><strong>{safe_name}</strong><div><a href="#about">About</a><a href="#services">Services</a><a href="#contact">Contact</a></div></nav>
<header class="hero"><h1>Welcome to {safe_name}</h1><p>{safe_desc}</p><a class="btn" href="#contact">Get in touch</a></header>
<section id="about"><h2>About Us</h2><p>{safe_desc}</p><p>{safe_type} · {html.escape(website["style"])} design</p></section>
<section id="services"><h2>What We Offer</h2><div class="cards"><div class="card"><h3>Quality</h3><p>Thoughtful service and attention to detail.</p></div><div class="card"><h3>Reliability</h3><p>A helpful experience you can count on.</p></div><div class="card"><h3>Support</h3><p>Friendly guidance whenever you need it.</p></div></div></section>
<section class="contact" id="contact"><h2>Let's work together</h2><p>Contact us to learn more about what we offer.</p><a class="btn" href="mailto:hello@example.com">Contact Us</a></section>
<footer>© 2026 {safe_name}. All rights reserved.</footer></body></html>"""
        st.divider()
        st.subheader("👁️ Full website preview")
        st.caption("Scroll inside the preview area to view the complete page.")
        components.html(html_code, height=650, scrolling=True)
        with st.expander("View generated HTML"):
            st.code(html_code, language="html")
        st.download_button("⬇️ Download website HTML", html_code, file_name="personal_assistant_website.html", mime="text/html", use_container_width=True)


# WEBSITE MANAGER
elif page == "Website Manager":
    st.markdown('<div class="hero"><h1>🛠️ Website Manager</h1><p>Organise your website links and open or preview saved sites.</p></div>', unsafe_allow_html=True)
    st.info("Some websites block embedded previews. Opening the website directly should still work. Editing or publishing a live site requires an authorised platform connection.")
    with st.form("add_website_form"):
        website_name = st.text_input("Website name")
        website_url = st.text_input("Website URL", placeholder="https://example.com")
        platform = st.selectbox("Platform", ["GitHub Pages", "WordPress", "Streamlit", "Other"])
        website_notes = st.text_area("Notes")
        save = st.form_submit_button("Save website")
        if save:
            parsed = urlparse(website_url.strip())
            if website_name.strip() and parsed.scheme in ("http", "https") and parsed.netloc:
                st.session_state.managed_websites.append({"name": website_name.strip(), "url": website_url.strip(), "platform": platform, "notes": website_notes.strip()})
                st.success("Website saved for this session.")
                st.rerun()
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
            parsed = urlparse(site["url"])
            if parsed.scheme in ("http", "https") and parsed.netloc:
                if st.button("Show embedded preview", key=f"show_preview_{i}"):
                    st.session_state[f"preview_{i}"] = True
                if st.session_state.get(f"preview_{i}", False):
                    st.caption("If blank, this website may prevent embedding.")
                    components.iframe(site["url"], height=500, scrolling=True)
            with st.form(f"edit_website_{i}"):
                edited_name = st.text_input("Edit name", value=site["name"])
                edited_url = st.text_input("Edit URL", value=site["url"])
                platforms = ["GitHub Pages", "WordPress", "Streamlit", "Other"]
                edited_platform = st.selectbox("Edit platform", platforms, index=platforms.index(site["platform"]))
                edited_notes = st.text_area("Edit notes", value=site["notes"])
                update = st.form_submit_button("Update details")
                if update:
                    p = urlparse(edited_url.strip())
                    if edited_name.strip() and p.scheme in ("http", "https") and p.netloc:
                        st.session_state.managed_websites[i] = {"name": edited_name.strip(), "url": edited_url.strip(), "platform": edited_platform, "notes": edited_notes.strip()}
                        st.rerun()
                    else:
                        st.warning("Enter a valid name and URL.")
            if st.button("Delete website", key=f"delete_website_{i}"):
                st.session_state.managed_websites.pop(i)
                st.rerun()


# MY PROJECTS
elif page == "My Projects":
    st.markdown('<div class="hero"><h1>📁 My Projects</h1><p>Capture ideas and keep project details together.</p></div>', unsafe_allow_html=True)
    with st.form("add_project_form"):
        project_name = st.text_input("Project name")
        project_description = st.text_area("Project description")
        create = st.form_submit_button("Save project")
        if create:
            if project_name.strip():
                st.session_state.projects.append({"name": project_name.strip(), "description": project_description.strip()})
                st.success("Project saved for this session.")
                st.rerun()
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
                        st.session_state.projects[i] = {"name": new_name.strip(), "description": new_description.strip()}
                        st.rerun()
                    else:
                        st.warning("Project name cannot be empty.")
            if st.button("Delete project", key=f"delete_project_{i}"):
                st.session_state.projects.pop(i)
                st.rerun()


# TOOLS & PLUGINS
elif page == "Tools & Plugins":
    st.markdown('<div class="hero"><h1>🧩 Tools & Plugins</h1><p>Explore planned integrations for your assistant.</p></div>', unsafe_allow_html=True)
    st.info("These are planned features, not active integrations yet.")
    categories = {
        "AI Tools": ["AI Chat Assistant", "AI Content Writer", "AI Research Helper"],
        "Website Tools": ["Website Creator", "Website Manager", "Website Analytics"],
        "Productivity": ["Notes Manager", "Task Manager", "Project Organiser"],
        "External Integrations": ["Google Services", "WhatsApp", "Other applications"],
    }
    for title, items in categories.items():
        with st.expander(title):
            for item in items:
                st.write(f"• {item} — Planned")


# NOTES
elif page == "Notes Sheets":
    
    st.subheader("✨ Notes AI Assistant")
    st.write(
        "Use Cloudflare AI to develop ideas, "
        "summarise notes and improve your writing."
    )

    notes_prompt = st.text_area(
        "What would you like Notes AI to do?",
        placeholder="For example: Help me organise my business ideas."
    )

    if st.button("✨ Ask Notes AI", use_container_width=True):
        if notes_prompt.strip():
            with st.spinner("Notes AI is thinking..."):
                try:
                    answer = ask_cloudflare_ai([
                        {
                            "role": "system",
                            "content": (
                                "You are Personal Assistant Notes AI. "
                                "Help users organise notes, develop ideas, "
                                "summarise information and write clearly. "
                                "Use helpful headings and practical steps."
                            )
                        },
                        {
                            "role": "user",
                            "content": notes_prompt
                        }
                    ])

                    st.session_state["notes_ai_answer"] = answer

                except Exception as exc:
                    st.error(str(exc))

    if st.session_state.get("notes_ai_answer"):
        st.markdown("### Notes AI Response")
        st.markdown(st.session_state["notes_ai_answer"])

        st.download_button(
            "⬇️ Download AI response",
            st.session_state["notes_ai_answer"],
            file_name="notes_ai_response.txt",
            mime="text/plain",
            use_container_width=True
        )

    st.divider()

    st.markdown('<div class="hero"><h1>📝 Notes Sheets</h1><p>Keep ideas, reminders and useful information together.</p></div>', unsafe_allow_html=True)
    with st.form("create_note_form"):
        title = st.text_input("Note title")
        content = st.text_area("Your note")
        save = st.form_submit_button("Save note")
        if save:
            if title.strip() and content.strip():
                st.session_state.notes.append({"title": title.strip(), "content": content.strip()})
                st.success("Note saved for this session.")
                st.rerun()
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
                        st.session_state.notes[i] = {"title": edited_title.strip(), "content": edited_content.strip()}
                        st.rerun()
                    else:
                        st.warning("Title and content cannot be empty.")
            if st.button("Delete note", key=f"delete_note_{i}"):
                st.session_state.notes.pop(i)
                st.rerun()


# SETTINGS
elif page == "Settings":
    st.markdown('<div class="hero"><h1>⚙️ Settings</h1><p>Manage your preferences and app information.</p></div>', unsafe_allow_html=True)
    st.selectbox("Preferred appearance", ["Light", "Dark"], key="appearance")
    st.caption("The appearance preference is stored for this session; a full theme switch is a future improvement.")
    st.subheader("AI connection")
    st.write("AI replies use your OpenRouter API key stored in Streamlit Secrets.")
    st.subheader("Data storage")
    st.warning("Chats, projects, notes and saved websites currently use session storage. They may reset when the app session restarts. Permanent storage requires a database.")


# ABOUT
elif page == "About Us":
    st.markdown('<div class="hero"><h1>About Personal Assistant</h1><p>A digital workspace for ideas, content, websites and productivity.</p></div>', unsafe_allow_html=True)
    st.subheader("Our mission")
    st.write("To make digital work easier by bringing AI assistance, content creation, website planning, projects and notes into one accessible workspace.")
    st.subheader("Current capabilities")
    st.markdown("- AI chat powered by OpenRouter\n- AI writing modes and personalisation\n- Browser-based spoken AI replies\n- Multi-section HTML website draft and preview\n- Website link organisation and optional embedded preview\n- Projects and notes workspace")
    st.caption("Some management and storage features still require authorised integrations and a permanent database.")
