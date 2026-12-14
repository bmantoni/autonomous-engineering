def progress_label(verified, total):
    if total == 0:
        return "0/0 verified (0%)"
    percent = verified * 100 // total
    return f"{verified}/{total} verified ({percent}%)"
