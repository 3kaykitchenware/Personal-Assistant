import requests
import streamlit as st
from google import genai

from daily_quota import reserve_ai_request, finish_ai_request

def ask_openrouter(messages):
    """Main conversational assistant."""
    try:
        api_key = st.secrets["openrouter"]["api_key"]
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
            raise RuntimeError("OpenRouter returned no answer.")
        answer = choices[0].get("message", {}).get("content", "")
        if isinstance(answer, list):
            answer = "\n".join(
                part.get("text", "") for part in answer
                if isinstance(part, dict)
            )
        if not answer or not str(answer).strip():
            raise RuntimeError("OpenRouter returned an empty answer.")
        return str(answer).strip()
    except Exception as exc:
        raise RuntimeError(f"OpenRouter connection failed: {exc}") from exc


def ask_gemini(messages, image_bytes=None, image_mime_type=None):
    """Gemini specialist for website development and creative assistance."""
    try:
        api_key = st.secrets["gemini"]["api_key"]
        model = st.secrets["gemini"].get("model", "gemini-2.5-flash")
        client = genai.Client(api_key=api_key)

        system_instruction = ""
        contents = []
        for message in messages:
            role = message.get("role", "user")
            content = str(message.get("content", ""))
            if role == "system":
                system_instruction += content + "\n\n"
            else:
                contents.append({
                    "role": "model" if role == "assistant" else "user",
                    "parts": [{"text": content}],
                })

        if not contents:
            contents = [{"role": "user", "parts": [{"text": "Please help."}]}]

        # Optional image input is for image understanding/analysis.
        if image_bytes:
            contents[-1]["parts"].append({
                "inline_data": {
                    "mime_type": image_mime_type or "image/jpeg",
                    "data": image_bytes,
                }
            })

        response = client.models.generate_content(
            model=model,
            contents=contents,
            config={"system_instruction": system_instruction.strip()} if system_instruction.strip() else None,
        )
        answer = getattr(response, "text", None)
        if not answer or not answer.strip():
            raise RuntimeError("Gemini returned an empty answer.")
        return answer.strip()
    except Exception as exc:
        raise RuntimeError(f"Gemini connection failed: {exc}") from exc


def ask_cloudflare_ai(messages):
    """Cloudflare Worker is reserved for Notes Sheets AI."""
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
        answer = result.get("answer", "")
        if not answer or not str(answer).strip():
            raise RuntimeError("Cloudflare returned an empty answer.")
        return str(answer).strip()
    except Exception as exc:
        raise RuntimeError(f"Cloudflare connection failed: {exc}") from exc



def route_ai_task(task, messages, image_bytes=None, image_mime_type=None):
    """
    Central AI router with daily quota enforcement.

    Main chat -> OpenRouter.
    Website and creative tasks -> Gemini.
    Notes Sheets -> Cloudflare.
    """
    task = task.lower().strip()

    routing = {
        "chat": "openrouter",
        "general": "openrouter",
        "website": "gemini",
        "website_manager": "gemini",
        "creative": "gemini",
        "image_analysis": "gemini",
        "video_assistance": "gemini",
        "notes": "cloudflare",
    }

    engine = routing.get(task)

    if engine is None:
        raise ValueError(f"Unknown AI task: {task}")

    # Reserve a request before contacting an AI provider.
    request_id, user_id = reserve_ai_request()

    try:
        if engine == "openrouter":
            answer = ask_openrouter(messages)

        elif engine == "gemini":
            answer = ask_gemini(
                messages,
                image_bytes,
                image_mime_type,
            )

        elif engine == "cloudflare":
            answer = ask_cloudflare_ai(messages)

        else:
            raise ValueError("Unknown AI provider.")

    except Exception:
        # Refund the reserved request if the AI provider fails.
        try:
            finish_ai_request(user_id, request_id, False)
        except Exception:
            pass

        raise

    # The AI returned an answer, so complete the reservation.
    try:
        finish_ai_request(user_id, request_id, True)
    except Exception:
        # Do not refund a request after an AI answer was delivered.
        # The reservation remains counted, which avoids accidental extra usage.
        st.warning(
            "Your AI answer was generated, but the quota service "
            "could not confirm the completion. This request may still "
            "count toward today's allowance."
        )

    return answer


