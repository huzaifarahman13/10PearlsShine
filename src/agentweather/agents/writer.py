"""Optional Groq weather editor. Never send credentials in the message."""
import os

import requests


def groq_writer(prompt):
    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]},
        json={"model": "openai/gpt-oss-20b", "temperature": 0, "max_completion_tokens": 512,
              "reasoning_effort": "low", "messages": [{"role": "user", "content": prompt}]},
        timeout=(3, 12), allow_redirects=False,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"]
