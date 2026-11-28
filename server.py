import asyncio
import json
import sys
import os
import chess
import chess.engine
from websockets.asyncio.server import serve

def pin_console_on_top():
    try:
        import win32gui, win32process, win32con, psutil
    except ImportError:
        print("[!] Установите: pip install pywin32 psutil")
        return

    # Ищем родительский процесс (консоль: cmd.exe / powershell.exe / WindowsTerminal.exe)
    try:
        parent = psutil.Process(os.getpid()).parent()
    except Exception:
        parent = None

    target_pids = {os.getpid()}
    if parent:
        target_pids.add(parent.pid)
        # На случай, если консоль — это "дедушка" (например, python запущен через bat)
        try:
            gp = parent.parent()
            if gp:
                target_pids.add(gp.pid)
        except Exception:
            pass

    found = []

    def enum_cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return True
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        if pid in target_pids:
            # Берём только "настоящие" окна с заголовком
            if win32gui.GetWindowText(hwnd):
                found.append(hwnd)
        return True

    win32gui.EnumWindows(enum_cb, None)

    if not found:
        print("[!] Окно консоли не найдено.")
        return

    hwnd = found[0]
    win32gui.SetWindowPos(
        hwnd, win32con.HWND_TOPMOST,
        0, 0, 0, 0,
        win32con.SWP_NOMOVE | win32con.SWP_NOSIZE
    )
    print(f"[+] Консоль (PID {win32process.GetWindowThreadProcessId(hwnd)[1]}) закреплена поверх окон.")

pin_console_on_top()

STOCKFISH_PATH = r"D:\Documents\stockfish\stockfish-windows-x86-64-universal.exe"
WS_HOST = "localhost"
WS_PORT = 8765

# --- Включаем VT-режим на Windows, чтобы ANSI-коды работали в cmd ---
if os.name == "nt":
    import ctypes
    _kernel32 = ctypes.windll.kernel32
    _kernel32.SetConsoleMode(_kernel32.GetStdHandle(-11), 7)


def redraw(lines):
    """Рисует блок в верхнем левом углу, не трогая scrollback и без мерцания."""
    sys.stdout.write("\033[H\033[J" + "\n".join(lines))
    sys.stdout.flush()


def pv_to_san(board, pv):
    """Преобразует список chess.Move (UCI) в список SAN."""
    b = board.copy()
    result = []
    for move in pv:
        result.append(b.san(move))
        b.push(move)
    return result


async def handle_connection(websocket):
    engine = chess.engine.SimpleEngine.popen_uci(STOCKFISH_PATH)
    redraw(["Wating for moves…"])

    try:
        async for message in websocket:
            data = json.loads(message)
            san_moves = data.get("moves", [])

            board = chess.Board()
            try:
                for san in san_moves:
                    board.push(board.parse_san(san))
            except ValueError as e:
                redraw([f"⚠️ Ошибка парсинга хода: {e}"])
                continue

            info = engine.analyse(
                board,
                chess.engine.Limit(depth=15),
                multipv=3,
            )

            # --- Собираем текст для отрисовки ---
            lines = []
            #    f"Позиция после {len(san_moves)} ход(ов): {' '.join(san_moves)}",
            #    "",
            #]

            for i, line in enumerate(info, 1):
                pv = line.get("pv", [])
                if not pv:
                    continue

                try:
                    best_san = board.san(pv[0])
                except ValueError:
                    best_san = pv[0].uci()

                score = line.get("score")
                if score:
                    ws_score = score.pov(chess.WHITE)
                    mate = ws_score.mate()
                    eval_str = (
                        f"мат {mate:+d}" if mate is not None
                        else f"{ws_score.score() / 100:+.2f}"
                    )
                else:
                    eval_str = "?"

                line_san = " ".join(pv_to_san(board, pv[:5]))
                lines.append(f"{i}. {best_san:6} ({eval_str})   line: {line_san}")

            redraw(lines)

    finally:
        try:
            engine.quit()
        except Exception:
            pass


async def main():
    async with serve(handle_connection, WS_HOST, WS_PORT):
        print(f"WebSocket-server ws://{WS_HOST}:{WS_PORT}")
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nServer stopped.")