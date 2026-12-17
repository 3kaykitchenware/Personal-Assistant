import json
import uuid
from datetime import datetime

import streamlit as st

from ai_engine import route_ai_task
import streamlit.components.v1 as components
from pypdf import PdfReader
from docx import Document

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
        "website_brief": None,
        "website_plan": None,
        "website_revision_request": "",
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



def build_system_prompt(personality, response_style, custom_instructions, writer_mode):
    return f"""
You are Personal Assistant, a capable, professional, friendly and encouraging AI assistant.

APPLICATION KNOWLEDGE:
- Home: overview and shortcuts.
- AI Assistant: ask questions, dictate using the microphone, attach supported documents, and receive written or spoken answers.
- Website Creator: use Gemini to plan, review, revise, generate and preview a custom HTML website.
- Website Publishing: connect GitHub and publish approved static websites to GitHub Pages when the secure publishing service is configured.
- Website Manager: save website addresses, open them, preview them, and ask Gemini to review or suggest improvements. Saving a link does not grant permission to edit or publish that website.
- Creative Studio: use Gemini for image understanding, creative prompts, design guidance and video-editing assistance. Actual image editing, image generation or video rendering requires a compatible media-generation service; do not claim it has happened unless such a service is connected.
- My Projects: organise project names and descriptions.
- Tools & Plugins: see integrations that are planned; do not claim they are connected unless confirmed.
- Notes Sheets: create and manage notes. Notes AI uses Cloudflare Workers AI.
- Settings: view AI connection and storage information.
- About Us: learn the purpose and current capabilities.
Chats, notes, projects and website links are saved to the signed-in user's private Firebase workspace. Provider access tokens are stored only by the separate encrypted publishing service, never in Firestore.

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



def generate_website_plan(website, previous_plan=None, revision_request=None):
    """Create a reviewable website proposal before generating its HTML."""
    prompt = f"""
Act as an experienced website planner and UX designer. Prepare a clear, practical website proposal.
Website name: {website['name']}
Category: {website['type']}
User's description: {website['description']}
Preferred design style: {website['style']}
Preferred main colour: {website['color']}

Include: the website's purpose and intended visitors; recommended pages; the sections on each page;
important features and user actions; visual direction, layout and colour use; mobile experience;
and any information the user still needs to provide. Clearly label placeholders for missing business
information. Never invent real addresses, phone numbers, testimonials, prices or business claims.
Use readable headings and concise bullet points. This is a proposal for the user to review, not HTML.
"""
    if previous_plan:
        prompt += f"\nPrevious proposal:\n{previous_plan}\n"
    if revision_request:
        prompt += f"\nUser's requested revisions:\n{revision_request}\nUpdate the proposal to reflect these changes."
    return route_ai_task("website", [{"role": "user", "content": prompt}])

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
Follow this user-approved website plan closely:
{website.get('approved_plan', 'Create a suitable structure based on the description.')}
Include polished navigation and all pages/sections described in the plan, within a single standalone HTML file.
Do not invent real contact details, customer reviews, addresses, prices or claims.
For missing details, use clearly labelled editable placeholders.
"""
    return route_ai_task(
        "website",
        [{"role": "user", "content": prompt}],
    )


