def detect_state(features):
    typing_speed = float(features["typing_speed"])
    error_rate = float(features["error_rate"])
    iki_mean = float(features["iki_mean"])
    iki_var = float(features["iki_var"])
    pause_ratio = float(features["pause_ratio"])
    mouse_var = float(features["mouse_var"])
    click_rate = float(features["click_rate"])

    stress_score = (error_rate * 4.0) + (iki_var * 1.6) + (mouse_var * 0.002) + (click_rate * 2.0)
    stress_score += pause_ratio * 2.4

    focus_score = (typing_speed * 2.0) + ((1.0 - pause_ratio) * 2.0) + ((1.0 - error_rate) * 2.0)
    focus_score -= iki_mean * 0.7

    fatigue_score = (pause_ratio * 3.5) + (iki_mean * 2.0) + (iki_var * 0.6)
    fatigue_score += max(0.0, 1.2 - typing_speed)

    scores = {
        "Stress": stress_score,
        "Focus": focus_score,
        "Fatigue": fatigue_score,
    }
    return max(scores, key=scores.get)
