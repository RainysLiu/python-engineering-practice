import * as api from "./api.js";
import { streamChat } from "./sse.js";

const chatChannel = new BroadcastChannel("chat-events");

const conversationList = document.getElementById("conversation-list");
const conversationTitle = document.getElementById("conversation-title");

const newChatBtn = document.getElementById("new-chat-btn");
const deleteChatBtn = document.getElementById("delete-chat-btn");
const loadMoreBtn = document.getElementById("load-more-btn");

const form = document.getElementById("chat-form");
const input = document.getElementById("message-input");
const messages = document.getElementById("messages");
const emptyState = document.getElementById("empty-state");

const sendBtn = document.getElementById("send-btn");
const stopBtn = document.getElementById("stop-btn");

const statusElement = document.getElementById("status");
const modelElement = document.getElementById("model");
const usageElement = document.getElementById("usage");

const STORAGE_KEY = "currentConversationId";
const PAGE_SIZE = 20;
const CANCEL_TIMEOUT_MS = 10000;

const state = {
    conversations: [],
    currentConversationId: null,
    currentMessageId: null,

    historyController: null,
    streamController: null,

    nextOffset: 0,
    hasMore: false,
    busy: false,

    cancelPromise: null,
    cancelTimer: null,
};

function notifyConversationUpdated(conversationId) {
    chatChannel.postMessage({
        type: "conversation_updated",
        conversationId,
    });
}

function scrollToBottom() {
    messages.scrollTop = messages.scrollHeight;
}

function resetMetadata() {
    modelElement.textContent = "Model: -";
    usageElement.textContent = "Tokens: -";
}

function clearMessages(text = "开始一次新的对话") {
    messages.replaceChildren(emptyState);

    emptyState.hidden = false;
    emptyState.textContent = text;

    resetMetadata();
}

function appendMessage(role, content = "") {
    emptyState.hidden = true;

    const element = document.createElement("div");

    element.classList.add("message", role);
    element.textContent = content;

    messages.appendChild(element);

    return element;
}

function updateControls() {
    if (
        refreshPending &&
        !state.busy &&
        !state.streamController &&
        !state.historyController
    )
        queueMicrotask(flushRefresh);
    const generating = state.streamController !== null;
    const loading = state.historyController !== null;
    const selected = state.currentConversationId !== null;

    const unavailable = state.busy || generating || loading || !selected;

    newChatBtn.disabled = state.busy || generating;

    deleteChatBtn.disabled = state.busy || generating || !selected;

    loadMoreBtn.disabled = state.busy || generating;
    loadMoreBtn.hidden = !state.hasMore;

    input.disabled = unavailable;
    sendBtn.disabled = unavailable;

    stopBtn.disabled =
        !generating || state.currentMessageId === null || state.cancelPromise !== null;

    stopBtn.textContent = state.cancelPromise !== null ? "正在停止..." : "停止生成";

    conversationList.querySelectorAll("button").forEach((button) => {
        button.disabled = state.busy || generating;
    });
}

async function stopGeneration() {
    const controller = state.streamController;
    const conversationId = state.currentConversationId;
    const messageId = state.currentMessageId;

    if (
        !controller ||
        conversationId === null ||
        messageId === null ||
        state.cancelPromise !== null
    ) {
        return;
    }

    statusElement.textContent = "Stopping...";

    const cancelPromise = api.cancelMessage(conversationId, messageId);

    state.cancelPromise = cancelPromise;

    updateControls();

    try {
        await cancelPromise;

        if (state.streamController !== controller) {
            return;
        }

        state.cancelTimer = setTimeout(() => {
            if (state.streamController === controller) {
                console.warn("Cancellation timeout");

                controller.abort();
            }
        }, CANCEL_TIMEOUT_MS);
    } catch (error) {
        if (state.streamController !== controller) {
            return;
        }

        state.cancelPromise = null;

        if (error instanceof api.ApiError && error.status === 409) {
            statusElement.textContent = "消息状态已发生变化";
        } else {
            showError(error);
        }

        updateControls();
    }
}

function showError(error) {
    console.error(error);

    statusElement.textContent = error.message;
}

async function sendMessage() {
    const message = input.value.trim();
    const conversationId = state.currentConversationId;

    if (
        !message ||
        conversationId === null ||
        state.streamController !== null ||
        state.historyController !== null ||
        state.busy
    ) {
        return;
    }

    const controller = new AbortController();

    let streamStarted = false;

    state.streamController = controller;
    state.currentMessageId = null;

    updateControls();
    resetMetadata();

    statusElement.textContent = "Generating...";

    appendMessage("user", message);

    const assistantMessage = appendMessage("assistant");

    input.value = "";

    scrollToBottom();

    try {
        for await (const event of streamChat(
            conversationId,
            message,
            controller.signal,
        )) {
            switch (event.event) {
                case "start":
                    state.currentMessageId = event.data.messageId;
                    streamStarted = true;

                    updateControls();

                    break;

                case "message":
                    assistantMessage.append(event.data.content);

                    scrollToBottom();
                    break;

                case "done":
                    modelElement.textContent = `Model: ${event.data.model}`;

                    usageElement.textContent = `Tokens: ${event.data.usage ?? "-"}`;

                    statusElement.textContent = "Completed";
                    break;

                case "cancelled": {
                    if (event.data.message_id !== state.currentMessageId) {
                        throw new Error("Cancelled message ID mismatch");
                    }

                    const label = document.createElement("span");

                    label.className = "message-status";
                    label.textContent = "已停止生成";

                    assistantMessage.appendChild(label);

                    statusElement.textContent = "Stopped";

                    scrollToBottom();

                    break;
                }

                case "error":
                    throw new Error(`[${event.data.code}] ${event.data.message}`);
            }
        }
    } catch (error) {
        const cancelPromise = state.cancelPromise;
        const messageId = state.currentMessageId;

        if (cancelPromise !== null && messageId !== null) {
            try {
                await cancelPromise;

                await handleCancellation(conversationId, messageId);
            } catch (cancelError) {
                await syncMessages(conversationId);

                showError(cancelError);
            }
        } else if (error.name === "AbortError") {
            await syncMessages(conversationId);
        } else {
            await syncMessages(conversationId);

            showError(error);
        }
    } finally {
        if (state.streamController === controller) {
            clearTimeout(state.cancelTimer);

            state.cancelTimer = null;
            state.streamController = null;
            state.currentMessageId = null;
            state.cancelPromise = null;

            updateControls();

            input.focus();
        }

        if (streamStarted) {
            notifyConversationUpdated(conversationId);
            queueRefresh(false);
        }
    }
}

async function syncMessages(conversationId) {
    if (state.currentConversationId !== conversationId) {
        return;
    }

    state.historyController?.abort();

    const controller = new AbortController();

    state.historyController = controller;

    updateControls();

    try {
        const history = await api.listMessages(conversationId, controller.signal);

        if (
            state.currentConversationId !== conversationId ||
            state.historyController !== controller
        ) {
            return;
        }

        renderMessages(history);

        const lastAssistant = history.findLast((message) => message.role === "assistant");

        const statusLabels = {
            generating: "Generating...",
            completed: "Completed",
            failed: "Failed",
            cancelled: "Stopped",
        };

        statusElement.textContent = statusLabels[lastAssistant?.status] ?? "Ready";
    } catch (error) {
        if (error.name !== "AbortError") {
            if (statusElement.textContent === "Loading...")
                clearMessages("历史消息加载失败");
            showError(error);
        }
    } finally {
        if (state.historyController === controller) {
            state.historyController = null;

            updateControls();
        }
    }
}

function renderConversationList() {
    const fragment = document.createDocumentFragment();

    for (const conversation of state.conversations) {
        const button = document.createElement("button");

        button.type = "button";
        button.className = "conversation-item";

        button.textContent = conversation.title;
        button.title = conversation.title;

        button.classList.toggle(
            "active",
            conversation.id === state.currentConversationId,
        );

        button.addEventListener("click", () => {
            selectConversation(conversation.id);
        });

        fragment.appendChild(button);
    }

    conversationList.replaceChildren(fragment);

    updateControls();
}

function renderMessages(history) {
    clearMessages();

    const statusLabels = {
        generating: "生成中",
        failed: "生成失败",
        cancelled: "已停止生成",
    };

    for (const message of history) {
        const element = appendMessage(message.role, message.content);

        if (message.status !== "completed") {
            const label = document.createElement("span");

            label.className = "message-status";

            label.textContent = statusLabels[message.status] ?? message.status;

            element.appendChild(label);
        }
    }

    const lastAssistant = history.findLast((message) => message.role === "assistant");

    if (lastAssistant) {
        modelElement.textContent = `Model: ${lastAssistant.model ?? "-"}`;

        usageElement.textContent = `Tokens: ${lastAssistant.total_tokens ?? "-"}`;
    }

    scrollToBottom();
}

async function selectConversation(conversationId) {
    if (state.streamController !== null) {
        return;
    }

    const conversation = state.conversations.find((item) => item.id === conversationId);

    if (!conversation) {
        return;
    }

    state.currentConversationId = conversationId;
    localStorage.setItem(STORAGE_KEY, String(conversationId));
    conversationTitle.textContent = conversation.title;
    clearMessages("正在加载历史消息...");
    renderConversationList();
    statusElement.textContent = "Loading...";
    await syncMessages(conversationId);
}

async function createNewConversation() {
    if (state.busy || state.streamController !== null) {
        return;
    }

    const title = window.prompt("请输入会话标题");

    if (!title?.trim()) {
        return;
    }

    state.busy = true;

    updateControls();

    try {
        const conversation = await api.createConversation(title.trim());

        notifyConversationUpdated(conversation.id);
        state.conversations.unshift(conversation);
        state.nextOffset++;

        await selectConversation(conversation.id);
    } catch (error) {
        showError(error);
    } finally {
        state.busy = false;

        updateControls();
    }
}

async function deleteCurrentConversation() {
    const conversationId = state.currentConversationId;

    if (conversationId === null || state.busy || state.streamController !== null) {
        return;
    }

    if (!window.confirm("确定删除当前会话及全部历史消息吗？")) {
        return;
    }

    state.busy = true;

    updateControls();

    try {
        await api.deleteConversation(conversationId);
        notifyConversationUpdated(conversationId);

        state.historyController?.abort();
        state.historyController = null;

        state.currentConversationId = null;
        localStorage.removeItem(STORAGE_KEY);
        state.conversations = state.conversations.filter(
            (item) => item.id !== conversationId,
        );
        conversationTitle.textContent = "AI Chat";
        clearMessages("选择或创建一个会话");
        statusElement.textContent = "Ready";
        renderConversationList();
        await refreshList(null, true);
    } catch (error) {
        showError(error);
    } finally {
        state.busy = false;

        updateControls();
    }
}

async function loadMoreConversations() {
    if (state.busy || !state.hasMore) {
        return;
    }

    state.busy = true;

    updateControls();

    try {
        const items = await api.listConversations({
            offset: state.nextOffset,
            limit: PAGE_SIZE,
        });

        state.nextOffset += items.length;
        const existingIds = new Set(state.conversations.map((item) => item.id));

        state.conversations.push(...items.filter((item) => !existingIds.has(item.id)));

        state.hasMore = items.length === PAGE_SIZE;

        renderConversationList();
    } catch (error) {
        showError(error);
    } finally {
        state.busy = false;

        updateControls();
    }
}

function sleep(ms) {
    return new Promise((resolve) => {
        setTimeout(resolve, ms);
    });
}

async function waitForMessageFinalization(conversationId, messageId) {
    const maxAttempts = 10;
    const interval = 500;

    for (let attempt = 0; attempt < maxAttempts; attempt++) {
        const history = await api.listMessages(conversationId);

        if (state.currentConversationId !== conversationId) {
            return null;
        }

        const message = history.find((item) => item.id === messageId);

        if (!message) {
            throw new Error("Message not found");
        }

        if (message.status !== "generating") {
            renderMessages(history);

            return message.status;
        }

        if (attempt < maxAttempts - 1) {
            await sleep(interval);
        }
    }

    return null;
}

async function handleCancellation(conversationId, messageId) {
    try {
        const status = await waitForMessageFinalization(conversationId, messageId);

        if (state.currentConversationId !== conversationId) {
            return;
        }

        switch (status) {
            case "cancelled":
                statusElement.textContent = "Stopped";
                break;

            case "completed":
                statusElement.textContent = "Completed";
                break;

            case "failed":
                statusElement.textContent = "Failed";
                break;

            default:
                statusElement.textContent = "取消请求已提交，等待服务端处理";
        }
    } catch (error) {
        showError(error);
    }
}

// The restored item may be outside the fetched pages. Never count it in the offset.
async function refreshList(preferredId, loadHistory) {
    const limit = Math.max(PAGE_SIZE, state.nextOffset);
    const items = [];
    while (items.length < limit) {
        const size = Math.min(100, limit - items.length);
        const page = await api.listConversations({ offset: items.length, limit: size });
        items.push(...page);
        if (page.length < size) break;
    }
    const count = items.length;
    let selected = items.find((item) => item.id === preferredId);
    if (!selected && preferredId > 0 && count === limit) {
        try {
            selected = await api.getConversation(preferredId);
            items.push(selected);
        } catch (error) {
            if (error.status !== 404) throw error;
        }
    }
    state.nextOffset = count;
    state.hasMore = count === limit;
    state.conversations = items;
    selected ??= items[0];
    if (!selected) {
        state.currentConversationId = null;
        localStorage.removeItem(STORAGE_KEY);
        conversationTitle.textContent = "AI Chat";
        clearMessages("选择或创建一个会话");
        statusElement.textContent = "Ready";
        renderConversationList();
    } else if (selected.id !== state.currentConversationId) {
        await selectConversation(selected.id);
    } else {
        renderConversationList();
        if (loadHistory) await syncMessages(selected.id);
    }
}

// Coalesce notifications received during a local request.
let refreshPending = false;
let historyPending = false;

function queueRefresh(history) {
    refreshPending = true;
    historyPending ||= history;
    void flushRefresh();
}

async function flushRefresh() {
    if (
        !refreshPending ||
        state.busy ||
        state.streamController ||
        state.historyController
    )
        return;
    const restoreFocus = document.activeElement === input;
    const history = historyPending;
    refreshPending = historyPending = false;
    state.busy = true;
    updateControls();
    try {
        await refreshList(state.currentConversationId, history);
    } catch (error) {
        showError(error);
    } finally {
        state.busy = false;
        updateControls();
        if (restoreFocus && document.activeElement === document.body) input.focus();
    }
}

async function initialize() {
    state.busy = true;
    updateControls();
    try {
        await refreshList(Number(localStorage.getItem(STORAGE_KEY)), true);
    } catch (error) {
        clearMessages("会话加载失败，请刷新页面重试");
        showError(error);
    } finally {
        state.busy = false;
        document.getElementById("initial-loading").hidden = true;
        const workspace = document.getElementById("workspace");
        workspace.inert = false;
        workspace.setAttribute("aria-busy", "false");
        updateControls();
        scrollToBottom();
    }
}

newChatBtn.addEventListener("click", createNewConversation);

deleteChatBtn.addEventListener("click", deleteCurrentConversation);

loadMoreBtn.addEventListener("click", loadMoreConversations);

stopBtn.addEventListener("click", stopGeneration);

form.addEventListener("submit", (event) => {
    event.preventDefault();

    sendMessage();
});

input.addEventListener("keydown", (event) => {
    if (event.isComposing) {
        return;
    }

    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();

        form.requestSubmit();
    }
});

chatChannel.addEventListener("message", ({ data }) => {
    if (data?.type === "conversation_updated") {
        queueRefresh(data.conversationId === state.currentConversationId);
    }
});

document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") queueRefresh(true);
});

initialize();
