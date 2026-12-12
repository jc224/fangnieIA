import { useState, type FormEvent } from "react";
import {
  useChat,
  type ChatMessage,
  type ChatReply,
} from "../../api/hooks/useDashboard";
import { Panel } from "../../components/Panel";
import { Pill } from "../../components/Pill";
import fr from "../../i18n/fr.json";

const labels = fr.chat;
// The API reads no more than the last ten messages.
const HISTORY = 10;

type Bubble = ChatMessage & { reply?: ChatReply };

function agentName(agent: ChatReply["agent"]) {
  return agent === "orchestrator" ? fr.nav.home : fr.nav[agent];
}

function Message({ message }: { message: Bubble }) {
  return (
    <div className={message.role === "user" ? "b u" : "b"}>
      {message.reply && (
        <div className="tr">
          <Pill tone="gold">{agentName(message.reply.agent)}</Pill>
          {message.reply.urgent && <Pill tone="red">{labels.urgent}</Pill>}
        </div>
      )}
      {message.text}
    </div>
  );
}

export function Chat({
  onAgent,
}: {
  onAgent: (agent: ChatReply["agent"]) => void;
}) {
  const chat = useChat();
  const [messages, setMessages] = useState<Bubble[]>([]);
  const [text, setText] = useState("");

  function send(question: string) {
    const content = question.trim();
    if (!content || chat.isPending) return;
    const asked: Bubble[] = [...messages, { role: "user", text: content }];
    setMessages(asked);
    setText("");
    const history = asked
      .slice(-HISTORY)
      .map(({ role, text }) => ({ role, text }));
    chat.mutate(history, {
      onSuccess: (reply) => {
        setMessages([...asked, { role: "assistant", text: reply.text, reply }]);
        onAgent(reply.agent);
      },
    });
  }

  return (
    <Panel title={labels.title}>
      <div className="chat">
        <div className="msgs" aria-live="polite">
          <div className="b">{labels.greeting}</div>
          {messages.map((message, index) => (
            <Message key={index} message={message} />
          ))}
          {chat.isPending && (
            <div className="b dots" role="status" aria-label={labels.waiting}>
              <i />
              <i />
              <i />
            </div>
          )}
          {chat.isError && <p className="error">{chat.error.message}</p>}
        </div>
        <div className="chips">
          {labels.suggestions.map((suggestion) => (
            <button
              key={suggestion}
              type="button"
              className="chip"
              onClick={() => send(suggestion)}
            >
              {suggestion}
            </button>
          ))}
        </div>
        <form
          className="row"
          onSubmit={(event: FormEvent) => {
            event.preventDefault();
            send(text);
          }}
        >
          <input
            aria-label={labels.input}
            placeholder={labels.placeholder}
            maxLength={2000}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <button className="pri" disabled={chat.isPending}>
            {labels.send}
          </button>
        </form>
      </div>
    </Panel>
  );
}
