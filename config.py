from dotenv import load_dotenv
from langchain_cerebras import ChatCerebras
import os
load_dotenv()
# Initialize Cerebras with LangChain
llm = ChatCerebras(
    model="qwen-3-32b", 
    api_key=os.getenv("CEREBRAS_API_KEY"),
    temperature=0,
)