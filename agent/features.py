import math
import statistics


def extract_features(data):
    duration = data["duration"]
    keys = data["keys"]
    backspaces = data["backspaces"]
    key_intervals = data["key_intervals"]
    mouse_moves = data["mouse_moves"]
    clicks = data["clicks"]

    typing_speed = keys / duration if duration > 0 else 0.0
    error_rate = backspaces / max(keys, 1)

    if key_intervals:
        iki_mean = statistics.mean(key_intervals)
        iki_var = statistics.pvariance(key_intervals)
    else:
        iki_mean = 0.0
        iki_var = 0.0

    pause_count = len([gap for gap in key_intervals if gap > 0.5])
    pause_ratio = pause_count / max(len(key_intervals), 1)

    mouse_step_sizes = []
    for index in range(1, len(mouse_moves)):
        x1, y1 = mouse_moves[index - 1]
        x2, y2 = mouse_moves[index]
        mouse_step_sizes.append(math.hypot(x2 - x1, y2 - y1))

    if mouse_step_sizes:
        mouse_mean = statistics.mean(mouse_step_sizes)
        mouse_var = statistics.pvariance(mouse_step_sizes)
    else:
        mouse_mean = 0.0
        mouse_var = 0.0

    click_rate = clicks / duration if duration > 0 else 0.0

    return {
        "typing_speed": typing_speed,
        "error_rate": error_rate,
        "iki_mean": iki_mean,
        "iki_var": iki_var,
        "pause_ratio": pause_ratio,
        "mouse_mean": mouse_mean,
        "mouse_var": mouse_var,
        "click_rate": click_rate,
    }
