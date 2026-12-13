import os
from dotenv import load_dotenv
from langchain_groq import ChatGroq

load_dotenv()

MODEL_NAME = "openai/gpt-oss-120b"
FALLBACK_MODEL = "openai/gpt-oss-20b"


def get_llm(temperature: float = 0, model: str = MODEL_NAME):
    return ChatGroq(model=model, temperature=temperature)


def structured_llm(schema):
    """Structured output with retry, then fallbacks if the model returns free text."""
    primary = get_llm().with_structured_output(schema, method="json_schema").with_retry(
        stop_after_attempt=2
    )
    same_model_tool_mode = get_llm().with_structured_output(schema)
    smaller_model = get_llm(model=FALLBACK_MODEL).with_structured_output(
        schema, method="json_schema"
    )
    return primary.with_fallbacks([same_model_tool_mode, smaller_model])
