import { streamChat } from "./sse.js";


const form = document.getElementById("chat-form");
const input = document.getElementById("message-input");
const messages = document.getElementById("messages");
const emptyState = document.getElementById("empty-state");

const sendBtn = document.getElementById("send-btn");
const stopBtn = document.getElementById("stop-btn");
const clearBtn = document.getElementById("clear-btn");

const statusElement = document.getElementById("status");
const modelElement = document.getElementById("model");
const usageElement = document.getElementById("usage");


let currentController = null;


function setGenerating(generating) {
    sendBtn.disabled = generating;
    stopBtn.disabled = !generating;
    clearBtn.disabled = generating;
}


function scrollToBottom() {
    messages.scrollTop = messages.scrollHeight;
}


function appendMessage(role, content = "") {
    emptyState.hidden = true;

    const element = document.createElement("div");

    element.classList.add("message", role);
    element.textContent = content;

    messages.appendChild(element);

    scrollToBottom();

    return element;
}


function resetMetadata() {
    modelElement.textContent = "Model: -";
    usageElement.textContent = "Tokens: -";
}


async function sendMessage() {
    const message = input.value.trim();

    if (!message || currentController !== null) {
        return;
    }

    const controller = new AbortController();

    currentController = controller;

    setGenerating(true);
    resetMetadata();

    statusElement.textContent = "Generating...";

    appendMessage("user", message);

    const assistantMessage = appendMessage("assistant");

    input.value = "";

    try {
        for await (
            const event of streamChat(message, controller.signal)
        ) {
            switch (event.event) {
                case "message":
                    assistantMessage.append(event.data.content);
                    scrollToBottom();
                    break;

                case "done":
                    modelElement.textContent =
                        `Model: ${event.data.model}`;

                    usageElement.textContent =
                        `Tokens: ${event.data.usage ?? "-"}`;

                    statusElement.textContent = "Completed";
                    break;

                case "error":
                    throw new Error(
                        `[${event.data.code}] ${event.data.message}`
                    );
            }
        }
    } catch (error) {
        if (error.name === "AbortError") {
            statusElement.textContent = "Stopped";

            if (!assistantMessage.textContent) {
                assistantMessage.textContent = "已停止生成";
            }
        } else {
            statusElement.textContent = "Error";

            if (!assistantMessage.textContent) {
                assistantMessage.remove();
            }

            appendMessage("error", error.message);

            console.error(error);
        }
    } finally {
        currentController = null;

        setGenerating(false);

        input.focus();
    }
}


function stopGeneration() {
    currentController?.abort();
}


function clearMessages() {
    if (currentController !== null) {
        return;
    }

    messages.replaceChildren(emptyState);

    emptyState.hidden = false;

    resetMetadata();

    statusElement.textContent = "Ready";

    input.focus();
}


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


stopBtn.addEventListener("click", stopGeneration);

clearBtn.addEventListener("click", clearMessages);


input.focus();