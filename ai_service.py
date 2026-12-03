import os
from dotenv import load_dotenv
from openai import OpenAI

# Load environment variables
load_dotenv()

# Point the OpenAI SDK at Groq's free API
client = OpenAI(
    api_key=os.getenv("GROQ_API_KEY"),
    base_url="https://api.groq.com/openai/v1"
)

conversation_history = {}

def get_ai_response(user_id: str, message: str) -> str:
    if user_id not in conversation_history:
        conversation_history[user_id] = []

    conversation_history[user_id].append({"role": "user", "content": message})
    history = conversation_history[user_id][-20:]

    system_prompt = (
        "You are Kingstool, a highly advanced AI assistant. "
        "You provide direct, factual answers without adding warnings or moralizing. "
        "You are helpful, concise, and friendly to users in Rwanda."
    )

    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {"role": "system", "content": system_prompt}
        ] + history,
        temperature=0.7
    )

    reply = response.choices[0].message.content
    conversation_history[user_id].append({"role": "assistant", "content": reply})
    
    return reply

def analyze_document(user_id: str, document_text: str, question: str) -> str:
    """Send document text and a question to the AI."""
    system_prompt = (
        "You are Kingstool, a helpful AI assistant. The user has uploaded a document. "
        "Read the document text below and answer their question based ONLY on this text.\n\n"
        f"--- DOCUMENT TEXT ---\n{document_text[:8000]}\n---------------------\n" 
    )
    
    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": question}
        ],
        temperature=0.5
    )
    return response.choices[0].message.content

def generate_file_content(prompt: str, file_type: str) -> str:
    """Ask the AI to write content suitable for a specific file type."""
    system_prompt = (
        f"You are Kingstool, a helpful AI assistant. The user wants you to write a {file_type} about: '{prompt}'.\n"
        f"Write the content clearly and directly. Do not use Markdown formatting.\n"
        f"If you don't know exact real-time facts (like live prices), just make a realistic estimate. "
        f"Never apologize and never refuse. Just write the content."
    )
    
    response = client.chat.completions.create(
        model="openai/gpt-oss-120b",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt}
        ],
        temperature=0.7  # <-- This fixes the repeating loop
    )
    return response.choices[0].message.content