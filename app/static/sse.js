function parseSSEEvent(rawEvent) {
    const lines = rawEvent.split("\n");

    let event = "message";
    const dataLines = [];

    for (const line of lines) {
        if (line.startsWith("event:")) {
            event = line.slice(6).trim();
        } else if (line.startsWith("data:")) {
            dataLines.push(line.slice(5).replace(/^ /, ""));
        }
    }

    if (dataLines.length === 0) {
        return null;
    }

    return {
        event,
        data: JSON.parse(dataLines.join("\n")),
    };
}

export async function* streamChat(conversationId, message, signal) {
    const response = await fetch(`/conversations/${conversationId}/chat/stream`, {
        method: "POST",
        headers: {
            "Content-Type": "application/json",
            Accept: "text/event-stream",
        },
        body: JSON.stringify({ message }),
        signal,
    });

    if (!response.ok) {
        const error = await response.json().catch(() => null);

        throw new Error(error?.message ?? `HTTP error: ${response.status}`);
    }

    if (!response.body) {
        throw new Error("Response body is empty");
    }

    const contentType = response.headers.get("content-type");

    if (!contentType?.includes("text/event-stream")) {
        throw new Error("Invalid response content type");
    }

    const messageId = Number(response.headers.get("X-Assistant-Message-ID"));

    if (!Number.isSafeInteger(messageId) || messageId <= 0) {
        throw new Error("Invalid assistant message ID");
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");

    let buffer = "";
    let streamEnded = false;

    try {
        signal?.throwIfAborted();

        yield {
            event: "start",
            data: {
                messageId,
            },
        };

        while (true) {
            signal?.throwIfAborted();

            const { done, value } = await reader.read();

            signal?.throwIfAborted();

            streamEnded = done;

            buffer += decoder.decode(value, {
                stream: !done,
            });

            const events = buffer.split(/\r?\n\r?\n/);

            buffer = events.pop();

            for (const rawEvent of events) {
                signal?.throwIfAborted();

                const parsed = parseSSEEvent(rawEvent.replace(/\r\n/g, "\n"));

                if (!parsed) {
                    continue;
                }

                yield parsed;

                if (
                    parsed.event === "done" ||
                    parsed.event === "cancelled" ||
                    parsed.event === "error"
                ) {
                    return;
                }
            }

            if (done) {
                throw new Error("Stream ended unexpectedly");
            }
        }
    } finally {
        if (!streamEnded) {
            await reader.cancel().catch(() => {});
        }

        reader.releaseLock();
    }
}
