"""Default Chrome commands and their Windows keyboard shortcuts."""

from luxai.default_app_commands import APP_COMMANDS
from luxai.default_preset import built_in

CHROME_GROUP = "Управление Google Chrome"

# Shortcut ID, chord(s), title, and spoken action in Russian, English and Romanian.
_CHROME_ACTIONS = {
    "Вкладки Chrome": (
        ("new_tab", "ctrl t", "Новая вкладка",
         ("открой новую вкладку", "open a new tab", "deschide o filă nouă")),
        ("close_tab", "ctrl w", "Закрыть вкладку",
         ("закрой вкладку", "close the tab", "închide fila curentă")),
        ("restore_tab", "ctrl shift t", "Вернуть закрытую вкладку",
         ("верни вкладку", "restore the tab", "redeschide ultima filă")),
        ("next_tab", "ctrl tab", "Следующая вкладка",
         ("на следующую вкладку", "go to the next tab", "mergi la fila următoare")),
        ("previous_tab", "ctrl shift tab", "Предыдущая вкладка",
         ("на предыдущую вкладку", "go to the previous tab", "mergi la fila precedentă")),
        ("first_tab", "ctrl 1", "Первая вкладка",
         ("на первую вкладку", "go to the first tab", "mergi la prima filă")),
        ("last_tab", "ctrl 9", "Последняя вкладка",
         ("на последнюю вкладку", "go to the last tab", "mergi la ultima filă")),
        ("move_tab_right", "ctrl shift pagedown", "Переместить вкладку вправо",
         ("сдвинь вкладку вправо", "move the tab to the right", "mută fila spre dreapta")),
        ("move_tab_left", "ctrl shift pageup", "Переместить вкладку влево",
         ("сдвинь вкладку влево", "move the tab to the left", "mută fila spre stânga")),
        ("search_tabs", "ctrl shift a", "Найти открытую вкладку",
         ("найди вкладку", "find an open tab", "găsește o filă deschisă")),
    ),
    "Навигация Chrome": (
        ("back", "alt left", "Назад в Chrome",
         ("вернись назад", "go back", "mergi înapoi")),
        ("forward", "alt right", "Вперёд в Chrome",
         ("иди вперёд", "go forward", "mergi înainte")),
        ("reload", "ctrl r", "Обновить страницу",
         ("обнови страницу", "refresh the page", "actualizează pagina")),
        ("hard_reload", "ctrl shift r", "Обновить без кэша",
         ("перезагрузи без кэша", "hard reload", "reîncarcă pagina fără cache")),
        ("home", "alt home", "Домашняя страница Chrome",
         ("открой домашнюю страницу", "open the home page", "deschide pagina de pornire")),
        ("address_bar", "ctrl l", "Адресная строка Chrome",
         ("перейди в адресную строку", "focus the address bar", "mută focusul în bara de adrese")),
        ("stop_loading", "esc", "Остановить загрузку страницы",
         ("останови загрузку", "stop loading", "oprește încărcarea")),
        ("search_web", "ctrl k", "Поиск в адресной строке",
         ("начни поиск в интернете", "start a web search", "pornește o căutare pe web")),
        ("copy_address", "ctrl l, ctrl c, esc", "Копировать адрес страницы",
         ("скопируй адрес", "copy the page link", "copiază linkul paginii")),
    ),
    "Страница Chrome": (
        ("find", "ctrl f", "Поиск на странице",
         ("найди на странице", "find text on the page", "caută text în pagină")),
        ("find_next", "ctrl g", "Следующее совпадение",
         ("покажи следующее совпадение", "show the next match", "arată următorul rezultat")),
        ("find_previous", "ctrl shift g", "Предыдущее совпадение",
         ("покажи предыдущее совпадение", "show the previous match", "arată rezultatul precedent")),
        ("zoom_in", "ctrl oem_plus", "Увеличить масштаб страницы",
         ("сделай крупнее", "increase zoom", "mărește zoomul")),
        ("zoom_out", "ctrl oem_minus", "Уменьшить масштаб страницы",
         ("сделай мельче", "decrease zoom", "micșorează zoomul")),
        ("zoom_reset", "ctrl 0", "Сбросить масштаб страницы",
         ("обычный масштаб", "restore normal zoom", "arată pagina la scara normală")),
        ("page_start", "home", "В начало страницы",
         ("прокрути в начало", "go to the top", "mergi la începutul paginii")),
        ("page_end", "end", "В конец страницы",
         ("прокрути в конец", "go to the bottom", "mergi la sfârșitul paginii")),
        ("scroll_down", "pagedown", "Прокрутить страницу вниз",
         ("прокрути вниз", "scroll down", "derulează pagina în jos")),
        ("scroll_up", "pageup", "Прокрутить страницу вверх",
         ("прокрути вверх", "scroll up", "derulează pagina în sus")),
        ("bookmark_tab", "ctrl d", "Добавить страницу в закладки",
         ("в закладки", "bookmark this tab", "pune pagina la marcaje")),
        ("bookmark_tabs", "ctrl shift d", "Сохранить все вкладки в закладки",
         ("все вкладки в закладки", "bookmark all open tabs", "pune toate filele la marcaje")),
        ("print", "ctrl p", "Печать страницы",
         ("распечатай страницу", "print this page", "imprimă pagina")),
        ("save_page", "ctrl s", "Сохранить веб-страницу",
         ("сохрани страницу", "save the page", "salvează pagina")),
        ("open_file", "ctrl o", "Открыть файл в Chrome",
         ("открой файл", "open a file", "deschide un fișier")),
        ("view_source", "ctrl u", "Показать исходный код страницы",
         ("исходный код", "view source", "arată codul sursă al paginii")),
        ("focus_page", "ctrl f6", "Перейти к содержимому страницы",
         ("перейди на страницу", "focus the web page", "mută focusul pe conținut")),
    ),
    "Окна и инструменты Chrome": (
        ("new_window", "ctrl n", "Новое окно Chrome",
         ("открой новое окно", "open a new window", "deschide o fereastră nouă")),
        ("incognito", "ctrl shift n", "Окно инкогнито",
         ("приватное окно", "open incognito", "deschide o fereastră incognito")),
        ("fullscreen", "f11", "Полноэкранный режим Chrome",
         ("полный экран", "toggle full screen", "comută ecranul complet")),
        ("history", "ctrl h", "История Chrome",
         ("открой историю", "open history", "deschide istoricul")),
        ("downloads", "ctrl j", "Загрузки Chrome",
         ("покажи загрузки", "open downloads", "arată descărcările")),
        ("bookmarks", "ctrl shift o", "Диспетчер закладок",
         ("открой закладки", "open bookmarks", "deschide marcajele")),
        ("bookmark_bar", "ctrl shift b", "Панель закладок",
         ("покажи панель закладок", "toggle the bookmarks bar", "arată bara de marcaje")),
        ("devtools", "f12", "Инструменты разработчика Chrome",
         ("открой инструменты разработчика", "open developer tools", "deschide instrumentele pentru dezvoltatori")),
        ("menu", "alt f", "Меню Chrome",
         ("открой меню браузера", "open browser menu", "deschide meniul browserului")),
        ("clear_dialog", "ctrl shift delete", "Открыть очистку данных Chrome",
         ("очистить историю", "open clear history", "deschide ștergerea istoricului")),
        ("close_window", "ctrl shift w", "Закрыть окно Chrome",
         ("закрой окно", "close the window", "închide fereastra")),
        ("task_manager", "shift esc", "Диспетчер задач Chrome",
         ("открой диспетчер задач", "open browser task manager", "deschide managerul de activități")),
        ("profile", "ctrl shift m", "Меню профилей Chrome",
         ("открой профиль", "open profiles", "deschide profilurile")),
        ("split_view", "shift alt n", "Разделить окно Chrome",
         ("открой разделённый вид", "split the view", "împarte fereastra")),
        ("help", "f1", "Справка Chrome",
         ("открой справку", "open help", "deschide ajutorul")),
    ),
}

CHROME_FOLDERS = tuple(_CHROME_ACTIONS)
CHROME_SHORTCUTS = {}
CHROME_SHORTCUT_LABELS = {}
CHROME_COMMANDS = []
_launcher = next(entry for entry in APP_COMMANDS if entry["target"] == "chrome")
CHROME_PRESET_GROUPS = {_launcher["id"]: CHROME_FOLDERS[0]}

for folder, actions in _CHROME_ACTIONS.items():
    for target, keys, title, (ru, en, ro) in actions:
        CHROME_SHORTCUTS[target] = tuple(tuple(chord.split()) for chord in keys.split(", "))
        CHROME_SHORTCUT_LABELS[target] = title
        short_ru = title.removesuffix(" в Chrome").removesuffix(" Chrome").casefold()
        phrases = tuple(dict.fromkeys((f"хром {ru}", f"{ru} хром", f"гугл хром {ru}",
                                       f"хром {short_ru}", f"{short_ru} хром",
                                       f"chrome {en}", f"{en} in chrome", f"{ro} în chrome", f"chrome {ro}")))
        if target == "new_tab":
            phrases += ("chrome new tab", "new tab chrome")
        entry = built_in(CHROME_GROUP, title, "chrome_shortcut", target, phrases)
        entry["steps"] = [{"action": "chrome_shortcut", "target": target}]
        CHROME_COMMANDS.append(entry)
        CHROME_PRESET_GROUPS[entry["id"]] = folder
