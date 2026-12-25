"""Centralized Qt stylesheet for Jarvis's Luxify-inspired interface."""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QUrl
from luxai.ui_fonts import font_stack


DARK = {
    "bg": "#0b0d11",
    "side": "#11161e",
    "surface": "#1b1d20",
    "control": "#24272b",
    "field": "#24272b",
    "hover": "#282e36",
    "border": "#30343a",
    "text": "#f0f2f6",
    "muted": "#a6acb8",
    "navtext": "#c6ccd7",
    "scroll": "#272c34",
    "selection": "#242a34",
    "black": "#0b0d11",
    "permfull": "#f0883e",
    "permdangerbg": "#4a2526",
    "permdangertext": "#ff9f97",
}

LIGHT = {
    "bg": "#f5f7fb",
    "side": "#e8edf6",
    "surface": "#ffffff",
    "control": "#edf1f7",
    "field": "#f7f9fc",
    "hover": "#dce7f7",
    "border": "#cdd6e4",
    "text": "#1c2738",
    "muted": "#667184",
    "navtext": "#334155",
    "scroll": "#cbd5e1",
    "selection": "#dce9ff",
    "black": "#f5f7fb",
    "permfull": "#c2410c",
    "permdangerbg": "#fde4e2",
    "permdangertext": "#b42318",
}


def mix_colors(base: str, accent: str, amount: float) -> str:
    """Blend opaque RGB colors for accent-derived surfaces and orb rings."""
    amount = max(0.0, min(1.0, float(amount)))
    first = tuple(int(base[index:index + 2], 16) for index in (1, 3, 5))
    second = tuple(int(accent[index:index + 2], 16) for index in (1, 3, 5))
    return "#" + "".join(f"{round(a + (b - a) * amount):02x}"
                          for a, b in zip(first, second))


def theme_colors(theme="dark", accent="#3978f6", background=None) -> dict:
    """Use the selected accent consistently in CSS and custom painting."""
    palette = dict(LIGHT if theme == "light" else DARK)
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", str(accent)):
        accent = "#3978f6"
    if re.fullmatch(r"#[0-9a-fA-F]{6}", str(background)):
        palette["bg"] = str(background).lower()
        palette["black"] = palette["bg"]
    palette["accent"] = str(accent).lower()
    palette["hover"] = mix_colors(palette["surface"], accent, 0.10)
    palette["selection"] = mix_colors(palette["surface"], accent, 0.18)
    palette["focus"] = mix_colors(accent, "#ffffff", 0.25)
    palette["slider_handle"] = "#334155" if theme == "light" else "#ffffff"
    return palette


_BASE_STYLE = """\
QWidget {
    background: $bg;
    color: $text;
    font-family: $font_family;
    font-size: 13px;
}
QMainWindow, QWidget#MainContent {
    background: $bg;
}
QStackedWidget#MainPages, QStackedWidget#AIViews, QWidget#AIPane, QWidget#WindowHeader,
QTabWidget#WorkspaceTabs, QTabWidget#WorkspaceTabs QStackedWidget, QTabWidget#WorkspaceTabs QTabBar {
    background: transparent;
    border: none;
}
QDialog {
    background: $bg;
}
QListWidget, QTreeWidget {
    background: $surface;
    color: $text;
    border: 1px solid $border;
    border-radius: 10px;
    outline: 0;
}
QListWidget::item, QTreeWidget::item {
    padding: 7px 8px;
    border: none;
}
QListWidget::item:hover, QTreeWidget::item:hover {
    background: $hover;
}
QListWidget::item:selected, QTreeWidget::item:selected {
    background: $selection;
    color: $text;
}
QLabel {
    background: transparent;
}
QFrame#Sidebar {
    background: $side;
    border-right: 1px solid $border;
}
QFrame#ChatHistoryFrame {
    background: $surface;
    border: none;
    border-radius: 17px;
}
"""

_CHAT_STYLE = """\
QTextEdit#ChatTranscript {
    background: transparent;
    border: none;
    padding: 8px;
    font-size: 14px;
}
QFrame#ChatComposer {
    background: $control;
    border: 1px solid $border;
    border-radius: 22px;
}
QPlainTextEdit#ChatMessageField {
    background: transparent;
    color: $text;
    border: none;
    padding: 5px 7px;
    font-size: 14px;
    selection-background-color: $accent;
}
QFrame#AttachmentTray, QWidget#AttachmentFilesViewport {
    background: transparent;
    border: none;
}
QListWidget#AttachmentFiles {
    background: transparent;
    border: none;
    outline: none;
    padding: 0;
    margin: 0;
}
QListWidget#AttachmentFiles::item, QListWidget#AttachmentFiles::item:selected {
    background: transparent;
    border: none;
    padding: 0;
    margin: 0;
}
QListWidget#AttachmentFiles QScrollBar:horizontal {
    background: transparent;
    height: 8px;
    margin: 0;
}
QListWidget#AttachmentFiles QScrollBar::handle:horizontal {
    background: $scroll;
    border-radius: 4px;
    min-width: 24px;
}
QListWidget#AttachmentFiles QScrollBar::add-line:horizontal,
QListWidget#AttachmentFiles QScrollBar::sub-line:horizontal {
    width: 0;
    background: transparent;
    border: none;
}
QListWidget#AttachmentFiles QScrollBar::add-page:horizontal,
QListWidget#AttachmentFiles QScrollBar::sub-page:horizontal {
    background: transparent;
}
QFrame#AttachmentChip {
    background: $surface;
    border: 1px solid $border;
    border-radius: 11px;
}
QFrame#AttachmentChip:hover {
    border-color: $accent;
}
QLabel#AttachmentFilename {
    background: transparent;
    color: $text;
    font-size: 11px;
}
QLabel#AttachmentThumbnail {
    background: transparent;
    border: none;
}
QPushButton#AttachmentChipRemove {
    background: $control;
    color: $text;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 0;
    margin: 0;
    font-size: 15px;
}
QPushButton#AttachmentAddButton {
    background: transparent;
    color: $text;
    border: none;
    border-radius: 10px;
    padding: 0;
    margin: 0;
    min-width: 34px;
    max-width: 34px;
    min-height: 34px;
    max-height: 34px;
    font-size: 25px;
}
QPushButton#AttachmentAddButton:hover {
    background: $composerhover;
}
QPushButton#AttachmentAddButton:pressed {
    background: $composerpress;
}
QPushButton#AttachmentChipRemove:hover {
    background: $hover;
}
QPushButton#ChatSendButton:hover {
    background: $accenthover;
}
QLabel#HoverHint {
    background: $control;
    color: $text;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 12px;
}
QFrame#AttachmentTray QLabel#Muted {
    background: transparent;
    color: $muted;
    font-size: 11px;
}
QPushButton#ChatSendButton {
    background: $accent;
    color: white;
    border: none;
    border-radius: 18px;
    padding: 0;
    margin: 0;
    font-size: 21px;
    font-weight: 600;
}
QPushButton#ChatSendButton:disabled {
    background: $selection;
    color: $muted;
}
QFrame#SlashMenu {
    background: $surface;
    border: 1px solid $border;
    border-radius: 12px;
}
QListWidget#SlashList {
    background: transparent;
    border: none;
    outline: none;
}
QListWidget#SlashList::item {
    color: $text;
    padding: 0 10px;
    border-radius: 7px;
    font-size: 13px;
}
QListWidget#SlashList::item:selected {
    background: $hover;
    color: $text;
}
QLabel#SlashHint {
    background: $control;
    color: $text;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 6px 10px;
    font-size: 12px;
}
"""

_ATTACHMENT_AND_PERMISSION_MENUS_STYLE = """\
QFrame#AttachMenu {
    background: $surface;
    border: 1px solid $border;
    border-radius: 14px;
}
QPushButton#AttachMenuItem {
    background: transparent;
    border: none;
    border-radius: 9px;
    text-align: left;
    padding: 0;
}
QPushButton#AttachMenuItem:hover, QPushButton#AttachMenuItem[current="true"] {
    background: $hover;
}
QLabel#AttachMenuTitle {
    color: $text;
    font-size: 13px;
}
QLabel#AttachMenuShortcut {
    color: $muted;
    font-size: 12px;
}
QPushButton#PermissionModeButton {
    background: transparent;
    color: $muted;
    border: none;
    border-radius: 15px;
    padding: 0 10px 0 8px;
    font-size: 12px;
}
QPushButton#PermissionModeButton[full="true"] {
    color: $permfull;
}
QPushButton#PermissionModeButton:hover {
    background: $composerhover;
}
QFrame#PermissionMenu {
    background: $surface;
    border: 1px solid $border;
    border-radius: 14px;
}
QLabel#PermissionMenuTitle {
    color: $muted;
    font-size: 12px;
    padding: 2px 12px 6px 12px;
}
QPushButton#PermissionOption {
    background: transparent;
    border: none;
    border-radius: 10px;
    text-align: left;
    padding: 0;
}
QPushButton#PermissionOption:hover, QPushButton#PermissionOption[current="true"] {
    background: $hover;
}
QLabel#PermissionOptionTitle {
    color: $text;
    font-size: 13px;
    font-weight: 600;
}
QLabel#PermissionOptionDetail {
    color: $muted;
    font-size: 12px;
}
QLabel#PermissionOptionTitle[full="true"], QLabel#PermissionOptionDetail[full="true"] {
    color: $permfull;
}
QWidget#FullAccessOverlay {
    background: transparent;
}
QFrame#FullAccessCard {
    background: $surface;
    border: 1px solid $border;
    border-radius: 16px;
}
QLabel#FullAccessTitle {
    color: $text;
    font-size: 18px;
    font-weight: 600;
}
QLabel#FullAccessText {
    color: $muted;
    font-size: 13px;
}
QFrame#FullAccessItems {
    background: $control;
    border: 1px solid $border;
    border-radius: 12px;
}
QLabel#FullAccessItemTitle {
    color: $text;
    font-size: 13px;
    font-weight: 600;
}
QLabel#FullAccessItemText {
    color: $muted;
    font-size: 12px;
}
QPushButton#FullAccessCancel {
    background: $control;
    color: $text;
    border: 1px solid $border;
    border-radius: 18px;
    padding: 0 18px;
}
QPushButton#FullAccessCancel:hover {
    background: $hover;
}
QPushButton#FullAccessConfirm {
    background: $permdangerbg;
    color: $permdangertext;
    border: 1px solid $permdangerbg;
    border-radius: 18px;
    padding: 0 18px;
}
QPushButton#FullAccessConfirm:hover {
    border-color: $permdangertext;
}
QWidget#WhatsNewView, QWidget#NewsContent, QScrollArea#NewsScroll, QStackedWidget#SettingsViews,
QWidget#SettingsMainView {
    background: transparent;
}
QScrollArea#NewsScroll > QWidget#qt_scrollarea_viewport {
    background: transparent;
}
"""

_NEWS_AND_MESSAGES_STYLE = """\
QFrame#NewsCard {
    /* 0.4.5r: «Что нового» — one card per version, like a game's news in Steam */
    background: $surface;
    border: 1px solid $border;
    border-radius: 14px;
}
QLabel#NewsKind {
    color: $accent;
    font-size: 11px;
    font-weight: 700;
    background: transparent;
}
QLabel#NewsMeta, QLabel#NewsDate, QLabel#NewsVersion {
    color: $muted;
    font-size: 11px;
    background: transparent;
}
QLabel#NewsMeta {
    font-weight: 600;
}
QLabel#NewsInstalled {
    color: $accent;
    background: $selection;
    border: 1px solid $accent;
    border-radius: 8px;
    padding: 2px 8px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#NewsTitle {
    color: $text;
    font-size: 21px;
    font-weight: 700;
    background: transparent;
}
QLabel#NewsBody {
    color: $navtext;
    font-size: 14px;
    background: transparent;
}
QPushButton#NewsMore {
    background: $control;
    border: 1px solid $border;
    border-radius: 18px;
    padding: 9px 22px;
}
QPushButton#NewsMore:hover {
    background: $hover;
}
QPushButton#MessageConfirm {
    /* 0.4.5n: message cards look like «Full access»; their «yes» button is the accent pill */
    background: $accent;
    color: #ffffff;
    border: none;
    border-radius: 18px;
    padding: 0 18px;
    font-weight: 600;
}
QPushButton#MessageConfirm:hover {
    background: $focus;
}
QLabel#MessageMark {
    background: transparent;
}
QPlainTextEdit#CardInput, QLineEdit#CardInput {
    background: $field;
}
QLabel#SidebarBrand {
    color: $text;
}
QLabel#SidebarVersion {
    color: $muted;
    font-size: 10px;
    font-weight: 400;
    padding: 0;
}
QWidget#SidebarVersionRow {
    background: transparent;
}
QLabel#SidebarBeta {
    /* 0.4.5s: Jarvis is a beta until 1.0.0; 0.4.5t: just the word, no outline */
    color: $accent;
    background: transparent;
    border: none;
    padding: 0;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1px;
}
"""

_NAVIGATION_AND_HOME_STYLE = """\
QPushButton#Nav {
    background: transparent;
    border: none;
    border-radius: 10px;
    text-align: left;
    padding: 10px 9px;
    color: $navtext;
    font-weight: 500;
}
QPushButton#Nav:hover {
    background: $hover;
    color: $text;
}
QPushButton#Nav[active="true"] {
    background: $selection;
    border-left: 3px solid $accent;
    color: $text;
    padding-left: 6px;
    font-weight: 600;
}
QPushButton#Nav[collapsed="true"], QPushButton#Nav[active="true"][collapsed="true"] {
    text-align: center;
    padding: 10px 0;
    border-left: none;
}
QFrame#HomeCard {
    background: $surface;
    border: 1px solid $border;
    border-radius: 17px;
}
QLabel#HomeCardTitle {
    font-size: 17px;
    font-weight: 700;
    color: $text;
}
QLabel#HomeRowLabel {
    color: $muted;
    font-size: 13px;
}
QLabel#HomeVolumeValue {
    font-size: 13px;
    color: $text;
}
QLabel#TaskActivity {
    color: $muted;
    border-left: 2px solid $accent;
    padding: 5px 8px;
    background: transparent;
}
QWidget#HomePage, QWidget#HomeLeft, QWidget#HeroOrb, QWidget#HeroSpace,
QWidget#HomeViewport, QScrollArea#HomeScroll {
    background: transparent;
    border: none;
}
QTextEdit#HomeHistory {
    background: transparent;
    border: none;
    padding: 0px;
    color: $text;
    font-size: 13px;
}
QFrame#Card, QFrame#SettingsCard, QFrame#SettingsSidebar {
    background: $surface;
    border: 1px solid $border;
    border-radius: 15px;
}
QLabel#SettingsSectionIcon {
    background: $control;
    border-radius: 11px;
}
QLabel#SettingsGroupLabel {
    color: $muted;
    font-size: 12px;
    font-weight: 600;
}
QWidget#SettingsAdvanced {
    background: transparent;
}
QPushButton#SettingsDisclosure {
    text-align: left;
    border: none;
    border-top: 1px solid $border;
    border-radius: 0;
    background: transparent;
    padding: 13px 0;
}
QDialog#SettingsResetDialog {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 $selection, stop:1 $surface);
    border: 1px solid $border;
    border-radius: 16px;
}
QLabel#ResetDialogTitle {
    font-size: 19px;
    font-weight: 700;
}
QLabel#ResetWarningIcon {
    background: $selection;
    border-radius: 12px;
}
"""

_PREFERENCES_STYLE = """\
QWidget#ApiKeyControls, QWidget#FishKeyControls, QWidget#FishVoiceControls {
    background: transparent;
    border: none;
}
QFrame#InterfaceRow {
    background: transparent;
    border: none;
    border-top: 1px solid $border;
}
QLabel#InterfaceRowTitle {
    color: $text;
    font-size: 14px;
    font-weight: 600;
}
QLabel#InterfaceRowHint {
    color: $muted;
    font-size: 12px;
}
QFrame#PreferenceSegments {
    background: $control;
    border: 1px solid $border;
    border-radius: 9px;
}
QPushButton#PreferenceSegment {
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 6px 10px;
}
QPushButton#PreferenceSegment[selected="true"] {
    background: $hover;
    font-weight: 600;
}
QPushButton#ColorPickerButton {
    background: transparent;
    border: 1px dashed $border;
    border-radius: 15px;
    padding: 0;
}
QPushButton#ColorPickerButton:hover, QPushButton#ColorPickerButton[selected="true"] {
    border-color: $accent;
}
QPushButton#InterfaceReset {
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 0;
}
QPushButton#InterfaceReset:hover {
    background: $hover;
}
QPushButton#ColorPickerButton:focus, QPushButton#InterfaceReset:focus {
    border: 1px solid $focus;
}
QLineEdit#BackgroundHex[invalid="true"] {
    border: 1px solid #e26675;
}
QLabel#SettingsSliderValue {
    background: $control;
    border: none;
    border-radius: 5px;
    padding: 3px 7px;
    color: $text;
}
QLabel#PageTitle {
    font-size: 23px;
    font-weight: 700;
    color: $text;
}
QLabel#Muted {
    color: $muted;
}
"""

_ACTION_PICKER_STYLE = """\
QLabel#PickerSubtitle, QLabel#ActionHint, QLabel#PickerGroup, QLabel#TileDescription {
    color: $muted;
    background: transparent;
}
QFrame#PickerCard {
    background: $surface;
    border: 1px solid $border;
    border-radius: 16px;
}
QLabel#PickerTitle, QLabel#TileTitle {
    color: $text;
    background: transparent;
}
QLabel#TileIcon, QLabel#PickerMark {
    background: $control;
    border: 1px solid $border;
    border-radius: 9px;
}
QLabel#SystemBadge {
    background: #3a2a12;
    color: #f0a73a;
    border-radius: 6px;
}
QLabel#ActionWarning {
    color: #f0b45a;
    background: transparent;
}
QFrame#ActionTile {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
}
QFrame#ActionTile:hover {
    background: $hover;
}
QFrame#ActionTile[chosen="true"] {
    background: $selection;
    border-color: $accent;
}
QFrame#PickerDivider {
    background: $border;
    border: none;
}
QListWidget#ActionCategories {
    background: transparent;
    border: none;
}
QListWidget#ActionCategories::item {
    color: $navtext;
}
QListWidget#ActionCategories::item:hover {
    background: $hover;
}
QListWidget#ActionCategories::item:selected {
    background: $selection;
    color: $text;
}
QFrame#SegmentBar, QFrame#InfoBox, QLabel#HotkeyBox, QListWidget#EventList, QListWidget#ProgramList {
    background: $control;
    border: 1px solid $border;
    border-radius: 12px;
}
QLabel#HotkeyBox {
    color: $text;
    font-size: 15px;
}
QLabel#InfoTitle, QLabel#FieldLabel {
    color: $text;
    font-weight: 600;
    background: transparent;
}
QLabel#FieldLabel {
    font-weight: 500;
}
QPushButton#SegmentButton {
    background: transparent;
    border: none;
    border-radius: 8px;
    color: $muted;
    padding: 7px 8px;
}
QPushButton#SegmentButton:hover {
    color: $text;
}
QPushButton#SegmentButton:checked {
    background: $hover;
    color: $text;
    font-weight: 600;
}
QPushButton#DayButton {
    background: $control;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 6px 0;
}
QPushButton#DayButton:checked {
    background: $selection;
    border-color: $accent;
    color: $text;
}
QListWidget#EventList::item, QListWidget#ProgramList::item {
    border-radius: 8px;
    padding: 7px 8px;
    margin: 1px 4px;
    color: $text;
}
QListWidget#ProgramList::item {
    padding: 0;
}
QListWidget#EventList::item:disabled {
    color: $muted;
}
QListWidget#EventList::item:selected, QListWidget#ProgramList::item:selected {
    background: $selection;
    color: $text;
}
QLabel#ProgramName {
    color: $text;
    font-weight: 600;
    background: transparent;
}
QPushButton#PickerCancel, QPushButton#PickerEmpty {
    background: $control;
    border: 1px solid $border;
    color: $text;
}
QPushButton#PickerCancel:hover, QPushButton#PickerEmpty:hover {
    background: $hover;
}
QPushButton#PickerClose:hover {
    background: $hover;
    color: $text;
}
QPushButton {
    background: $control;
    border: 1px solid $border;
    border-radius: 9px;
    color: $text;
    padding: 8px 12px;
}
QPushButton:hover {
    background: $hover;
    border-color: $accent;
}
"""

_SETTINGS_STYLE = """\
QPushButton#Primary {
    background: $accent;
    color: white;
    border: none;
    font-weight: 600;
}
QPushButton#Primary:hover {
    background: $accent;
}
QPushButton#SettingsNav {
    border: none;
    border-radius: 9px;
    padding: 9px 11px;
    text-align: left;
    background: transparent;
    color: $navtext;
}
QPushButton#SettingsNav:hover {
    background: $hover;
}
QPushButton#SettingsNav[selected="true"] {
    background: $selection;
    border-left: 3px solid $accent;
    color: $text;
}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTimeEdit, QDateEdit {
    background: $field;
    color: $text;
    border: 1px solid $border;
    border-radius: 9px;
    padding: 8px;
    selection-background-color: $accent;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QTimeEdit:focus, QDateEdit:focus {
    border-color: $accent;
}
QDateEdit {
    /* 0.4.5l: a date field had no style at all (black box, the system's green frame) */
    padding-right: 29px;
}
QDateEdit::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 27px;
    border: none;
    background: transparent;
}
QDateEdit::down-arrow {
    image: url("$chevron_down");
    width: 14px;
    height: 14px;
}
"""

_CALENDAR_AND_LISTS_STYLE = """\
QCalendarWidget QWidget {
    alternate-background-color: $surface;
}
QCalendarWidget QWidget#qt_calendar_navigationbar {
    background: $surface;
    border-bottom: 1px solid $border;
}
QCalendarWidget QToolButton {
    color: $text;
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 4px 8px;
    font-weight: 600;
}
QCalendarWidget QToolButton:hover {
    background: $hover;
}
QCalendarWidget QToolButton::menu-indicator {
    image: none;
}
QCalendarWidget QToolButton#qt_calendar_prevmonth {
    qproperty-icon: url("$chevron_left");
}
QCalendarWidget QToolButton#qt_calendar_nextmonth {
    qproperty-icon: url("$chevron_right");
}
QCalendarWidget QSpinBox {
    padding: 2px 22px 2px 6px;
    border-radius: 6px;
}
QCalendarWidget QMenu {
    background: $surface;
    color: $text;
    border: 1px solid $border;
}
QCalendarWidget QAbstractItemView {
    background: $surface;
    color: $text;
    selection-background-color: $accent;
    selection-color: #ffffff;
    outline: 0;
    border: none;
}
QCalendarWidget QAbstractItemView:disabled {
    color: $muted;
}
QTabWidget#WorkspaceTabs::pane {
    border: none;
    padding: 10px 0px 0px 0px;
}
QTabWidget#WorkspaceTabs QTabBar::tab {
    padding: 9px 16px;
    margin-right: 6px;
    background: $control;
    color: $text;
    border: 1px solid $border;
    border-radius: 9px;
}
QTabWidget#WorkspaceTabs QTabBar::tab:hover { background: $hover; }
QTabWidget#WorkspaceTabs QTabBar::tab:selected {
    background: $selection;
    border: 1px solid $accent;
    font-weight: 600;
}
QListWidget#WorkspaceList { padding: 5px; }
QListWidget#WorkspaceList::item { border-radius: 6px; padding: 9px 8px; }
QMenu, QListView#JarvisChoices {
    background: $surface;
    color: $text;
    border: 1px solid $border;
    border-radius: 12px;
    padding: 6px;
    font-size: 13px;
}
QMenu::item {
    padding: 8px 22px 8px 16px;
    min-height: 17px;
    border-radius: 6px;
}
QMenu::item:selected { background: $hover; }
QMenu::item:disabled { color: $muted; }
QMenu::separator { height: 1px; background: $border; margin: 6px 8px; }
QMenu::icon { left: 10px; width: 16px; height: 16px; }
QFrame#JarvisChoiceWindow { background: transparent; border: none; padding: 0; }
QListView#JarvisChoices {
    alternate-background-color: $selection;
    selection-background-color: $hover;
    outline: 0;
}
/* QCompleter allocates only six extra vertical pixels, including the frame. */
QListView#JarvisChoices[completion="true"] { padding: 2px 6px; }
QListView#JarvisChoices:disabled { color: $muted; }
QComboBox {
    combobox-popup: 0;
    padding-right: 29px;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 27px;
    border: none;
    background: transparent;
}
QComboBox::down-arrow {
    image: url("$chevron_down");
    width: 14px;
    height: 14px;
}
"""

_NUMBER_FIELDS_STYLE = """\
QSpinBox, QDoubleSpinBox, QTimeEdit {
    padding-right: 25px;
    padding-left: 10px;
}
QSpinBox::up-button, QDoubleSpinBox::up-button, QTimeEdit::up-button {
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 23px;
    border: none;
    background: transparent;
}
QSpinBox::down-button, QDoubleSpinBox::down-button, QTimeEdit::down-button {
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 23px;
    border: none;
    background: transparent;
}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QTimeEdit::up-arrow {
    image: url("$chevron_up");
    width: 12px;
    height: 12px;
}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QTimeEdit::down-arrow {
    image: url("$chevron_down");
    width: 12px;
    height: 12px;
}
QTreeView::branch:closed:has-children {
    image: url("$chevron_right");
}
QTreeView::branch:open:has-children {
    image: url("$chevron_down");
}
QCheckBox {
    color: $text;
    background: transparent;
    spacing: 10px;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
}
QCheckBox::indicator:unchecked {
    background: $control;
    border: 1px solid $border;
    border-radius: 8px;
}
QCheckBox::indicator:checked {
    background: $accent;
    border: 1px solid $accent;
    border-radius: 8px;
}
"""

_SLIDERS_AND_SCROLLBARS_STYLE = """\
QSlider {
    background: transparent;
    border: none;
    padding: 0;
    min-height: 20px;
}
QSlider::groove:horizontal {
    height: 4px;
    background: $scroll;
    border: none;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: $accent;
    border: none;
    border-radius: 2px;
}
QSlider::add-page:horizontal {
    background: $scroll;
    border: none;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 16px;
    margin: -6px 0;
    background: $slider_handle;
    border: none;
    border-radius: 8px;
}
QSlider::handle:horizontal:focus {
    border: 2px solid $focus;
}
QProgressBar {
    background: $control;
    color: $text;
    border: 1px solid $border;
    border-radius: 4px;
    text-align: center;
    min-height: 14px;
}
QProgressBar::chunk {
    background: $accent;
    border-radius: 3px;
}
QWidget#qt_scrollarea_vcontainer, QWidget#qt_scrollarea_hcontainer {
    /* Qt's own holder of a scroll bar: without this the general QWidget rule paints a dark stripe */
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 12px;
    margin: 4px 0;
}
QScrollBar::handle:vertical {
    /* a thin pill: the radius is exactly half the 6 px width, so it is round */
    background: $barhandle;
    border-radius: 3px;
    min-height: 40px;
    margin: 0 3px;
}
QScrollBar::handle:vertical:hover, QScrollBar::handle:vertical:pressed {
    background: $accent;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: transparent;
}
QScrollBar:horizontal {
    background: transparent;
    height: 12px;
    margin: 0 4px;
}
QScrollBar::handle:horizontal {
    background: $barhandle;
    border-radius: 3px;
    min-width: 40px;
    margin: 3px 0;
}
QScrollBar::handle:horizontal:hover, QScrollBar::handle:horizontal:pressed {
    background: $accent;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
QPushButton#HeaderMic {
    border: 1px solid $border;
    background: $surface;
    border-radius: 11px;
    padding: 2px;
    font-size: 20px;
    color: $text;
}
QPushButton#HeaderMic:checked {
    border-color: $accent;
    color: $accent;
}
"""

_WINDOW_CONTROLS_STYLE = """\
QPushButton#WindowControl, QPushButton#WindowClose {
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 0;
}
QPushButton#WindowControl:hover {
    background: $control;
}
QPushButton#WindowClose:hover {
    background: #c8374f;
    color: white;
}
QPushButton#WindowControl:focus, QPushButton#WindowClose:focus {
    border: 1px solid $focus;
}
QWidget#ExtensionsPage, QWidget#ExtContent, QStackedWidget#ExtStack, QScrollArea#ExtScroll {
    background: transparent;
    border: none;
}
QPushButton#ExtTab {
    background: $surface;
    border: 1px solid $border;
    border-radius: 11px;
    padding: 8px 18px;
    font-weight: 600;
    text-align: left;
}
QPushButton#ExtTab:hover {
    background: $hover;
}
QPushButton#ExtTab[selected="true"] {
    background: $accent;
    border-color: $accent;
    color: white;
}
"""

_EXTENSIONS_STYLE = """\
QFrame#ExtCard, QFrame#ExtRow {
    background: $surface;
    border: 1px solid $border;
    border-radius: 15px;
}
QFrame#ExtCard:hover, QFrame#ExtRow:hover {
    border-color: $hover;
}
QLabel#ExtTitle {
    font-size: 16px;
    font-weight: 700;
    color: $text;
}
QLabel#ExtSection {
    font-size: 16px;
    font-weight: 700;
    color: $text;
    padding-top: 4px;
}
QLabel#ExtDescription {
    color: $muted;
    font-size: 13px;
}
QLabel#ExtBadge {
    background: $accent;
    color: white;
    border-radius: 6px;
    padding: 1px 6px;
    font-size: 11px;
    font-weight: 700;
}
QLabel#ExtStatus {
    color: $muted;
    font-size: 12px;
}
QLabel#ExtNote {
    background: $selection;
    border-left: 3px solid $accent;
    border-radius: 6px;
    padding: 8px 10px;
    color: $text;
}
QFrame#ExtTag {
    background: $control;
    border: 1px solid $border;
    border-radius: 8px;
}
QFrame#ExtTag QToolButton {
    color: $muted;
    background: transparent;
    border: none;
    padding: 0 4px;
}
QFrame#ExtTag QToolButton:hover {
    color: $text;
}
QWidget#ClipRow QToolButton#ClipAI {
    background: transparent;
    border: none;
    border-radius: 7px;
    padding: 4px;
}
QWidget#ClipRow QToolButton#ClipAI:hover {
    background: $hover;
}
QLabel#ExtError {
    color: #e26675;
}
QPushButton#ExtConfigure {
    background: $control;
    border: 1px solid $border;
    border-radius: 9px;
    padding: 6px 12px;
    font-weight: 600;
}
QPushButton#ExtConfigure:hover {
    background: $hover;
    border-color: $accent;
}
QFrame#ExtSide {
    background: $surface;
    border: 1px solid $border;
    border-radius: 15px;
}
QLineEdit#ExtSearch {
    border-radius: 10px;
    padding: 7px 8px;
}
QPushButton#ExtTopic {
    background: transparent;
    border: none;
    border-radius: 9px;
    padding: 0;
    text-align: left;
}
QPushButton#ExtTopic:hover {
    background: $hover;
}
QPushButton#ExtTopic[active="true"] {
    background: $selection;
}
QPushButton#ExtTopic:disabled {
    background: transparent;
}
QLabel#ExtTopicTitle {
    color: $navtext;
    font-size: 13px;
}
QLabel#ExtTopicTitle[active="true"] {
    color: $text;
    font-weight: 600;
}
QLabel#ExtTopicCount {
    color: $muted;
    font-size: 12px;
}
QPushButton#Primary:disabled {
    background: $control;
    color: $muted;
    border: 1px solid $border;
}
QWidget#ExtSettingsView {
    background: transparent;
}
QLabel#ExtSectionIcon {
    background: transparent;
    border: none;
}
QFrame#ExtSettingRow {
    background: transparent;
    border: none;
    border-top: 1px solid $border;
}
QLabel#ExtRowTitle {
    font-size: 14px;
    font-weight: 600;
    color: $text;
}
QLabel#ExtRowHint, QLabel#ExtHowText {
    color: $muted;
    font-size: 12px;
}
QLabel#ExtHowText {
    color: $text;
    font-size: 13px;
}
QLabel#ExtRowTitle:disabled, QLabel#ExtRowHint:disabled {
    color: $border;
}
QLabel#ExtKeyChip {
    background: $control;
    border: 1px solid $border;
    border-radius: 7px;
    padding: 4px 9px;
    font-weight: 700;
    color: $text;
}
QFrame#ExtHowBox {
    background: $control;
    border: 1px solid $border;
    border-radius: 12px;
}
QPushButton#ExtNav {
    background: transparent;
    border: none;
    border-radius: 9px;
    padding: 9px 10px;
    text-align: left;
    color: $navtext;
}
QPushButton#ExtNav:hover {
    background: $hover;
}
QPushButton#ExtNav[active="true"] {
    background: $selection;
    color: $text;
    font-weight: 600;
}
QPushButton#ExtIconButton {
    background: transparent;
    border: none;
    border-radius: 8px;
    padding: 0;
}
QPushButton#ExtIconButton:hover {
    background: $hover;
}
QPlainTextEdit#ExtTestBox {
    background: $control;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 6px;
}
QLabel#ExtPreviewButton {
    background: $surface;
    border: 1px solid $border;
    border-radius: 7px;
    padding: 5px 8px;
    color: $text;
    font-size: 12px;
}
QLabel#ExtGroupLabel {
    color: $text;
    font-size: 13px;
    font-weight: 700;
    padding-top: 6px;
}
QLabel#ExtGridLabel {
    color: $text;
    font-size: 13px;
}
QLabel#ExtCounter {
    background: $control;
    border: 1px solid $border;
    border-radius: 10px;
    padding: 9px 10px;
    color: $text;
}
"""


def build_styles(theme="dark", accent="#3978f6", background=None, *, font_family="Onest"):
    p = theme_colors(theme, accent, background)
    accent = p["accent"]

    css = "\n" + "".join((
        _BASE_STYLE,
        _CHAT_STYLE,
        _ATTACHMENT_AND_PERMISSION_MENUS_STYLE,
        _NEWS_AND_MESSAGES_STYLE,
        _NAVIGATION_AND_HOME_STYLE,
        _PREFERENCES_STYLE,
        _ACTION_PICKER_STYLE,
        _SETTINGS_STYLE,
        _CALENDAR_AND_LISTS_STYLE,
        _NUMBER_FIELDS_STYLE,
        _SLIDERS_AND_SCROLLBARS_STYLE,
        _WINDOW_CONTROLS_STYLE,
        _EXTENSIONS_STYLE,
    ))
    # A clearly visible scroll handle (the old one was nearly invisible).
    css = css.replace("$barhandle", mix_colors(p["control"], p["muted"], 0.45))
    # 0.4.5e: the chat bar's buttons show the mouse (a lighter rounded square), like chat assistants do. Replaced
    # BEFORE the palette keys: «$accent» would otherwise eat the start of «$accenthover».
    css = css.replace("$composerhover", mix_colors(p["control"], p["text"], 0.12))
    css = css.replace("$composerpress", mix_colors(p["control"], p["text"], 0.20))
    css = css.replace("$accenthover", mix_colors(accent, "#ffffff", 0.14))
    for key, value in p.items():
        css = css.replace("$" + key, value)
    css = css.replace("$font_family", font_stack(font_family))
    css = css.replace("$accent", accent)
    # Qt URLs preserve spaces and Unicode paths on Windows installations.
    arrow_theme = "light" if theme == "light" else "dark"
    icon_root = Path(__file__).resolve().parent / "assets" / "icons" / "ui"
    for direction in ("down", "up", "right", "left"):
        # QSS image loaders expect a quoted local filename. Passing file://
        # makes Qt SVG treat it as a relative "file:/..." path on Linux.
        url = QUrl.fromLocalFile(str(icon_root / f"chevron-{direction}-{arrow_theme}.svg")).toLocalFile().replace("\\", "/")
        css = css.replace("$chevron_" + direction, url)
    return css
