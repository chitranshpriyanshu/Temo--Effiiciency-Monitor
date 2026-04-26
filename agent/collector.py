import threading
import time

from pynput import keyboard, mouse


class Collector:
    def __init__(self):
        self._lock = threading.Lock()
        self.reset()
        self._start_listeners()

    def _start_listeners(self):
        keyboard.Listener(on_press=self.on_press).start()
        mouse.Listener(on_move=self.on_move, on_click=self.on_click).start()

    def reset(self):
        with self._lock:
            self.keys = 0
            self.backspaces = 0
            self.mouse_moves = []
            self.clicks = 0
            self.last_key_time = None
            self.key_intervals = []
            self.start_time = time.time()

    def on_press(self, key):
        now = time.time()

        with self._lock:
            if self.last_key_time is not None:
                self.key_intervals.append(now - self.last_key_time)

            self.last_key_time = now
            self.keys += 1

            if key == keyboard.Key.backspace:
                self.backspaces += 1

    def on_move(self, x, y):
        with self._lock:
            self.mouse_moves.append((x, y))

    def on_click(self, x, y, button, pressed):
        if not pressed:
            return

        with self._lock:
            self.clicks += 1

    def get_data(self):
        with self._lock:
            return {
                "keys": self.keys,
                "backspaces": self.backspaces,
                "mouse_moves": list(self.mouse_moves),
                "clicks": self.clicks,
                "key_intervals": list(self.key_intervals),
                "duration": time.time() - self.start_time,
            }
