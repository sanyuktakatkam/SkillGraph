
import os
from dotenv import load_dotenv
from google import genai
import streamlit as st

load_dotenv()


API_KEY = st.secrets.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")



def get_gemini_response(user_message, detected_skills=None, chat_history=None):

    if not API_KEY:
        return "Gemini API key not found. Please check your .env file."

    try:
        client = genai.Client(api_key=API_KEY)

        skills = detected_skills or []
        history = chat_history or []

        prompt = f"""
        You are SkillGraph AI Mentor, a helpful programming mentor.

        The user's detected technical skills are:
        {skills}

        Previous conversation:
        {history}

        User's question:
        {user_message}

        Instructions:
        1. Explain programming concepts in simple language.
        2. Give practical examples where useful.
        3. Help users understand coding errors.
        4. Suggest ways to improve their programming skills.
        5. Adapt explanations to the user's detected skills.
        6. Use a friendly, professional teaching style.
        7. Whenever you provide Python or other programming code,
           format it using proper Markdown code blocks with the
           correct language name, such as ```python.
        8. Keep code properly indented and on separate lines.
        9. Explain the code briefly after the code block.
        10. Never put an entire code example in one paragraph.
        """

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt
        )

        return response.text or "Sorry, I couldn't generate a response."

    except Exception as e:
        return f"Gemini API error: {str(e)}"

