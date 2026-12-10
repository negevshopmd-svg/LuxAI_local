"""Jarvis | Настройки | Что нового (0.4.5r): the release notes as news cards, like a game's news in Steam.

Each version is a card: «КРУПНОЕ ОБНОВЛЕНИЕ / ИСПРАВЛЕНИЯ И УЛУЧШЕНИЯ · ОПУБЛИКОВАНО чт, 10 декабря», a title,
the text. No likes, comments or sharing. The text is in the interface language (luxai.whats_new); the
cards are built 20 at a time so the page opens at once.
"""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from luxai.ui_i18n import get_ui_language, tr

PAGE_SIZE = 20


def _label(text, name, *, wrap=True, skip=False):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(wrap)
    label.setTextFormat(Qt.TextFormat.PlainText)
    if skip:
        label.setProperty("i18n_skip", True)
    return label


class NewsCard(QFrame):
    def __init__(self, release, language, installed, parent=None):
        super().__init__(parent)
        from luxai.whats_new import format_day
        self.setObjectName("NewsCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 20, 26, 22)
        layout.setSpacing(8)
        meta = QHBoxLayout()
        meta.setSpacing(8)
        kind = tr("Крупное обновление" if release.major else "Исправления и улучшения", language).upper()
        meta.addWidget(_label(kind, "NewsKind", wrap=False, skip=True))
        day = format_day(release.published, language)
        if day:
            meta.addWidget(_label(tr("Опубликовано", language).upper(), "NewsMeta", wrap=False, skip=True))
            meta.addWidget(_label(day, "NewsDate", wrap=False, skip=True))
        meta.addStretch()
        version = _label(release.version, "NewsVersion", wrap=False, skip=True)
        if release.version == installed:
            version.setText(tr("Ваша версия", language) + " · " + release.version)
            version.setObjectName("NewsInstalled")
        meta.addWidget(version)
        layout.addLayout(meta)
        layout.addWidget(_label(release.title, "NewsTitle", skip=True))
        body = _label(release.body, "NewsBody", skip=True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(body)
        self.version = release.version


class WhatsNewView(QWidget):
    """The page inside Settings; ``load()`` reads the notes again (the language may have changed)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("WhatsNewView")
        self._releases = []
        self._shown = 0
        self.language = get_ui_language()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("NewsScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self.scroll)
        content = QWidget()
        content.setObjectName("NewsContent")
        row = QHBoxLayout(content)
        row.setContentsMargins(0, 2, 8, 16)
        column = QWidget()
        column.setObjectName("NewsContent")
        column.setMaximumWidth(900)
        self.column = QVBoxLayout(column)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(16)
        row.addStretch(1)
        row.addWidget(column, 100)
        row.addStretch(1)
        self.scroll.setWidget(content)
        self.heading = _label("", "PageTitle", skip=True)
        self.note = _label("", "Muted", skip=True)
        self.column.addWidget(self.heading)
        self.column.addWidget(self.note)
        self.cards = QVBoxLayout()
        self.cards.setSpacing(16)
        self.column.addLayout(self.cards)
        self.more = QPushButton()
        self.more.setObjectName("NewsMore")
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.clicked.connect(self._show_more)
        self.column.addWidget(self.more, 0, Qt.AlignmentFlag.AlignHCenter)
        self.column.addStretch(1)

    def load(self, language=None):
        from luxai.ui_sidebar import application_version
        from luxai.whats_new import releases
        self.language = language or get_ui_language()
        self.installed = application_version()
        while self.cards.count():
            widget = self.cards.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self._releases = releases(self.language)
        self._shown = 0
        self.heading.setText(tr("Что нового", self.language))
        self.note.setText(tr("Изменения Jarvis по версиям, самые новые сверху.", self.language)
                          + (" " + tr("Ваша версия", self.language) + ": " + self.installed if self.installed else ""))
        self.more.setText(tr("Показать более ранние", self.language))
        if not self._releases:
            self.cards.addWidget(_label(tr("Список изменений не найден.", self.language), "Muted", skip=True))
        self._show_more()
        self.scroll.verticalScrollBar().setValue(0)

    def _show_more(self):
        for release in self._releases[self._shown:self._shown + PAGE_SIZE]:
            self.cards.addWidget(NewsCard(release, self.language, self.installed))
        self._shown = min(len(self._releases), self._shown + PAGE_SIZE)
        self.more.setVisible(self._shown < len(self._releases))
