const WS_URL = "ws://localhost:8765";

let ws = null;
let reconnectTimer = null;
let lastSentMoves = null;   // ← кэш последнего отправленного состояния

function connectWebSocket() {
  if (ws && ws.readyState === WebSocket.OPEN) return;

  ws = new WebSocket(WS_URL);

  ws.onopen = () => {
    console.log("[Chess Sender] WebSocket подключён");
    lastSentMoves = null;   // при переподключении отправим заново
    sendMoves();
  };

  ws.onclose = () => {
    console.log("[Chess Sender] WebSocket закрыт, переподключение…");
    lastSentMoves = null;
    if (reconnectTimer) clearTimeout(reconnectTimer);
    reconnectTimer = setTimeout(connectWebSocket, 2000);
  };

  ws.onerror = (err) => console.error("[Chess Sender] WebSocket ошибка", err);
}

function sendMoves() {
  const moveEls = document.querySelectorAll("app z7yx");
  if (moveEls.length === 0) return;

  const moves = Array.from(moveEls)
    .map(el => {
        // Берём только прямые текстовые узлы, без вложенных <draw> и т.п.
        const directText = Array.from(el.childNodes)
            .filter(node => node.nodeType === Node.TEXT_NODE)
            .map(node => node.textContent)
            .join("")
            .trim();
        return directText;
    })
    .filter(text => text.length > 0);

  if (moves.length === 0) return;

  const key = moves.join(",");
  if (key === lastSentMoves) return;   // ничего не поменялось — молчим

  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify({ moves }));
    lastSentMoves = key;               // запоминаем только после успешной отправки
    console.log("[Chess Sender] отправлены ходы:", moves);
  }
}

function observeMoves() {
  let debounce = null;
  const observer = new MutationObserver(() => {
    // Дебаунс: ждём 150 мс тишины, чтобы не дёргать sendMoves на каждый узел
    if (debounce) clearTimeout(debounce);
    debounce = setTimeout(sendMoves, 150);
  });

  observer.observe(document.body, {
    childList: true,
    subtree: true,
    characterData: true,
  });

  sendMoves();
}

connectWebSocket();
observeMoves();