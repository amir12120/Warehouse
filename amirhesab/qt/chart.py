# -*- coding: utf-8 -*-
"""نمودار حرفه‌ای گزارش‌ها: میله‌های چسبیده، خط/سطح، دو محور و راهنمای شناور.

نمودار قبلی فقط یک ستون سود خالص با فاصلهٔ زیاد بین ستون‌ها بود. این ویجت
چند سری را با هم نشان می‌دهد (فروش و سود در یک نمودار)، فاصلهٔ بین میله‌ها را
تقریباً صفر می‌کند، خطوط راهنما و برچسب محور پول می‌گذارد و با بردن ماوس روی
نمودار، عدد همان روز را نشان می‌دهد. محور اصلی پول سمت راست است (رابط
راست‌به‌چپ) و محور دوم، اگر لازم شود، سمت چپ نمایش داده می‌شود.

هیچ کتابخانهٔ نموداری به برنامه اضافه نشده؛ همه‌چیز با QPainter رسم می‌شود تا
حجم بستهٔ نصب و وابستگی‌های ویندوز عوض نشود.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPolygonF)
from PySide6.QtWidgets import QWidget

from ..ui.theme import COLORS

RIGHT = "right"
LEFT = "left"


class ChartSeries:
    """یک سری نمودار: میله، خط یا سطح."""

    def __init__(self, key: str, label: str, kind: str = "bar",
                 axis: str = RIGHT, color: Optional[str] = None) -> None:
        self.key = key
        self.label = label
        self.kind = kind if kind in ("bar", "line", "area") else "bar"
        self.axis = axis if axis in (LEFT, RIGHT) else RIGHT
        self.color = color


class SeriesChart(QWidget):
    """نمودار چندسری با محور پول، شبکه، راهنما و برچسب شناور."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.labels: List[str] = []
        self.series: List[ChartSeries] = []
        self.values: List[List[int]] = []
        self.fmt = None
        self.unit = "تومان"
        self.empty_text = "برای این بازه داده‌ای نیست"
        self.hover = -1
        self._plot_rect: Optional[QRectF] = None
        self.setMouseTracking(True)
        self.setMinimumHeight(210)
        self.setMinimumWidth(320)

    # ------------------------------------------------------------------ داده
    def set_data(self, labels: Sequence[str], series: Sequence[ChartSeries],
                 values: Sequence[Sequence[int]], fmt=None, unit: str = "تومان",
                 empty_text: str = "برای این بازه داده‌ای نیست") -> None:
        self.labels = [str(label) for label in labels]
        self.series = list(series)
        self.values = [[int(value or 0) for value in row] for row in values]
        self.fmt = fmt
        self.unit = unit
        self.empty_text = empty_text
        self.hover = -1
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - امضای Qt
        return QSize(660, 250)

    def has_data(self) -> bool:
        return bool(self.series) and bool(self.values) and any(
            any(row) for row in self.values)

    # ------------------------------------------------------------------ رسم
    def paintEvent(self, event) -> None:  # noqa: N802 - امضای Qt
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        width = max(self.width(), 160)
        height = max(self.height(), 100)
        if not self.has_data():
            painter.setPen(QPen(QColor(COLORS["muted"])))
            painter.drawText(self.rect(), Qt.AlignCenter, self.empty_text)
            return

        colors = [COLORS["primary"], COLORS["ok"], COLORS["warn"], COLORS["bad"],
                  COLORS["neon_2"]]
        for index, item in enumerate(self.series):
            if not item.color:
                item.color = colors[index % len(colors)]

        # فونت کوچک برای محورها و راهنما
        small = QFont(self.font())
        small.setPointSize(max(7, small.pointSize() - 2))
        metrics = QFontMetrics(small)
        painter.setFont(small)

        # فاصلهٔ محورها به اندازهٔ عریض‌ترین برچسب پول همان محور است، وگرنه
        # برچسبی مثل «-۱٫۵ میلیون» از لبهٔ ویجت بیرون می‌زند.
        axes = self._axis_ranges(QRectF())
        pad_right = max(metrics.horizontalAdvance(self._axis_text(value))
                        for value in self._axis_ticks(axes[RIGHT])) + 24
        pad_left = 14
        if LEFT in axes:
            pad_left = max(metrics.horizontalAdvance(self._axis_text(value))
                           for value in self._axis_ticks(axes[LEFT])) + 16
        pad_top, pad_bottom = 40, 30
        plot = QRectF(pad_left, pad_top, max(width - pad_left - pad_right, 10),
                      max(height - pad_top - pad_bottom, 10))
        self._plot_rect = plot

        # شبکه و برچسب محورها
        self._draw_grid(painter, plot, axes, metrics)

        count = max(len(self.labels), 1)
        slot = plot.width() / count
        bars = [item for item in self.series if item.kind == "bar"]
        lines = [item for item in self.series if item.kind != "bar"]

        zero_y = self._y_of(0, plot, axes[RIGHT])
        if bars:
            self._draw_bars(painter, plot, axes, bars, slot, zero_y)
        for item in lines:
            self._draw_series_line(painter, plot, axes, item, slot)

        self._draw_labels(painter, plot, slot, metrics)
        self._draw_legend(painter, width, metrics)
        if 0 <= self.hover < count:
            self._draw_hover(painter, plot, slot, metrics, width, height)

    # ------------------------------------------------------------------ محور
    def _axis_ranges(self, plot: QRectF) -> Dict[str, Dict[str, float]]:
        ranges: Dict[str, Dict[str, float]] = {}
        for axis in (RIGHT, LEFT):
            values = [
                value for index, item in enumerate(self.series) if item.axis == axis
                for row_index, row in enumerate(self.values)
                if index < len(row) for value in [row[index]]
            ]
            if not values:
                continue
            low, high = min(0, min(values)), max(0, max(values))
            span = high - low
            if span == 0:
                span = max(abs(high), 1)
                high = high or span
            step = self._nice_step(span / 4.0)
            # floor/ceil واقعی: با int() عدد منفی به سمت صفر گرد می‌شد و نقطه‌ای
            # که از کف محور پایین‌تر بود، بیرون کادر رسم می‌شد.
            low = math.floor(low / step) * step
            high = math.ceil(high / step) * step
            if high <= low:
                high = low + step
            ranges[axis] = {"low": float(low), "high": float(high), "step": float(step)}
        if RIGHT not in ranges:
            ranges[RIGHT] = {"low": 0.0, "high": 1.0, "step": 0.5}
        return ranges

    @staticmethod
    def _nice_step(raw: float) -> float:
        """گام «تخت» برای محور: ۱، ۲، ۲٫۵، ۵ و توان‌های ده."""
        raw = abs(float(raw)) or 1.0
        power = 10 ** int(_floor_log10(raw))
        for factor in (1, 2, 2.5, 5, 10):
            step = factor * power
            if raw <= step:
                return step
        return 10 * power

    def _y_of(self, value: float, plot: QRectF, axis: Dict[str, float]) -> float:
        span = axis["high"] - axis["low"] or 1.0
        return plot.bottom() - (float(value) - axis["low"]) * plot.height() / span

    def _axis_color(self, axis: str) -> str:
        """رنگ برچسب محور هم‌رنگ سری همان محور است تا خواننده بداند کدام عدد
        مال کدام خط/میله است."""
        for item in self.series:
            if item.axis == axis and item.color:
                return item.color
        return COLORS["muted"]

    @staticmethod
    def _axis_ticks(axis: Dict[str, float]) -> List[float]:
        """مقدار خطوط افقی یک محور، از کم به زیاد."""
        step = axis["step"] or 1.0
        ticks: List[float] = []
        value = axis["low"]
        while value <= axis["high"] + step / 2 and len(ticks) < 40:
            ticks.append(value)
            value += step
        return ticks

    def _draw_grid(self, painter: QPainter, plot: QRectF,
                   axes: Dict[str, Dict[str, float]], metrics: QFontMetrics) -> None:
        axis = axes[RIGHT]
        for value in self._axis_ticks(axis):
            y = self._y_of(value, plot, axis)
            if abs(value) < 1e-9:
                painter.setPen(QPen(QColor(COLORS["muted"]), 1))
            else:
                pen = QPen(QColor(COLORS["line"]), 1)
                pen.setStyle(Qt.DashLine)
                painter.setPen(pen)
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(QPen(QColor(self._axis_color(RIGHT))))
            # راست‌چین تا برچسب‌های بلند (مثل «-۲ میلیون») از لبهٔ ویجت بیرون نزنند.
            painter.drawText(QRectF(plot.right() + 8, y - metrics.height() / 2,
                                    max(self.width() - plot.right() - 14, 40),
                                    metrics.height()),
                             int(Qt.AlignRight | Qt.AlignVCenter),
                             self._axis_text(value))
        # محور دوم (چپ) فقط اگر سری‌ای روی آن باشد
        left_axis = axes.get(LEFT)
        if left_axis:
            painter.setPen(QPen(QColor(self._axis_color(LEFT))))
            for value in self._axis_ticks(left_axis):
                y = self._y_of(value, plot, left_axis)
                painter.drawText(QRectF(4, y - metrics.height() / 2, plot.left() - 10,
                                        metrics.height()),
                                 int(Qt.AlignRight | Qt.AlignVCenter),
                                 self._axis_text(value))

    def _draw_bars(self, painter: QPainter, plot: QRectF,
                   axes: Dict[str, Dict[str, float]], bars: List[ChartSeries],
                   slot: float, zero_y: float) -> None:
        axis = axes[RIGHT]
        groups = max(int(round(slot * 0.94)), 1) if len(bars) == 1 else max(
            int(round(slot * 0.96)), len(bars))
        inner = max(groups // max(len(bars), 1), 1)
        painter.setPen(Qt.NoPen)
        for index, item in enumerate(bars):
            color = QColor(item.color or COLORS["primary"])
            for row_index, row in enumerate(self.values):
                value = row[index] if index < len(row) else 0
                top = self._y_of(max(value, 0), plot, axis)
                bottom = self._y_of(min(value, 0), plot, axis)
                if bottom - top < 1:
                    bottom = top + 1
                center = plot.left() + slot * (row_index + 0.5)
                x = center - groups / 2 + index * inner
                painter.setBrush(color if value >= 0 else QColor(COLORS["bad"]))
                painter.drawRect(QRectF(x, top, max(inner - (0 if len(bars) == 1 else 1), 1),
                                        bottom - top))

    def _draw_series_line(self, painter: QPainter, plot: QRectF,
                          axes: Dict[str, Dict[str, float]], item: ChartSeries,
                          slot: float) -> None:
        axis = axes.get(item.axis, axes[RIGHT])
        index = self.series.index(item)
        points = [QPointF(plot.left() + slot * (row_index + 0.5),
                          self._y_of(row[index] if index < len(row) else 0, plot, axis))
                  for row_index, row in enumerate(self.values)]
        color = QColor(item.color or COLORS["primary"])
        if item.kind == "area" and points:
            # سطح از خط صفر پر می‌شود، نه از کف نمودار؛ وگرنه سود منفی هم
            # مثل سود مثبت پر به‌نظر می‌رسد.
            base = self._y_of(0, plot, axis)
            area = QPolygonF(points + [QPointF(points[-1].x(), base),
                                       QPointF(points[0].x(), base)])
            gradient = QLinearGradient(0, plot.top(), 0, plot.bottom())
            top_color = QColor(color)
            top_color.setAlpha(80)
            bottom_color = QColor(color)
            bottom_color.setAlpha(8)
            gradient.setColorAt(0.0, top_color)
            gradient.setColorAt(1.0, bottom_color)
            painter.setPen(Qt.NoPen)
            painter.setBrush(gradient)
            painter.drawPolygon(area)
        pen = QPen(color, 2)
        pen.setJoinStyle(Qt.RoundJoin)
        pen.setCapStyle(Qt.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        path = QPainterPath(points[0]) if points else QPainterPath()
        for point in points[1:]:
            path.lineTo(point)
        painter.drawPath(path)
        if 2 < len(points) <= 45:
            painter.setBrush(color)
            painter.setPen(QPen(QColor(COLORS["card"]), 1))
            for point in points:
                painter.drawEllipse(point, 3, 3)

    def _draw_labels(self, painter: QPainter, plot: QRectF, slot: float,
                     metrics: QFontMetrics) -> None:
        if not self.labels:
            return
        widest = max(metrics.horizontalAdvance(label) for label in self.labels)
        # سقف برچسب‌ها: بیش از ۱۲ برچسب روی هم می‌افتد؛ هرچه لازم شد، یکی‌درمیان.
        cap = -(-len(self.labels) // 12)
        step = max(int((widest + 14) // max(slot, 1)), cap, 1)
        painter.setPen(QPen(QColor(COLORS["muted"])))
        for index, label in enumerate(self.labels):
            if index % step and index != len(self.labels) - 1:
                continue
            center = plot.left() + slot * (index + 0.5)
            text_width = metrics.horizontalAdvance(label)
            x = min(max(center - text_width / 2, plot.left() - 6),
                    plot.right() - text_width + 6)
            painter.drawText(QRectF(x, plot.bottom() + 6, text_width + 2,
                                    metrics.height()),
                             int(Qt.AlignLeft | Qt.AlignVCenter), label)

    def _draw_legend(self, painter: QPainter, width: int, metrics: QFontMetrics) -> None:
        x = width - 12
        y = 12
        for item in self.series:
            label = item.label
            text_width = metrics.horizontalAdvance(label)
            x -= text_width
            painter.setPen(QPen(QColor(COLORS["text"])))
            painter.drawText(QRectF(x, y, text_width + 2, metrics.height()),
                             int(Qt.AlignLeft | Qt.AlignVCenter), label)
            x -= 14
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(item.color or COLORS["primary"]))
            painter.drawRoundedRect(QRectF(x, y + 2, 10, 10), 2, 2)
            x -= 20

    def _draw_hover(self, painter: QPainter, plot: QRectF, slot: float,
                    metrics: QFontMetrics, width: int, height: int) -> None:
        center = plot.left() + slot * (self.hover + 0.5)
        pen = QPen(QColor(COLORS["muted"]), 1)
        pen.setStyle(Qt.DashLine)
        painter.setPen(pen)
        painter.drawLine(QPointF(center, plot.top()), QPointF(center, plot.bottom()))

        title = self.labels[self.hover] if self.hover < len(self.labels) else ""
        rows = []
        for index, item in enumerate(self.series):
            value = (self.values[self.hover][index]
                     if self.hover < len(self.values) and index < len(self.values[self.hover])
                     else 0)
            rows.append((item.label, self._money_text(value), item.color))
        box_w = max([metrics.horizontalAdvance(title)] +
                    [metrics.horizontalAdvance(f"{label}: {value}") for label, value, _c in rows]) + 24
        box_w = min(max(box_w, 120), max(width - 20, 120))
        box_h = metrics.height() * (len(rows) + 1) + 14
        x = center + 10
        if x + box_w > width - 6:
            x = max(center - box_w - 10, 6)
        y = plot.top() + 6
        if y + box_h > height - 6:
            y = max(height - box_h - 6, 4)
        box = QRectF(x, y, box_w, box_h)
        painter.setPen(QPen(QColor(COLORS["line"]), 1))
        painter.setBrush(QColor(COLORS["card"]))
        painter.drawRoundedRect(box, 6, 6)
        painter.setPen(QPen(QColor(COLORS["text"])))
        painter.drawText(QRectF(box.left() + 8, box.top() + 4, box.width() - 16,
                                metrics.height()),
                         int(Qt.AlignRight | Qt.AlignVCenter), title)
        line_y = box.top() + 6 + metrics.height()
        for label, value, color in rows:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(color or COLORS["primary"]))
            painter.drawEllipse(QPointF(box.right() - 13, line_y + metrics.height() / 2),
                                3.5, 3.5)
            painter.setPen(QPen(QColor(COLORS["text"])))
            painter.drawText(QRectF(box.left() + 8, line_y, box.width() - 30,
                                    metrics.height()),
                             int(Qt.AlignRight | Qt.AlignVCenter), f"{label}: {value}")
            line_y += metrics.height()

    # ------------------------------------------------------------------ ماوس
    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - امضای Qt
        if not self.has_data():
            return
        plot = self._plot_rect
        if plot is None or plot.width() <= 0:
            slot = 10.0
            plot = QRectF(14, 40, max(self.width() - 120, 10), max(self.height() - 70, 10))
        else:
            slot = plot.width() / max(len(self.labels), 1)
        index = int((event.position().x() - plot.left()) // max(slot, 1))
        index = max(0, min(index, len(self.labels) - 1))
        if index != self.hover:
            self.hover = index
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802 - امضای Qt
        if self.hover != -1:
            self.hover = -1
            self.update()

    # ------------------------------------------------------------------ متن
    def _axis_text(self, value: float) -> str:
        amount = int(round(value))
        if abs(amount) >= 1_000_000_000:
            text = f"{amount / 1_000_000_000:.1f} میلیارد"
        elif abs(amount) >= 1_000_000:
            text = f"{amount / 1_000_000:.1f} میلیون"
        elif abs(amount) >= 1000:
            text = f"{amount / 1000:.1f} هزار"
        else:
            text = str(amount)
        text = text.replace(".0", "")
        if self.fmt is not None:
            try:
                return self.fmt.text(text)
            except Exception:
                return text
        return text

    def _money_text(self, value: int) -> str:
        if self.fmt is not None:
            return self.fmt.money_t(value)
        return f"{int(value):,} {self.unit}"

    def _fa(self) -> bool:
        try:
            return bool(self.fmt.fa) if self.fmt is not None else True
        except Exception:
            return True


def _floor_log10(value: float) -> float:
    """لگاریتم دهدهی برای انتخاب گام محور."""
    return math.floor(math.log10(value))


__all__ = ["ChartSeries", "SeriesChart", "RIGHT", "LEFT"]
