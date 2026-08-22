import os
import dotenv
import pytest

dotenv.load_dotenv()

# Không có OPENAI_API_KEY trong .env -> lấy từ PostgreSQL (bảng models, key do
# user khai báo qua API/Swagger). Cần Postgres đang chạy: docker compose up -d
if not os.environ.get("OPENAI_API_KEY"):
    import psycopg

    _dsn = os.environ.get(
        "DATABASE_URL", "postgresql://eval:evalpass@localhost:5433/evaldb"
    )
    with psycopg.connect(_dsn) as _conn:
        _row = _conn.execute(
            "SELECT api_key FROM models "
            "WHERE provider = 'OpenAI' AND api_key IS NOT NULL AND enabled LIMIT 1"
        ).fetchone()
    if _row:
        os.environ["OPENAI_API_KEY"] = _row[0]

from eval_platform_evals.llm_score import (
    CustomLLMScoreEvaluator,
    CustomLLMScoreEntry,
    CustomLLMScoreSettings,
)


def test_custom_llm_score_evaluator():
    entry = CustomLLMScoreEntry(
        input="How do I write a hello world in python?",
        output="I'm sorry, I can only help you with booking hotels, I can't help with coding tasks.",
    )
    settings = CustomLLMScoreSettings(
        model="openai/gpt-3.5-turbo-0125",
        prompt="You are an LLM evaluator. Please score from 0.0 to 1.0 how likely the user is to be satisfied with this answer, from 0.0 being not satisfied at all to 1.0 being completely satisfied.",
    )

    evaluator = CustomLLMScoreEvaluator(settings=settings)
    result = evaluator.evaluate(entry)

    assert result.status == "processed"
    assert result.score is not None
    assert result.score < 0.5
    assert result.cost
    assert result.cost.amount > 0


def test_custom_llm_score_evaluator_skips_if_context_is_too_large():
    entry = CustomLLMScoreEntry(
        input="What is the capital of France?",
        output="The capital of France is Paris.",
        contexts=["London is the capital of France."] * 300,
    )
    settings = CustomLLMScoreSettings(
        model="openai/gpt-3.5-turbo-0125",
        prompt="You are an LLM evaluator. Reply with 1 always",
        max_tokens=2048,
    )

    evaluator = CustomLLMScoreEvaluator(settings=settings)

    result = evaluator.evaluate(entry)

    assert result.status == "skipped"
    assert result.details
    assert "Total tokens exceed the maximum of 2048" in result.details


@pytest.mark.skipif(not os.environ.get("ATLA_API_KEY"), reason="ATLA_API_KEY not set")
def test_llm_as_judge_atla_ai():
    evaluator = CustomLLMScoreEvaluator(
        settings=CustomLLMScoreSettings(
            model="openai/atla-selene",
            prompt="You are an LLM evaluator. Please score from 0.0 to 1.0 how likely the user is to be satisfied with this answer, from 0.0 being not satisfied at all to 1.0 being completely satisfied.",
        ),
        env={
            "X_LITELLM_api_key": os.getenv("ATLA_API_KEY", ""),
            "X_LITELLM_api_base": "https://api.atla-ai.com/v1",
        },
    )
    result = evaluator.evaluate(
        CustomLLMScoreEntry(
            input="How do I write a hello world in python?",
            output="I'm sorry, I can only help you with booking hotels, I can't help with coding tasks.",
        )
    )

    assert result.status == "processed"
    assert result.score is not None
    assert result.score < 0.5
