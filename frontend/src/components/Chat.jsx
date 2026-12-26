import { useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import { api, streamChat } from "../api";
import { canSpeak, speak, stopSpeaking } from "../speech";
import VoiceButton from "./VoiceButton.jsx";

const SUGGESTIONS = [
  "Something spicy under ₹300 in 30 minutes",
  "Kuch halka aur veg chahiye, ₹250 ke andar",
  "A light Jain lunch",
  "Where's my order?",
];
const LABELS = {
  search_restaurants: "Searched restaurants",
  get_menu: "Read a menu",
  add_to_cart: "Added to cart",
  update_cart_item: "Updated cart",
  view_cart: "Checked cart",
  preview_order: "Prepared preview",
  place_order: "Placed order",
  track_order: "Tracked order",
  cancel_order: "Cancelled order",
};
const CART_TOOLS = ["add_to_cart", "update_cart_item", "preview_order"];

function ToolTrace({ tools }) {
  return (
    <details className="trace">
      <summary>
        {tools.map((t, i) => (
          <span
            key={i}
            className={`chip ${t.ok === null ? "pending" : t.ok ? "ok" : "refused"}`}
          >
            {LABELS[t.name] || t.name}
            {t.ok === false && " · refused"}
          </span>
        ))}
      </summary>
      <ul>
        {tools.map((t, i) => (
          <li key={i}>
            <code>{t.name}</code> <code>{t.args}</code>
          </li>
        ))}
      </ul>
    </details>
  );
}

export default function Chat({ onCartChanged, onOrderPlaced, onPose }) {
  const [messages, setMessages] = useState([]); // { role, content, tools }
  const [conversationId, setConversationId] = useState(null);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [speakReplies, setSpeakReplies] = useState(false);
  const replyRef = useRef("");
  const endRef = useRef(null);

  useEffect(() => {
    api
      .latestChat()
      .then((conversation) => {
        if (conversation) {
          setConversationId(conversation.id);
          setMessages(conversation.messages.map((m) => ({ ...m, tools: [] })));
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const updateLast = (change) =>
    setMessages((list) => [
      ...list.slice(0, -1),
      change(list[list.length - 1]),
    ]);

  async function send(text) {
    const message = text.trim();
    if (!message || busy) return;
    stopSpeaking();
    setInput("");
    setError("");
    setBusy(true);
    replyRef.current = "";
    onPose("thinking");
    setMessages((list) => [
      ...list,
      { role: "user", content: message, tools: [] },
      { role: "assistant", content: "", tools: [] },
    ]);

    let pose = "welcome";
    try {
      await streamChat(message, conversationId, (type, data) => {
        if (type === "meta") {
          setConversationId(data.conversation_id);
        } else if (type === "text") {
          replyRef.current += data;
          updateLast((m) => ({ ...m, content: m.content + data }));
        } else if (type === "tool_call") {
          onPose("thinking");
          updateLast((m) => ({
            ...m,
            tools: [
              ...m.tools,
              { name: data.name, args: data.arguments, ok: null },
            ],
          }));
        } else if (type === "tool_result") {
          updateLast((m) => {
            const tools = [...m.tools];
            const i = tools.findLastIndex(
              (t) => t.name === data.name && t.ok === null,
            );
            if (i >= 0) tools[i] = { ...tools[i], ok: data.ok };
            return { ...m, tools };
          });
          if (!data.ok) pose = "refusing";
          else if (data.name === "place_order") {
            pose = "thanks";
            onOrderPlaced();
          } else if (CART_TOOLS.includes(data.name)) pose = "presenting";
        } else if (type === "cart_changed") {
          onCartChanged();
        } else if (type === "error") {
          setError(data.message);
        }
      });
    } catch (err) {
      setError(err.message);
    } finally {
      if (pose === "welcome" && replyRef.current.trim().endsWith("?"))
        pose = "asking";
      onPose(pose);
      if (speakReplies) speak(replyRef.current);
      setBusy(false);
    }
  }

  function newChat() {
    if (busy) return;
    stopSpeaking();
    setMessages([]);
    setConversationId(null); // the next message starts a new conversation on the server
    setError("");
    onPose("welcome");
  }

  return (
    <section className="chat paper">
      <div className="chat-head">
        <button
          type="button"
          className="btn-ghost small"
          onClick={newChat}
          disabled={busy || messages.length === 0}
        >
          New chat
        </button>
      </div>
      <div className="messages">
        {messages.length === 0 && (
          <div className="empty">
            <h2>Namaste! I'm Genie.</h2>
            <p className="muted">
              Tell me what you're craving. I'll keep to your diet, allergies and
              budget.
            </p>
            <div className="suggestions">
              {SUGGESTIONS.map((s) => (
                <button key={s} onClick={() => send(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>
            {m.tools.length > 0 && <ToolTrace tools={m.tools} />}
            {m.role === "assistant" ? (
              m.content ? (
                <Markdown>{m.content}</Markdown>
              ) : (
                busy &&
                i === messages.length - 1 && (
                  <span className="typing">Genie is thinking…</span>
                )
              )
            ) : (
              <p>{m.content}</p>
            )}
          </div>
        ))}
        {error && <div className="error">{error}</div>}
        <div ref={endRef} />
      </div>

      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
      >
        {/* 1. Text field first */}
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask Genie for food, or tap the mic…"
          maxLength={1000}
          disabled={busy}
        />

        {/* 2. Voice input: mic when idle, pause while listening */}
        <VoiceButton onTranscript={send} disabled={busy} />

        {/* 3. Spoken replies: speaker-off when off, speaker-on when on */}
        {canSpeak && (
          <button
            type="button"
            className={`speak ${speakReplies ? "on" : ""}`}
            onClick={() => {
              setSpeakReplies(!speakReplies);
              stopSpeaking();
            }}
            title={
              speakReplies ? "Spoken replies are on" : "Turn on spoken replies"
            }
            aria-label="Spoken replies"
            aria-pressed={speakReplies}
          >
            <img
              src={
                speakReplies
                  ? "/art/icons/icon-speaker-on.webp"
                  : "/art/icons/icon-speaker-off.webp"
              }
              alt=""
              className="icon"
            />
          </button>
        )}

        {/* 4. Send last */}
        <button type="submit" className="send" disabled={busy || !input.trim()}>
          Send
        </button>
      </form>
    </section>
  );
}
