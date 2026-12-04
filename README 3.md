# 🛡️ CodeGuardian AI - Autonomous PR Reviewer

An event-driven **DevSecOps AI Agent** built with **FastAPI** and **Google Gemini** that automatically reviews GitHub Pull Requests for security vulnerabilities, logical bugs, and performance bottlenecks in real time.

## 🚀 Key Features
- **Real-Time Webhook Listener:** Automatically triggers upon Pull Request creation or updates.
- **Security Auditing:** Detects exposed secrets, SQL injections, and unsafe code patterns.
- **Complexity & Bug Analysis:** Evaluates time/space complexity and edge cases.
- **Automated Code Fixes:** Posts actionable, copy-pasteable code patches directly as PR comments.

## 🛠️ Tech Stack
- **Backend:** Python, FastAPI, Uvicorn
- **AI Engine:** Google Gemini 2.5 Flash (`google-genai`)
- **Integration:** GitHub REST API & Webhooks
- **Containerization:** Docker

## ⚙️ Folder Structure
Place `main.py`, `ai_reviewer.py`, and `github_client.py` inside an `app/` folder along with an empty `__init__.py` file, and keep `requirements.txt` and `README.md` in the root folder.

## ⚙️ Local Setup
1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Create a `.env` file in the root directory:
   ```env
   GEMINI_API_KEY=your_gemini_api_key
   GITHUB_TOKEN=your_github_pat_token
   ```
3. Start the server:
   ```bash
   uvicorn app.main:app --reload
   ```
