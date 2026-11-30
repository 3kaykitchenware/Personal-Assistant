
import streamlit as st

import requests


def ask_openrouter(messages):
    api_key = st.secrets["openrouter"]["api_key"]

    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        json={
            "model": "openrouter/free",
            "messages": messages
        },
        timeout=60
    )

    response.raise_for_status()

    result = response.json()
    return result["choices"][0]["message"]["content"]

st.set_page_config(
    page_title="Personal Assistant",
    page_icon="🤖",
    layout="wide"
)

# Save information during the session
if "messages" not in st.session_state:
    st.session_state.messages = []

if "projects" not in st.session_state:
    st.session_state.projects = []

if "appearance" not in st.session_state:
    st.session_state.appearance = "Light"

# Sidebar navigation
st.sidebar.title("🤖 Personal Assistant")
st.sidebar.caption("Your personal digital workspace")

page = st.sidebar.radio(
    "Navigation",
    [
        "Home",
        "AI Assistant",
        "Website Creator",
        "Website Manager",
        "My Projects",
        "Tools & Plugins",
        "Notes Sheets",
        "Settings",
        "About Us",
    ]
)

st.sidebar.divider()
st.sidebar.caption("Personal Assistant 1.0")

# HOME
if page == "Home":
    st.title("Welcome to Personal Assistant 👋")
    st.write("Your digital workspace for ideas, projects and productivity.")

    st.subheader("Your workspace")

    col1, col2 = st.columns(2)

    with col1:
        st.info("🤖 **AI Assistant**\n\nChat with your assistant. AI connection will be added later.")

    with col2:
        st.info("🌐 **Website Creator**\n\nPlan and organise your website projects.")

    col3, col4 = st.columns(2)

    with col3:
        st.info("📁 **My Projects**\n\nKeep your projects organised.")

    with col4:
        st.info("🧩 **Tools & Plugins**\n\nExplore tools and future integrations.")

    st.subheader("Quick start")
    if st.button("Open AI Assistant"):
        st.session_state.open_chat = True
        st.rerun()

    if st.session_state.get("open_chat", False):
        st.session_state.open_chat = False
        st.info("Choose AI Assistant from the navigation menu.")


# AI ASSISTANT
elif page == "AI Assistant":

    import uuid
    from datetime import datetime

    st.title("🤖 AI Assistant")
    st.write("Your personal AI conversation space.")

    # INITIALIZE CHAT HISTORY
    if "conversations" not in st.session_state:
        st.session_state.conversations = []

    if "active_chat_id" not in st.session_state:
        st.session_state.active_chat_id = None

    # INITIALIZE PERSONALIZATION
    defaults = {
        "ai_personality": "Friendly and helpful",
        "ai_speed": 1.0,
        "ai_response_style": "Balanced",
        "ai_voice_enabled": True,
        "ai_custom_instructions": ""
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    # CREATE NEW CONVERSATION
    def create_conversation():
        chat = {
            "id": str(uuid.uuid4()),
            "title": "New Conversation",
            "messages": [],
            "updated": datetime.now().strftime(
                "%d %b %Y, %H:%M"
            )
        }

        st.session_state.conversations.insert(0, chat)
        st.session_state.active_chat_id = chat["id"]

    if not st.session_state.conversations:
        create_conversation()

    # FIND ACTIVE CONVERSATION
    def get_active_chat():
        return next(
            (
                chat for chat in st.session_state.conversations
                if chat["id"] == st.session_state.active_chat_id
            ),
            None
        )

    active_chat = get_active_chat()

    if active_chat is None:
        create_conversation()
        active_chat = get_active_chat()

    # PERSONALIZATION SETTINGS
    with st.expander("⚙️ Personalization Settings"):

        st.subheader("🎭 AI Personality")

        st.selectbox(
            "Choose AI personality",
            [
                "Friendly and helpful",
                "Professional",
                "Funny and playful",
                "Dramatic and theatrical",
                "Calm and supportive",
                "Creative storyteller"
            ],
            key="ai_personality"
        )

        st.subheader("🔊 Voice Preferences")

        st.checkbox(
            "Enable spoken responses (future feature)",
            key="ai_voice_enabled"
        )

        st.slider(
            "Speaking speed",
            min_value=0.5,
            max_value=2.0,
            step=0.1,
            key="ai_speed",
            help="0.5 = slower, 1.0 = normal, 2.0 = faster"
        )

        st.subheader("💬 Response Style")

        st.selectbox(
            "How detailed should responses be?",
            [
                "Short",
                "Balanced",
                "Detailed",
                "Step-by-step"
            ],
            key="ai_response_style"
        )

        st.subheader("✍️ Custom Instructions")

        st.text_area(
            "Tell your AI how you want it to behave",
            key="ai_custom_instructions",
            placeholder=(
                "Example: Speak slowly, use humour, "
                "explain things simply and make stories dramatic."
            )
        )

        st.success("Your preferences are saved for this session.")

    st.divider()

    # CHAT LAYOUT
    history_column, chat_column = st.columns([1, 2])

    with history_column:

        st.subheader("📚 Chat History")

        if st.button("➕ New Chat", use_container_width=True):
            create_conversation()
            st.rerun()

        for chat in st.session_state.conversations:

            is_active = (
                chat["id"] == st.session_state.active_chat_id
            )

            button_label = (
                "🟢 " if is_active else "💬 "
            ) + chat["title"]

            if st.button(
                button_label,
                key="history_" + chat["id"],
                use_container_width=True
            ):
                st.session_state.active_chat_id = chat["id"]
                st.rerun()

        st.divider()

        # RENAME CONVERSATION
        with st.expander("✏️ Rename Current Chat"):

            new_title = st.text_input(
                "Conversation name",
                key="rename_chat_input"
            )

            if st.button("Save Name"):
                if new_title.strip():
                    active_chat["title"] = new_title.strip()
                    st.rerun()

        # DELETE CURRENT CONVERSATION
        if st.button("🗑️ Delete Current Chat"):
            st.session_state.conversations = [
                chat for chat in st.session_state.conversations
                if chat["id"] != st.session_state.active_chat_id
            ]

            st.session_state.active_chat_id = None

            if not st.session_state.conversations:
                create_conversation()

            st.rerun()

        # CLEAR ALL HISTORY
        if st.button("🧹 Clear All History"):
            st.session_state.conversations = []
            create_conversation()
            st.rerun()

    with chat_column:

        st.subheader("💬 Conversation")

        st.caption(
            "Personality: " + st.session_state.ai_personality
        )

        # DISPLAY MESSAGES
        for message in active_chat["messages"]:

            with st.chat_message(message["role"]):
                st.write(message["content"])

        
        # MESSAGE INPUT
        prompt = st.chat_input(
            "Ask your Personal Assistant..."
        )

        if prompt:
            active_chat["messages"].append({
                "role": "user",
                "content": prompt
            })

            # SET CONVERSATION TITLE
            if active_chat["title"] == "New Conversation":
                active_chat["title"] = prompt[:30]

            # REAL AI RESPONSE THROUGH OPENROUTER
            personality = st.session_state.ai_personality
            response_style = st.session_state.ai_response_style
            custom_instructions = st.session_state.ai_custom_instructions

            
system_prompt = f"""
You are Personal Assistant, a highly capable, professional,
friendly and encouraging AI assistant.

YOUR RESPONSIBILITIES:
1. Answer questions intelligently and accurately.
2. Generate professional articles, business plans,
   proposals, emails, reports and documents.
3. Help users create content for websites and social media.
4. Generate creative ideas, recommendations and solutions.
5. Help users plan, organise and complete projects.
6. Explain difficult subjects in simple, clear steps.
7. Give practical suggestions rather than vague answers.

WRITING QUALITY:
- Use professional, natural and engaging language.
- Organise long answers with useful headings.
- Avoid repetitive, robotic or generic responses.
- Make writing persuasive when the task requires it.
- Give examples where they genuinely help.
- Be encouraging without making unrealistic promises.

CONVERSATION:
- Remember the context available in this conversation.
- Ask for clarification when essential information is missing.
- Adapt your tone to the user's request.
- Never pretend to have completed an action you have not performed.

PERSONALITY: {personality}
RESPONSE STYLE: {response_style}
ADDITIONAL USER INSTRUCTIONS: {custom_instructions}
"""


            provider_messages = [
                {
                    "role": "system",
                    "content": system_prompt
                }
            ] + active_chat["messages"]

            try:
                reply = ask_openrouter(provider_messages)

                if not reply or not reply.strip():
                    raise ValueError("The AI returned an empty response.")

                active_chat["messages"].append({
                    "role": "assistant",
                    "content": reply
                })

                active_chat["updated"] = datetime.now().strftime(
                    "%d %b %Y, %H:%M"
                )

                st.rerun()

            except Exception as error:
                st.error("Sorry, I couldn't connect to the AI service.")
                st.caption(
                    f"Technical detail: {type(error).__name__}"
                )





# WEBSITE CREATOR
elif page == "Website Creator":
    st.title("🌐 Website Creator")

    st.write(
        "Create your website ideas and generate a basic "
        "HTML preview using Personal Assistant."
    )

    st.divider()

    st.subheader("📝 Website Information")

    website_name = st.text_input(
        "Website Name",
        placeholder="Example: My Business Website"
    )

    website_type = st.selectbox(
        "Website Category",
        [
            "Business Website",
            "Online Store",
            "Portfolio",
            "Blog",
            "Personal Website",
            "Educational Website",
            "Other"
        ]
    )

    website_description = st.text_area(
        "Describe your website",
        placeholder="What is your website about?"
    )

    design_style = st.selectbox(
        "Choose a Design Style",
        [
            "Modern",
            "Professional",
            "Minimal",
            "Creative"
        ]
    )

    st.divider()

    st.subheader("⚙️ Website Generation")

    if st.button("🚀 Generate Website Preview"):

        if website_name.strip() and website_description.strip():

            st.session_state.generated_website = {
                "name": website_name.strip(),
                "type": website_type,
                "description": website_description.strip(),
                "style": design_style
            }

            st.success("Website preview generated successfully!")

        else:
            st.warning(
                "Please enter your website name and description."
            )

    # WEBSITE PREVIEW
    if "generated_website" in st.session_state:

        website = st.session_state.generated_website

        st.divider()
        st.subheader("👁️ Website Preview")

        st.markdown(
            f"""
            <div style="
                background-color: #f4f6f9;
                color: #222;
                padding: 25px;
                border-radius: 12px;
                text-align: center;
                border: 1px solid #ddd;
            ">
                <h1>{website["name"]}</h1>
                <p><strong>{website["type"]}</strong></p>
                <p>{website["description"]}</p>
                <button style="
                    background-color: #2563eb;
                    color: white;
                    padding: 10px 20px;
                    border: none;
                    border-radius: 6px;
                ">
                    Learn More
                </button>
            </div>
            """,
            unsafe_allow_html=True
        )

        st.write("**Selected design:**", website["style"])

        # GENERATE HTML CODE
        import html

        safe_name = html.escape(website["name"])
        safe_type = html.escape(website["type"])
        safe_description = html.escape(
            website["description"]
        )

        html_code = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{safe_name}</title>
    <style>
        body {{
            font-family: Arial, sans-serif;
            background: #f4f6f9;
            margin: 0;
            padding: 40px 20px;
            text-align: center;
        }}
        .website {{
            background: white;
            max-width: 700px;
            margin: auto;
            padding: 40px 20px;
            border-radius: 12px;
        }}
        button {{
            background: #2563eb;
            color: white;
            padding: 12px 24px;
            border: none;
            border-radius: 6px;
        }}
    </style>
</head>
<body>
    <div class="website">
        <h1>{safe_name}</h1>
        <p>{safe_type}</p>
        <p>{safe_description}</p>
        <button>Learn More</button>
    </div>
</body>
</html>
"""

        st.divider()
        st.subheader("💻 Generated HTML Code")

        st.code(html_code, language="html")

        st.download_button(
            label="⬇️ Download Website HTML",
            data=html_code,
            file_name="my_website.html",
            mime="text/html"
        )



# WEBSITE MANAGER
elif page == "Website Manager":
    st.title("🛠️ Website Manager")

    st.write(
        "Your workspace for organising and managing "
        "your existing websites."
    )

    if "managed_websites" not in st.session_state:
        st.session_state.managed_websites = []

    st.divider()

    # ADD A WEBSITE
    st.subheader("➕ Add a Website")

    with st.form("add_website_form"):
        website_name = st.text_input(
            "Website Name",
            placeholder="Example: My Business Website"
        )

        website_url = st.text_input(
            "Website Address",
            placeholder="https://example.com"
        )

        platform = st.selectbox(
            "Website Platform",
            [
                "GitHub Pages",
                "WordPress",
                "Streamlit",
                "Other"
            ]
        )

        website_notes = st.text_area(
            "Website Notes",
            placeholder="Add information about this website."
        )

        save_website = st.form_submit_button(
            "Save Website"
        )

        if save_website:
            if website_name.strip() and website_url.strip():
                st.session_state.managed_websites.append({
                    "name": website_name.strip(),
                    "url": website_url.strip(),
                    "platform": platform,
                    "notes": website_notes.strip()
                })

                st.success("Website saved successfully!")
                st.rerun()
            else:
                st.warning(
                    "Please enter both the website name and address."
                )

    st.divider()

    # SAVED WEBSITES
    st.subheader("🌐 Your Managed Websites")

    if st.session_state.managed_websites:

        for number, website in enumerate(
            st.session_state.managed_websites
        ):

            with st.expander(
                f"{number + 1}. {website['name']}"
            ):

                st.write("**Website Address:**", website["url"])
                st.write("**Platform:**", website["platform"])
                st.write(
                    "**Notes:**",
                    website["notes"] or "No notes added."
                )

                st.divider()
                st.write("Edit Website Details")

                edited_name = st.text_input(
                    "Website Name",
                    value=website["name"],
                    key=f"managed_name_{number}"
                )

                edited_url = st.text_input(
                    "Website Address",
                    value=website["url"],
                    key=f"managed_url_{number}"
                )

                edited_platform = st.selectbox(
                    "Website Platform",
                    [
                        "GitHub Pages",
                        "WordPress",
                        "Streamlit",
                        "Other"
                    ],
                    index=[
                        "GitHub Pages",
                        "WordPress",
                        "Streamlit",
                        "Other"
                    ].index(website["platform"]),
                    key=f"managed_platform_{number}"
                )

                edited_notes = st.text_area(
                    "Website Notes",
                    value=website["notes"],
                    key=f"managed_notes_{number}"
                )

                if st.button(
                    "Update Website",
                    key=f"update_website_{number}"
                ):
                    if edited_name.strip() and edited_url.strip():

                        st.session_state.managed_websites[number] = {
                            "name": edited_name.strip(),
                            "url": edited_url.strip(),
                            "platform": edited_platform,
                            "notes": edited_notes.strip()
                        }

                        st.success("Website updated!")
                        st.rerun()

                    else:
                        st.warning(
                            "Website name and address cannot be empty."
                        )

                if st.button(
                    "Delete Website",
                    key=f"delete_website_{number}"
                ):
                    st.session_state.managed_websites.pop(number)
                    st.success("Website deleted!")
                    st.rerun()

    else:
        st.info("You have not added any websites yet.")

    st.divider()

    st.subheader("🚀 Future Management Features")

    st.write("""
    - Edit website pages and content.
    - Upload and manage images.
    - Manage products and categories.
    - Change website appearance.
    - Publish website updates.
    """)



# MY PROJECTS
elif page == "My Projects":
    st.title("📁 My Projects")
    st.write("Create, organise and manage your projects.")

    # CREATE A PROJECT
    st.subheader("➕ Create a New Project")

    with st.form("add_project_form"):
        project_name = st.text_input("Project Name")
        project_description = st.text_area("Project Description")

        create_project = st.form_submit_button("Save Project")

        if create_project:
            if project_name.strip():
                st.session_state.projects.append({
                    "name": project_name.strip(),
                    "description": project_description.strip()
                })
                st.success("Project saved successfully!")
                st.rerun()
            else:
                st.warning("Please enter a project name.")

    st.divider()

    # VIEW AND MANAGE PROJECTS
    st.subheader("📂 Your Saved Projects")

    if st.session_state.projects:
        for number, project in enumerate(
            st.session_state.projects
        ):
            with st.expander(
                f"{number + 1}. {project['name']}"
            ):
                st.write(
                    project["description"] or
                    "No description added."
                )

                st.divider()
                st.write("Edit Project")

                edited_name = st.text_input(
                    "Project Name",
                    value=project["name"],
                    key=f"project_name_{number}"
                )

                edited_description = st.text_area(
                    "Project Description",
                    value=project["description"],
                    key=f"project_description_{number}"
                )

                if st.button(
                    "Update Project",
                    key=f"update_project_{number}"
                ):
                    if edited_name.strip():
                        st.session_state.projects[number] = {
                            "name": edited_name.strip(),
                            "description": edited_description.strip()
                        }
                        st.success("Project updated!")
                        st.rerun()
                    else:
                        st.warning("Project name cannot be empty.")

                if st.button(
                    "Delete Project",
                    key=f"delete_project_{number}"
                ):
                    st.session_state.projects.pop(number)
                    st.success("Project deleted!")
                    st.rerun()

    else:
        st.info("You have not saved any projects yet.")


# TOOLS AND PLUGINS
elif page == "Tools & Plugins":
    st.title("🧩 Tools & Plugins")

    st.write(
        "Manage the tools and integrations that will "
        "extend the capabilities of Personal Assistant."
    )

    st.divider()

    # CONNECTION OVERVIEW
    st.subheader("📊 Connection Overview")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric("Connected Tools", "0")

    with col2:
        st.metric("Available Categories", "4")

    with col3:
        st.metric("Active Integrations", "0")

    st.info(
        "Tool connections are not active yet. "
        "This dashboard is currently a prototype."
    )

    st.divider()

    # TOOL CATEGORIES
    st.subheader("🗂️ Explore Tool Categories")

    category = st.selectbox(
        "Choose a category",
        [
            "All Categories",
            "AI Tools",
            "Website Tools",
            "Productivity Tools",
            "External App Integrations"
        ]
    )

    tools = {
        "AI Tools": [
            "AI Chat Assistant",
            "AI Content Generator",
            "AI Writing Assistant"
        ],

        "Website Tools": [
            "Website Creator",
            "Website Manager",
            "Website Analytics"
        ],

        "Productivity Tools": [
            "Notes Manager",
            "Task Manager",
            "Project Organiser"
        ],

        "External App Integrations": [
            "Google Services",
            "WhatsApp Integration",
            "Other External Applications"
        ]
    }

    for tool_category, tool_list in tools.items():

        if category == "All Categories" or category == tool_category:

            st.subheader(tool_category)

            for tool in tool_list:
                with st.container(border=True):
                    col1, col2 = st.columns([3, 1])

                    with col1:
                        st.write(f"🔧 **{tool}**")
                        st.caption("Planned integration")

                    with col2:
                        st.warning("Not connected")

    st.divider()

    # FUTURE DEVELOPMENT
    st.subheader("🚀 Future Development")

    st.write(
        "In future updates, you will be able to connect "
        "external services, manage integrations and "
        "extend Personal Assistant with additional tools."
    )

# SETTINGS
elif page == "Settings":
    st.title("⚙️ Settings")

    st.subheader("Appearance")

    appearance = st.selectbox(
        "Choose your preferred appearance",
        ["Light", "Dark"],
        index=["Light", "Dark"].index(st.session_state.appearance)
    )

    st.session_state.appearance = appearance

    st.success(f"Appearance preference saved for this session: {appearance}")

    st.subheader("About")
    st.write("Personal Assistant")
    st.write("Version 1.0")
    st.write("Python-powered personal assistant interface.")

    st.caption("More settings will be introduced in future updates.")
    
#Notes Sheets 
elif page == "Notes Sheets":
    st.title("📝 Notes Sheets")
    st.write("Create and organise your personal notes.")

    if "notes" not in st.session_state:
        st.session_state.notes = []

    st.subheader("Create a new note")

    with st.form("create_note_form"):
        new_title = st.text_input("Note title")
        new_content = st.text_area("Write your note here")
        add_note = st.form_submit_button("Save Note")

        if add_note:
            if new_title.strip() and new_content.strip():
                st.session_state.notes.append({
                    "title": new_title.strip(),
                    "content": new_content.strip()
                })
                st.success("Your note has been saved!")
            else:
                st.warning("Please enter a title and note.")

    st.divider()
    st.subheader("Your saved notes")

    if st.session_state.notes:
        note_index = st.selectbox(
            "Choose a note",
            range(len(st.session_state.notes)),
            format_func=lambda i: st.session_state.notes[i]["title"]
        )

        selected_note = st.session_state.notes[note_index]

        edited_title = st.text_input(
            "Edit title",
            value=selected_note["title"],
            key=f"edit_title_{note_index}"
        )

        edited_content = st.text_area(
            "Edit note",
            value=selected_note["content"],
            key=f"edit_content_{note_index}"
        )

        if st.button("Update Note"):
            if edited_title.strip() and edited_content.strip():
                selected_note["title"] = edited_title.strip()
                selected_note["content"] = edited_content.strip()
                st.success("Note updated!")
                st.rerun()
            else:
                st.warning("Title and content cannot be empty.")

        if st.button("Delete Note"):
            st.session_state.notes.pop(note_index)
            st.success("Note deleted!")
            st.rerun()

    else:
        st.info("You haven't created any notes yet.")
# ABOUT US
elif page == "About Us":
    st.title("🤖 About Personal Assistant")

    st.write(
        "Welcome to Personal Assistant, "
        "your personal digital workspace."
    )

    st.divider()

    st.subheader("🌟 Who We Are")

    st.write(
        "Personal Assistant is an AI-powered project "
        "designed to help people organise their work, "
        "manage projects, create websites and access "
        "useful digital tools in one place."
    )

    st.subheader("🎯 Our Mission")

    st.write(
        "Our mission is to make digital work easier "
        "by providing a simple platform where users "
        "can manage tasks, projects and creative ideas."
    )

    st.subheader("🚀 Our Vision")

    st.write(
        "Our vision is to develop a powerful personal "
        "assistant that can help users work smarter, "
        "save time and bring their ideas to life."
    )

    st.subheader("🛠️ What Personal Assistant Offers")

    st.markdown("""
    - AI Assistant
    - Website Creator
    - Website Manager
    - Project Management
    - Notes Sheets
    - Tools and Plugins
    - Personal Settings
    """)

    st.divider()

    st.subheader("🔮 Future Development")

    st.write(
        "We plan to introduce advanced AI features, "
        "database storage, website management tools, "
        "and more powerful integrations in future updates."
    )

    st.success("Thank you for being part of Personal Assistant!")
