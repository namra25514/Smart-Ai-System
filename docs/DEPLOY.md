# Deploying (not yet done: needs your account)
Docker: `docker build -t smartsupport .` then `docker run -p 8501:8501 smartsupport`.
Hugging Face Spaces (free, no card): create a Docker Space, upload this repo, set `LLM_API_KEY` as a secret, expose port 8501.
Render: new Web Service from the GitHub repo, runtime Docker, add `LLM_API_KEY` as an environment variable.
Data resets on free hosts because SQLite is stored on local disk. Keep the laptop demo as your fallback.
