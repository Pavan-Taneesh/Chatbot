# Chatbot## Setup (Windows PowerShell)

```powershell
git clone https://github.com/Pavan-Taneesh/Chatbot.git
cd Chatbot
git checkout feature/chatbot-logic
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
Copy-Item .env.example .env
```

Open `.env`, set your own `GEMINI_API_KEY`. Never commit `.env` or share keys in chat.
Get a free key: https://aistudio.google.com/apikey

## Test backend

```powershell
python tests/run_domain_tests.py
python tests/chat_cli.py
```

## Run app

```powershell
streamlit run app.py
```

## Backend interface

```python
from chatbot.controller import handle_message
reply = handle_message(message, history)
# history = previous turns: [{"role": "user"|"assistant", "content": "..."}]
```
