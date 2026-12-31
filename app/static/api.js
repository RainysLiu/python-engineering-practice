export class ApiError extends Error {
    constructor(status, message, data = null) {
        super(message);

        this.name = "ApiError";
        this.status = status;
        this.data = data;
    }
}

async function request(url, options = {}) {
    const timeout = AbortSignal.timeout(10000);
    const signal = options.signal ? AbortSignal.any([options.signal, timeout]) : timeout;
    const response = await fetch(url, { ...options, signal });

    if (response.status === 204) {
        return null;
    }

    if (!response.ok) {
        const data = await response.json().catch(() => null);

        throw new ApiError(
            response.status,
            data?.message ?? `HTTP ${response.status}`,
            data,
        );
    }

    return response.json();
}

export function listConversations({ offset = 0, limit = 20, signal } = {}) {
    const params = new URLSearchParams({
        offset: String(offset),
        limit: String(limit),
    });

    return request(`/conversations/?${params}`, {
        signal,
    });
}

export function createConversation(title) {
    return request("/conversations/", {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
        },
        body: JSON.stringify({
            title,
        }),
    });
}

export function getConversation(conversationId, signal) {
    return request(`/conversations/${conversationId}`, {
        signal,
    });
}

export function deleteConversation(conversationId) {
    return request(`/conversations/${conversationId}`, {
        method: "DELETE",
    });
}

export function listMessages(conversationId, signal) {
    return request(`/conversations/${conversationId}/messages`, {
        signal,
    });
}

export function cancelMessage(conversationId, messageId) {
    return request(`/conversations/${conversationId}/messages/${messageId}/cancel`, {
        method: "POST",
    });
}
