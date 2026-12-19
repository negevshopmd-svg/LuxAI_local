"""Shared recognition options and card layout for the main window."""


def _command_match_options(config):
    """Forward nondefault recognition preferences without redundant arguments."""
    sensitivity = config.get("recognition_sensitivity", 100)
    paraphrases = config.get("understand_paraphrases", False)
    return ({"sensitivity": sensitivity, "paraphrases": paraphrases}
            if sensitivity != 100 or paraphrases else {})


def card():
    from PySide6.QtWidgets import QFrame, QVBoxLayout
    frame = QFrame()
    frame.setObjectName("Card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(13)
    return frame, layout
