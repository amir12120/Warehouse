# -*- coding: utf-8 -*-
"""ماشین‌حساب مستقل Qt (همان منطق ui.calculator.evaluate)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QGridLayout, QLabel, QPushButton, QVBoxLayout

from ..ui.calculator import evaluate, _pretty
from .style import qss


class CalculatorDialog(QDialog):
    def __init__(self, parent=None, use_fa: bool = False):
        super().__init__(parent)
        self.use_fa = use_fa
        self.expr = ""
        self.setWindowTitle("ماشین‌حساب")
        self.setLayoutDirection(Qt.RightToLeft)
        self.setStyleSheet(qss())
        self.setMinimumWidth(280)
        # کلیدهای صفحه‌کلید هم کار کنند؛ فوکوس روی خود پنجره می‌ماند.
        self.setFocusPolicy(Qt.StrongFocus)
        layout = QVBoxLayout(self)
        self.display = QLabel("0")
        self.display.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.display.setMinimumHeight(40)
        layout.addWidget(self.display)
        grid = QGridLayout()
        keys = [
            ("C", 0, 0), ("⌫", 0, 1), ("%", 0, 2), ("÷", 0, 3),
            ("7", 1, 0), ("8", 1, 1), ("9", 1, 2), ("×", 1, 3),
            ("4", 2, 0), ("5", 2, 1), ("6", 2, 2), ("−", 2, 3),
            ("1", 3, 0), ("2", 3, 1), ("3", 3, 2), ("+", 3, 3),
            ("0", 4, 0), (".", 4, 1), ("=", 4, 2),
        ]
        for text, r, c in keys:
            btn = QPushButton(text)
            btn.setFocusPolicy(Qt.NoFocus)
            if text == "=":
                btn.setObjectName("primary")
                grid.addWidget(btn, r, c, 1, 2)
            else:
                grid.addWidget(btn, r, c)
            btn.clicked.connect(lambda checked=False, t=text: self._press(t))
        layout.addLayout(grid)

    def keyPressEvent(self, event) -> None:  # noqa: N802 - امضای Qt
        """ورودی صفحه‌کلید فیزیکی (اعداد فارسی و علائم ریاضی هم پذیرفته می‌شوند)."""
        key = event.key()
        text = event.text()
        if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Equal):
            self._press("=")
            return
        if key == Qt.Key_Backspace:
            self._press("⌫")
            return
        if key in (Qt.Key_Delete, Qt.Key_Escape):
            self._press("C")
            return
        if key == Qt.Key_Percent:
            self._press("%")
            return
        mapping = {"*": "×", "/": "÷", "-": "−", "+": "+",
                   ".": ".", ",": "."}
        if text in mapping:
            self._press(mapping[text])
            return
        if text and text in "0123456789":
            self._press(text)
            return
        fa_digits = "۰۱۲۳۴۵۶۷۸۹"
        if text and text in fa_digits:
            self._press(str(fa_digits.index(text)))
            return
        super().keyPressEvent(event)

    def _press(self, key: str):
        key = {"*": "×", "/": "÷", "-": "−"}.get(key, key)
        if key == "C":
            self.expr = ""
        elif key == "⌫":
            self.expr = self.expr[:-1]
        elif key == "=":
            value = evaluate(self.expr)
            if value is None:
                self.display.setText("خطا")
                return
            if value == int(value):
                self.expr = str(int(value))
            else:
                self.expr = str(value)
        else:
            self.expr += key
        self.display.setText(_pretty(self.expr) or "0")
        self.setFocus()

