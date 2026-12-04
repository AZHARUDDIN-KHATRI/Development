import os
import requests
from dotenv import load_dotenv

load_dotenv()

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

HEADERS = {
    "Authorization": f"Bearer {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json"
}

def get_pr_diff(diff_url: str) -> str:
    """Fetches the raw code diff of a Pull Request."""
    diff_headers = {
        "Authorization": f"Bearer {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3.diff"
    }
    response = requests.get(diff_url, headers=diff_headers)
    if response.status_code == 200:
        return response.text
    return ""

def post_pr_comment(comments_url: str, review_body: str):
    """Posts the AI review as a comment on the GitHub PR."""
    payload = {
        "body": f"## 🛡️ CodeGuardian AI - Automated PR Review\n\n{review_body}\n\n---\n*Powered by Autonomous AI DevSecOps Agent*"
    }
    response = requests.post(comments_url, json=payload, headers=HEADERS)
    return response.status_code == 201
