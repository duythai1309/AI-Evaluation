import json
import logging
import os
from typing import Optional, cast
from langevals_core.base_evaluator import (
    MAX_TOKENS_HARD_LIMIT,
    BaseEvaluator,
    EvaluatorEntry,
    EvaluationResult,
    LLMEvaluatorSettings,
    SingleEvaluationResult,
    EvaluationResultSkipped,
    Money,
)
from langevals_core.image_support import build_content_parts
from pydantic import Field
import litellm
from litellm import Choices, Message
from litellm.files.main import ModelResponse
from litellm.cost_calculator import completion_cost
import dspy

logger = logging.getLogger("eval_platform.llm_judge")


class CustomLLMScoreEntry(EvaluatorEntry):
    input: Optional[str] = None
    output: Optional[str] = None
    contexts: Optional[list[str]] = None


class CustomLLMScoreSettings(LLMEvaluatorSettings):
    prompt: str = Field(
        default="You are an LLM evaluator. Please score from 0.0 to 1.0 how likely the user is to be satisfied with this answer, from 0.0 being not satisfied at all to 1.0 being completely satisfied",
        description="The system prompt to use for the LLM to run the evaluation",
    )
    choice_scores: Optional[dict[str, float]] = Field(
        default=None,
        description=(
            "Bật chế độ chấm bằng NHÃN RỜI RẠC, vd {'A':1.0,'B':0.75,...}. "
            "Có giá trị: model chỉ chọn một chữ cái, HỆ THỐNG map ra điểm — "
            "ổn định hơn hẳn để model tự sinh số thực. "
            "None: giữ hành vi cũ (model trả final_score 0.0–1.0)."
        ),
    )
    few_shot: Optional[list[dict]] = Field(
        default=None,
        description=(
            "Message user/assistant hiệu chuẩn, chèn giữa system và turn thật. "
            "Mỗi phần tử: {'role': 'user'|'assistant', 'content': str}."
        ),
    )


class CustomLLMScoreResult(EvaluationResult):
    score: float = Field(
        default=0.0, description="The score given by the LLM, according to the prompt"
    )
    choice: Optional[str] = Field(
        default=None,
        description="Nhãn model đã chọn khi dùng choice_scores (None nếu chấm bằng số)",
    )


class CustomLLMScoreEvaluator(
    BaseEvaluator[CustomLLMScoreEntry, CustomLLMScoreSettings, CustomLLMScoreResult]
):
    """
    Use an LLM as a judge with custom prompt to do a numeric score evaluation of the message.
    """

    name = "LLM-as-a-Judge Score Evaluator"
    category = "custom"
    env_vars = []
    default_settings = CustomLLMScoreSettings()
    is_guardrail = False

    def evaluate(self, entry: CustomLLMScoreEntry) -> SingleEvaluationResult:
        if self.env:
            for key, env in self.env.items():
                os.environ[key] = env

        if not entry.input and not entry.output and not entry.contexts:
            return EvaluationResultSkipped(details="No content to evaluate")

        # `task` cố ý KHÔNG truyền: prompt đã là system message bên dưới. Trước đây
        # truyền vào đây khiến toàn bộ prompt bị gửi HAI lần mỗi request — tốn token
        # và lặp hướng dẫn dài ngay trước câu trả lời làm loãng attention khỏi nội
        # dung cần chấm. Nhánh dspy (không có system role) vẫn tự ghép lại bên dưới.
        content = build_content_parts(
            input=entry.input,
            output=entry.output,
            contexts=entry.contexts,
        )

        # Token counting uses the plain-text version for estimation
        content_text = content if isinstance(content, str) else " ".join(
            p["text"] for p in content if p.get("type") == "text"  # type: ignore
        )
        total_tokens = len(
            litellm.encode(  # type: ignore
                model=self.settings.model, text=f"{self.settings.prompt} {content_text}"
            )
        )
        max_tokens = min(self.settings.max_tokens, MAX_TOKENS_HARD_LIMIT)
        if total_tokens > max_tokens:
            return EvaluationResultSkipped(
                details=f"Total tokens exceed the maximum of {max_tokens}: {total_tokens}"
            )

        cost = None
        choice_scores = self.settings.choice_scores

        if "atla-selene" in self.settings.model:

            if choice_scores:
                letters = sorted(choice_scores)

                class LLMJudge(dspy.Signature):
                    content: str = dspy.InputField()
                    reasoning: str = dspy.OutputField()
                    choice: str = dspy.OutputField(desc=f"one of {', '.join(letters)}")

            else:

                class LLMJudge(dspy.Signature):  # type: ignore[no-redef]
                    content: str = dspy.InputField()
                    reasoning: str = dspy.OutputField()
                    final_score: float = dspy.OutputField()

            judge = dspy.Predict(LLMJudge.with_instructions(self.settings.prompt))
            judge.set_lm(lm=dspy.LM(model=self.settings.model))
            # dspy path always uses plain text
            dspy_content = content if isinstance(content, str) else content_text

            arguments = judge(content=dspy_content)

        else:
            if choice_scores:
                letters = sorted(choice_scores)
                verdict_field = {
                    "choice": {
                        "type": "string",
                        "enum": letters,
                        "description": (
                            "exactly ONE letter from the Rating Rubric. Do not output a "
                            "numeric score — the system maps the letter to a score."
                        ),
                    }
                }
                required = ["reasoning", "choice"]
            else:
                verdict_field = {
                    "final_score": {
                        "type": "number",
                        "description": "your final score for the task",
                    }
                }
                required = ["reasoning", "final_score"]

            messages: list[dict] = [
                {
                    "role": "system",
                    # Không nối thêm chuỗi tiếng Anh vào cuối prompt tiếng Việt:
                    # tool_choice đã ép model gọi hàm nên câu "always output a valid
                    # json" là thừa, lại tạo dấu chấm kép ở cuối JUDGE_PROMPT.
                    "content": self.settings.prompt,
                },
            ]
            # Ví dụ hiệu chuẩn đứng GIỮA system và ca thật — model thấy dạng đầu ra
            # đúng và thấy ranh giới giữa các band trước khi phải tự quyết.
            for msg in self.settings.few_shot or []:
                role = msg.get("role")
                if role in ("user", "assistant") and msg.get("content"):
                    messages.append({"role": role, "content": msg["content"]})
            messages.append({"role": "user", "content": content})

            tools = [
                {
                    "type": "function",
                    "function": {
                        "name": "evaluation",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                # reasoning khai TRƯỚC verdict: model sinh field theo
                                # thứ tự schema, nên lập luận xong mới chốt kết luận.
                                "reasoning": {
                                    "type": "string",
                                    "description": "break down the task and explain your reasoning step by step, quoting verbatim evidence, BEFORE deciding the verdict",
                                },
                                **verdict_field,
                            },
                            "required": required,
                        },
                        "description": "use this function to write your thoughts on the reasoning, then decide the verdict with this json structure",
                    },
                },
            ]
            tool_choice = {"type": "function", "function": {"name": "evaluation"}}

            # Không có timeout/retry thì một kết nối OpenRouter/provider bị rớt giữa
            # chừng (chunked read đứt) sẽ TREO cuộc gọi vô thời hạn — cả run offline
            # eval chạy TUẦN TỰ từng judge một nên một cuộc gọi treo là đứng khựng cả
            # run, trông như đơ chứ không phải lỗi hiện ra. timeout để lỗi mạng thoảng
            # qua nổi lên như exception (đã có except ở judge.py xử lý, hiện "–" +
            # lý do) thay vì treo; num_retries để tự thử lại vài lần trước khi báo lỗi,
            # vì lỗi rớt kết nối kiểu này thường qua khỏi ngay ở lần gọi lại.
            response = litellm.completion(
                model=self.settings.model,
                messages=messages,
                tools=tools,
                tool_choice=tool_choice,  # type: ignore
                timeout=60,
                num_retries=2,
            )

            response = cast(ModelResponse, response)
            choice = cast(Choices, response.choices[0])
            arguments = json.loads(
                cast(Message, choice.message).tool_calls[0].function.arguments  # type: ignore
            )
            cost = completion_cost(completion_response=response)

        if choice_scores:
            picked = str(arguments["choice"]).strip().upper()
            if picked not in choice_scores:
                return EvaluationResultSkipped(
                    details=f"judge trả choice không hợp lệ: {picked!r} (hợp lệ: {sorted(choice_scores)})"
                )
            return CustomLLMScoreResult(
                score=choice_scores[picked],
                choice=picked,
                details=arguments["reasoning"],
                cost=Money(amount=cost, currency="USD") if cost else None,
            )

        return CustomLLMScoreResult(
            score=arguments["final_score"],
            details=arguments["reasoning"],
            cost=Money(amount=cost, currency="USD") if cost else None,
        )
