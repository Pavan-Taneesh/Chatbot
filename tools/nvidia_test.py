import os, time
from openai import OpenAI
for line in open(".env", encoding="utf-8"):
    if line.startswith("NVIDIA_API_KEY="):
        os.environ["NVIDIA_API_KEY"] = line.split("=", 1)[1].strip()
c = OpenAI(base_url="https://integrate.api.nvidia.com/v1", api_key=os.environ["NVIDIA_API_KEY"], timeout=120)
models = [
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    "mistralai/mistral-large-4-1t-a52b",
    "moonshotai/kimi-k3.1-pro",
]
q = "Recommend 3 anime like Death Note. One line each, say why. No spoilers."
for m in models:
    t = time.time()
    try:
        r = c.chat.completions.create(model=m, messages=[{"role": "user", "content": q}], max_tokens=1500)
        msg = r.choices[0].message
        print(f"\n=== {m} ({time.time()-t:.1f}s) finish={r.choices[0].finish_reason} ===")
        print("CONTENT:", msg.content)
        print("REASONING:", str(getattr(msg, "reasoning_content", None))[:200])
    except Exception as e:
        print(f"\n=== {m} FAILED: {str(e)[:150]}")
