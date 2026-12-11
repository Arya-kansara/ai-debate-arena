import os
from dotenv import load_dotenv

load_dotenv(override=True)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-change-me")
    DATABASE_URL = os.getenv("DATABASE_URL")
    GROQ_API_KEY = os.getenv("GROQ_API_KEY")
    GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

    TURN_SECONDS = int(os.getenv("TURN_SECONDS", "60"))
    MAX_WORDS_PER_TURN = int(os.getenv("MAX_WORDS_PER_TURN", "150"))  # ~60s of speech
    # Hybrid evaluation triggers when |PRO - CON| (main judge) <= CLOSE_THRESHOLD
    CLOSE_THRESHOLD = int(os.getenv("CLOSE_THRESHOLD", "5"))
    HYBRID_JUDGE_WEIGHT = float(os.getenv("HYBRID_JUDGE_WEIGHT", "0.7"))  # rule-based gets the rest
    DRAW_MARGIN = float(os.getenv("DRAW_MARGIN", "1.0"))  # final hybrid gap <= this => draw
    MEMORY_RECALL = int(os.getenv("MEMORY_RECALL", "4"))
