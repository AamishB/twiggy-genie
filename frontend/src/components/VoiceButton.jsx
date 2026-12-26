import { useRef, useState } from "react";
import { canListen, listen } from "../speech";

export default function VoiceButton({ onTranscript, disabled }) {
  const [listening, setListening] = useState(false);
  const [error, setError] = useState("");
  const stopRef = useRef(null);

  if (!canListen) return null; // unsupported browser: no button at all

  function toggle() {
    if (listening) {
      stopRef.current?.();
      return;
    }
    setError("");
    setListening(true);
    stopRef.current = listen({
      onResult: onTranscript,
      onEnd: () => setListening(false),
      onError: (code) => {
        setListening(false);
        if (code === "not-allowed") setError("Microphone access is blocked");
        else if (code !== "aborted" && code !== "no-speech")
          setError("Didn't catch that, try again");
      },
    });
  }

  return (
    <button
      type="button"
      className={`mic ${listening ? "on" : ""}`}
      onClick={toggle}
      disabled={disabled}
      title={
        error || (listening ? "Listening… tap to stop" : "Speak your order")
      }
      aria-label={listening ? "Stop listening" : "Speak your order"}
    >
      <img
        src={
          listening ? "/art/icons/icon-stop.webp" : "/art/icons/icon-mic.webp"
        }
        alt=""
        className="icon"
      />
    </button>
  );
}
