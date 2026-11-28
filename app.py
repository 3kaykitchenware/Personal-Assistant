
import streamlit as st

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
    st.title("🤖 AI Assistant")
    st.write("Your conversation space.")

    st.warning("The AI engine has not been connected yet. This is a prototype.")

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.write(message["content"])

    prompt = st.chat_input("Type your message here...")

    if prompt:
        st.session_state.messages.append(
            {"role": "user", "content": prompt}
        )

        with st.chat_message("user"):
            st.write(prompt)

        reply = (
            "Thank you for your message! The AI brain will be connected "
            "in a future update. Your message is displayed in this prototype."
        )

        st.session_state.messages.append(
            {"role": "assistant", "content": reply}
        )

        with st.chat_message("assistant"):
            st.write(reply)

# WEBSITE CREATOR
elif page == "Website Creator":
    st.title("🌐 Website Creator")
    st.write("Start planning a new website project.")

    with st.form("website_form"):
        website_name = st.text_input("Website name")
        description = st.text_area("Describe the website you want to create")

        submitted = st.form_submit_button("Save Website Project")

        if submitted:
            if website_name.strip():
                st.session_state.projects.append({
                    "name": website_name.strip(),
                    "description": description.strip()
                })
                st.success("Your website project has been saved!")
            else:
                st.error("Please enter a website name.")

    st.caption("Automatic website generation will be added in a future version.")

# WEBSITE MANAGER
elif page == "Website Manager":
    st.title("🛠️ Website Manager")
    st.write("A workspace for managing your websites.")

    st.info(
        "Website editing, image uploads, product management and publishing "
        "features will be developed in a future update."
    )

    st.subheader("Planned features")
    st.write("- Edit website content")
    st.write("- Add images and products")
    st.write("- Change website appearance")
    st.write("- Manage website pages")
    st.write("- Publish website updates")

# MY PROJECTS
elif page == "My Projects":
    st.title("📁 My Projects")
    st.write("Your saved website projects.")

    if st.session_state.projects:
        for number, project in enumerate(st.session_state.projects, 1):
            with st.expander(f"{number}. {project['name']}"):
                st.write(project["description"] or "No description added.")
    else:
        st.info("You have not saved any projects yet.")

# TOOLS AND PLUGINS
elif page == "Tools & Plugins":
    st.title("🧩 Tools & Plugins")
    st.write("Your future collection of connected tools.")

    st.info("Plugin connections are not active yet.")

    st.subheader("Planned integrations")
    st.write("- AI tools")
    st.write("- Website tools")
    st.write("- Productivity tools")
    st.write("- External app integrations")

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

