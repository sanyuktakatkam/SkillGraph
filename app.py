import streamlit as st
import sqlite3
import json
import math
import textwrap
import hashlib
import secrets
import hmac
from html import escape
from datetime import datetime

from modules.analyzer import analyze_python_code
from modules.skill_detector import detect_skills
from gemini_helper import get_gemini_response


def get_database_connection():
    return sqlite3.connect("skillgraph_history.db")


def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        salt,
        600000
    ).hex()


def create_user(name, email, password):
    conn = get_database_connection()
    cursor = conn.cursor()

    salt = secrets.token_bytes(16)
    password_hash = hash_password(password, salt)

    try:
        cursor.execute("""
            INSERT INTO users (name, email, password_hash, salt)
            VALUES (?, ?, ?, ?)
        """, (
            name.strip(),
            email.lower().strip(),
            password_hash,
            salt.hex()
        ))

        conn.commit()
        return True, "Account created successfully!"

    except sqlite3.IntegrityError:
        return False, "This email is already registered."

    finally:
        conn.close()


def authenticate_user(email, password):
    conn = get_database_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT id, name, password_hash, salt FROM users WHERE email = ?",
        (email.lower().strip(),)
    )

    user = cursor.fetchone()
    conn.close()

    if user:
        user_id, name, stored_hash, salt = user
        entered_hash = hash_password(
            password,
            bytes.fromhex(salt)
        )

        if hmac.compare_digest(entered_hash, stored_hash):
            return {
                "id": user_id,
                "name": name,
                "email": email.lower().strip()
            }

    return None


def initialize_database():
    conn = get_database_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS analysis_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_name TEXT,
            created_at TEXT,
            imports TEXT,
            functions TEXT,
            classes TEXT,
            skills TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            salt TEXT NOT NULL
        )
    """)

    columns = [
        column[1]
        for column in cursor.execute(
            "PRAGMA table_info(analysis_history)"
        ).fetchall()
    ]

    if "user_id" not in columns:
        cursor.execute(
            "ALTER TABLE analysis_history ADD COLUMN user_id INTEGER"
        )
    
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS roadmap_progress (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        topic TEXT NOT NULL,
        subtopic TEXT NOT NULL,
        completed INTEGER DEFAULT 0,
        UNIQUE(user_id, topic, subtopic)
    )
""")

    conn.commit()
    conn.close()

def get_roadmap_progress(user_id, topic, subtopic):
    conn = get_database_connection()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT completed FROM roadmap_progress
        WHERE user_id = ? AND topic = ? AND subtopic = ?
    """, (user_id, topic, subtopic))

    result = cursor.fetchone()
    conn.close()

    return bool(result[0]) if result else False


def save_roadmap_progress(user_id, topic, subtopic, key):
    completed = int(st.session_state[key])

    conn = get_database_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO roadmap_progress
        (user_id, topic, subtopic, completed)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id, topic, subtopic)
        DO UPDATE SET completed = excluded.completed
    """, (user_id, topic, subtopic, completed))

    conn.commit()
    conn.close()


def save_analysis(project_name, result, skills, user_id):
    conn = get_database_connection()
    cursor = conn.cursor()

    cursor.execute("""
        INSERT INTO analysis_history
        (project_name, created_at, imports, functions, classes, skills, user_id)
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        project_name,
        datetime.now().strftime("%d-%m-%Y %H:%M"),
        json.dumps(result.get("imports", [])),
        json.dumps(result.get("functions", [])),
        json.dumps(result.get("classes", [])),
        json.dumps(skills),
        user_id
    ))

    conn.commit()
    conn.close()


def get_history(user_id):
    conn = get_database_connection()
    cursor = conn.cursor()

    cursor.execute(
        "SELECT * FROM analysis_history WHERE user_id = ? ORDER BY id DESC",
        (user_id,)
    )

    records = cursor.fetchall()
    conn.close()

    return records


def delete_analysis(record_id, user_id):
    conn = get_database_connection()
    cursor = conn.cursor()

    cursor.execute(
        "DELETE FROM analysis_history WHERE id = ? AND user_id = ?",
        (record_id, user_id)
    )

    conn.commit()
    conn.close()


def normalize_value(value):
    if value is None:
        return []

    if isinstance(value, list):
        return value

    if isinstance(value, tuple):
        return list(value)

    if isinstance(value, str):
        return [value] if value.strip() else []

    return [value]


def combine_analysis_results(results):
    combined = {
        "status": "success",
        "imports": [],
        "functions": [],
        "classes": []
    }

    for result in results:
        if not isinstance(result, dict):
            continue

        if result.get("status") not in (None, "success"):
            combined["status"] = result.get("status")
            return combined

        for key in ["imports", "functions", "classes"]:
            combined[key].extend(
                normalize_value(result.get(key))
            )

    for key in ["imports", "functions", "classes"]:
        combined[key] = list(dict.fromkeys(combined[key]))

    return combined


initialize_database()

st.set_page_config(
    page_title="SkillGraph",
    page_icon="🎯",
    layout="wide"
)



st.markdown("""
<style>
.stApp {
    background-color: #D8E0E9;
    color: #263445;
}

[data-testid="stHeader"] {
    background-color: #D8E0E9;
}

[data-testid="stSidebar"] {
    background-color: #202B3C;
}

[data-testid="stSidebar"] * {
    color: #F1F4F8;
}

[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
    color: #D5DDE8;
}

h1, h2, h3 {
    color: #26374B;
}

p, label {
    color: #34465B;
}

.stButton > button {
    background-color: #4B83B8;
    color: #FFFFFF;
    border: none;
    border-radius: 7px;
    padding: 8px 18px;
}

.stButton > button:hover {
    background-color: #376B9D;
    color: #FFFFFF;
    border: none;
}

[data-testid="stMetric"] {
    background-color: #F4F6F8;
    padding: 16px;
    border-radius: 8px;
    border: 1px solid #C5D0DC;
}

[data-testid="stMetricLabel"] {
    color: #526477 !important;
}

[data-testid="stMetricValue"] {
    color: #26374B !important;
}

[data-testid="stMetric"] * {
    color: #26374B;
}

[data-testid="stFileUploaderDropzone"] {
    background-color: #F4F6F8 !important;
    border: 1px dashed #8295AA !important;
    border-radius: 8px;
}

[data-testid="stFileUploaderDropzone"] button {
    background-color: #4B83B8 !important;
    color: #FFFFFF !important;
    border: none !important;
}

[data-testid="stFileUploaderDropzone"] button * {
    color: #FFFFFF !important;
}

[data-testid="stFileUploaderDropzone"] span {
    color: #34465B !important;
}

.stTextArea textarea {
    background-color: #F4F6F8 !important;
    color: #263445 !important;
    border: 1px solid #B8C5D3 !important;
    border-radius: 8px !important;
    font-family: Consolas, monospace !important;
}

.stTextArea textarea::placeholder {
    color: #718096 !important;
    opacity: 1;
}

.stTextArea textarea:focus {
    border: 1px solid #4B83B8 !important;
    box-shadow: 0 0 0 1px #4B83B8 !important;
}

[data-testid="stAlert"] > div {
    background-color: #DCE6F0 !important;
    border: 1px solid #B8C8D8 !important;
    border-left: 4px solid #4B83B8 !important;
    border-radius: 7px !important;
}

[data-testid="stAlert"] p {
    color: #263445 !important;
}

[data-testid="stAlert"] svg {
    color: #4B83B8 !important;
    fill: #4B83B8 !important;
}

[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p {
    font-size: 17px !important;
}

[data-testid="stSidebar"] label {
    font-size: 17px !important;
}

[data-testid="stSidebar"] h1,
[data-testid="stSidebar"] h2 {
    font-size: 27px !important;
}

/* AI Mentor response styling */
[data-testid="stChatMessage"] {
    color: #263445 !important;
}

[data-testid="stChatMessage"] [data-testid="stMarkdownContainer"] {
    color: #263445 !important;
}

[data-testid="stChatMessage"] h1,
[data-testid="stChatMessage"] h2,
[data-testid="stChatMessage"] h3,
[data-testid="stChatMessage"] h4 {
    color: #26374B !important;
}

[data-testid="stChatMessage"] p,
[data-testid="stChatMessage"] li,
[data-testid="stChatMessage"] strong {
    color: #263445 !important;
}

[data-testid="stChatMessage"] pre {
    background-color: #202B3C !important;
    border-radius: 8px !important;
}

[data-testid="stChatMessage"] pre code {
    color: #F1F4F8 !important;
}

/* AI Mentor chat input */
[data-testid="stChatInput"] {
    background-color: #F4F6F8 !important;
    border: 1px solid #B8C5D3 !important;
    border-radius: 10px !important;
}

[data-testid="stChatInput"] textarea {
    background-color: #F4F6F8 !important;
    color: #263445 !important;
    -webkit-text-fill-color: #263445 !important;
    caret-color: #263445 !important;
}

[data-testid="stChatInput"] textarea::placeholder {
    color: #718096 !important;
    -webkit-text-fill-color: #718096 !important;
    opacity: 1 !important;
}

[data-testid="stChatInput"] button {
    color: #4B83B8 !important;
}

</style>
""", unsafe_allow_html=True)


if "current_user" not in st.session_state:
    st.session_state.current_user = None


def clear_user_session():
    keys_to_clear = [
        "detected_skills",
        "saved_project_files",
        "project_uploader_version",
        "mentor_messages"
    ]

    for key in keys_to_clear:
        st.session_state.pop(key, None)


if st.session_state.current_user is None:

    st.title("🎯 SkillGraph")
    st.caption("AI-powered skill discovery and learning platform")

    st.divider()

    col1, col2, col3 = st.columns([1, 2, 1])

    with col2:

        st.subheader("Welcome to SkillGraph")

        auth_choice = st.radio(
            "Choose an option",
            ["Login", "Sign Up"],
            horizontal=True
        )

        if auth_choice == "Login":

            st.subheader("Login to your account")

            with st.form("login_form"):

                email = st.text_input("Email Address")
                password = st.text_input(
                    "Password",
                    type="password"
                )

                login_button = st.form_submit_button(
                    "Login",
                    use_container_width=True
                )

                if login_button:

                    if not email.strip() or not password:
                        st.warning("Please enter your email and password.")

                    else:
                        user = authenticate_user(email, password)

                        if user:
                            clear_user_session()
                            st.session_state.current_user = user
                            st.rerun()

                        else:
                            st.error("Invalid email or password.")

        else:

            st.subheader("Create a new account")

            with st.form("signup_form"):

                name = st.text_input("Full Name")
                email = st.text_input("Email Address")
                password = st.text_input(
                    "Create Password",
                    type="password"
                )
                confirm_password = st.text_input(
                    "Confirm Password",
                    type="password"
                )

                signup_button = st.form_submit_button(
                    "Create Account",
                    use_container_width=True
                )

                if signup_button:

                    if not name.strip() or not email.strip() or not password:
                        st.warning("Please fill in all the fields.")

                    elif "@" not in email or "." not in email.split("@")[-1]:
                        st.warning("Please enter a valid email address.")

                    elif len(password) < 8:
                        st.warning("Password must contain at least 8 characters.")

                    elif password != confirm_password:
                        st.error("Passwords do not match.")

                    else:
                        success, message = create_user(
                            name,
                            email,
                            password
                        )

                        if success:
                            st.success(message)
                            st.info("You can now log in using your new account.")

                        else:
                            st.error(message)


else:

    current_user = st.session_state.current_user
    user_id = current_user["id"]

    st.sidebar.title("SkillGraph")
    st.sidebar.write(f"Welcome, {current_user['name']}!")

    if st.sidebar.button("Logout", use_container_width=True):
        clear_user_session()
        st.session_state.current_user = None
        st.rerun()

    page = st.sidebar.radio(
        "Navigation",
        [
            "Dashboard",
            "Project Analysis",
            "Skill Graph",
            "Learning Roadmap",
            "AI Mentor",
            "Analysis History"
        ]
    )

    st.title("🎯 SkillGraph")
    st.caption("AI-powered skill discovery and learning platform")

    st.divider()

    if page == "Dashboard":

        st.header("Dashboard Overview")

        st.title(f"Welcome back, {current_user['name']}!")

        st.write(
            "Welcome to SkillGraph. Explore your technical skills, "
            "analyze your projects and plan your learning journey."
        )

        st.divider()

        col1, col2, col3 = st.columns(3)

        with col1:
            st.metric(
                "Detected Skills",
                len(st.session_state.get("detected_skills", []))
            )

        with col2:
            st.metric("Development Language", "Python")

        with col3:
            st.metric("AI Mentor", "Available")

        st.divider()

        st.subheader("Platform Features")

        col1, col2 = st.columns(2)

        with col1:
            with st.container(border=True):
                st.subheader("Project Analysis")
                st.write(
                    "Upload Python files and identify libraries, "
                    "functions and classes."
                )

            with st.container(border=True):
                st.subheader("Skill Graph")
                st.write(
                    "Explore the technical skills detected "
                    "from your projects."
                )

            with st.container(border=True):
                st.subheader("Learning Roadmap")
                st.write(
                    "Follow a structured path to develop "
                    "your technical skills."
                )

        with col2:
            with st.container(border=True):
                st.subheader("AI Mentor")
                st.write(
                    "Get programming explanations and guidance through AI."
                )

            with st.container(border=True):
                st.subheader("Analysis History")
                st.write(
                    "Access and review your previously analyzed projects."
                )

        st.divider()

        st.subheader("Recent Project Activity")

        history = get_history(user_id)

        if history:
            for record in history[:3]:
                with st.container(border=True):
                    st.write(f"**{record[1]}**")
                    st.caption(f"Analyzed on: {record[2]}")
        else:
            st.info(
                "No project analyses yet. Upload a Python project to get started."
            )


    elif page == "Project Analysis":

        st.header("📂 Project Analysis")

        st.write(
            "Upload multiple Python files or paste your code "
            "to discover the technical skills used in your project."
        )

        if "saved_project_files" not in st.session_state:
            st.session_state.saved_project_files = []

        if "project_uploader_version" not in st.session_state:
            st.session_state.project_uploader_version = 0

        def reset_project_upload():
            st.session_state.saved_project_files = []
            st.session_state.project_uploader_version += 1

        uploaded_files = st.file_uploader(
            "Upload Python Files",
            type=["py"],
            accept_multiple_files=True,
            key=f"project_file_uploader_{st.session_state.project_uploader_version}"
        )

        if uploaded_files:
            st.session_state.saved_project_files = [
                (file.name, file.getvalue())
                for file in uploaded_files
            ]

        saved_files = st.session_state.saved_project_files

        if saved_files:
            st.subheader("Selected Project Files")

            for file_name, file_data in saved_files:
                st.write(f"📄 {file_name}")

            st.button(
                "🔄 Replace Files",
                on_click=reset_project_upload
            )

        code = st.text_area(
            "Or paste your Python Code",
            height=250
        )

        if st.button("Analyze Project"):

            if saved_files:
                analysis_results = []

                for file_name, file_data in saved_files:
                    file_code = file_data.decode("utf-8")
                    file_result = analyze_python_code(file_code)
                    analysis_results.append(file_result)

                result = combine_analysis_results(analysis_results)

                project_name = ", ".join(
                    file_name for file_name, file_data in saved_files
                )

            elif code.strip():
                result = analyze_python_code(code)
                project_name = "Pasted Code"

            else:
                st.warning(
                    "Please upload Python files or paste your code."
                )
                st.stop()

            if result.get("status") not in (None, "success"):
                st.error("Project analysis could not be completed.")

            else:
                skills = detect_skills(result)

                st.session_state.detected_skills = skills

                save_analysis(
                    project_name,
                    result,
                    skills,
                    user_id
                )

                st.success("Project analyzed successfully!")

                st.subheader("Detected Libraries")
                st.write(result.get("imports", []))

                st.subheader("Detected Functions")
                st.write(result.get("functions", []))

                st.subheader("Detected Classes")
                st.write(result.get("classes", []))

                st.subheader("Detected Technical Skills")

                if skills:
                    for skill in skills:
                        st.write(f"✓ {skill}")
                else:
                    st.info("No technical skills detected.")


    elif page == "Skill Graph":

        st.header("Skill Graph")

        st.write(
            "A visual representation of the technical skills "
            "identified in your project."
        )

        st.divider()

        skills = st.session_state.get("detected_skills", [])

        if skills:

            st.subheader("Project Skill Network")

            st.caption(
                "The connections represent skills identified "
                "through your project's source code."
            )

            width = 760
            height = 520
            center_x = 380
            center_y = 250
            radius = 175

            svg = f"""
            <div style="
                background-color: #EAF0F5;
                border: 1px solid #B8C5D3;
                border-radius: 12px;
                padding: 15px;
                width: 100%;
                box-sizing: border-box;
            ">
            <svg viewBox="0 0 {width} {height}"
                 width="100%"
                 xmlns="http://www.w3.org/2000/svg">

                <circle cx="{center_x}" cy="{center_y}"
                        r="165"
                        fill="none"
                        stroke="#C1CEDB"
                        stroke-width="1.5"
                        stroke-dasharray="5 7"/>

                <circle cx="{center_x}" cy="{center_y}"
                        r="115"
                        fill="none"
                        stroke="#D0DAE4"
                        stroke-width="1"/>

            """

            positions = []

            for i, skill in enumerate(skills):
                angle = (
                    (2 * math.pi * i / len(skills))
                    - math.pi / 2
                )

                x = center_x + radius * math.cos(angle)
                y = center_y + radius * math.sin(angle)

                positions.append((x, y))

                svg += f"""
                <line x1="{center_x}" y1="{center_y}"
                      x2="{x}" y2="{y}"
                      stroke="#7895B2"
                      stroke-width="2.5"/>
                """

            svg += f"""
                <circle cx="{center_x}" cy="{center_y}"
                        r="66"
                        fill="#263B52"
                        stroke="#547A9F"
                        stroke-width="3"/>

                <text x="{center_x}" y="{center_y - 8}"
                      text-anchor="middle"
                      fill="#FFFFFF"
                      font-size="15"
                      font-weight="bold">
                    Your Project
                </text>

                <text x="{center_x}" y="{center_y + 15}"
                      text-anchor="middle"
                      fill="#DCE6F0"
                      font-size="12">
                    SkillGraph
                </text>
            """

            for i, skill in enumerate(skills):

                x, y = positions[i]

                skill_lines = textwrap.wrap(
                    str(skill),
                    width=14,
                    break_long_words=True,
                    break_on_hyphens=True
                )

                if not skill_lines:
                    skill_lines = [str(skill)]

                line_height = 13
                start_y = y - (
                    (len(skill_lines) - 1) * line_height / 2
                ) + 4

                text_lines = ""

                for line_index, line in enumerate(skill_lines):
                    safe_line = escape(line)

                    text_lines += f"""
                    <tspan x="{x}"
                           y="{start_y + line_index * line_height}">
                        {safe_line}
                    </tspan>
                    """

                svg += f"""
                <circle cx="{x}" cy="{y}"
                        r="60"
                        fill="#4B83B8"
                        stroke="#FFFFFF"
                        stroke-width="3"/>

                <text text-anchor="middle"
                      fill="#FFFFFF"
                      font-size="10"
                      font-weight="600">
                    {text_lines}
                </text>
                """

            svg += """
            </svg>
            </div>
            """

            st.components.v1.html(
                svg,
                height=700,
                scrolling=False
            )

            st.divider()

            col1, col2 = st.columns(2)

            with col1:
                st.metric("Total Skills Detected", len(skills))

            with col2:
                st.metric("Project Analysis", "Completed")

            st.subheader("Detected Skills")

            for index, skill in enumerate(skills, start=1):
                st.write(f"**{index}.** {skill}")

        else:

            st.info(
                "No skills available yet. Analyze a Python project "
                "to generate your Skill Graph."
            )


    
    elif page == "Learning Roadmap":

        st.header("📚 Learning Roadmap")
        st.write(
            "Follow a structured roadmap to improve your technical skills."
        )

        roadmap = {
            "Object-Oriented Programming": [
                "Classes and Objects",
                "Inheritance",
                "Polymorphism",
                "Encapsulation",
                "Abstraction"
            ],
            "Modular Programming": [
                "Functions",
                "Modules",
                "Packages",
                "File Handling"
            ],
            "Data Analysis": [
                "Python Basics",
                "NumPy",
                "Pandas",
                "Data Visualization"
            ],
            "Web Development": [
                "HTML",
                "CSS",
                "JavaScript",
                "Streamlit"
            ]
        }

        for topic, subtopics in roadmap.items():
            with st.expander(topic):
                for subtopic in subtopics:
                    key = f"roadmap_{user_id}_{topic}_{subtopic}"

                    if key not in st.session_state:
                        st.session_state[key] = get_roadmap_progress(
                            user_id, topic, subtopic
                        )

                    st.checkbox(
                        subtopic,
                        key=key,
                        on_change=save_roadmap_progress,
                        args=(user_id, topic, subtopic, key)
                    )

    elif page == "AI Mentor":

        st.header("🤖 SkillGraph AI Mentor")
        st.write(
            "Your personal AI programming assistant. "
            "Ask questions, understand concepts and improve your coding skills."
        )
        st.divider()

        if "mentor_messages" not in st.session_state:
            st.session_state.mentor_messages = []

        col1, col2 = st.columns([5, 1])

        with col2:
            if st.button("🗑️ Clear Chat"):
                st.session_state.mentor_messages = []
                st.rerun()

        if not st.session_state.mentor_messages:
            st.info(
                "Hello! I'm your SkillGraph AI Mentor. "
                "Ask me anything about Python, programming, "
                "data structures or your projects!"
            )

        for message in st.session_state.mentor_messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

        user_input = st.chat_input(
            "Ask your programming question..."
        )

        if user_input:
            st.session_state.mentor_messages.append({
                "role": "user",
                "content": user_input
            })

            with st.chat_message("user"):
                st.markdown(user_input)

            with st.chat_message("assistant"):
                with st.spinner("SkillGraph Mentor is thinking..."):
                    detected_skills = st.session_state.get(
                        "detected_skills", []
                    )
                    chat_history = st.session_state.mentor_messages[:-1]

                    response = get_gemini_response(
                        user_input,
                        detected_skills,
                        chat_history
                    )

                    st.write(response)

            st.session_state.mentor_messages.append({
                "role": "assistant",
                "content": response
            })

    elif page == "Analysis History":

        st.header("📜 Analysis History")
        records = get_history(user_id)

        if records:
            for record in records:
                with st.expander(
                    f"{record[1]} - {record[2]}"
                ):
                    st.write("**Detected Libraries:**")
                    st.write(json.loads(record[3]))

                    st.write("**Detected Functions:**")
                    st.write(json.loads(record[4]))

                    st.write("**Detected Classes:**")
                    st.write(json.loads(record[5]))

                    st.write("**Detected Skills:**")
                    st.write(json.loads(record[6]))

                    if st.button(
                        "Delete Analysis",
                        key=f"delete_{record[0]}"
                    ):
                        delete_analysis(record[0], user_id)
                        st.rerun()
        else:
            st.info("No analysis history available yet.")

