# -*- coding: utf-8 -*-
"""استایل حرفه‌ای Qt (QSS) با جهت راست‌به‌چپ."""

from __future__ import annotations

from ..ui.theme import COLORS


def qss() -> str:
    c = COLORS
    return f"""
    * {{
        font-family: "Vazirmatn", "Segoe UI", Tahoma, sans-serif;
        font-size: 13px;
    }}
    QMainWindow, QDialog, QWidget#root {{
        background: {c["bg"]};
        color: {c["text"]};
    }}
    QWidget#sidebar {{
        background: {c["sidebar"]};
        color: {c["on_header"]};
    }}
    QLabel#brand {{
        color: {c["on_header"]};
        font-size: 16px;
        font-weight: 700;
    }}
    QLabel#brandSub {{
        color: #9fb3c8;
        font-size: 11px;
    }}
    QPushButton#nav {{
        background: transparent;
        color: #d5e4f5;
        border: none;
        border-radius: 10px;
        padding: 10px 14px;
        text-align: right;
    }}
    QPushButton#nav:hover {{
        background: rgba(255,255,255,0.08);
    }}
    QPushButton#navActive {{
        background: {c["primary"]};
        color: {c["on_primary"]};
        border: none;
        border-radius: 10px;
        padding: 10px 14px;
        font-weight: 600;
        text-align: right;
    }}
    QFrame#card {{
        background: {c["card"]};
        border: 1px solid {c["edge"]};
        border-radius: 14px;
    }}
    QLabel#cardTitle {{
        font-size: 15px;
        font-weight: 700;
        color: {c["text"]};
    }}
    QLabel#muted {{
        color: {c["muted"]};
    }}
    QLineEdit, QComboBox, QSpinBox, QDateEdit, QPlainTextEdit {{
        background: {c["input_bg"]};
        border: 1px solid {c["line"]};
        border-radius: 8px;
        padding: 7px 10px;
        color: {c["text"]};
        min-height: 22px;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border: 1px solid {c["primary"]};
    }}
    QPushButton {{
        background: {c["chip"]};
        border: 1px solid {c["line"]};
        border-radius: 8px;
        padding: 8px 14px;
        color: {c["text"]};
    }}
    QPushButton:hover {{
        background: {c["primary_soft"]};
    }}
    QPushButton#primary {{
        background: {c["primary"]};
        color: {c["on_primary"]};
        border: none;
        font-weight: 600;
        padding: 9px 18px;
    }}
    QPushButton#primary:hover {{
        background: {c["primary_dark"]};
    }}
    QPushButton#danger {{
        background: {c["bad_soft"]};
        color: {c["bad"]};
        border: 1px solid {c["bad"]};
    }}
    QTableWidget {{
        background: {c["tree_bg"]};
        alternate-background-color: {c["card_alt"]};
        gridline-color: {c["line"]};
        border: 1px solid {c["line"]};
        border-radius: 10px;
        selection-background-color: {c["sel"]};
        selection-color: {c["text"]};
    }}
    QHeaderView::section {{
        background: {c["tree_head"]};
        color: {c["text"]};
        padding: 8px;
        border: none;
        border-bottom: 1px solid {c["line"]};
        font-weight: 600;
    }}
    QStatusBar {{
        background: {c["status_bg"]};
        color: {c["muted"]};
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 4px;
    }}
    QScrollBar::handle:vertical {{
        background: {c["scroll"]};
        border-radius: 5px;
        min-height: 32px;
    }}
    QMessageBox {{
        background: {c["card"]};
    }}
    """
