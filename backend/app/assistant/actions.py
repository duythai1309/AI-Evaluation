"""Chạy action đã approve ở background để HTTP request không bị treo lâu."""
from __future__ import annotations

import logging
import threading
from typing import Any

from ..builders.evaluator.llm_provider import _find_chat_model
from ..core.config import ASSISTANT_MAX_HISTORY_MESSAGES
from ..repositories import assistant as assistant_repo
from .orchestrator import stream_reply
from .review_log import write_review_event
from .tools import ToolContext, execute_approved_tool

logger = logging.getLogger("eval_platform.assistant.actions")


def action_result_message(result: dict[str, Any]) -> str:
    if not result.get("ok"):
        return f"Không thể chạy hành động: {result.get('error', 'lỗi không xác định')}."
    data = result.get("data") or {}
    if data.get("operation") == "regenerate_inputs":
        generated = int(data.get("generated_count") or 0)
        target = int(data.get("target_count") or 0)
        return (
            f"Đã sinh lại {generated}/{target} inputs và cập nhật Data Builder draft."
            if not data.get("complete")
            else f"Đã sinh lại đủ {generated} inputs và cập nhật Data Builder draft."
        )
    if data.get("operation") == "generate_outputs":
        processed = int(data.get("processed_count") or 0)
        errors = len(data.get("errors") or [])
        if errors:
            return (
                f"Đã sinh output cho {max(0, processed - errors)}/{processed} items. "
                f"Có {errors} items lỗi; draft Data Builder đã được cập nhật."
            )
        return f"Đã sinh output cho {processed} items và cập nhật draft Data Builder."
    if data.get("operation") == "update_data_builder_draft":
        fields = ", ".join((data.get("patch") or {}).keys())
        return f"Đã cập nhật Data Builder draft: {fields}."
    if data.get("operation") == "suggest_data_builder_topics":
        content = len(data.get("content_topics") or [])
        failure = len(data.get("failure_topics") or [])
        mode = "thay thế bằng" if data.get("replace") else "bổ sung"
        return (
            f"Đã {mode} {content} chủ đề nội dung và {failure} kiểu lỗi "
            "trong Data Builder draft."
        )
    if data.get("operation") == "clear_data_builder_items":
        count = int(data.get("cleared_count") or 0)
        return f"Đã xóa {count} item khỏi Data Builder draft."
    if data.get("operation") == "patch_data_builder_item":
        item_id = data.get("item_id") or "item"
        fields = ", ".join((data.get("patch") or {}).keys())
        return f"Đã cập nhật {fields} cho item **{item_id}** trong Data Builder draft."
    if data.get("operation") == "remove_data_builder_item":
        item_id = data.get("item_id") or "item"
        return f"Đã xóa item **{item_id}** khỏi Data Builder draft."
    if data.get("operation") == "save_data_builder_dataset":
        name = data.get("name") or "Dataset"
        count = int(data.get("row_count") or 0)
        route = data.get("route")
        link = f" [Mở Dataset]({route})" if route else ""
        return f"Đã lưu **{name}** thành Draft Dataset với {count} rows.{link}"
    if data.get("operation") == "create_evaluation_set":
        name = data.get("name") or "Evaluation Set"
        version = data.get("version") or "v1.0"
        count = int(data.get("evaluator_count") or 0)
        route = data.get("route")
        link = f" [Mở Evaluation Set]({route})" if route else ""
        return (
            f"Đã tạo **{name}** {version} với {count} evaluator."
            f"{link}"
        )
    if data.get("operation") == "bulk_create_evaluation_sets":
        created = int(data.get("created_count") or 0)
        requested = int(data.get("requested_count") or 0)
        route = data.get("route")
        link = f" [Mở Evaluation Sets]({route})" if route else ""
        created_names = [str(item.get("name")) for item in data.get("created") or []]
        failed_items = data.get("failed") or []
        created_note = (
            " " + ", ".join(f"**{name}**" for name in created_names[:12])
            + (f" và {len(created_names) - 12} set khác." if len(created_names) > 12 else ".")
            if created_names
            else ""
        )
        failed_note = (
            " Không tạo được: "
            + "; ".join(
                f"{item.get('name')}: {item.get('error')}" for item in failed_items[:8]
            )
            + (f"; và {len(failed_items) - 8} set khác." if len(failed_items) > 8 else ".")
            if failed_items
            else ""
        )
        return f"Đã tạo {created}/{requested} Evaluation Sets.{created_note}{failed_note}{link}"
    if data.get("operation") == "update_evaluation_set":
        name = data.get("name") or "Evaluation Set"
        version = data.get("version") or "version mới"
        count = int(data.get("evaluator_count") or 0)
        change = data.get("change")
        if change == "add_evaluators":
            detail = "Đã thêm " + ", ".join(data.get("added") or []) + ". "
        elif change == "remove_evaluators":
            detail = "Đã bỏ " + ", ".join(data.get("removed") or []) + ". "
        else:
            detail = ""
        route = data.get("route")
        link = f" [Mở Evaluation Set]({route})" if route else ""
        return (
            f"{detail}Đã lưu **{name}** thành {version} với {count} evaluator."
            f"{link}"
        )
    if data.get("operation") == "delete_evaluation_set":
        name = data.get("name") or "Evaluation Set"
        versions = int(data.get("deleted_version_count") or 0)
        historical_runs = int(data.get("historical_run_count") or 0)
        route = data.get("route")
        link = f" [Mở danh sách Evaluation Sets]({route})" if route else ""
        history_note = (
            f" {historical_runs} Offline Run lịch sử vẫn giữ kết quả."
            if historical_runs
            else ""
        )
        return (
            f"Đã xóa vĩnh viễn **{name}** cùng {versions} version."
            f"{history_note}{link}"
        )
    if data.get("operation") == "start_offline_run":
        name = data.get("name") or "Offline Run"
        rows = int(data.get("effective_rows") or 0)
        status = data.get("status") or "queued"
        route = data.get("route")
        link = f" [Theo dõi Run]({route})" if route else ""
        return (
            f"Đã tạo **{name}** với {rows} rows; trạng thái hiện tại là "
            f"**{status}**.{link}"
        )
    if data.get("operation") == "generate_offline_run_insights":
        findings = int(data.get("finding_count") or 0)
        failures = int(data.get("failed_trace_count") or 0)
        route = data.get("route")
        link = f" [Mở Run Detail]({route})" if route else ""
        return (
            f"Đã tổng hợp {findings} insight từ {failures} failed traces."
            f"{link}"
        )
    if data.get("operation") == "delete_offline_run":
        name = data.get("name") or data.get("run_id") or "Offline Run"
        route = data.get("route")
        link = f" [Mở danh sách Offline Runs]({route})" if route else ""
        return f"Đã xóa vĩnh viễn run **{name}**.{link}"
    if data.get("operation") in {"create_model", "update_model", "delete_model"}:
        name = data.get("name") or data.get("model_code") or "LLM Model"
        route = data.get("route")
        link = f" [Mở LLM Models]({route})" if route else ""
        verb = {"create_model": "Đã tạo", "update_model": "Đã cập nhật", "delete_model": "Đã xóa"}[data["operation"]]
        return f"{verb} model **{name}**.{link}"
    if data.get("operation") == "test_model":
        state = "Healthy" if data.get("healthy") else "Unhealthy"
        return f"Test model hoàn tất: **{state}**. {data.get('message') or ''}".strip()
    if data.get("operation") in {"create_connector", "update_connector", "delete_connector"}:
        name = data.get("name") or data.get("connector_id") or "Connector"
        route = data.get("route")
        link = f" [Mở Connectors]({route})" if route else ""
        verb = {"create_connector": "Đã tạo", "update_connector": "Đã cập nhật", "delete_connector": "Đã xóa"}[data["operation"]]
        return f"{verb} connector **{name}**.{link}"
    if data.get("operation") == "test_connector":
        state = "Healthy" if data.get("healthy") else "Unhealthy"
        return f"Test connector hoàn tất: **{state}**. {data.get('message') or ''}".strip()
    if data.get("operation") == "create_empty_dataset":
        name = data.get("name") or "Dataset"
        route = data.get("route")
        link = f" [Mở Dataset]({route})" if route else ""
        return f"Đã tạo Draft Dataset rỗng **{name}**.{link}"
    if data.get("operation") == "commit_dataset_import":
        name = data.get("name") or "Dataset"
        rows = int(data.get("row_count") or 0)
        route = data.get("route")
        link = f" [Mở Dataset]({route})" if route else ""
        already = "Dataset đã được import trước đó: " if data.get("idempotent") else "Đã import "
        return f"{already}**{name}** thành Draft Dataset với {rows} rows.{link}"
    if data.get("operation") == "discard_dataset_import":
        return "Đã bỏ snapshot import tạm; chưa có Dataset nào được tạo."
    retrying = data.get("retrying")
    if retrying is not None:
        return (
            f"Đã bắt đầu chạy lại {retrying} sample lỗi. "
            "Bạn có thể theo dõi tiến độ ở Run Detail."
        )
    return "Hành động đã hoàn thành."


def _continue_plan(session_id: str, project_slug: str, user_id: str, role: str) -> None:
    """Sau khi 1 hành động được duyệt chạy xong, để model tự xem còn bước nào
    trong kế hoạch (đã nêu trong lời giải thích trước đó, vd "xóa set rồi xóa
    evaluator") cần đề xuất tiếp, thay vì im lặng dừng lại và bắt user tự nhắc.
    """
    try:
        session = assistant_repo.find_session(session_id, project_slug, user_id)
        if session is None:
            return
        model_config = _find_chat_model(project_slug, session.get("model_code"))
        if model_config is None:
            return
        history = assistant_repo.list_messages(
            session_id, limit=ASSISTANT_MAX_HISTORY_MESSAGES
        )
        last_user = next(
            (m for m in reversed(history) if m["role"] == "user"), None
        )
        if last_user is None:
            return
        app_context = last_user.get("context_snapshot") or {}
        for _ in stream_reply(
            session_id=session_id,
            project_slug=project_slug,
            user_id=user_id,
            role=role,
            model_config=model_config,
            user_message=last_user["content"],
            app_context=app_context,
        ):
            pass  # chạy nền, không ai lắng nghe SSE ở đây — chỉ cần side-effect ghi DB
    except Exception:  # noqa: BLE001 — tiếp tục kế hoạch là best-effort, không được làm crash worker
        logger.exception(
            "Assistant plan continuation crashed session=%s", session_id
        )


def run_approved_action(
    *,
    session_id: str,
    tool_call_id: str,
    project_slug: str,
    user_id: str,
    role: str,
) -> None:
    """Worker load toàn bộ arguments/context từ DB, không tin lại frontend."""
    tool_name = "unknown"
    try:
        tool_call = assistant_repo.find_tool_call(session_id, tool_call_id)
        if tool_call is None or tool_call.get("status") != "running":
            return
        tool_name = tool_call["name"]
        result = execute_approved_tool(
            ToolContext(
                project_slug=project_slug,
                user_id=user_id,
                role=role,
                action_context=assistant_repo.get_tool_execution_context(
                    session_id, tool_call_id
                ) or {},
            ),
            tool_name,
            tool_call.get("arguments") or {},
        )
    except Exception:  # noqa: BLE001 — worker phải đóng trạng thái, không chết lặng
        logger.exception(
            "Assistant action crashed session=%s tool=%s", session_id, tool_name
        )
        result = {"ok": False, "error": "Action gặp lỗi nội bộ khi chạy nền"}
    try:
        assistant_repo.finish_tool_call(session_id, tool_call_id, result)
        assistant_repo.append_message(
            session_id, "assistant", action_result_message(result)
        )
    except Exception:  # session có thể đã bị user xóa trong lúc action đang chạy
        logger.exception(
            "Assistant action result persistence failed session=%s tool=%s",
            session_id,
            tool_name,
        )
    else:
        if result.get("ok"):
            _continue_plan(session_id, project_slug, user_id, role)
    logger.info(
        "Assistant action finished session=%s tool=%s status=%s",
        session_id,
        tool_name,
        "succeeded" if result.get("ok") else "failed",
    )
    write_review_event(
        "tool.finished",
        session_id=session_id,
        project_slug=project_slug,
        user_id=user_id,
        tool_call_id=tool_call_id,
        tool_name=tool_name,
        status="succeeded" if result.get("ok") else "failed",
        result_summary=action_result_message(result),
    )


def start_approved_action(**kwargs: Any) -> None:
    threading.Thread(
        target=run_approved_action,
        kwargs=kwargs,
        daemon=True,
        name=f"assistant-action-{str(kwargs.get('tool_call_id', ''))[:20]}",
    ).start()
