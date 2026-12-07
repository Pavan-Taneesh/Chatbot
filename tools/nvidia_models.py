import os
from openai import OpenAI
for line in open(".env", encoding="utf-8"):
    if line.startswith("NVIDIA_API_KEY="):
        os.environ["NVIDIA_API_KEY"] = line.split("=", 1)[1].strip()
c = OpenAI(base_url="https://integrate.api.nvidia.com/v1", api_key=os.environ["NVIDIA_API_KEY"])
for m in sorted(x.id for x in c.models.list().data):
    print(m)
