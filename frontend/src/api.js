/** Small wrapper over fetch: sends the session cookie, parses JSON, and turns errors into readable messages. */
async function request(path, options = {}) {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...options,
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
  });
  if (response.status === 204) return null;
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = body?.detail;
    const message =
      body?.error?.message ||
      (typeof detail === "string" ? detail : detail?.[0]?.msg) ||
      `Request failed (${response.status})`;
    throw new Error(message);
  }
  return body;
}

const post = (path, data) =>
  request(path, {
    method: "POST",
    body: data ? JSON.stringify(data) : undefined,
  });

export const api = {
  me: () => request("/api/me"),
  login: (email, password) => post("/api/auth/login", { email, password }),
  signup: (data) => post("/api/auth/signup", data),
  logout: () => post("/api/auth/logout"),
  updateMe: (data) =>
    request("/api/me", { method: "PATCH", body: JSON.stringify(data) }),
  cart: () => request("/api/cart"),
  orders: () => request("/api/orders"),
  latestChat: () => request("/api/chat/latest"),
  createMcpToken: (label) => post("/api/me/mcp-tokens", { label }),
};

/** POST a chat message and call onEvent(type, data) for each Server-Sent Event as it arrives. */
export async function streamChat(message, conversationId, onEvent) {
  const response = await fetch("/api/chat", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, conversation_id: conversationId }),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(
      body?.error?.message ||
        body?.detail ||
        `Chat failed (${response.status})`,
    );
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let end;
    while ((end = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, end);
      buffer = buffer.slice(end + 2);
      let type = "message";
      let data = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event: ")) type = line.slice(7);
        else if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (data) onEvent(type, JSON.parse(data));
    }
  }
}
