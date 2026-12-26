const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

export const canListen = Boolean(Recognition);
export const canSpeak = "speechSynthesis" in window;

/** Listen once; returns a function that stops listening. */
export function listen({ onResult, onEnd, onError }) {
  const recognition = new Recognition();
  recognition.lang = "en-IN"; // Indian English copes well with Hinglish and dish names
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;
  recognition.onresult = (event) => onResult(event.results[0][0].transcript);
  recognition.onerror = (event) => onError?.(event.error);
  recognition.onend = () => onEnd?.();
  recognition.start();
  return () => recognition.abort();
}

/** Read a reply aloud, without markdown symbols or dish ids. */
export function speak(markdown) {
  if (!canSpeak || !markdown) return;
  const text = markdown
    .replace(/\[D\d{4}\]/g, "")
    .replace(/[*_#`>|]/g, "")
    .replace(/₹\s?(\d+)/g, "$1 rupees")
    .replace(/\s+/g, " ")
    .trim();
  window.speechSynthesis.cancel(); // never talk over the previous reply
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "en-IN";
  window.speechSynthesis.speak(utterance);
}

export const stopSpeaking = () => canSpeak && window.speechSynthesis.cancel();
