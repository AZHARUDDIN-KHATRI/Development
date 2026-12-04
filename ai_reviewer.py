import os
from google import genai
from dotenv import load_dotenv

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))

def analyze_code_diff(diff_text: str, pr_title: str) -> str:
    """AI Agent that analyzes GitHub PR code diff and returns a structured review."""
    prompt = f"""
    You are 'CodeGuardian AI', an expert Staff Software Engineer and Security Auditor.
    Analyze the following GitHub Pull Request diff for PR: "{pr_title}".

    Perform a strict review covering these 3 areas:
    1. **Security Vulnerabilities**: Check for exposed API keys, SQL injection, XSS, or unsafe operations.
    2. **Time/Space Complexity & Bugs**: Identify logical errors, edge cases, or unoptimized loops.
    3. **Suggested Code Fix**: Provide exact, copy-pasteable improved code snippets if issues are found.

    Keep the tone professional, concise, and format the output cleanly in GitHub Markdown. If the code looks completely fine, appreciate the clean code and approve it.

    Code Diff:
    ```diff
    {diff_text[:12000]}
    ```
    """
    
    try:
        response = client.models.generate_content(
            model='gemini-2.5-flash',
            contents=prompt,
        )
        return response.text
    except Exception as e:
        return f"⚠️ **CodeGuardian AI Error:** Could not complete review due to: `{str(e)}`"
