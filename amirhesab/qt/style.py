# -*- coding: utf-8 -*-
"""استایل حرفه‌ای Qt (QSS) با جهت راست‌به‌چپ و کنتراست درست در هر دو حالت.

هر رنگ از پالت تم (``COLORS``) خوانده می‌شود تا در حالت روشن و تیره متن‌ها
خوانا باشند؛ هیچ رنگ ثابتی مخصوص یک حالت در این فایل نیست.
"""

from __future__ import annotations

from ..ui.theme import COLORS


def qss() -> str:
    c = COLORS
    return f"""
    * {{
        font-family: "Vazirmatn", "Segoe UI", Tahoma, sans-serif;
        font-size: 13px;
        color: {c["text"]};
    }}
    QMainWindow, QDialog {{
        background: {c["bg"]};
    }}
    QLabel {{
        background: transparent;
    }}
    QFrame#header {{
        background: {c["card"]};
        border-bottom: 1px solid {c["edge"]};
    }}
    QFrame#navBar {{
        background: {c["card_alt"]};
        border-bottom: 1px solid {c["edge"]};
    }}
    QLabel#brand {{
        color: {c["text"]};
        font-size: 16px;
        font-weight: 700;
    }}
    QLabel#brandSub {{
        color: {c["muted"]};
        font-size: 11px;
    }}
    QPushButton#nav {{
        background: transparent;
        color: {c["text"]};
        border: 1px solid transparent;
        border-radius: 10px;
        padding: 7px 12px;
        text-align: right;
    }}
    QPushButton#nav:hover {{
        background: {c["primary_soft"]};
        color: {c["primary"]};
        border: 1px solid {c["line"]};
    }}
    QPushButton#nav:pressed {{
        background: {c["primary_dark"]};
        color: {c["on_primary"]};
    }}
    QPushButton#navActive {{
        background: {c["primary"]};
        color: {c["on_primary"]};
        border: 1px solid {c["primary_dark"]};
        border-radius: 10px;
        padding: 7px 12px;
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
    /* برچسب فیلدهای فرم: فاصلهٔ افقی از کادر خودش و از کادر کنارش، تا در
       ردیف‌های شلوغ («کالا / تعداد / قیمت») معلوم باشد هر عدد مال کدام کادر است. */
    QLabel#fieldLabel {{
        color: {c["muted"]};
        padding: 0px 8px;
        font-weight: 600;
    }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QPlainTextEdit {{ 
        background: {c["input_bg"]};
        border: 1px solid {c["line"]};
        border-radius: 8px;
        padding: 5px 8px;
        color: {c["text"]};
        selection-background-color: {c["sel"]};
        selection-color: {c["text"]};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus {{
        border: 1px solid {c["primary"]};
    }}
    QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled {{
        color: {c["muted"]};
        background: {c["card_alt"]};
    }}
    QComboBox QAbstractItemView {{
        background: {c["input_bg"]};
        color: {c["text"]};
        border: 1px solid {c["line"]};
        selection-background-color: {c["primary_soft"]};
        selection-color: {c["text"]};
        outline: 0;
    }}
    QComboBox::drop-down {{
        border: none;
        width: 18px;
    }}
    QPushButton {{
        background: {c["chip"]};
        border: 1px solid {c["line"]};
        border-radius: 8px;
        padding: 6px 12px;
        color: {c["text"]};
    }}
    QPushButton:hover {{
        background: {c["primary_soft"]};
        border: 1px solid {c["primary"]};
    }}
    QPushButton:pressed {{
        background: {c["primary_dark"]};
        color: {c["on_primary"]};
    }}
    QPushButton:disabled {{
        color: {c["muted"]};
        background: {c["card_alt"]};
    }}
    QPushButton#primary {{
        background: {c["primary"]};
        color: {c["on_primary"]};
        border: none;
        font-weight: 600;
        padding: 7px 14px;
    }}
    QPushButton#primary:hover {{
        background: {c["primary_dark"]};
    }}
    /* فلش قرمز کنار کادر فاکتور در پنجرهٔ سند برگشت؛ با کلیک، فهرست باز می‌شود. */
    QPushButton#comboArrow {{
        background: {c["bad_soft"]};
        color: {c["bad"]};
        border: 1px solid {c["bad"]};
        border-radius: 8px;
        padding: 2px 4px;
        font-size: 14px;
        font-weight: 700;
    }}
    QPushButton#comboArrow:hover {{
        background: {c["bad"]};
        color: {c["on_primary"]};
    }}
    QPushButton#danger {{
        background: {c["bad_soft"]};
        color: {c["bad"]};
        border: 1px solid {c["bad"]};
    }}
    QPushButton#danger:hover {{
        background: {c["bad"]};
        color: {c["on_primary"]};
    }}
    QToolButton {{
        background: {c["chip"]};
        color: {c["text"]};
        border: 1px solid {c["line"]};
        border-radius: 8px;
        padding: 3px 6px;
    }}
    QToolButton:hover {{
        background: {c["primary_soft"]};
    }}
    QCalendarWidget QWidget {{
        background: {c["card"]};
        color: {c["text"]};
    }}
    QCalendarWidget QAbstractItemView {{
        background: {c["input_bg"]};
        color: {c["text"]};
        selection-background-color: {c["primary"]};
        selection-color: {c["on_primary"]};
    }}
    QCalendarWidget QToolButton {{
        background: {c["chip"]};
        color: {c["text"]};
    }}
    QTableWidget, QTreeWidget, QListWidget {{
        background: {c["tree_bg"]};
        alternate-background-color: {c["card_alt"]};
        gridline-color: {c["line"]};
        border: 1px solid {c["line"]};
        border-radius: 10px;
        selection-background-color: {c["sel"]};
        selection-color: {c["text"]};
        color: {c["text"]};
    }}
    QTableWidget::item, QTreeWidget::item, QListWidget::item {{
        color: {c["text"]};
        padding: 2px;
    }}
    QTableWidget::item:selected, QTreeWidget::item:selected, QListWidget::item:selected {{
        background: {c["sel"]};
        color: {c["text"]};
    }}
    QHeaderView::section {{
        background: {c["tree_head"]};
        color: {c["text"]};
        padding: 6px;
        border: none;
        border-bottom: 1px solid {c["line"]};
        font-weight: 600;
    }}
    QTableCornerButton::section {{
        background: {c["tree_head"]};
        border: none;
    }}
    QMenu {{
        background: {c["card"]};
        color: {c["text"]};
        border: 1px solid {c["edge"]};
        padding: 4px;
    }}
    QMenu::item {{
        padding: 6px 18px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background: {c["primary_soft"]};
        color: {c["text"]};
    }}
    QCheckBox, QRadioButton {{
        color: {c["text"]};
        spacing: 6px;
    }}
    QGroupBox {{
        color: {c["text"]};
        border: 1px solid {c["line"]};
        border-radius: 10px;
        margin-top: 10px;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        padding: 0 6px;
        color: {c["text"]};
    }}
    QStatusBar {{
        background: {c["status_bg"]};
        color: {c["muted"]};
    }}
    QStatusBar QLabel {{
        color: {c["muted"]};
    }}
    QScrollArea {{
        background: transparent;
        border: none;
    }}
    /* نوار اسکرول: ناحیهٔ شیار رنگ کارت و دستگیره رنگ اصلی تم تا در هر
       دو حالت روز و شب کاملاً پیدا باشد. */
    QScrollBar:vertical {{
        background: {c["card_alt"]};
        border: 1px solid {c["line"]};
        border-radius: 7px;
        width: 14px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {c["primary"]};
        border: 1px solid {c["primary_dark"]};
        border-radius: 6px;
        min-height: 40px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {c["primary_dark"]};
    }}
    QScrollBar:horizontal {{
        background: {c["card_alt"]};
        border: 1px solid {c["line"]};
        border-radius: 7px;
        height: 14px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {c["primary"]};
        border: 1px solid {c["primary_dark"]};
        border-radius: 6px;
        min-width: 40px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {c["primary_dark"]};
    }}
    QScrollBar::add-line, QScrollBar::sub-line {{
        width: 0;
        height: 0;
    }}
    QScrollBar::add-page, QScrollBar::sub-page {{
        background: transparent;
    }}
    QProgressDialog, QInputDialog, QMessageBox, QFileDialog {{
        background: {c["card"]};
        color: {c["text"]};
    }}
    QMessageBox QLabel, QInputDialog QLabel {{
        color: {c["text"]};
    }}
    QToolTip {{
        background: {c["card"]};
        color: {c["text"]};
        border: 1px solid {c["edge"]};
        padding: 4px;
    }}
    QSplitter::handle {{
        background: {c["line"]};
    }}
    """
