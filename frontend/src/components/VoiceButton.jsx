import { useRef, useState } from "react";
import { canListen, listen } from "../speech";

const MESSAGES = {
  "not-allowed":
    "Microphone access is blocked. Allow it from the padlock in the address bar.",
  "service-not-allowed": "This browser doesn't allow speech recognition here.",
  "audio-capture": "No microphone was found. Check your sound input settings.",
  network:
    "Voice needs Google's speech service, which seems blocked on this network.",
  aborted:
    "Voice input stopped unexpectedly. Your network or browser may be blocking Google's speech service.",
};

export default function VoiceButton({ onTranscript, disabled, onError }) {
  const [listening, setListening] = useState(false);
  const stopRef = useRef(null);
  const stoppedByUser = useRef(false);

  if (!canListen) return null; // unsupported browser: no button at all

  function toggle() {
    if (listening) {
      stoppedByUser.current = true;
      stopRef.current?.();
      return;
    }
    stoppedByUser.current = false;
    onError?.("");
    setListening(true);
    stopRef.current = listen({
      onResult: onTranscript,
      onEnd: () => setListening(false),
      onError: (code) => {
        setListening(false);
        if (
          code === "no-speech" ||
          (code === "aborted" && stoppedByUser.current)
        )
          return;
        onError?.(MESSAGES[code] || `Voice input failed (${code}).`);
      },
    });
  }

  return (
    <button
      type="button"
      className={`mic ${listening ? "on" : ""}`}
      onClick={toggle}
      disabled={disabled}
      title={listening ? "Listening… tap to stop" : "Speak your order"}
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
