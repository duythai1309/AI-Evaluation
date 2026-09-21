import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { useLocation } from 'react-router-dom';
import { useProject } from '../../context/ProjectContext.jsx';
import { assistantApi } from './assistantApi.js';
import { attachToolApprovals } from './approvalState.js';
import {
  contextForPath,
  isAssistantAvailableForPath,
} from './assistantContext.js';
import {
  applyDataBuilderActionResult,
  attachDataBuilderContext,
} from './dataBuilderContext.js';
import { readAssistantOpen, writeAssistantOpen } from './assistantOpenState.js';

const AssistantContext = createContext(null);

const assistantFlag = import.meta.env.VITE_ASSISTANT_ENABLED;
export const ASSISTANT_ENABLED =
  assistantFlag == null ? import.meta.env.DEV : assistantFlag === 'true';

function applyAssistantActionResult(slug, result) {
  applyDataBuilderActionResult(slug, result);
  if (
    [
      'create_evaluation_set',
      'bulk_create_evaluation_sets',
      'update_evaluation_set',
      'delete_evaluation_set',
    ]
      .includes(result?.operation)
  ) {
    window.dispatchEvent(
      new CustomEvent('assistant:evaluation-set-result', { detail: result })
    );
  }
  if (
    ['start_offline_run', 'generate_offline_run_insights', 'delete_offline_run']
      .includes(result?.operation)
  ) {
    window.dispatchEvent(
      new CustomEvent('assistant:offline-run-result', { detail: result })
    );
  }
  if (
    ['create_evaluator', 'update_evaluator', 'delete_evaluator']
      .includes(result?.operation)
  ) {
    window.dispatchEvent(
      new CustomEvent('assistant:evaluator-result', { detail: result })
    );
  }
  if (
    [
      'update_dataset',
      'publish_dataset',
      'duplicate_dataset',
      'delete_dataset',
      'create_empty_dataset',
      'commit_dataset_import',
    ]
      .includes(result?.operation)
  ) {
    window.dispatchEvent(
      new CustomEvent('assistant:dataset-result', { detail: result })
    );
  }
  if (
    ['create_model', 'update_model', 'delete_model', 'test_model']
      .includes(result?.operation)
  ) {
    window.dispatchEvent(
      new CustomEvent('assistant:model-result', { detail: result })
    );
  }
  if (
    ['create_connector', 'update_connector', 'delete_connector', 'test_connector']
      .includes(result?.operation)
  ) {
    window.dispatchEvent(
      new CustomEvent('assistant:connector-result', { detail: result })
    );
  }
}

export function AssistantProvider({ children }) {
  const { slug } = useProject();
  const { pathname } = useLocation();
  const [open, setOpenState] = useState(readAssistantOpen);
  const setOpen = useCallback((next) => {
    setOpenState((current) => {
      const value = typeof next === 'function' ? next(current) : next;
      writeAssistantOpen(value);
      return value;
    });
  }, []);
  const [showHistory, setShowHistory] = useState(false);
  const [sessions, setSessions] = useState([]);
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [streaming, setStreaming] = useState(false);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [pageUiState, setPageUiState] = useState({});
  const [modelOptions, setModelOptions] = useState([]);
  const [modelsLoading, setModelsLoading] = useState(false);
  const [changingModel, setChangingModel] = useState(false);
  const [selectedModelCode, setSelectedModelCode] = useState('');
  const abortRef = useRef(null);
  const appliedActionIdsRef = useRef(new Set());
  const availableOnCurrentPath = useMemo(
    () => isAssistantAvailableForPath(pathname),
    [pathname]
  );
  const appContext = useMemo(() => contextForPath(pathname), [pathname]);
  const enabled = ASSISTANT_ENABLED && Boolean(slug);
  const available = enabled && availableOnCurrentPath;

  const refreshSessions = useCallback(async () => {
    if (!slug || !available) return;
    try {
      setSessions(await assistantApi.listSessions(slug));
    } catch (err) {
      setError(err.message);
    }
  }, [available, slug]);

  const refreshModels = useCallback(async () => {
    if (!slug || !available) return;
    setModelsLoading(true);
    try {
      const models = await assistantApi.listModels(slug);
      setModelOptions(models || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setModelsLoading(false);
    }
  }, [available, slug]);

  useEffect(() => {
    if (availableOnCurrentPath) return;
    abortRef.current?.abort();
    setOpen(false);
    setStreaming(false);
    setStatus('');
  }, [availableOnCurrentPath]);

  useEffect(() => {
    if (open) {
      refreshSessions();
      refreshModels();
    }
  }, [open, refreshModels, refreshSessions]);

  useEffect(() => {
    const refresh = () => refreshModels();
    window.addEventListener('assistant:model-result', refresh);
    return () => window.removeEventListener('assistant:model-result', refresh);
  }, [refreshModels]);

  useEffect(() => {
    abortRef.current?.abort();
    setSessionId(null);
    setMessages([]);
    setStreaming(false);
    setStatus('');
    setError('');
    setModelOptions([]);
    setSelectedModelCode('');
    setChangingModel(false);
    setShowHistory(false);
    appliedActionIdsRef.current.clear();
  }, [slug]);

  useEffect(() => {
    setPageUiState({});
  }, [pathname]);

  const newChat = useCallback(() => {
    abortRef.current?.abort();
    setSessionId(null);
    setMessages([]);
    setStreaming(false);
    setStatus('');
    setError('');
    setShowHistory(false);
    setPageUiState((current) => {
      const { dataset_import: _removed, ...rest } = current;
      return rest;
    });
  }, []);

  const loadSession = useCallback(async (id) => {
    if (!slug || streaming) return;
    try {
      setError('');
      const data = await assistantApi.getSession(slug, id);
      setSessionId(id);
      setSelectedModelCode(data.model_code || '');
      setMessages(attachToolApprovals(data.messages || [], data.tool_calls || []));
      (data.tool_calls || []).forEach((call) => {
        if (call.status === 'succeeded') appliedActionIdsRef.current.add(call.id);
      });
      setShowHistory(false);
    } catch (err) {
      setError(err.message);
    }
  }, [slug, streaming]);

  const deleteSession = useCallback(async (id) => {
    if (!slug || streaming) return;
    try {
      await assistantApi.deleteSession(slug, id);
      if (id === sessionId) newChat();
      await refreshSessions();
    } catch (err) {
      setError(err.message);
    }
  }, [slug, streaming, sessionId, newChat, refreshSessions]);

  const stop = useCallback(() => abortRef.current?.abort(), []);

  const changeModel = useCallback(async (modelCode) => {
    if (streaming || changingModel) return;
    const nextCode = modelCode || '';
    if (!sessionId) {
      setSelectedModelCode(nextCode);
      return;
    }
    setChangingModel(true);
    setError('');
    try {
      const updated = await assistantApi.updateSessionModel(slug, sessionId, nextCode);
      setSelectedModelCode(updated.model_code || '');
    } catch (err) {
      setError(err.message);
    } finally {
      setChangingModel(false);
    }
  }, [changingModel, sessionId, slug, streaming]);

  // Không để "chưa chọn" là trạng thái nghỉ hợp lệ — model nào cũng phải là một
  // trong các model thật của project, không âm thầm chấm rơi vào lựa chọn "tự động"
  // (khó biết đang chấm bằng model nào). Có model mà chưa chọn thì ưu tiên cái ĐẦU
  // TIÊN còn bật (enabled), không có cái nào bật thì mới chịu để trống.
  useEffect(() => {
    if (selectedModelCode || changingModel || !modelOptions.length) return;
    const first = modelOptions.find((m) => m.enabled) || modelOptions[0];
    if (first) changeModel(first.code);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- chỉ chạy lại khi danh sách model đổi
  }, [modelOptions]);

  const sendMessage = useCallback(async (rawText, additionalUiState = {}) => {
    const text = rawText.trim();
    if (!text || !slug || streaming || !available) return;

    setError('');
    setStatus('Đang kết nối');
    setStreaming(true);
    let activeId = sessionId;
    let assistantError = '';
    const userLocalId = `user-${Date.now()}`;
    const assistantLocalId = `assistant-${Date.now()}`;
    setMessages((current) => [
      ...current,
      { id: userLocalId, role: 'user', content: text, status: 'completed' },
      {
        id: assistantLocalId,
        role: 'assistant',
        content: '',
        status: 'streaming',
        activities: [],
      },
    ]);

    try {
      if (!activeId) {
        const session = await assistantApi.createSession(
          slug,
          selectedModelCode ? { model_code: selectedModelCode } : {}
        );
        activeId = session.id;
        setSessionId(activeId);
      }
      const controller = new AbortController();
      abortRef.current = controller;
      const contextualAppContext = {
        ...appContext,
        ui_state: { ...appContext.ui_state, ...pageUiState, ...additionalUiState },
      };
      // Data Builder draft thuộc project và nằm trong browser storage, không thuộc
      // riêng route Data Builder. Gửi summary ở mọi màn để global Assistant vẫn đọc
      // được; payload action không đi vào prompt và chỉ được snapshot khi tool hợp lệ.
      const dataBuilderContext = attachDataBuilderContext(contextualAppContext, slug);
      await assistantApi.streamMessage(
        slug,
        activeId,
        {
          message: text,
          context: dataBuilderContext.context,
          action_context: dataBuilderContext.action_context,
        },
        (event) => {
          if (event.type === 'text.delta') {
            setMessages((current) => current.map((message) =>
              message.id === assistantLocalId
                ? { ...message, content: message.content + event.delta }
                : message
            ));
          } else if (event.type === 'status.changed') {
            setStatus(event.label || 'Đang xử lý');
          } else if (event.type === 'tool.started') {
            setStatus(event.label || 'Đang đọc dữ liệu');
            setMessages((current) => current.map((message) =>
              message.id === assistantLocalId
                ? {
                    ...message,
                    activities: [
                      ...(message.activities || []).filter(
                        (activity) => activity.id !== event.tool_call_id
                      ),
                      {
                        id: event.tool_call_id,
                        name: event.tool_name,
                        label: event.label || event.tool_name,
                        status: 'running',
                      },
                    ],
                  }
                : message
            ));
          } else if (event.type === 'tool.proposed') {
            setStatus(event.label || 'Đang chuẩn bị xác nhận');
            setMessages((current) => current.map((message) =>
              message.id === assistantLocalId
                ? {
                    ...message,
                    activities: [
                      ...(message.activities || []).filter(
                        (activity) => activity.id !== event.tool_call_id
                      ),
                      {
                        id: event.tool_call_id,
                        name: event.tool_name,
                        label: event.label || event.tool_name,
                        status: 'proposed',
                      },
                    ],
                  }
                : message
            ));
          } else if (event.type === 'approval.required') {
            setStatus('Chờ bạn xác nhận');
            setMessages((current) => current.map((message) =>
              message.id === assistantLocalId
                ? {
                    ...message,
                    approvals: [
                      ...(message.approvals || []).filter(
                        (approval) => approval.id !== event.tool_call_id
                      ),
                      {
                        id: event.tool_call_id,
                        toolName: event.tool_name,
                        status: 'proposed',
                        proposal: event.proposal || {},
                        minimumRole: event.minimum_role,
                        canApprove: Boolean(event.can_approve),
                      },
                    ],
                  }
                : message
            ));
          } else if (event.type === 'tool.completed') {
            setMessages((current) => current.map((message) =>
              message.id === assistantLocalId
                ? {
                    ...message,
                    activities: (message.activities || []).map((activity) =>
                      activity.id === event.tool_call_id
                        ? {
                            ...activity,
                            status: event.success ? 'completed' : 'failed',
                          }
                        : activity
                    ),
                  }
                : message
            ));
          } else if (event.type === 'message.completed') {
            setMessages((current) => current.map((message) =>
              message.id === assistantLocalId
                ? { ...message, id: event.message_id || message.id, status: 'completed' }
                : message
            ));
          } else if (event.type === 'error') {
            assistantError = event.message || 'Evalain không thể hoàn thành câu trả lời';
          }
        },
        controller.signal
      );
      if (assistantError) throw new Error(assistantError);
      await refreshSessions();
    } catch (err) {
      if (err.name !== 'AbortError') setError(err.message);
      setMessages((current) => current.filter(
        (message) => message.id !== assistantLocalId || message.content
      ));
    } finally {
      abortRef.current = null;
      setStreaming(false);
      setStatus('');
    }
  }, [
    appContext, available, pageUiState, refreshSessions, selectedModelCode,
    sessionId, slug, streaming,
  ]);

  const stageDatasetImport = useCallback(async (payload) => {
    if (!slug || !available) throw new Error('Evalain hiện không khả dụng ở màn hình này');
    const staged = await assistantApi.stageDatasetImport(slug, payload);
    const datasetImport = {
      token: staged.token,
      source_file: staged.source_file,
      columns: staged.columns,
      row_count: staged.row_count,
      reject_count: staged.reject_count,
      state: staged.state,
    };
    setPageUiState((current) => ({ ...current, dataset_import: datasetImport }));
    return datasetImport;
  }, [available, slug]);

  const clearDatasetImport = useCallback(() => {
    setPageUiState((current) => {
      const { dataset_import: _removed, ...rest } = current;
      return rest;
    });
  }, []);

  const decideTool = useCallback(async (toolCallId, decision) => {
    if (!slug || !sessionId) return;
    setError('');
    setMessages((current) => current.map((message) => ({
      ...message,
      approvals: (message.approvals || []).map((approval) =>
        approval.id === toolCallId ? { ...approval, deciding: true } : approval
      ),
    })));
    try {
      const data = await assistantApi.decideTool(slug, sessionId, toolCallId, decision);
      const status = data.tool_call?.status || (decision === 'skip' ? 'skipped' : 'failed');
      const actionResult = data.tool_call?.result?.execution?.data;
      if (status === 'succeeded' && actionResult) {
        appliedActionIdsRef.current.add(toolCallId);
        applyAssistantActionResult(slug, actionResult);
        if (
          ['commit_dataset_import', 'discard_dataset_import']
            .includes(actionResult.operation)
        ) clearDatasetImport();
      }
      setMessages((current) => {
        const updated = current.map((message) => ({
          ...message,
          approvals: (message.approvals || []).map((approval) =>
            approval.id === toolCallId
              ? { ...approval, status, deciding: false }
              : approval
          ),
        }));
        const assistantMessage = data.assistant_message;
        if (!assistantMessage || updated.some((message) => message.id === assistantMessage.id)) {
          return updated;
        }
        return [...updated, assistantMessage];
      });
      await refreshSessions();
    } catch (err) {
      setError(err.message);
      setMessages((current) => current.map((message) => ({
        ...message,
        approvals: (message.approvals || []).map((approval) =>
          approval.id === toolCallId ? { ...approval, deciding: false } : approval
        ),
      })));
    }
  }, [clearDatasetImport, refreshSessions, sessionId, slug]);

  const runningApprovalIds = useMemo(() => messages.flatMap((message) =>
    (message.approvals || [])
      .filter((approval) => approval.status === 'running')
      .map((approval) => approval.id)
  ), [messages]);

  useEffect(() => {
    if (!slug || !sessionId || runningApprovalIds.length === 0) return undefined;
    let canceled = false;
    let timer;
    const poll = async () => {
      try {
        const data = await assistantApi.getSession(slug, sessionId);
        if (canceled) return;
        setMessages(attachToolApprovals(data.messages || [], data.tool_calls || []));
        (data.tool_calls || []).forEach((call) => {
          const result = call.result?.execution?.data;
          if (
            call.status === 'succeeded'
            && result
            && !appliedActionIdsRef.current.has(call.id)
          ) {
            appliedActionIdsRef.current.add(call.id);
            applyAssistantActionResult(slug, result);
            if (
              ['commit_dataset_import', 'discard_dataset_import']
                .includes(result.operation)
            ) clearDatasetImport();
          }
        });
        if ((data.tool_calls || []).some((call) => call.status === 'running')) {
          timer = window.setTimeout(poll, 1500);
        } else {
          refreshSessions();
        }
      } catch (err) {
        if (!canceled) {
          setError(err.message);
          timer = window.setTimeout(poll, 3000);
        }
      }
    };
    timer = window.setTimeout(poll, 500);
    return () => {
      canceled = true;
      window.clearTimeout(timer);
    };
  }, [clearDatasetImport, refreshSessions, runningApprovalIds.join(','), sessionId, slug]);

  const value = useMemo(() => ({
    enabled,
    available,
    open,
    setOpen,
    showHistory,
    setShowHistory,
    sessions,
    sessionId,
    messages,
    streaming,
    status,
    error,
    modelOptions,
    modelsLoading,
    changingModel,
    selectedModelCode,
    changeModel,
    appContext,
    datasetImport: pageUiState.dataset_import || null,
    setPageUiState,
    stageDatasetImport,
    clearDatasetImport,
    newChat,
    loadSession,
    deleteSession,
    sendMessage,
    decideTool,
    stop,
  }), [
    enabled, available, slug, open, showHistory, sessions, sessionId, messages, streaming, status,
    error, modelOptions, modelsLoading, changingModel, selectedModelCode, appContext,
    pageUiState.dataset_import, newChat, loadSession, deleteSession,
    sendMessage, changeModel, stageDatasetImport, clearDatasetImport, decideTool, stop,
  ]);

  return <AssistantContext.Provider value={value}>{children}</AssistantContext.Provider>;
}

export const useAssistant = () => useContext(AssistantContext);
