"""Visible UI strings for Russian, English and Romanian.

Speech recognition / voice commands remain separately configured. This module
never translates user input, saved command titles, messages or API values.
"""
from __future__ import annotations

import re

from PySide6.QtWidgets import (
    QAbstractButton, QComboBox, QGroupBox, QLabel, QLineEdit,
    QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit, QTreeWidget, QWidget,
)

LANGUAGES = (("Русский", "ru"), ("English", "en"), ("Română", "ro"))
VALID_LANGUAGES = frozenset(("ru", "en", "ro"))


def normalize_language(value):
    return value if value in VALID_LANGUAGES else "ru"


_DATA = r"""
Режим префикса включён.|||Prefix mode enabled.|||Modul cu prefix este activat.
Тихий режим включён.|||Quiet mode enabled.|||Modul silențios este activat.
Цепочка команд остановлена.|||Command chain stopped.|||Lanțul de comenzi a fost oprit.
Обновления|||Updates|||Actualizări
Версия программы и новые выпуски|||Application version and new releases|||Versiunea aplicației și lansări noi
Версия программы и новые выпуски.|||Application version and new releases.|||Versiunea aplicației și lansări noi.
Меньше ошибок в живой речи; распознавание может работать медленнее.|||Fewer errors in natural speech; recognition may be slower.|||Mai puține erori în vorbirea naturală; recunoașterea poate fi mai lentă.
Авто определяет язык речи. Язык интерфейса настраивается отдельно.|||Auto detects the spoken language. Interface language is set separately.|||Auto detectează limba vorbită. Limba interfeței se setează separat.
Всегда|||Always|||Mereu
Пока держу клавишу|||While holding a key|||Cât țin tasta apăsată
Слушать команды|||Listen for commands|||Ascultă comenzile
Всегда или только пока зажата клавиша.|||Always or only while a key is held.|||Mereu sau doar cât timp ții tasta apăsată.
Клавиша прослушивания|||Listening key|||Tasta de ascultare
Windows: держите клавишу нажатой, пока говорите.|||Windows: hold the key while speaking.|||Windows: ține tasta apăsată în timp ce vorbești.
Чувствительность распознавания|||Recognition sensitivity|||Sensibilitatea recunoașterii
Выше — прощает небольшие ошибки в начале сохранённой команды.|||Higher values allow minor errors at the start of a saved command.|||Valorile mai mari permit mici erori la începutul unei comenzi salvate.
Понимать перефразировки|||Understand paraphrases|||Înțelege reformulările
Учитывать близкие глаголы и вежливые формы сохранённых команд, без нейросети.|||Recognize similar verbs and polite forms of saved commands, without AI.|||Recunoaște verbe similare și forme politicoase ale comenzilor salvate, fără AI.
Фразы для переключения режимов|||Phrases for switching modes|||Fraze pentru schimbarea modurilor
Режим префикса|||Prefix mode|||Mod cu prefix
Включить обращение по имени. Несколько фраз через запятую.|||Enable activation by name. Separate multiple phrases with commas.|||Activează adresarea pe nume. Separă mai multe fraze prin virgulă.
Отключить озвучивание ответов голосовой фразой.|||Turn off spoken replies with a voice phrase.|||Oprește redarea vocală a răspunsurilor printr-o frază.
Выключить микрофон|||Turn off the microphone|||Oprește microfonul
Остановить прослушивание голосовой фразой.|||Stop listening with a voice phrase.|||Oprește ascultarea printr-o frază.
Сбросить настройки озвучки|||Reset voice output settings|||Resetează setările de redare vocală
Сброс настроек|||Reset settings|||Resetarea setărilor
Вернуть настройки озвучки к значениям по умолчанию?|||Restore voice output settings to their defaults?|||Restabilești valorile implicite ale setărilor de redare vocală?
Дополнительные настройки|||Advanced settings|||Setări avansate
Остановить всю цепочку|||Stop the entire chain|||Oprește întregul lanț
Прервать оставшиеся команды. Несколько фраз через запятую.|||Cancel remaining commands. Separate multiple phrases with commas.|||Anulează comenzile rămase. Separă mai multe fraze prin virgulă.
Onest — как в Luxify|||Onest — like Luxify|||Onest — ca în Luxify
Системный|||System|||Sistem
Шрифт программы|||Application font|||Fontul aplicației
Применяется сразу ко всему интерфейсу.|||Applies immediately throughout the interface.|||Se aplică imediat în întreaga interfață.
Обновления ещё не проверялись|||Updates have not been checked yet|||Actualizările nu au fost încă verificate
Установленная версия|||Installed version|||Versiunea instalată
Что нового|||What's new|||Noutăți
Проверить обновления|||Check for updates|||Verifică actualizările
Закрыть Jarvis и обновить|||Close Jarvis and update|||Închide Jarvis și actualizează
Проверять обновления автоматически|||Check for updates automatically|||Verifică automat actualizările
Один раз при открытии настроек. Установка запускается только по вашей кнопке.|||Once when opening Settings. Installation starts only when you click its button.|||O dată la deschiderea Setărilor. Instalarea începe doar când apeși butonul ei.
На Windows обновление выполняется через Update.bat после закрытия Jarvis.|||On Windows, updates run through Update.bat after Jarvis closes.|||Pe Windows, actualizarea se face prin Update.bat după închiderea lui Jarvis.
Проверяю обновления…|||Checking for updates…|||Verific actualizările…
Не удалось проверить обновления. Проверьте подключение и повторите.|||Could not check for updates. Check your connection and try again.|||Nu am putut verifica actualizările. Verifică conexiunea și încearcă din nou.
Не удалось определить установленную версию.|||Could not determine the installed version.|||Nu am putut determina versiunea instalată.
Доступна версия {version}|||Version {version} is available|||Este disponibilă versiunea {version}
У вас последняя версия|||You have the latest version|||Ai cea mai recentă versiune
Установленная версия новее опубликованной|||The installed version is newer than the published version|||Versiunea instalată este mai nouă decât cea publicată
Закрыть Jarvis и запустить обновление? Настройки и модели сохранятся.|||Close Jarvis and start the update? Your settings and models will be preserved.|||Închizi Jarvis și pornești actualizarea? Setările și modelele vor fi păstrate.
Не удалось запустить Update.bat. Закройте Jarvis и запустите его вручную.|||Could not start Update.bat. Close Jarvis and run it manually.|||Nu am putut porni Update.bat. Închide Jarvis și pornește fișierul manual.
Последняя проверка: {time}|||Last checked: {time}|||Ultima verificare: {time}
Последняя проверка: ещё не выполнялась|||Last checked: never|||Ultima verificare: încă nu a fost efectuată
Локальные голоса Piper и Windows или Fish Audio через интернет.|||Local Piper and Windows voices, or Fish Audio over the internet.|||Voci locale Piper și Windows sau Fish Audio prin internet.
Fish Audio — бесплатно|||Fish Audio — free|||Fish Audio — gratuit
Fish Audio озвучивает ответы через интернет: текст отправляется Fish Audio. Используется только бесплатная модель s2.1-pro-free с ограничениями fair use. Нужны аккаунт и свой API-ключ.|||Fish Audio reads replies over the internet: text is sent to Fish Audio. Only the free s2.1-pro-free model is used, subject to fair-use limits. An account and your own API key are required.|||Fish Audio redă răspunsurile prin internet: textul este trimis către Fish Audio. Se folosește doar modelul gratuit s2.1-pro-free, cu limite de utilizare rezonabilă. Ai nevoie de un cont și de propria cheie API.
Введите ссылку на голос Fish Audio или его ID из 32 символов.|||Enter a Fish Audio voice link or its 32-character ID.|||Introdu un link către o voce Fish Audio sau ID-ul ei de 32 de caractere.
Ключ Fish Audio уже настроен|||Fish Audio key already configured|||Cheia Fish Audio este deja configurată
Введите свой ключ Fish Audio|||Enter your Fish Audio key|||Introdu cheia ta Fish Audio
Ключ Fish Audio найден на этом компьютере. Подключение проверяется при озвучке.|||Fish Audio key found on this computer. The connection is checked when speaking.|||Cheia Fish Audio a fost găsită pe calculator. Conexiunea se verifică la redarea vocii.
Ключ Fish Audio не настроен. Получите его в своём аккаунте.|||Fish Audio key is not configured. Get it from your account.|||Cheia Fish Audio nu este configurată. Obține-o din contul tău.
Не удалось сохранить ключ Fish Audio. Поле не очищено; повторите сохранение.|||Could not save the Fish Audio key. The field was kept; try saving again.|||Nu am putut salva cheia Fish Audio. Câmpul a fost păstrat; încearcă din nou.
Выбрать русский голос Джарвиса|||Select the Russian Jarvis voice|||Alege vocea rusă a lui Jarvis
Голос Fish Audio|||Fish Audio voice|||Vocea Fish Audio
Вставьте ссылку из библиотеки или ID голоса.|||Paste a library link or voice ID.|||Lipește un link din bibliotecă sau ID-ul vocii.
Удалить сохранённый ключ Fish Audio|||Delete saved Fish Audio key|||Șterge cheia Fish Audio salvată
API-ключ Fish Audio|||Fish Audio API key|||Cheia API Fish Audio
На Windows ключ хранится зашифрованным отдельно от config.json.|||On Windows, the key is encrypted and stored separately from config.json.|||Pe Windows, cheia este criptată și păstrată separat de config.json.
Получить ключ Fish Audio|||Get a Fish Audio key|||Obține o cheie Fish Audio
Библиотека голосов|||Voice library|||Biblioteca de voci
Добавьте API-ключ Fish Audio в настройках синтеза речи.|||Add your Fish Audio API key in speech synthesis settings.|||Adaugă cheia API Fish Audio în setările de sinteză vocală.
Создаю пример голоса через Fish Audio…|||Generating a voice sample with Fish Audio…|||Generez un exemplu de voce prin Fish Audio…
Формат или версия файла команд не поддерживается.|||The command file format or version is not supported.|||Formatul sau versiunea fișierului de comenzi nu este acceptată.
Некорректный файл команд.|||Invalid command file.|||Fișier de comenzi nevalid.
Некорректная команда в файле.|||Invalid command in the file.|||Comandă nevalidă în fișier.
Некорректные данные папок или коллекций.|||Invalid folder or collection data.|||Date nevalide pentru dosare sau colecții.
Некорректная вкладка команд.|||Invalid command tab.|||Filă de comenzi nevalidă.
Некорректное название папки.|||Invalid folder name.|||Nume de dosar nevalid.
Файл команд превышает ограничение 4 МБ.|||The command file exceeds the 4 MB limit.|||Fișierul de comenzi depășește limita de 4 MB.
Слишком много пользовательских команд.|||Too many personal commands.|||Prea multe comenzi personale.
Сохранённые действия агента. Проверьте шаги перед запуском.|||Saved agent actions. Review the steps before running.|||Acțiuni salvate ale agentului. Verifică pașii înainte de executare.
Здесь пока пусто|||Nothing here yet|||Aici nu este încă nimic
Нажмите «Новая команда», чтобы собрать действия с AI, или откройте Jarvis AI.|||Choose “New command” to build actions with AI, or open Jarvis AI.|||Apasă „Comandă nouă” pentru a crea acțiuni cu AI sau deschide Jarvis AI.
Открыть Jarvis AI|||Open Jarvis AI|||Deschide Jarvis AI
Коллекций: {count}|||Collections: {count}|||Colecții: {count}
Экспорт выбранной команды|||Export selected command|||Exportă comanda selectată
Экспорт выбранной коллекции|||Export selected collection|||Exportă colecția selectată
Экспорт выбранной папки|||Export selected folder|||Exportă dosarul selectat
Экспорт всех команд этой вкладки|||Export all commands in this tab|||Exportă toate comenzile din această filă
Локальный AI: проверка состояния…|||Local AI: checking status…|||AI local: verific starea…
Проверяю модель и локальный движок без загрузки модели.|||Checking the model and local engine without loading the model.|||Verific modelul și motorul local fără să încarc modelul.
Локальный AI выключен|||Local AI is disabled|||AI-ul local este dezactivat
Включите локальный AI и выберите модель в настройках.|||Enable local AI and select a model in Settings.|||Activează AI-ul local și alege un model în Setări.
Локальный AI: модель не выбрана|||Local AI: no model selected|||AI local: niciun model selectat
Выберите доступный файл .gguf в настройках.|||Select an available .gguf file in Settings.|||Alege un fișier .gguf disponibil în Setări.
Локальный AI: файл модели недоступен|||Local AI: model file unavailable|||AI local: fișierul modelului nu este disponibil
Файл GGUF повреждён или неполон. Проверьте модель в настройках.|||The GGUF file is damaged or incomplete. Check the model in Settings.|||Fișierul GGUF este deteriorat sau incomplet. Verifică modelul în Setări.
Локальный AI: движок подготавливается…|||Local AI: preparing the engine…|||AI local: motorul este în pregătire…
Автоматическая подготовка движка ещё не завершена.|||Automatic engine setup has not finished yet.|||Pregătirea automată a motorului nu s-a încheiat încă.
Локальный AI: движок недоступен|||Local AI: engine unavailable|||AI local: motorul nu este disponibil
Движок подготавливается автоматически при запуске и обновлении. Проверьте состояние в настройках.|||The engine is prepared automatically at startup and during updates. Check its status in Settings.|||Motorul se pregătește automat la pornire și actualizare. Verifică starea în Setări.
Локальный AI готов к запуску|||Local AI is ready to run|||AI-ul local este pregătit pentru utilizare
Модель и движок найдены. Работа подтвердится после ответа локальной модели.|||The model and engine were found. Operation will be confirmed after a local model reply.|||Modelul și motorul au fost găsite. Funcționarea se confirmă după un răspuns al modelului local.
Локальный AI готовит ответ…|||Local AI is generating a reply…|||AI-ul local pregătește un răspuns…
Сейчас выполняется запрос к выбранной локальной модели.|||A request to the selected local model is running.|||Se execută o cerere către modelul local selectat.
Локальный AI работает|||Local AI is working|||AI-ul local funcționează
Выбранная локальная модель успешно вернула ответ в этом сеансе.|||The selected local model successfully returned a reply in this session.|||Modelul local selectat a returnat cu succes un răspuns în această sesiune.
Локальный AI: последний запрос завершился ошибкой|||Local AI: the last request failed|||AI local: ultima cerere a eșuat
Проверьте файл модели и доступную память в настройках.|||Check the model file and available memory in Settings.|||Verifică fișierul modelului și memoria disponibilă în Setări.
Локальный AI: состояние недоступно|||Local AI: status unavailable|||AI local: starea nu este disponibilă
Не удалось проверить локальную модель. Проверьте настройки.|||Could not check the local model. Check Settings.|||Nu am putut verifica modelul local. Verifică Setările.
Всего команд: {count}|||Total commands: {count}|||Total comenzi: {count}
Включить|||Enable|||Activează
Отключить|||Disable|||Dezactivează
Включить / отключить группу|||Enable / disable group|||Activează / dezactivează grupul
Активные команды: {active} из {total}|||Active commands: {active} of {total}|||Comenzi active: {active} din {total}
Команда включена|||Command enabled|||Comandă activă
Команда выключена|||Command disabled|||Comandă oprită
Развернуть все|||Expand all|||Extinde tot
Свернуть все|||Collapse all|||Restrânge tot
Команды агента пока не настроены.|||Agent commands are not configured yet.|||Comenzile agentului nu sunt încă configurate.
команды|||commands|||comenzi
мои / выученные|||personal / learned|||personale / învățate
Открыть|||Open|||Deschide
{count} команд|||{count} commands|||{count} comenzi
Добавить обязательную фразу|||Add required phrase|||Adaugă o frază obligatorie
Добавить необязательную фразу|||Add optional phrase|||Adaugă o frază opțională
Клонировать|||Clone|||Clonează
Копировать|||Copy|||Copiază
копия|||copy|||copie
Фраза|||Phrase|||Frază
Префикс перед фразами всех команд папки|||Prefix for every command phrase in this folder|||Prefix pentru frazele tuturor comenzilor din acest dosar
Переименовать|||Rename|||Redenumește
Удалить папку?|||Delete folder?|||Ștergi dosarul?
Удалить папку «{title}»? Команды будут перемещены в «Мои команды».|||Delete folder “{title}”? Its commands will move to “My commands”.|||Ștergi dosarul „{title}”? Comenzile vor fi mutate în „Comenzile mele”.
Удалить все команды из папки «{title}»?|||Delete all commands in folder “{title}”?|||Ștergi toate comenzile din dosarul „{title}”?
Команда была удалена.|||The command was deleted.|||Comanda a fost ștearsă.
Команда не найдена.|||Command not found.|||Comanda nu a fost găsită.
Папка не найдена.|||Folder not found.|||Dosarul nu a fost găsit.
Папка с таким названием уже существует.|||A folder with this name already exists.|||Există deja un dosar cu acest nume.
Некорректный список команд.|||Invalid command list.|||Listă de comenzi nevalidă.
Сохранённое действие|||Saved action|||Acțiune salvată
Исходное действие сохранится, пока вы явно не замените его.|||The original action is preserved until you explicitly replace it.|||Acțiunea originală se păstrează până când o înlocuiești explicit.
Заменить действие|||Replace action|||Înlocuiește acțiunea
Эта команда отключена в библиотеке команд.|||This command is disabled in the command library.|||Această comandă este dezactivată în biblioteca de comenzi.
Мои команды|||My commands|||Comenzile mele
Команды агента|||Agent commands|||Comenzile agentului
Ваши команды|||Your commands|||Comenzile tale
Двойной щелчок по команде — открыть её.|||Double-click a command to open it.|||Dublu clic pe comandă pentru a o deschide.
Управление Windows|||Manage Windows|||Control Windows
Управление Google Chrome|||Manage Google Chrome|||Control Google Chrome
Вкладки Chrome|||Chrome tabs|||File Chrome
Навигация Chrome|||Chrome navigation|||Navigare Chrome
Страница Chrome|||Chrome page|||Pagină Chrome
Окна и инструменты Chrome|||Chrome windows and tools|||Ferestre și instrumente Chrome
Новая вкладка|||New tab|||Filă nouă
Закрыть вкладку|||Close tab|||Închide fila
Вернуть закрытую вкладку|||Reopen closed tab|||Redeschide fila închisă
Следующая вкладка|||Next tab|||Fila următoare
Предыдущая вкладка|||Previous tab|||Fila precedentă
Первая вкладка|||First tab|||Prima filă
Последняя вкладка|||Last tab|||Ultima filă
Переместить вкладку вправо|||Move tab right|||Mută fila la dreapta
Переместить вкладку влево|||Move tab left|||Mută fila la stânga
Найти открытую вкладку|||Search open tabs|||Caută în filele deschise
Назад в Chrome|||Back in Chrome|||Înapoi în Chrome
Вперёд в Chrome|||Forward in Chrome|||Înainte în Chrome
Обновить страницу|||Reload page|||Reîncarcă pagina
Обновить без кэша|||Reload without cache|||Reîncarcă fără cache
Домашняя страница Chrome|||Chrome home page|||Pagina de pornire Chrome
Адресная строка Chrome|||Chrome address bar|||Bara de adrese Chrome
Остановить загрузку страницы|||Stop loading the page|||Oprește încărcarea paginii
Поиск в адресной строке|||Search from the address bar|||Caută din bara de adrese
Копировать адрес страницы|||Copy page address|||Copiază adresa paginii
Поиск на странице|||Find on page|||Caută în pagină
Следующее совпадение|||Next search match|||Rezultatul următor
Предыдущее совпадение|||Previous search match|||Rezultatul precedent
Увеличить масштаб страницы|||Zoom in|||Mărește pagina
Уменьшить масштаб страницы|||Zoom out|||Micșorează pagina
Сбросить масштаб страницы|||Reset zoom|||Resetează zoomul
В начало страницы|||Go to page top|||La începutul paginii
В конец страницы|||Go to page end|||La sfârșitul paginii
Прокрутить страницу вниз|||Scroll page down|||Derulează în jos
Прокрутить страницу вверх|||Scroll page up|||Derulează în sus
Добавить страницу в закладки|||Bookmark this page|||Adaugă pagina la marcaje
Сохранить все вкладки в закладки|||Bookmark all tabs|||Adaugă toate filele la marcaje
Печать страницы|||Print page|||Tipărește pagina
Сохранить веб-страницу|||Save web page|||Salvează pagina web
Открыть файл в Chrome|||Open file in Chrome|||Deschide un fișier în Chrome
Показать исходный код страницы|||View page source|||Arată sursa paginii
Перейти к содержимому страницы|||Focus web page content|||Mută focusul pe pagină
Новое окно Chrome|||New Chrome window|||Fereastră Chrome nouă
Окно инкогнито|||Incognito window|||Fereastră incognito
Полноэкранный режим Chrome|||Toggle Chrome full screen|||Comută Chrome pe ecran complet
История Chrome|||Chrome history|||Istoricul Chrome
Загрузки Chrome|||Chrome downloads|||Descărcări Chrome
Диспетчер закладок|||Bookmark manager|||Manager de marcaje
Панель закладок|||Toggle bookmarks bar|||Comută bara de marcaje
Инструменты разработчика Chrome|||Chrome Developer Tools|||Instrumente pentru dezvoltatori Chrome
Меню Chrome|||Chrome menu|||Meniul Chrome
Открыть очистку данных Chrome|||Open clear browsing data|||Deschide ștergerea datelor Chrome
Закрыть окно Chrome|||Close Chrome window|||Închide fereastra Chrome
Диспетчер задач Chrome|||Chrome Task Manager|||Manager de activități Chrome
Меню профилей Chrome|||Chrome profiles menu|||Meniul profilurilor Chrome
Разделить окно Chrome|||Open Chrome split view|||Deschide vizualizarea divizată
Справка Chrome|||Chrome Help|||Ajutor Chrome
Команда Google Chrome|||Google Chrome command|||Comandă Google Chrome
Отправляет выбранное сочетание в окно Google Chrome|||Sends the selected shortcut to a Google Chrome window|||Trimite scurtătura selectată către o fereastră Google Chrome
Выберите окно Google Chrome.|||Select a Google Chrome window.|||Selectează o fereastră Google Chrome.
Неизвестная команда Google Chrome.|||Unknown Google Chrome command.|||Comandă Google Chrome necunoscută.
Закрытие этого окна Chrome не подтверждено.|||Closing this Chrome window was not confirmed.|||Închiderea acestei ferestre Chrome nu a fost confirmată.
Закрыть это окно Google Chrome?|||Close this Google Chrome window?|||Închizi această fereastră Google Chrome?
Команда передана Google Chrome.|||Shortcut sent to Google Chrome.|||Scurtătura a fost trimisă în Google Chrome.
Управление YouTube|||Manage YouTube|||Control YouTube
Управление Telegram|||Manage Telegram|||Control Telegram
Чаты Telegram|||Telegram chats|||Conversații Telegram
Открыть избранное Telegram|||Open Saved Messages|||Deschide Mesaje salvate
Поиск в чате Telegram|||Search in Telegram chat|||Caută în conversația Telegram
Следующий чат Telegram|||Next Telegram chat|||Conversația următoare
Предыдущий чат Telegram|||Previous Telegram chat|||Conversația precedentă
Первый чат Telegram|||First Telegram chat|||Prima conversație Telegram
Последний чат Telegram|||Last Telegram chat|||Ultima conversație Telegram
Контакты Telegram|||Telegram contacts|||Contacte Telegram
Меню текущего чата Telegram|||Telegram chat menu|||Meniul conversației Telegram
Предпросмотр чата Telegram|||Preview Telegram chat|||Previzualizează conversația Telegram
Папки Telegram|||Telegram folders|||Dosare Telegram
Открыть архив Telegram|||Open Telegram archive|||Deschide arhiva Telegram
Следующая папка Telegram|||Next Telegram folder|||Dosarul Telegram următor
Предыдущая папка Telegram|||Previous Telegram folder|||Dosarul Telegram precedent
Черновики Telegram|||Telegram drafts|||Ciorne Telegram
Выбрать сообщение для ответа в Telegram|||Choose a message to reply to in Telegram|||Alege un mesaj pentru răspuns în Telegram
Редактировать последнее отправленное сообщение Telegram|||Edit last sent Telegram message|||Editează ultimul mesaj trimis în Telegram
Выбрать вложение Telegram|||Choose a Telegram attachment|||Alege un atașament Telegram
Вставить текст без оформления в Telegram|||Paste plain text in Telegram|||Lipește text simplu în Telegram
Полужирный текст в Telegram|||Bold text in Telegram|||Text aldin în Telegram
Курсив в Telegram|||Italic text in Telegram|||Text cursiv în Telegram
Подчеркнуть текст в Telegram|||Underline text in Telegram|||Subliniază textul în Telegram
Зачеркнуть текст в Telegram|||Strikethrough text in Telegram|||Text tăiat în Telegram
Моноширинный текст в Telegram|||Monospace text in Telegram|||Text monospațiat în Telegram
Скрыть текст спойлером в Telegram|||Mark text as a spoiler in Telegram|||Marchează textul ca spoiler în Telegram
Добавить ссылку в черновик Telegram|||Add a link to Telegram draft|||Adaugă un link în ciorna Telegram
Окно Telegram|||Telegram window|||Fereastră Telegram
Назад или отмена в Telegram|||Back or cancel in Telegram|||Înapoi sau anulare în Telegram
Свернуть Telegram|||Minimize Telegram|||Minimizează Telegram
Закрыть окно Telegram|||Close Telegram window|||Închide fereastra Telegram
Заблокировать Telegram|||Lock Telegram|||Blochează Telegram
Вернуть закрытое окно Telegram|||Reopen closed Telegram window|||Redeschide fereastra Telegram închisă
Команда Telegram Desktop|||Telegram Desktop command|||Comandă Telegram Desktop
Отправляет выбранное сочетание в окно Telegram Desktop|||Sends the selected shortcut to a Telegram Desktop window|||Trimite scurtătura selectată către o fereastră Telegram Desktop
Выберите окно Telegram Desktop.|||Select a Telegram Desktop window.|||Selectează o fereastră Telegram Desktop.
Неизвестная команда Telegram.|||Unknown Telegram command.|||Comandă Telegram necunoscută.
Команда передана Telegram Desktop.|||Shortcut sent to Telegram Desktop.|||Scurtătura a fost trimisă în Telegram Desktop.
Управление Spotify|||Manage Spotify|||Control Spotify
Открыть Spotify|||Open Spotify|||Deschide Spotify
Воспроизведение|||Playback|||Redare
Разделы|||Sections|||Secțiuni
Пауза|||Pause|||Pauză
Продолжи|||Resume|||Continuă
Следующий трек|||Next track|||Piesa următoare
Предыдущий трек|||Previous track|||Piesa anterioară
Громче|||Volume up|||Mai tare
Тише|||Volume down|||Mai încet
Без звука|||Mute|||Fără sunet
Перемешать|||Shuffle|||Redare aleatorie
Лайк|||Like|||Apreciază
Поиск|||Search|||Căutare
Моя медиатека|||Your Library|||Biblioteca mea
Любимые треки|||Liked Songs|||Piese apreciate
Очередь|||Queue|||Coada de redare
Сейчас играет|||Now Playing|||În redare
Подборки для меня|||Made For You|||Recomandări pentru mine
Новинки|||New releases|||Noutăți
Включить звук|||Unmute|||Pornește sunetul
Трек с начала|||Restart track|||Reia piesa de la început
Быстрый поиск|||Quick search|||Căutare rapidă
Фильтр в плейлисте|||Filter playlist|||Filtrează playlistul
Плейлисты|||Playlists|||Playlisturi
Подкасты|||Podcasts|||Podcasturi
Исполнители|||Artists|||Artiști
Альбомы|||Albums|||Albume
Аудиокниги|||Audiobooks|||Cărți audio
Чарты|||Charts|||Clasamente
Панель трека|||Now Playing sidebar|||Panoul piesei
Панель медиатеки|||Library sidebar|||Panoul bibliotecii
Команда Spotify|||Spotify command|||Comandă Spotify
Управляет воспроизведением, громкостью и разделами Spotify Desktop|||Controls playback, volume and navigation in Spotify Desktop|||Controlează redarea, volumul și navigarea în Spotify Desktop
Неизвестная команда Spotify.|||Unknown Spotify command.|||Comandă Spotify necunoscută.
Команда передана Spotify.|||Command sent to Spotify.|||Am trimis comanda către Spotify.
Отправлена команда Spotify для добавления трека в любимые или удаления из них.|||Sent Spotify the shortcut to add or remove the track from Liked Songs.|||Am trimis către Spotify comanda de adăugare sau eliminare a piesei din favorite.
Включите музыку в Spotify Desktop, чтобы появилась аудиосессия.|||Start playing music in Spotify Desktop to create an audio session.|||Pornește o piesă în Spotify Desktop pentru a activa sesiunea audio.
Откройте окно Spotify Desktop и повторите команду.|||Open the Spotify Desktop window and try again.|||Deschide fereastra Spotify Desktop și repetă comanda.
Spotify не принял команду. Проверьте воспроизведение и доступность функции.|||Spotify did not accept the command. Check playback and feature availability.|||Spotify nu a acceptat comanda. Verifică redarea și disponibilitatea funcției.
Spotify уже на паузе.|||Spotify is already paused.|||Redarea în Spotify este deja pe pauză.
Spotify уже играет.|||Spotify is already playing.|||Redarea în Spotify este deja pornită.
Управление Word|||Manage Word|||Control Word
Управление Yandex Music|||Manage Yandex Music|||Control Yandex Music
Другие приложения|||Other applications|||Alte aplicații
Новая папка|||New folder|||Dosar nou
Новая коллекция|||New collection|||Colecție nouă
Импорт из файла|||Import from file|||Importă din fișier
Экспорт в файл|||Export to file|||Exportă în fișier
Сохранено автоматически|||Saved automatically|||Salvat automat
Все изменения сохраняются автоматически.|||All changes are saved automatically.|||Toate modificările sunt salvate automat.
Действия с командой|||Command actions|||Acțiuni pentru comandă
Открыть / изменить|||Open / edit|||Deschide / editează
Создать копию|||Duplicate|||Creează o copie
Копировать название|||Copy title|||Copiază numele
Копировать как JSON|||Copy as JSON|||Copiază ca JSON
Переместить в папку|||Move to folder|||Mută în dosar
Команды по умолчанию|||Default commands|||Comenzi implicite
Создать|||Create|||Creează
Управление|||Manage|||Gestionează
Идёт запись|||Recording in progress|||Înregistrare în curs
Поймано|||Captured|||Capturate
Стоп и добавить|||Stop and add|||Oprește și adaugă
Нажмите Esc или Стоп, чтобы завершить запись.|||Press Esc or Stop to finish recording.|||Apasă Esc sau Oprește pentru a încheia înregistrarea.
Команда изменилась или отключена до запуска.|||The command changed or was disabled before it started.|||Comanda a fost modificată sau dezactivată înainte de pornire.
Последовательность клавиш|||Key sequence|||Secvență de taste
По очереди нажимает 2–24 буквы или цифры, например Q,W,E,R,D|||Presses 2–24 letters or digits in order, for example Q,W,E,R,D|||Apasă în ordine 2–24 de litere sau cifre, de exemplu Q,W,E,R,D
Q,W,E,R,D — от 2 до 24 клавиш|||Q,W,E,R,D — 2 to 24 keys|||Q,W,E,R,D — de la 2 la 24 de taste
Открыть Jarvis|||Open Jarvis|||Deschide Jarvis
Выход|||Exit|||Ieșire
Главная|||Home|||Acasă
Команды|||Commands|||Comenzi
Дополнения|||Tools|||Instrumente
Расширения|||Extensions|||Extensii
Файлы…|||Files…|||Fișiere…
Папку…|||Folder…|||Dosar…
Ошибка сохранения ключа API. Проверьте права Windows.|||Could not save the API key. Check Windows permissions.|||Nu am putut salva cheia API. Verifică permisiunile Windows.
Проверяю подключение к API…|||Checking the API connection…|||Verific conexiunea la API…
Автозапуск|||Startup|||Pornire automată
Микрофон завершает текущую обработку…|||The microphone is finishing the current task…|||Microfonul încheie procesarea curentă…
Диктовка включена — скажите «стоп» для завершения|||Dictation is on. Say “stop” to finish.|||Dictarea este activă. Spune „stop” pentru a încheia.
Откройте и активируйте окно редактора. В окне Jarvis диктовка не печатает.|||Activate the editor window. Dictation cannot type inside Jarvis.|||Activează fereastra editorului. Dictarea nu poate scrie în fereastra Jarvis.
Диктовка: текст отправлен в активное окно|||Dictation sent text to the active window.|||Dictarea a trimis textul în fereastra activă.
Чтение выделенного текста доступно только в Windows.|||Reading selected text requires Windows.|||Citirea textului selectat necesită Windows.
Не вижу внешнее окно с выделением. Выделите текст в браузере или редакторе, переключитесь в него и повторите команду.|||Select text in a browser or editor, activate that window and try again.|||Selectează text într-un browser sau editor, activează acea fereastră și încearcă din nou.
Читаю выделенный текст из активного окна…|||Reading the selection in the active window…|||Citesc selecția din fereastra activă…
Составляю краткий пересказ выделения…|||Summarising the selection…|||Rezum textul selectat…
Просмотр кнопок доступен только в Windows.|||Inspecting buttons requires Windows.|||Inspectarea butoanelor necesită Windows.
Сканирую видимые кнопки Windows UI Automation…|||Scanning visible buttons with Windows UI Automation…|||Caut butoanele vizibile cu Windows UI Automation…
Для поиска пользователя Discord нужен AI с изображениями.|||Finding a Discord user requires an AI model with vision.|||Căutarea unui utilizator Discord necesită un model AI care poate analiza imagini.
Проверяю пользователя Discord…|||Checking the Discord user…|||Verific utilizatorul Discord…
Команда из нескольких шагов не выполнена. Для анализа снимков и поиска элементов включите онлайн AI с поддержкой изображений и проверьте API-ключ.|||The multi-step command failed. Enable cloud AI with image support and check your API key.|||Comanda cu mai mulți pași a eșuat. Activează un model AI cloud cu suport pentru imagini și verifică cheia API.
AI планирует всю последовательность действий…|||Planning the sequence of actions…|||Planific succesiunea acțiunilor…
Получаю актуальный прогноз Open-Meteo…|||Getting the latest Open-Meteo forecast…|||Obțin prognoza actuală de la Open-Meteo…
Читаю снимок экрана локально…|||Reading the screenshot locally…|||Citesc local captura de ecran…
Получаю три факта из Википедии и проверяю Блокнот…|||Getting three facts from Wikipedia and checking Notepad…|||Caut trei informații pe Wikipedia și verific Notepad…
Discord: проверяю пользователя и готовлю черновик…|||Checking the Discord user and preparing a draft…|||Verific utilizatorul Discord și pregătesc o ciornă…
Для звонка через интерфейс Discord нужен AI с поддержкой изображений.|||Calling through Discord requires an AI model with vision.|||Apelurile prin interfața Discord necesită un model AI care poate analiza imagini.
Звонок Discord отменён: анализ снимков не разрешён.|||Discord call cancelled. Screenshot analysis is disabled.|||Apelul Discord a fost anulat. Analiza capturilor de ecran este dezactivată.
Ищу пользователя Discord и кнопку голосового вызова…|||Looking for the Discord user and the call button…|||Caut utilizatorul Discord și butonul de apel…
Для проверки Discord нужен AI с изображениями.|||Checking Discord requires an AI model with vision.|||Verificarea Discord necesită un model AI care poate analiza imagini.
Анализ окна Discord отменён.|||Discord window analysis cancelled.|||Analiza ferestrei Discord a fost anulată.
Смотрю на Discord…|||Inspecting Discord…|||Verific fereastra Discord…
Для проверки наушников Discord нужен AI с изображениями.|||Checking Discord audio requires an AI model with vision.|||Verificarea sunetului în Discord necesită un model AI cu suport pentru imagini.
Проверяю наушники Discord…|||Checking Discord headphones…|||Verific căștile în Discord…
Для чтения имени в Steam требуется онлайн AI с анализом изображений.|||Reading the Steam account name requires cloud AI with image support.|||Citirea numelui contului Steam necesită un model AI cloud cu suport pentru imagini.
Анализ окна Steam отменён.|||Steam window analysis cancelled.|||Analiza ferestrei Steam a fost anulată.
Открываю Steam и проверяю имя аккаунта…|||Opening Steam and checking the account name…|||Deschid Steam și verific numele contului…
Для визуального поиска кнопки микрофона в Discord нужен включённый AI с поддержкой изображений и API-ключ.|||Finding the microphone button in Discord requires an AI model with vision and an API key.|||Căutarea butonului microfonului în Discord necesită un model AI cu suport pentru imagini și o cheie API.
Визуальное управление микрофоном отменено.|||Visual microphone control cancelled.|||Controlul vizual al microfonului a fost anulat.
Проверяю окно Discord и кнопку микрофона…|||Checking the Discord window and microphone button…|||Verific fereastra Discord și butonul microfonului…
AI не нашёл допустимых действий.|||The AI found no permitted actions.|||AI-ul nu a găsit acțiuni permise.
Команда отменена пользователем.|||Command cancelled by the user.|||Utilizatorul a anulat comanda.
Jarvis: воспроизведение остановлено.|||Jarvis stopped playback.|||Jarvis a oprit redarea.
Не удалось изменить автозапуск: {0}|||Could not change startup settings. {0}|||Nu am putut modifica pornirea automată. {0}
Диктовка: текст не введён: {0}|||Dictation could not enter text. {0}|||Dictarea nu a putut introduce textul. {0}
Не удалось ввести текст: {0}|||Could not enter text. {0}|||Nu am putut introduce textul. {0}
Шаг 1/2: онлайн-планировщик {0} анализирует запрос…|||Step 1/2 · {0} is analysing your request…|||Pasul 1/2 · {0} analizează cererea…
Недопустимая команда: {0}|||Invalid command. {0}|||Comandă nevalidă. {0}
Выполняется шаг {0}: {1}|||Running step {0} · {1}|||Execut pasul {0} · {1}
AI анализирует окно для «{0}»…|||Analysing the window for “{0}”…|||Analizez fereastra pentru „{0}”…
Проверяю Discord и открываю чат {0}…|||Checking Discord and opening the chat with {0}…|||Verific Discord și deschid conversația cu {0}…
Открываю Discord и ищу @{0}…|||Opening Discord and searching for @{0}…|||Deschid Discord și caut utilizatorul @{0}…
Ищу информацию и чат Discord @{0}…|||Looking for information and the Discord chat with @{0}…|||Caut informații și conversația Discord cu @{0}…
Пауза {0} {1} (шаг {2})|||Waiting {0} {1} (step {2})|||Aștept {0} {1} (pasul {2})
Выполняю команду «{0}»…|||Running “{0}”…|||Execut comanda „{0}”…
Проверяю чат @{0} и подготавливаю одобренный текст…|||Checking the chat with @{0} and preparing the approved text…|||Verific conversația cu @{0} și pregătesc textul aprobat…
Шаг 2/2: локальный исполнитель выполняет план {0}…|||Step 2/2 · Running the {0} plan locally…|||Pasul 2/2 · Execut local planul {0}…
Не удалось отправить ввод:|||Could not send input.|||Nu am putut trimite comanda de introducere.
Команда не выполнена:|||Command failed.|||Comanda a eșuat.
нет подходящего плана|||No suitable plan|||Nu există un plan potrivit
Ошибка онлайн-планировщика:|||Cloud planner error.|||Eroare la planificarea în cloud.
Локальный ИИ готовит ответ…|||Local AI is preparing an answer…|||AI-ul local pregătește un răspuns…
локально|||locally|||local
Не удалось выполнить локальное открытие.|||Could not open the item locally.|||Nu am putut deschide elementul local.
мин|||min|||min
сек|||s|||s
Команда не выполнена.|||Command failed.|||Comanda a eșuat.
Команда распознана — выполняю…|||Command recognized. Running…|||Comandă recunoscută. O execut…
Системное действие НЕ выполнено{0}. Проверьте Gemini/API или создайте пользовательскую команду.|||System action failed{0}. Check Gemini/API or create a custom command.|||Acțiunea de sistem a eșuat{0}. Verifică Gemini/API sau creează o comandă personalizată.
Отправка снимка отменена пользователем.|||Screenshot sending cancelled.|||Trimiterea capturii a fost anulată.
AI визуальных действий|||Visual AI actions|||Acțiuni vizuale cu AI
AI → инструмент → наблюдение → проверка|||AI → tool → observation → verification|||AI → instrument → observare → verificare
AI: наблюдение → действие → проверка|||AI: observation → action → verification|||AI: observare → acțiune → verificare
Discord: быстрая проверка|||Discord: quick check|||Discord: verificare rapidă
Discord: визуальное управление|||Discord: visual control|||Discord: control vizual
Discord: голосовой звонок|||Discord: voice call|||Discord: apel vocal
Discord: горячая клавиша|||Discord: shortcut|||Discord: tastă rapidă
Discord: кнопки без облака|||Discord: local controls|||Discord: comenzi locale
Discord: проверка видимого окна|||Discord: visible window check|||Discord: verificarea ferestrei vizibile
Discord: проверка голосового вызова|||Discord: call check|||Discord: verificarea apelului
Discord: проверка состояния наушников|||Discord: checking headphones|||Discord: verificarea căștilor
Discord: состояние наушников проверено|||Discord: headphones checked|||Discord: căști verificate
Discord: уточнение сообщения|||Discord: message clarification|||Discord: clarificarea mesajului
Steam: проверка своего аккаунта|||Steam: checking your account|||Steam: verificarea contului tău
Steam: прочитано из окна аккаунта|||Steam: read from account window|||Steam: date citite din fereastra contului
Windows: выделенный текст|||Windows: selected text|||Windows: text selectat
Windows: локальные клавиши и мышь|||Windows: local keyboard and mouse|||Windows: tastatură și mouse locale
cloud: файлы|||cloud: files|||cloud: fișiere
без тяжёлой модели|||lightweight mode|||mod economic
браузер HTTPS|||HTTPS browser|||browser HTTPS
быстрое действие|||quick action|||acțiune rapidă
быстрый ответ|||quick reply|||răspuns rapid
выключенная команда|||disabled command|||comandă dezactivată
готовая команда|||built-in command|||comandă predefinită
каталог действий|||action catalog|||catalog de acțiuni
локальная конфигурация дисплея|||local display settings|||setări locale de afișare
локальный GGUF|||local GGUF|||GGUF local
локальный исполнитель (без Gemini)|||local executor (without Gemini)|||execuție locală (fără Gemini)
операция не выполнена|||operation failed|||operațiune eșuată
ошибка команды|||command error|||eroare la executarea comenzii
сложные голосовые команды|||complex voice commands|||comenzi vocale complexe
сохранённая команда|||saved command|||comandă salvată
файлы|||files|||fișiere
Сохранено в «Память AI».|||Saved in AI memory.|||Am salvat în „Memorie AI”.
Не удалось сохранить запись. Проверьте длину и удалите секретные данные.|||Could not save. Check length and remove sensitive information.|||Nu am putut salva. Verifică lungimea și elimină informațiile sensibile.
Память|||Memory|||Memorie
Память AI|||AI memory|||Memorie AI
Команда YouTube|||YouTube command|||Comandă YouTube
Управляет проигрывателем YouTube и открывает разделы сайта|||Control the YouTube player and open sections|||Controlează playerul YouTube și deschide secțiunile site-ului
Неизвестная команда YouTube.|||Unknown YouTube command.|||Comandă YouTube necunoscută.
Команда передана проигрывателю YouTube.|||Shortcut sent to the YouTube player.|||Am trimis comanda către playerul YouTube.
Не удалось открыть YouTube.|||Could not open YouTube.|||Nu am putut deschide YouTube.
Запрошено открытие раздела YouTube.|||Asked the browser to open YouTube.|||Am cerut browserului să deschidă YouTube.
Выберите вкладку YouTube и нажмите на проигрыватель.|||Select the YouTube tab and click the player.|||Selectează fila YouTube și apasă pe player.
Перемотка и главы|||Seeking and chapters|||Derulare și capitole
Экран и субтитры|||Display and captions|||Ecran și subtitrări
Разделы YouTube|||YouTube sections|||Secțiuni YouTube
Открыть YouTube|||Open YouTube|||Deschide YouTube
Пауза / продолжить|||Pause / resume|||Pauză / continuă
Следующее видео|||Next video|||Videoclipul următor
Предыдущее видео|||Previous video|||Videoclipul anterior
Включить или выключить звук|||Mute / unmute|||Oprește sau pornește sunetul
Ускорить видео|||Speed up|||Accelerează
Замедлить видео|||Slow down|||Încetinește
С начала|||From the start|||De la început
Вперёд на 10 секунд|||Forward 10 seconds|||Înainte 10 secunde
Назад на 10 секунд|||Back 10 seconds|||Înapoi 10 secunde
Следующая глава|||Next chapter|||Capitolul următor
Предыдущая глава|||Previous chapter|||Capitolul anterior
Следующий кадр|||Next frame|||Cadrul următor
Предыдущий кадр|||Previous frame|||Cadrul anterior
Перейти к 10 %|||Jump to 10%|||Sari la 10%
Перейти к 20 %|||Jump to 20%|||Sari la 20%
Перейти к 30 %|||Jump to 30%|||Sari la 30%
Перейти к 40 %|||Jump to 40%|||Sari la 40%
Перейти к 50 %|||Jump to 50%|||Sari la 50%
Перейти к 60 %|||Jump to 60%|||Sari la 60%
Перейти к 70 %|||Jump to 70%|||Sari la 70%
Перейти к 80 %|||Jump to 80%|||Sari la 80%
Перейти к 90 %|||Jump to 90%|||Sari la 90%
Полный экран|||Full screen|||Ecran complet
Мини-плеер|||Miniplayer|||Miniplayer
Субтитры|||Subtitles|||Subtitrări
Сочетания клавиш|||Keyboard shortcuts|||Scurtături
Подписки|||Subscriptions|||Abonamente
История просмотров|||Watch history|||Istoricul vizionărilor
Смотреть позже|||Watch later|||Vezi mai târziu
Понравившиеся|||Liked videos|||Videoclipuri apreciate
Библиотека|||Library|||Bibliotecă
Короткие видео|||Shorts|||Clipuri scurte
Прямые эфиры|||Live streams|||Transmisiuni live
Настройки YouTube|||YouTube settings|||Setări YouTube
Файлы и копии|||Files and backups|||Fișiere și copii
Добавить папку|||Add a folder|||Adaugă un dosar
Настройки|||Settings|||Setări
Свернуть|||Collapse|||Restrânge
Локальный режим|||Local mode|||Mod local
Включить или выключить микрофон|||Turn microphone on or off|||Activează sau dezactivează microfonul
История команд|||Command history|||Istoricul comenzilor
Здесь появятся распознанные команды и ответы Jarvis.|||Recognized commands and Jarvis replies will appear here.|||Comenzile recunoscute și răspunsurile Jarvis vor apărea aici.
Панель управления|||Control panel|||Panou de control
Режим префикса|||Wake-word mode|||Mod cuvânt de activare
Тихий режим|||Quiet mode|||Mod silențios
Анимация аватара|||Avatar animation|||Animația avatarului
Окно поверх|||Always on top|||Fereastră deasupra celorlalte
Громкость|||Volume|||Volum
Посмотреть кнопки на экране|||View on-screen buttons|||Vezi butoanele de pe ecran
Пересказать выделенный текст|||Summarize selected text|||Rezumă textul selectat
Ваши команды|||Your commands|||Comenzile tale
Готовые команды выполняются мгновенно. Двойной щелчок запускает выбранную команду.|||Ready-made commands run instantly. Double-click to run a selected command.|||Comenzile predefinite se execută imediat. Dublu clic pentru a executa comanda selectată.
Название команды|||Command name|||Numele comenzii
Состояние|||Status|||Stare
Поиск команд|||Search commands|||Caută comenzi
Новая команда|||New command|||Comandă nouă
Создать голосом|||Create by voice|||Creează prin voce
Изменить выбранную|||Edit selected|||Editează selecția
Выключить команду|||Disable command|||Dezactivează comanda
Включить команду|||Enable command|||Activează comanda
Удалить выбранную|||Delete selected|||Șterge selecția
Выполнить сейчас|||Run now|||Execută acum
Изменения сохраняются между обновлениями.|||Changes are kept across updates.|||Modificările se păstrează după actualizări.
Приложения|||Applications|||Aplicații
Игры Steam|||Steam games|||Jocuri Steam
Управление Steam|||Manage Steam|||Control Steam
Библиотека и загрузки Steam|||Steam library and downloads|||Bibliotecă și descărcări Steam
Открыть библиотеку Steam|||Open Steam library|||Deschide biblioteca Steam
Открыть загрузки Steam|||Open Steam downloads|||Deschide descărcările Steam
Открыть скриншоты Steam|||Open Steam screenshots|||Deschide capturile Steam
Магазин и друзья Steam|||Steam store and friends|||Magazin și prieteni Steam
Открыть магазин Steam|||Open Steam store|||Deschide magazinul Steam
Открыть список друзей Steam|||Open Steam friends list|||Deschide lista de prieteni Steam
Открыть новости Steam|||Open Steam news|||Deschide știrile Steam
Клиент Steam|||Steam client|||Client Steam
Открыть настройки Steam|||Open Steam settings|||Deschide setările Steam
Открыть игровые серверы Steam|||Open Steam game servers|||Deschide serverele Steam
Открыть Steam Big Picture|||Open Steam Big Picture|||Deschide Steam Big Picture
Раздел Steam|||Steam section|||Secțiune Steam
Открывает выбранный раздел в клиенте Steam|||Opens a selected section in the Steam client|||Deschide secțiunea aleasă în clientul Steam
Неизвестный раздел Steam.|||Unknown Steam section.|||Secțiune Steam necunoscută.
Не удалось открыть раздел Steam.|||Could not open the Steam section.|||Secțiunea Steam nu a putut fi deschisă.
Команда передана Steam.|||Request sent to Steam.|||Comanda a fost trimisă către Steam.
Файлы|||Files|||Fișiere
Мои команды|||My commands|||Comenzile mele
Выученные команды|||Learned commands|||Comenzi învățate
Удалить команду?|||Delete command?|||Ștergi comanda?
Ошибка|||Error|||Eroare
Инструменты, доступные локально на этом компьютере.|||Tools available locally on this computer.|||Instrumente disponibile local pe acest calculator.
Снимок экрана|||Screenshot|||Captură de ecran
Сохранить снимок текущего экрана на этом компьютере.|||Save a screenshot of this computer.|||Salvează o captură a ecranului acestui calculator.
Распознавание текста (OCR)|||Text recognition (OCR)|||Recunoaștere text (OCR)
Сделать снимок и извлечь из него видимый текст.|||Capture the screen and extract visible text.|||Capturează ecranul și extrage textul vizibil.
Выбрать локальную AI-модель|||Choose local AI model|||Alege modelul AI local
Указать путь к файлу модели .gguf на компьютере.|||Select the .gguf model file on this computer.|||Alege fișierul modelului .gguf de pe calculator.
Запустить|||Run|||Execută
Общение с локальным помощником. Ваши модели и настройки остаются на компьютере.|||Chat with your local assistant. Models and settings stay on your computer.|||Discută cu asistentul local. Modelele și setările rămân pe calculator.
Jarvis появится здесь после первого сообщения.|||Jarvis will appear here after the first message.|||Jarvis va apărea aici după primul mesaj.
Напишите сообщение или команду…|||Type a message or command…|||Scrie un mesaj sau o comandă…
Отправить|||Send|||Trimite
Устройства обновлены.|||Devices refreshed.|||Dispozitive actualizate.
Поиск настроек|||Search settings|||Caută setări
РАЗДЕЛЫ|||SECTIONS|||SECȚIUNI
Сбросить поиск|||Clear search|||Șterge căutarea
Сохранить настройки|||Save settings|||Salvează setările
Настройки сохраняются на этом компьютере. Изменения применяются после сохранения.|||Settings are stored on this computer. Changes take effect after saving.|||Setările sunt salvate pe acest calculator. Modificările se aplică după salvare.
Голосовой ввод|||Voice input|||Intrare vocală
Микрофон, распознавание и обращение|||Microphone, speech recognition and wake word|||Microfon, recunoaștere vocală și cuvânt de activare
Озвучка|||Voice output|||Redare vocală
Голос ассистента и громкость|||Assistant voice and volume|||Vocea asistentului și volumul
Выполнение команд|||Command execution|||Executarea comenzilor
Подтверждения и управление|||Confirmations and controls|||Confirmări și control
Интерфейс|||Interface|||Interfață
Цвета, прозрачность и оформление|||Colors, transparency and appearance|||Culori, transparență și aspect
ИИ-провайдер|||AI provider|||Furnizor AI
Локальная нейросеть и модель|||Local AI and model|||AI local și model
Синтез речи|||Speech synthesis|||Sinteză vocală
Движок речи и скорость|||Speech engine and speed|||Motor vocal și viteză
Система|||System|||Sistem
Автозапуск и сворачивание|||Autostart and minimizing|||Pornire automată și minimizare
Как Jarvis слышит вас: распознавание речи и микрофон.|||How Jarvis hears you: speech recognition and microphone.|||Cum te aude Jarvis: recunoaștere vocală și microfon.
Распознавание речи|||Speech recognition|||Recunoaștere vocală
Работает локально, без облака.|||Runs locally, without cloud access.|||Funcționează local, fără servicii cloud.
Whisper (локально)|||Whisper (local)|||Whisper (local)
Повышенная точность|||Recognition accuracy|||Precizia recunoașterii
Более точное распознавание может работать медленнее.|||Higher accuracy may run more slowly.|||Precizia mai mare poate funcționa mai lent.
Быстрее|||Faster|||Mai rapid
Сбалансированно|||Balanced|||Echilibrat
Точнее|||More accurate|||Mai precis
Язык распознавания|||Recognition language|||Limba recunoașterii
Также задаёт язык ответов ассистента.|||Also controls the language of assistant replies.|||Stabilește și limba răspunsurilor asistentului.
Авто|||Auto|||Automat
Русский|||Russian|||Rusă
По умолчанию|||Default|||Implicit
Микрофон|||Microphone|||Microfon
Выберите устройство входа.|||Select input device.|||Alege dispozitivul de intrare.
Автовключение микрофона|||Automatically enable microphone|||Activează automat microfonul
Начать прослушивание после запуска приложения.|||Start listening when the app opens.|||Pornește ascultarea la deschiderea aplicației.
Обращение (префикс)|||Wake word (prefix)|||Cuvânt de activare (prefix)
Реагировать только после имени Jarvis.|||Respond only after the name Jarvis.|||Răspunde doar după numele Jarvis.
Варианты обращения|||Wake-word variants|||Variante de activare
Несколько вариантов через запятую.|||Separate variants with commas.|||Separă variantele prin virgule.
Голос, которым звучат ответы Jarvis.|||Voice used for Jarvis replies.|||Vocea folosită pentru răspunsurile Jarvis.
Голосовой ответ|||Spoken replies|||Răspunsuri vocale
Озвучивать текст ответа.|||Read replies aloud.|||Citește răspunsurile cu voce tare.
Голос ассистента|||Assistant voice|||Vocea asistentului
Список локально установленных моделей Piper.|||Locally installed Piper voices.|||Vocile Piper instalate local.
Дмитрий — русский (по умолчанию)|||Dmitri — Russian (default)|||Dmitri — rusă (implicit)
0–100%, применяется к озвучке.|||0–100%, applies to spoken output.|||0–100%, se aplică răspunsurilor vocale.
Прослушать пример|||Preview voice|||Ascultă exemplul
Обычные голосовые действия выполняются сразу. Сон, выключение, скрипты и опасные действия требуют разрешения.|||Ordinary voice actions run immediately. Sleep, shutdown, scripts and risky actions require approval.|||Comenzile vocale obișnuite se execută imediat. Repausul, oprirea, scripturile și acțiunile riscante necesită confirmare.
Подтверждать также обычные действия|||Confirm ordinary actions too|||Confirmă și acțiunile obișnuite
Необязательная настройка: спрашивать разрешение даже для открытия приложений, сайтов и документов. Опасные действия спрашивают, пока в чате не выбран «Полный доступ».|||Optional: request permission even to open apps, websites and documents. Risky actions ask unless «Full access» is chosen in the chat.|||Opțional: solicită permisiune și pentru deschiderea aplicațiilor, site-urilor și documentelor. Acțiunile riscante întreabă, dacă în chat nu e ales «Acces complet».
Слова «да»|||Yes words|||Cuvinte pentru „da”
Варианты голосового подтверждения через запятую.|||Voice confirmation variants separated by commas.|||Variante de confirmare vocală separate prin virgule.
Слова «нет»|||No words|||Cuvinte pentru „nu”
Варианты голосового отказа через запятую.|||Voice rejection variants separated by commas.|||Variante de refuz vocal separate prin virgule.
Автоотмена подтверждения|||Confirmation timeout|||Expirarea confirmării
Отмена, если нет ответа в течение заданного времени.|||Cancel if there is no answer within the selected time.|||Anulează dacă nu se răspunde în timpul stabilit.
Связка команд|||Command connectors|||Legături între comenzi
Разделите две простые команды одним из этих выражений.|||Separate two simple commands with one of these phrases.|||Separă două comenzi simple cu una dintre aceste expresii.
Вид окна и оформление.|||Window appearance and styling.|||Aspectul și stilul ferestrei.
Оформление|||Appearance|||Aspect
Тёмное или светлое окно.|||Dark or light window.|||Fereastră întunecată sau luminoasă.
Тёмное|||Dark|||Întunecat
Светлое|||Light|||Luminos
Цвет темы|||Theme color|||Culoarea temei
Акцент кнопок и навигации.|||Accent color for buttons and navigation.|||Culoare de accent pentru butoane și navigare.
Синий|||Blue|||Albastru
Фиолетовый|||Purple|||Violet
Зелёный|||Green|||Verde
Розовый|||Pink|||Roz
Прозрачность|||Transparency|||Transparență
0–35% окна приложения.|||0–35% window transparency.|||0–35% transparența ferestrei.
Анимации|||Animations|||Animații
Отображение анимированного аватара.|||Show animated avatar.|||Afișează avatarul animat.
Поверх остальных окон|||Always on top|||Deasupra celorlalte ferestre
Оставлять Jarvis видимым поверх приложений.|||Keep Jarvis above other applications.|||Păstrează Jarvis deasupra altor aplicații.
Язык интерфейса|||Interface language|||Limba interfeței
Меняет только интерфейс. Язык распознавания и озвучивания настраивается отдельно.|||Changes the interface only. Speech recognition and voice language are configured separately.|||Modifică doar interfața. Recunoașterea și limba vocii se configurează separat.
Онлайн-ИИ разбирает сложные команды, локальный агент проверяет и выполняет действия.|||Online AI interprets complex commands; the local agent validates and executes actions.|||AI online interpretează comenzile complexe; agentul local verifică și execută acțiunile.
Облачный помощник|||Cloud assistant|||Asistent cloud
Работает только при подключении к интернету и с вашим ключом выбранного сервиса.|||Requires internet access and your selected provider's API key.|||Necesită internet și cheia API a furnizorului ales.
Поставщик AI API|||AI API provider|||Furnizor API AI
OrcaRouter и OpenRouter — разные сервисы. Ключ должен принадлежать выбранному провайдеру.|||OrcaRouter and OpenRouter are different services. Use the key from the selected provider.|||OrcaRouter și OpenRouter sunt servicii diferite. Folosește cheia furnizorului ales.
Введите ID модели|||Enter model ID|||Introdu ID-ul modelului
Модель API|||API model|||Model API
У разных сервисов разные названия моделей. При смене сервиса будет подставлен пример.|||Model names differ between services. An example appears when changing providers.|||Numele modelelor diferă între servicii. La schimbarea furnizorului apare un exemplu.
Gemini: «Antigravity» — агент AI Studio, а не модель chat API. Нажмите «Проверить ключ»: Jarvis подберёт доступную модель из вашего проекта.|||Gemini: “Antigravity” is an AI Studio agent, not a chat API model. Use “Test key” to select an available model.|||Gemini: „Antigravity” este un agent AI Studio, nu un model chat API. Folosește „Verifică cheia” pentru a selecta un model disponibil.
Другой HTTPS endpoint|||Custom HTTPS endpoint|||Endpoint HTTPS personalizat
Только для пункта «Другой API». Ключ будет отправлен указанному вами серверу.|||Only for “Custom API”. Your key will be sent to the chosen server.|||Doar pentru „API personalizat”. Cheia va fi trimisă serverului ales.
Ключ скрыт. Не делитесь им с другими.|||Key is hidden. Do not share it.|||Cheia este ascunsă. Nu o distribui.
Проверить ключ|||Test key|||Verifică cheia
Проверить введённый или сохранённый ключ. Тест использует небольшую часть квоты API.|||Test the new or saved key. This uses a small part of the API quota.|||Verifică cheia nouă sau salvată. Testul consumă o parte mică din cota API.
API-ключ выбранного сервиса|||Selected provider API key|||Cheia API a furnizorului ales
Проверка доступна до сохранения ключа; тестовый запрос может расходовать квоту.|||You can test before saving the key; a request may consume quota.|||Poți verifica înainte de salvare; cererea poate consuma din cotă.
Время ответа облачного ИИ|||Cloud AI timeout|||Timp de răspuns AI cloud
Gemini может думать от 35 до 120 секунд. По умолчанию 60 сек. При HTTP 429 лимит аккаунта не исчезнет от увеличения времени.|||Gemini may need 35–120 seconds. Default is 60. Increasing it does not fix HTTP 429 limits.|||Gemini poate avea nevoie de 35–120 de secunde. Implicit 60. Mărirea timpului nu rezolvă limitările HTTP 429.
Получить ключ|||Get API key|||Obține cheia API
Удалить ключ|||Delete key|||Șterge cheia
У каждого поставщика собственный ключ и лимиты. Некоторые сервисы предоставляют бесплатные квоты, но это зависит от аккаунта. При включении онлайн-ИИ команда и до четырёх предыдущих реплик отправляются выбранному сервису. Никогда не публикуйте ключи в чате или на GitHub.|||Each provider has its own keys and limits. Free quotas depend on the account. With cloud AI enabled, your request and up to four earlier messages go to the provider. Never publish keys in chat or GitHub.|||Fiecare furnizor are chei și limite proprii. Cotele gratuite depind de cont. Cu AI online activat, cererea și până la patru mesaje anterioare sunt trimise furnizorului. Nu publica niciodată cheile în chat sau pe GitHub.
Резервный локальный ИИ|||Backup local AI|||AI local de rezervă
Если облачный API недоступен, запускать тяжёлую GGUF-модель. Выключите для максимальной скорости: быстрые команды работают и без неё.|||If the cloud API fails, run the heavier local GGUF model. Disable for maximum speed; quick commands still work.|||Dacă API-ul cloud nu funcționează, pornește modelul local GGUF mai greu. Dezactivează pentru viteză maximă; comenzile rapide funcționează oricum.
Модель не выбрана|||No model selected|||Niciun model selectat
Локальная модель ИИ|||Local AI model|||Model AI local
Продолжает работать без интернета, даже если онлайн API недоступен.|||Works offline even if the cloud API is unavailable.|||Funcționează fără internet chiar dacă API-ul cloud nu este disponibil.
Выбрать локальную модель .gguf|||Choose local .gguf model|||Alege modelul local .gguf
Похоже, это ключ OrcaRouter. Выберите «OrcaRouter (orcarouter.ai)» в списке провайдеров, иначе проверка может вернуть 401.|||This seems to be an OrcaRouter key. Select OrcaRouter to avoid a 401 error.|||Aceasta pare o cheie OrcaRouter. Selectează OrcaRouter pentru a evita eroarea 401.
Новый ключ введён. Нажмите «Проверить ключ», затем «Сохранить настройки».|||New key entered. Choose “Test key”, then “Save settings”.|||Cheie nouă introdusă. Apasă „Verifică cheia”, apoi „Salvează setările”.
Проверка…|||Testing…|||Verificare…
Проверка ключа и выбранной модели через API…|||Testing API key and selected model…|||Verific cheia API și modelul ales…
Локальный Piper или голос Windows (если установлен нужный язык).|||Local Piper or Windows voice (if that language is installed).|||Piper local sau voce Windows (dacă limba este instalată).
Piper — нейросеть (локально)|||Piper — neural (local)|||Piper — neural (local)
Windows SAPI (локально)|||Windows SAPI (local)|||Windows SAPI (local)
Провайдер синтеза|||Speech engine|||Motor de sinteză
Piper загружает русскую модель Дмитрий при первом запуске.|||Piper downloads the Russian Dmitri model on first use.|||Piper descarcă modelul rus Dmitri la prima utilizare.
Скорость речи|||Speech speed|||Viteza vorbirii
70–140% обычной скорости.|||70–140% of normal speed.|||70–140% din viteza normală.
Голоса Luxify / Fish Audio и облачные модели требуют отдельного доступа. В этой версии используются только установленные локальные голоса.|||Luxify / Fish Audio and cloud voices require separate access. This version uses installed local voices only.|||Vocile Luxify / Fish Audio și cele cloud necesită acces separat. Această versiune folosește doar vocile locale instalate.
Запуск вместе с Windows и работа в фоновом режиме.|||Start with Windows and run in background.|||Pornește cu Windows și rulează în fundal.
Автозапуск программы|||Start with Windows|||Pornește odată cu Windows
Запускать Jarvis при входе в Windows.|||Start Jarvis on Windows sign-in.|||Pornește Jarvis la autentificarea în Windows.
Запускать Jarvis от имени администратора|||Run Jarvis as administrator|||Pornește Jarvis ca administrator
Нужно, чтобы читать текст и нажимать клавиши в программах, запущенных от имени администратора (например, Discord). Windows один раз спросит разрешение. Тогда у Jarvis полные права на компьютере.|||Needed to read text and press keys in programs started as administrator (for example Discord). Windows asks for permission once. Jarvis then has full rights on the computer.|||Necesar ca să citească text și să apese taste în programe pornite ca administrator (de ex. Discord). Windows cere permisiunea o singură dată. Atunci Jarvis are drepturi depline pe calculator.
Готово. Перезапустить Jarvis с правами администратора сейчас?|||Done. Restart Jarvis with administrator rights now?|||Gata. Repornesc Jarvis cu drepturi de administrator acum?
Windows не разрешил изменить запуск от имени администратора.|||Windows did not allow changing the run-as-administrator mode.|||Windows nu a permis schimbarea pornirii ca administrator.
Сворачивать в трей при закрытии|||Minimize to tray on close|||Minimizează în zona de notificare la închidere
Не завершать Jarvis при закрытии главного окна.|||Keep Jarvis running when closing the main window.|||Păstrează Jarvis activ când închizi fereastra principală.
Город для прогноза погоды|||Forecast city|||Oraș pentru prognoza meteo
Open-Meteo работает без ключа Gemini. Этот город по умолчанию.|||Open-Meteo works without a Gemini key. This is the default city.|||Open-Meteo funcționează fără cheie Gemini. Acesta este orașul implicit.
Встроенный Tesseract OCR|||Built-in Tesseract OCR|||Tesseract OCR integrat
Автоматически: встроенный Tesseract-OCR (путь необязателен)|||Automatic: built-in Tesseract OCR (optional path)|||Automat: Tesseract OCR integrat (cale opțională)
Обзор|||Browse|||Răsfoiește
Устанавливается автоматически с Jarvis и Update.bat; русский и английский пакеты загружаются сами. Выбор внешнего tesseract.exe необязателен.|||Installed automatically with Jarvis and Update.bat; Russian and English OCR data download automatically. External tesseract.exe is optional.|||Instalat automat cu Jarvis și Update.bat; datele OCR rusă și engleză se descarcă automat. Un tesseract.exe extern este opțional.
Настройки применяются и сохраняются в config.json. Для смены микрофона перезапускается распознавание.|||Settings are saved in config.json. Speech recognition restarts after changing the microphone.|||Setările sunt salvate în config.json. Recunoașterea vocală repornește când schimbi microfonul.
Готово:|||Ready:|||Gata:
Недоступно:|||Unavailable:|||Indisponibil:
Новая команда|||New command|||Comandă nouă
Изменить команду|||Edit command|||Editează comanda
Назовите команду, добавьте фразы и выберите действия. Jarvis выполнит их по порядку, без ожидания ИИ.|||Name the command, add phrases and choose actions. Jarvis runs them in order without waiting for AI.|||Dă un nume comenzii, adaugă expresii și alege acțiunile. Jarvis le execută în ordine, fără să aștepte AI.
Например: Открыть мой рабочий набор|||Example: Open my work setup|||Exemplu: Deschide mediul meu de lucru
Фразы  (несколько вариантов через запятую)|||Phrases (comma-separated alternatives)|||Expresii (variante separate prin virgule)
открой мой набор, включи рабочие программы|||open my tools, start my work apps|||deschide instrumentele mele, pornește aplicațiile de lucru
Действия|||Actions|||Acțiuni
Добавить действие|||Add action|||Adaugă acțiune
Изменить|||Edit|||Editează
Выше|||Move up|||Mai sus
Ниже|||Move down|||Mai jos
Удалить|||Delete|||Șterge
Доступно до 8 действий в одной команде.|||Up to 8 actions per command.|||Până la 8 acțiuni per comandă.
Создание файлов, взаимодействие с клавиатурой и мышью требуют подтверждения. CMD и PowerShell не исполняются автоматически.|||File creation and keyboard/mouse interactions require confirmation. CMD and PowerShell are not run automatically.|||Crearea fișierelor și interacțiunile cu tastatura/mouse-ul necesită confirmare. CMD și PowerShell nu rulează automat.
Отмена|||Cancel|||Anulează
Время ответа истекло. Повторите команду целиком.|||The reply timed out. Please repeat the full command.|||A expirat timpul pentru răspuns. Repetă comanda completă.
Выберите клавишу|||Choose a key|||Alege o tastă
Пробел|||Space|||Spațiu
Какую клавишу нажать через {time}? Скажите название клавиши.|||Which key should I press in {time}? Say the key name.|||Ce tastă să apăs peste {time}? Spune numele tastei.
Отложенное нажатие отменено.|||Scheduled key press cancelled.|||Am anulat apăsarea programată.
Укажите один интервал и одну клавишу. Например, «Через 20 минут нажми Enter».|||Give one delay and one key. For example, “Press Enter in 20 minutes”.|||Spune un interval și o singură tastă. De exemplu, „Apasă Enter peste 20 de minute”.
Такого отложенного нажатия нет.|||No matching key press is scheduled.|||Nu există o astfel de apăsare programată.
До нажатия {key} осталось {time}.|||{time} left until I press {key}.|||Mai sunt {time} până la apăsarea tastei {key}.
Уже ожидается нажатие {key}. Для замены сначала отмените его.|||A press of {key} is already scheduled. Cancel it first to replace it.|||Tasta {key} este deja programată. Anulează apăsarea înainte de a programa alta.
Нажать {key} через {time} в окне «{window}»?|||Press {key} in {time} in “{window}”?|||Apăs {key} peste {time} în fereastra „{window}”?
Сначала завершите текущее подтверждение.|||Finish the current confirmation first.|||Încheie mai întâi confirmarea în curs.
Нажатие {key} пропущено. Теперь требуется подтверждение.|||I skipped {key}. Confirmation is now required.|||Am omis apăsarea tastei {key}. Acum este necesară confirmarea.
Выберите окно нужной программы и повторите команду.|||Select the target window and repeat the command.|||Selectează fereastra dorită și repetă comanda.
Нажму {key} через {time}, если то же окно активно. Для отмены скажите «Отмени нажатие».|||I’ll press {key} in {time} if the same window is active. To cancel, say “Cancel key press”.|||Voi apăsa {key} peste {time} dacă aceeași fereastră este activă. Pentru anulare, spune „Anulează apăsarea”.
Срок прошёл. Нажатие {key} пропущено.|||The time has passed. I skipped {key}.|||A trecut ora programată. Am omis apăsarea tastei {key}.
Клавиша {key} нажата.|||Pressed {key}.|||Am apăsat {key}.
Нажатие {key} пропущено. Проверьте активное окно и зажатые клавиши.|||I skipped {key}. Check the active window and any keys held down.|||Am omis apăsarea tastei {key}. Verifică fereastra activă și tastele ținute apăsat.
Не удалось нажать {key}. Повторной попытки не будет.|||Couldn’t press {key}. I won’t retry.|||Nu am reușit să apăs {key}. Nu voi reîncerca.
Управляйте отложенным нажатием с этого компьютера.|||Manage scheduled key presses on this computer.|||Gestionează apăsările programate de pe acest calculator.
Сохранить команду|||Save command|||Salvează comanda
Старая сохранённая команда Steam: действие сохранено без изменений|||Legacy Steam command: action unchanged|||Comandă Steam veche: acțiune nemodificată
Настроить действие|||Configure action|||Configurează acțiunea
Приложение|||Application|||Aplicație
Игра Steam|||Steam game|||Joc Steam
Клавиша|||Key|||Tastă
Сочетание|||Shortcut|||Combinație de taste
Рабочий стол|||Desktop|||Desktop
Документы|||Documents|||Documente
Загрузки|||Downloads|||Descărcări
Папка|||Folder|||Dosar
Название|||Name|||Nume
Значение|||Value|||Valoare
Аудиофайл|||Audio file|||Fișier audio
Координаты X,Y|||Coordinates X,Y|||Coordonate X,Y
Действие не требует параметров.|||This action needs no parameters.|||Această acțiune nu necesită parametri.
Добавить|||Add|||Adaugă
Применить|||Apply|||Aplică
Что сделает команда. Двойной щелчок — добавить сразу.|||Choose what the command does. Double-click to add immediately.|||Alege ce face comanda. Dublu clic pentru adăugare imediată.
Пустое действие|||Empty action|||Acțiune goală
Действия не найдены. Попробуйте другой запрос.|||No actions found. Try a different search.|||Nu s-au găsit acțiuni. Încearcă altă căutare.
Выберите действие, чтобы изменить или переместить.|||Select an action to edit or move.|||Selectează o acțiune pentru editare sau mutare.
Открыть приложение|||Open application|||Deschide aplicația
Запустить игру Steam|||Launch Steam game|||Pornește jocul Steam
Создать файл|||Create file|||Creează fișier
Создать папку|||Create folder|||Creează dosar
Показать список файлов|||List files|||Listează fișierele
Сказать текущее время|||Say current time|||Spune ora curentă
Свернуть все окна|||Minimize all windows|||Minimizează toate ferestrele
Выберите файл или программу…|||Select a file or program…|||Alege un fișier sau program…
Ошибка команды|||Command error|||Eroare de comandă
Некорректное действие|||Invalid action|||Acțiune invalidă
Ошибка сохранения ключа API.|||Could not save API key.|||Nu s-a putut salva cheia API.
Настройки сохранены.|||Settings saved.|||Setări salvate.
Облачный ИИ выключен — локальный режим|||Cloud AI disabled — local mode|||AI cloud dezactivat — mod local
Онлайн-ИИ включён, но ключ выбранного провайдера не сохранён|||Online AI enabled, but the selected provider key is missing|||AI online activat, dar cheia furnizorului ales lipsește
Создание голосовой команды|||Creating voice command|||Creez comanda vocală
Все действия|||All actions|||Toate acțiunile
Запуск|||Launch|||Pornire
Клавиши|||Keyboard|||Tastatură
Мышь|||Mouse|||Mouse
Программа|||Program|||Program
Звук|||Sound|||Sunet
Браузер|||Browser|||Navigator
Запустить программу|||Launch application|||Pornește aplicația
Открывает выбранное установленное приложение|||Opens the selected installed application|||Deschide aplicația instalată selectată
Запустить файл или программу|||Launch file or application|||Pornește fișierul sau aplicația
Открывает файл, вручную выбранный на вашем компьютере|||Opens the file selected from your computer|||Deschide fișierul ales de pe calculator
Открыть файл по имени|||Open a file by name|||Deschide fișier după nume
Ищет на рабочем столе, в Документах или Загрузках и открывает через Windows|||Looks on Desktop, Documents and Downloads and opens with Windows|||Caută pe Desktop, în Documente și Descărcări și deschide cu Windows
Открыть сайт|||Open website|||Deschide site
Открывает указанный HTTPS-сайт в браузере|||Opens the specified HTTPS website in a browser|||Deschide site-ul HTTPS specificat în navigator
Выполнить команду CMD|||Run CMD command|||Execută comandă CMD
Только сохранённый пользователем скрипт; подтверждение при каждом запуске|||Only manually saved scripts; confirmation each time|||Doar scripturi salvate manual; confirmare la fiecare execuție
Выполнить команду PowerShell|||Run PowerShell command|||Execută comandă PowerShell
Только сохранённая вручную команда; обязательное подтверждение|||Manually saved command only; confirmation required|||Doar comenzi salvate manual; confirmare obligatorie
Ввести текст|||Type text|||Introdu text
Печатает указанный текст в активном окне|||Types the specified text in the active window|||Tastează textul specificat în fereastra activă
Нажать клавишу или сочетание|||Press key or shortcut|||Apasă tastă sau combinație
Выбираемое сочетание из безопасного списка|||Choose a shortcut from the allowed list|||Alege combinația din lista permisă
Нажать одну клавишу|||Press one key|||Apasă o tastă
Буквы, цифры и стандартные клавиши|||Letters, digits and standard keys|||Litere, cifre și taste standard
Нажать Enter|||Press Enter|||Apasă Enter
Отправляет Enter в активное окно|||Sends Enter to the active window|||Trimite Enter în fereastra activă
Сохранить (Ctrl+S)|||Save (Ctrl+S)|||Salvează (Ctrl+S)
Отправляет Ctrl+S в активное окно|||Sends Ctrl+S to the active window|||Trimite Ctrl+S în fereastra activă
Двойной клик|||Double-click|||Dublu clic
Двойной щелчок левой кнопкой|||Double-clicks the left mouse button|||Dublu clic cu butonul stâng
Правый клик|||Right-click|||Clic dreapta
Щелчок правой кнопкой мыши|||Click right mouse button|||Clic cu butonul drept
Левый клик|||Left-click|||Clic stânga
Нажимает левую кнопку мыши|||Clicks the left mouse button|||Apasă butonul stâng al mouse-ului
Клик колесом / прокрутка|||Scroll wheel|||Rotița de derulare
Прокрутка колеса мыши|||Scrolls the mouse wheel|||Derulează cu rotița mouse-ului
Переместить курсор|||Move cursor|||Mută cursorul
Перемещает курсор к координатам экрана|||Moves cursor to screen coordinates|||Mută cursorul la coordonatele ecranului
Зажать левую кнопку|||Hold left button|||Ține apăsat butonul stâng
Удерживает кнопку 1–5 секунд и отпускает автоматически|||Holds button for 1–5 seconds then releases|||Ține apăsat 1–5 secunde și eliberează automat
Не выполняет никаких действий — разделитель шагов|||Does nothing — separator between steps|||Nu execută nimic — separator între pași
Пауза в секундах|||Wait seconds|||Pauză în secunde
Ждёт 1–30 секунд до следующего действия|||Waits 1–30 seconds before next action|||Așteaptă 1–30 de secunde înainte de acțiunea următoare
Пауза в минутах|||Wait minutes|||Pauză în minute
Ждёт 1–10 минут без блокировки окна|||Waits 1–10 minutes without freezing the window|||Așteaptă 1–10 minute fără să blocheze fereastra
Свернуть Jarvis в трей|||Minimize Jarvis to tray|||Minimizează Jarvis în zona de notificare
Скрывает окно Jarvis в системный трей|||Hides Jarvis in the system tray|||Ascunde Jarvis în zona de notificare
Произнести текст|||Speak text|||Rostește textul
Произносит указанный текст голосом Jarvis|||Speaks the specified text using Jarvis' voice|||Rostește textul folosind vocea Jarvis
Вас понял, сэр|||Understood, sir|||Am înțeles, domnule
Готовая фраза подтверждения|||Ready confirmation phrase|||Expresie predefinită de confirmare
Всё готово, сэр|||All done, sir|||Totul este gata, domnule
Готовая фраза завершения|||Ready completion phrase|||Expresie predefinită de finalizare
Воспроизвести MP3|||Play MP3|||Redă MP3
Воспроизводит выбранный MP3 через Windows Media Control|||Plays the selected MP3 using Windows media|||Redă MP3-ul selectat folosind Windows
Воспроизвести WAV|||Play WAV|||Redă WAV
Воспроизводит выбранный WAV через Windows|||Plays the selected WAV with Windows|||Redă WAV-ul selectat folosind Windows
Увеличить громкость|||Increase volume|||Crește volumul
Повышает системную громкость|||Raises system volume|||Mărește volumul sistemului
Уменьшить громкость|||Decrease volume|||Scade volumul
Понижает системную громкость|||Lowers system volume|||Reduce volumul sistemului
Громкость приложения|||Application volume|||Volumul aplicației
Устанавливает громкость выбранного приложения, если оно запущено|||Sets volume for selected running app|||Setează volumul aplicației pornite
Произнести женским голосом|||Speak with female voice|||Rostește cu voce feminină
Использует доступный женский голос Windows SAPI|||Uses available female Windows SAPI voice|||Folosește vocea feminină Windows SAPI disponibilă
Произнести мужским голосом|||Speak with male voice|||Rostește cu voce masculină
Использует настроенный голос Jarvis|||Uses configured Jarvis voice|||Folosește vocea configurată pentru Jarvis
Клик колёсиком|||Middle click|||Clic mijlociu
Нажимает среднюю кнопку мыши|||Presses the middle mouse button|||Apasă butonul mijlociu al mouse-ului
Зажать правую кнопку|||Hold right button|||Ține apăsat butonul drept
Удерживает правую кнопку 1–5 секунд|||Holds the right button 1–5 seconds|||Ține apăsat butonul drept 1–5 secunde
Включить монитор|||Turn on monitor|||Pornește monitorul
Посылает Windows запрос включения монитора|||Asks Windows to wake the monitor|||Solicită Windows să pornească monitorul
Выключить монитор|||Turn off monitor|||Oprește monitorul
Гасит дисплей, не выключая компьютер|||Turns off the display, not the PC|||Stinge ecranul fără a opri calculatorul
Заблокировать экран|||Lock screen|||Blochează ecranul
Блокирует текущую сессию Windows|||Locks current Windows session|||Blochează sesiunea Windows curentă
Спящий режим|||Sleep mode|||Mod repaus
Отправляет Windows в сон после подтверждения|||Puts Windows to sleep after confirmation|||Pune Windows în repaus după confirmare
Сворачивает открытые окна Windows|||Minimizes open Windows windows|||Minimizează ferestrele deschise
Найти в интернете|||Search the web|||Caută pe internet
Открывает результаты поиска по запросу|||Opens search results for the query|||Deschide rezultatele căutării
Открыть первый результат поиска|||Open first search result|||Deschide primul rezultat al căutării
Открывает первый найденный результат через поисковик|||Opens the first search-engine result|||Deschide primul rezultat al motorului de căutare
Создаёт новый файл без перезаписи существующего|||Creates a file without overwriting existing files|||Creează un fișier fără să suprascrie fișiere existente
Создаёт новую папку в выбранном месте|||Creates a folder in the selected location|||Creează un dosar în locația aleasă
Показать файлы|||Show files|||Afișează fișierele
Показывает имена файлов в выбранной папке|||Displays filenames in the selected folder|||Afișează numele fișierelor din dosarul ales
Называет текущее время|||Says the current time|||Spune ora curentă
Jarvis | Просмотр экрана|||Jarvis | Screen inspection|||Jarvis | Inspectare ecran
Экран и кнопки Windows|||Windows screen and buttons|||Ecranul și butoanele Windows
Снимок экрана недоступен.|||Screenshot unavailable.|||Captura ecranului nu este disponibilă.
Найденные кнопки Да / Нет|||Detected Yes / No buttons|||Butoane Da / Nu detectate
Для голосового нажатия скажите «Жарвис, нажми да» или «нажми нет». Нажимается только одна точно найденная кнопка после подтверждения. Защищённые окна и непонятные кнопки не нажимаются.|||To activate by voice, say “Jarvis, press yes” or “press no”. One clearly identified button is clicked after approval. Protected or unclear controls are never clicked.|||Pentru apăsare vocală spune „Jarvis, apasă da” sau „apasă nu”. Se apasă doar un buton clar identificat după confirmare. Controalele protejate sau neclare nu sunt apăsate.
Нажать Да|||Press Yes|||Apasă Da
Нажать Нет|||Press No|||Apasă Nu
Обновить снимок|||Refresh screenshot|||Actualizează captura
Закрыть|||Close|||Închide
Показать локальный снимок и кнопки Да/Нет активной программы. Можно также сказать: «Жарвис, покажи кнопки на экране».|||Display a local screenshot and Yes/No controls of the active app. You can also ask Jarvis to show on-screen buttons.|||Afișează captura locală și butoanele Da/Nu ale aplicației active. Îi poți cere și vocal lui Jarvis să arate butoanele.
Выделите текст в браузере или Word. Затем нажмите здесь или скажите: «Жарвис, перескажи выделенное». Jarvis копирует выделенный текст, возвращает прежний буфер обмена и делает краткий пересказ на русском.|||Select text in the browser or Word, then click here or ask Jarvis to summarize selection. Jarvis copies the selection, restores the clipboard and summarizes it in Russian.|||Selectează text în navigator sau Word, apoi apasă aici ori cere-i lui Jarvis să rezume selecția. Jarvis copiază textul, restaurează clipboardul și îl rezumă în rusă.
Jarvis спросит фразу и действие, затем сохранит команду.|||Jarvis will ask for a phrase and action, then save the command.|||Jarvis va cere o expresie și o acțiune, apoi va salva comanda.
Поиск: «открыть», «клавиши», «громкость»…|||Search: “open”, “keyboard”, “volume”…|||Caută: „deschide”, „tastatură”, „volum”…
Внимание! Это действие может изменить работу Windows. Jarvis покажет содержимое и всегда спросит разрешение перед выполнением. ИИ не сможет вставлять команды CMD сюда.|||Warning: This action may change Windows behavior. Jarvis shows the content and requires approval. AI cannot insert CMD commands here.|||Atenție! Această acțiune poate modifica Windows. Jarvis va afișa conținutul și va solicita confirmare. AI nu poate insera aici comenzi CMD.
Что найти в интернете|||What to search for|||Ce să cauți pe internet
Что искать и открыть|||What to search and open|||Ce să cauți și să deschizi
Текст для активного окна|||Text for active window|||Text pentru fereastra activă
Текст для Jarvis|||Text for Jarvis|||Text pentru Jarvis
Текст женским голосом|||Text with female voice|||Text cu voce feminină
Текст мужским голосом|||Text with male voice|||Text cu voce masculină
Команда CMD — вводить только вручную|||CMD command — enter manually only|||Comandă CMD — introdu doar manual
PowerShell — вводить только вручную|||PowerShell — enter manually only|||PowerShell — introdu doar manual
Например: 600,350|||Example: 600,350|||Exemplu: 600,350
Выберите аудиофайл|||Select audio file|||Alege fișier audio
API-ключ|||API key|||Cheie API
Выберите tesseract.exe|||Select tesseract.exe|||Alege tesseract.exe
Исполняемые файлы (*.exe)|||Executable files (*.exe)|||Fișiere executabile (*.exe)
Автоматически — по языку ответа|||Automatic — match reply language|||Automat — după limba răspunsului
✓ установлен, ↓ загрузится при первом использовании. Голос выбирается по языку ответа, а не по языку интерфейса.|||✓ installed, ↓ downloads on first use. Voice follows reply language, not interface language.|||✓ instalat, ↓ se descarcă la prima utilizare. Vocea urmează limba răspunsului, nu limba interfeței.
Автоматически — как язык распознавания|||Automatic — match recognition language|||Automat — ca limba recunoașterii
Язык ответов Jarvis|||Jarvis reply language|||Limba răspunsurilor Jarvis
Определяет язык текста и озвучивания. Не меняет язык микрофона или интерфейса.|||Sets the text and speech language. Does not change microphone or interface language.|||Stabilește limba textului și a vocii. Nu schimbă limba microfonului sau interfeței.
Модели в папке models|||Models in the models folder|||Modele din dosarul models
Все файлы .gguf в папке LuxAI_Local/models. Недостаточно просто выбрать файл: для чата также требуется llama-cpp-python.|||All .gguf files in LuxAI_Local/models. Chat also requires llama-cpp-python.|||Toate fișierele .gguf din LuxAI_Local/models. Conversația necesită și llama-cpp-python.
Обновить список моделей|||Refresh model list|||Actualizează lista modelelor
Установить локальный AI-движок (llama-cpp-python)|||Install local AI engine (llama-cpp-python)|||Instalează motorul AI local (llama-cpp-python)
Модель распознавания|||Speech recognition model|||Model de recunoaștere vocală
Успешная проверка автоматически сохраняет ключ и модель. Запрос может расходовать квоту.|||Successful testing saves the key and model automatically. The request may use API quota.|||Verificarea reușită salvează automat cheia și modelul. Cererea poate consuma din cota API.
Проверить облачный AI|||Check cloud AI|||Verifică AI cloud
Перепроверить|||Recheck|||Reverifică
Перепроверить облачный AI|||Recheck cloud AI|||Reverifică AI-ul din cloud
Перепроверить локальный AI|||Recheck local AI|||Reverifică AI-ul local
Проверить голос|||Test voice|||Verifică vocea
Голос не проверен|||Voice untested|||Voce neverificată
Воспроизведите короткий пример выбранным голосом.|||Play a short sample with the selected voice.|||Redă un exemplu scurt cu vocea selectată.
Проверка голоса…|||Testing voice…|||Verific vocea…
Готовлю и воспроизвожу пример.|||Preparing and playing the sample.|||Pregătesc și redau exemplul.
Пример воспроизведён|||Sample played|||Exemplu redat
Если звука не слышно, проверьте устройство вывода Windows.|||If you did not hear it, check your Windows audio output.|||Dacă nu ai auzit exemplul, verifică ieșirea audio din Windows.
Не удалось воспроизвести голос|||Could not play the voice|||Vocea nu a putut fi redată
Проверьте голос в настройках синтеза речи и устройство вывода.|||Check the voice in Speech synthesis settings and your audio output.|||Verifică vocea în setările de sinteză vocală și ieșirea audio.
Нет ключа Fish Audio|||Fish Audio key missing|||Lipsește cheia Fish Audio
Добавьте ключ в настройках синтеза речи.|||Add the key in Speech synthesis settings.|||Adaugă cheia în setările de sinteză vocală.
Громкость голоса 0%|||Voice volume is 0%|||Volumul vocii este la 0%
Увеличьте громкость голоса в Jarvis и повторите проверку.|||Raise the voice volume in Jarvis and try again.|||Mărește volumul vocii în Jarvis și încearcă din nou.
Очередь озвучивания заполнена|||Speech queue is full|||Coada de redare este plină
Повторите проверку после текущих ответов.|||Try again after the current replies.|||Încearcă din nou după redarea răspunsurilor curente.
Проверка голоса отменена|||Voice test cancelled|||Verificarea vocii a fost anulată
Проверку можно запустить снова.|||You can run the test again.|||Poți porni verificarea din nou.
Ключ и связь с API будут проверены через выбранный провайдер.|||The key and API connection will be tested with the selected provider.|||Cheia și conexiunea API vor fi verificate la furnizorul ales.
Чувствительность микрофона|||Microphone sensitivity|||Sensibilitatea microfonului
100% — обычная; увеличьте для тихого микрофона. Это не меняет громкость Windows.|||100% is normal; increase for quiet microphones. This does not change Windows volume.|||100% este normal; mărește pentru un microfon slab. Volumul Windows nu se schimbă.
Уровень микрофона|||Microphone level|||Nivelul microfonului
Говорите: шкала должна двигаться.|||Speak: the meter should move.|||Vorbește: indicatorul trebuie să se miște.
Обновить устройства|||Refresh devices|||Actualizează dispozitivele
Проверить микрофон|||Test microphone|||Testează microfonul
Перезапустить микрофон|||Restart microphone|||Repornește microfonul
Сохранить диагностику|||Save diagnostics|||Salvează diagnosticul
Не удалось сохранить диагностику.|||Could not save diagnostics.|||Diagnosticul nu a putut fi salvat.
Для беспроводной гарнитуры выберите вход Headset / Hands-Free. Разрешите доступ к микрофону для настольных приложений в Windows.|||For wireless headsets, select the Headset / Hands-Free input. Allow microphone access for desktop apps in Windows.|||Pentru căști wireless, alege intrarea Headset / Hands-Free. Permite accesul la microfon pentru aplicațiile desktop în Windows.
Недоступен|||Unavailable|||Indisponibil
Устройства обновлены. Выберите вход и сохраните настройки.|||Devices refreshed. Select an input and save settings.|||Dispozitivele au fost actualizate. Alege intrarea și salvează setările.
Микрофон выключен|||Microphone off|||Microfon oprit
Загрузка модели распознавания… Первый запуск может занять несколько минут.|||Loading speech model… First launch may take several minutes.|||Se încarcă modelul vocal… Prima pornire poate dura câteva minute.
Модель готова. Открытие микрофона…|||Model ready. Opening microphone…|||Model pregătit. Se deschide microfonul…
Микрофон принимает звук|||Microphone is receiving audio|||Microfonul primește sunet
Речь обнаружена…|||Speech detected…|||Voce detectată…
Распознавание речи…|||Transcribing speech…|||Se recunoaște vocea…
Речь не распознана. Проверьте язык и уровень сигнала.|||No speech recognized. Check the language and signal level.|||Nu s-a recunoscut vorbirea. Verifică limba și nivelul semnalului.
Ошибка распознавания|||Speech recognition error|||Eroare de recunoaștere vocală
Проблема аудиопотока|||Audio stream problem|||Problemă cu fluxul audio
Нет аудиоданных. Переподключите гарнитуру и перезапустите микрофон.|||No audio data. Reconnect the headset and restart the microphone.|||Nu sunt date audio. Reconectează căștile și repornește microfonul.
Восстанавливаю подключение к микрофону…|||Reconnecting the microphone…|||Reconectez microfonul…
Повтор через {seconds} с.|||Retrying in {seconds} s.|||Reîncerc peste {seconds} s.
Для разговора удерживайте клавишу|||To speak, hold|||Pentru a vorbi, ține apăsat
Микрофон не запущен|||Microphone could not start|||Microfonul nu a pornit
Проверка микрофона: говорите в течение четырёх секунд…|||Testing microphone: speak for four seconds…|||Test microfon: vorbește timp de patru secunde…
Ожидание завершения текущей загрузки или распознавания. Проверка начнётся после остановки микрофона.|||Waiting for the current download or transcription to finish. Testing will begin after the microphone stops.|||Se așteaptă terminarea încărcării sau recunoașterii curente. Testul începe după oprirea microfonului.
Микрофон слышит звук. Если команд нет, проверьте язык и модель Whisper.|||Microphone receives sound. If commands are missing, check the language and Whisper model.|||Microfonul primește sunet. Dacă nu apar comenzi, verifică limba și modelul Whisper.
Звука нет. Проверьте вход Headset / Hands-Free, кнопку Mute и разрешения Windows.|||No sound. Check the Headset / Hands-Free input, Mute switch and Windows permissions.|||Nu este sunet. Verifică intrarea Headset / Hands-Free, butonul Mute și permisiunile Windows.
Сигнал перегружен. Уменьшите усиление микрофона в Windows.|||Signal is clipping. Reduce microphone gain in Windows.|||Semnalul este prea puternic. Redu amplificarea microfonului în Windows.
Развернуть|||Maximize|||Maximizează
Восстановить|||Restore|||Restaurează
Свернуть окно|||Minimize window|||Minimizează fereastra
Свернуть окна|||Minimize all windows|||Minimizează toate ferestrele
Переместить окно|||Move window|||Mută fereastra
Подтвердите действие|||Confirm action|||Confirmă acțiunea
Джарвис хочет выполнить действие:|||Jarvis wants to perform this action:|||Jarvis dorește să execute acțiunea:
Скажите «да» или «нет», либо нажмите кнопку.|||Say “yes” or “no”, or choose a button.|||Spune „da” sau „nu” ori alege un buton.
Голосовое подтверждение доступно, пока микрофон включён.|||Voice confirmation is available while the microphone is on.|||Confirmarea vocală este disponibilă cât timp microfonul este pornit.
Да|||Yes|||Da
Нет|||No|||Nu
Снимок сохранён на этом компьютере:|||Screenshot saved on this computer:|||Captura a fost salvată pe acest calculator:
Текст на экране|||On-screen text|||Textul de pe ecran
(Текст не обнаружен.)|||(No text detected.)|||(Nu s-a detectat text.)
Распознавание текста недоступно или завершилось ошибкой:|||Text recognition is unavailable or failed:|||Recunoașterea textului este indisponibilă sau a eșuat:
Изменения автоматически сохраняются на этом компьютере и применяются без кнопки сохранения.|||Changes are saved and applied automatically on this computer.|||Modificările sunt salvate și aplicate automat pe acest calculator.
Быстрый ответ|||Fast response|||Răspuns rapid
Распознавать короткие команды и вопросы раньше. Если ответ неточный, отключите этот режим.|||Recognize short commands and questions sooner. Turn this off if accuracy drops.|||Recunoaște mai repede comenzile și întrebările scurte. Dezactivează dacă scade precizia.
Пауза перед распознаванием|||Pause before recognition|||Pauză înainte de recunoaștere
Jarvis дождётся этой паузы после вашей речи (1,2–4,0 с). Если обрывает фразы, увеличьте до 3 секунд.|||Jarvis waits for this pause after your speech (1.2–4.0 s). If phrases are cut off, increase it to 3 seconds.|||Jarvis așteaptă această pauză după vorbire (1,2–4,0 s). Dacă frazele sunt întrerupte, mărește la 3 secunde.
Для румынского языка рекомендуется Medium, если хватает памяти. Модель загружается при первом использовании.|||Medium is recommended for Romanian if enough RAM is available. Downloads on first use.|||Medium este recomandat pentru română dacă există suficientă memorie RAM. Modelul se descarcă la prima utilizare.
Dmitri — Русский|||Dmitri — Russian|||Dmitri — Rusă
Mihai — Румынский|||Mihai — Romanian|||Mihai — Română
Lessac — Английский|||Lessac — English|||Lessac — Engleză
— Модель не выбрана —|||— No model selected —|||— Niciun model selectat —
Модель не выбрана|||No model selected|||Niciun model selectat
внешняя модель|||external model|||model extern
Выберите модель GGUF|||Choose a GGUF model|||Alege un model GGUF
Модели GGUF (*.gguf)|||GGUF models (*.gguf)|||Modele GGUF (*.gguf)
Модель выбрана. Локальный движок подготавливается автоматически.|||Model selected. The local engine is prepared automatically.|||Model selectat. Motorul local se pregătește automat.
Изменения автоматически сохраняются в config.json. При смене микрофона распознавание перезапускается.|||Changes are saved automatically. Changing the microphone restarts speech recognition.|||Modificările se salvează automat. Schimbarea microfonului repornește recunoașterea vocală.
Ключ сохраняется после завершения ввода. Нажмите «Проверить ключ» для проверки.|||The key is saved after editing finishes. Select “Test key” to verify it.|||Cheia se salvează după terminarea editării. Apasă „Verifică cheia” pentru verificare.
Цвет темы, фон, прозрачность и язык. Изменения видны сразу.|||Theme color, background, transparency and language. Changes appear immediately.|||Culoarea temei, fundalul, transparența și limba. Modificările se văd imediat.
Цвет фона|||Background color|||Culoarea fundalului
Подложка окна под содержимым.|||Window background behind the content.|||Fundalul ferestrei din spatele conținutului.
По теме|||Match theme|||După temă
Свой цвет|||Custom color|||Culoare personalizată
Другой цвет|||Another color|||Altă culoare
Цвет в формате #RRGGBB|||Color in #RRGGBB format|||Culoare în format #RRGGBB
Выберите цвет|||Choose a color|||Alege o culoare
Сбросить оформление|||Reset appearance|||Resetează aspectul
Пурпурный|||Purple|||Purpuriu
Оранжевый|||Orange|||Portocaliu
Красный|||Red|||Roșu
Белый|||White|||Alb
Блокнот|||Notepad|||Notepad
Калькулятор|||Calculator|||Calculator
Проводник|||File Explorer|||Explorator de fișiere
Проводник Windows|||Windows File Explorer|||Explorator de fișiere Windows
Обзор…|||Browse…|||Răsfoiește…
Название кнопки или объекта||1 (1–10 кликов)|||Button or object name||1 (1–10 clicks)|||Numele butonului sau obiectului||1 (1–10 clicuri)
Тема статьи||пользователь Discord|||Article topic||Discord user|||Subiectul articolului||utilizator Discord
Точное имя пользователя Discord|||Exact Discord username|||Numele exact al utilizatorului Discord
Отчёт.docx|||Report.docx|||Raport.docx
Новый файл.txt|||New file.txt|||Fișier nou.txt
Новая папка|||New folder|||Dosar nou
Кнопки через UI Automation не обнаружены.|||No buttons detected through UI Automation.|||Nu s-au detectat butoane prin UI Automation.
Удалить команду «{title}»?|||Delete command “{title}”?|||Ștergi comanda „{title}”?
Модель не выбрана или файл не найден. Поместите файл .gguf в папку models.|||No model selected or model file missing. Place a .gguf in models/.|||Nu este selectat un model sau fișierul lipsește. Pune un fișier .gguf în dosarul models/.
Файл GGUF повреждён или загружен не полностью. Скачайте или скопируйте его заново.|||GGUF file is invalid or incomplete. Download/copy it again.|||Fișierul GGUF este invalid sau incomplet. Descarcă-l sau copiază-l din nou.
Локальный движок ИИ подготавливается автоматически. Обновите список моделей после завершения.|||The local AI engine is being prepared automatically. Refresh models after setup.|||Motorul AI local se pregătește automat. Actualizează lista modelelor după terminare.
Локальный движок ИИ подготавливается автоматически при запуске и обновлении. Если он недоступен, проверьте logs/local_ai_install.log и повторите Update.bat с интернетом.|||The local AI engine is prepared automatically at startup/update. If unavailable, check logs/local_ai_install.log and retry Update.bat online.|||Motorul AI local se pregătește automat la pornire și actualizare. Dacă este indisponibil, verifică logs/local_ai_install.log și repetă Update.bat cu internet.
GGUF найден, локальный движок установлен. Загрузка модели зависит от свободной памяти.|||GGUF found and local backend installed. Actual load depends on available RAM.|||Modelul GGUF a fost găsit și motorul local este instalat. Încărcarea depinde de memoria RAM disponibilă.
Движок локального ИИ подготавливается…|||Preparing the local AI engine…|||Se pregătește motorul AI local…
Движок локального ИИ готов.|||Local AI engine ready.|||Motorul AI local este pregătit.
Движок локального ИИ пока недоступен. Подключитесь к интернету и повторите Update.bat.|||The local AI engine is unavailable. Connect to the internet and run Update.bat again.|||Motorul AI local este indisponibil. Conectează-te la internet și rulează din nou Update.bat.
Движок локального ИИ подготавливается автоматически при запуске и обновлении.|||The local AI engine is prepared automatically at startup and update.|||Motorul AI local se pregătește automat la pornire și actualizare.
Выбранный голос Piper загружается при первом использовании.|||The selected Piper voice downloads on first use.|||Vocea Piper selectată se descarcă la prima utilizare.
Для голоса Windows нужен установленный языковой пакет. Piper работает локально после загрузки голоса.|||Windows voices require an installed language pack. Piper works locally after downloading the voice.|||Vocile Windows necesită un pachet de limbă instalat. Piper funcționează local după descărcarea vocii.
+ Клавиша|||+ Key|||+ Tastă
+ По расписанию|||+ Schedule|||+ Programare
+ По событию|||+ Event|||+ Eveniment
+ Слово|||+ Word|||+ Cuvânt
+ Фраза|||+ Phrase|||+ Frază
В команде может быть не более 8 действий.|||A command can contain at most 8 actions.|||O comandă poate conține cel mult 8 acțiuni.
Введите фразу для проверки.|||Enter a phrase to test.|||Introdu o frază pentru verificare.
Введите фразу…|||Enter a phrase…|||Introdu o frază…
Время|||Time|||Ora
Вс|||Sun|||Du
Вт|||Tue|||Ma
Голос, горячие клавиши, расписание и события работают, пока Jarvis запущен.|||Voice, hotkeys, schedules and events work while Jarvis is running.|||Vocea, tastele rapide, programările și evenimentele funcționează cât timp Jarvis rulează.
Голосовой запуск выключен.|||Voice activation is off.|||Activarea vocală este oprită.
Голосом|||By voice|||Prin voce
Готово к запуску|||Ready to run|||Gata de executare
Дата|||Date|||Data
Действие|||Action|||Acțiune
Действия добавлены. Проверьте их перед сохранением.|||Actions added. Review them before saving.|||Acțiunile au fost adăugate. Verifică-le înainte de salvare.
Действия с ИИ|||Actions with AI|||Acțiuni cu AI
Действия: {count}|||Actions: {count}|||Acțiuni: {count}
Дни|||Days|||Zile
Добавьте действие|||Add an action|||Adaugă o acțiune
Добавьте действие, запишите шаги или опишите задачу ИИ.|||Add an action, record steps or describe the task to AI.|||Adaugă o acțiune, înregistrează pașii sau descrie sarcina pentru AI.
Добавьте название|||Add a name|||Adaugă un nume
Добавьте фразу|||Add a phrase|||Adaugă o frază
Дополнительно|||Advanced|||Opțiuni avansate
Дополнительное подтверждение всей команды. Подтверждения опасных действий сохраняются.|||Request an extra confirmation for the whole command. Risky actions still require their own confirmation.|||Solicită o confirmare suplimentară pentru întreaga comandă. Acțiunile riscante necesită în continuare confirmarea lor.
Ежедневно|||Daily|||Zilnic
Записать|||Record|||Înregistrează
Запись завершена. Проверьте действия перед сохранением.|||Recording finished. Review the actions before saving.|||Înregistrarea s-a încheiat. Verifică acțiunile înainte de salvare.
Запись: выполните действия в другом приложении и остановите запись здесь. Текст не записывается.|||Recording: perform actions in another app, then stop recording here. Text is not recorded.|||Înregistrare: execută acțiunile în altă aplicație, apoi oprește înregistrarea aici. Textul nu este înregistrat.
ИИ не предложил допустимых действий. Уточните задачу.|||AI did not suggest valid actions. Clarify the task.|||AI nu a propus acțiuni valide. Clarifică sarcina.
ИИ подбирает действия…|||AI is choosing actions…|||AI alege acțiunile…
Изменения ещё не сохранены.|||Changes have not been saved yet.|||Modificările nu au fost salvate încă.
Любая из этих фраз запускает команду. Можно добавить несколько вариантов.|||Any of these phrases starts the command. You can add several variants.|||Oricare dintre aceste fraze pornește comanda. Poți adăuga mai multe variante.
Можно добавить|||Optional words|||Cuvinte opționale
Назад|||Back|||Înapoi
Например: Начать рабочий день|||For example: Start the workday|||De exemplu: Începe ziua de lucru
Например: пожалуйста|||For example: please|||De exemplu: te rog
Необязательные слова в начале или конце фразы, например «пожалуйста».|||Optional words at the start or end of a phrase, such as “please”.|||Cuvinte opționale la începutul sau sfârșitul frazei, precum „te rog”.
Один раз|||Once|||O singură dată
Опишите, что должна сделать команда:|||Describe what the command should do:|||Descrie ce trebuie să facă comanda:
Остановить запись|||Stop recording|||Oprește înregistrarea
Пн|||Mon|||Lu
По дням недели|||On selected weekdays|||În zilele selectate
По расписанию|||On a schedule|||La ora programată
По событию|||On an event|||La un eveniment
Повтор|||Repeat|||Repetare
При запуске приложения|||When the app starts|||La pornirea aplicației
При подключении наушников|||When headphones connect|||La conectarea căștilor
Проверка команды|||Command check|||Verificarea comenzii
Проверка фразы не выполняет действия.|||Testing a phrase does not run actions.|||Verificarea frazei nu execută acțiuni.
Проверьте настройки запуска|||Check the trigger settings|||Verifică setările de pornire
Проверьте фразу перед сохранением.|||Test the phrase before saving.|||Verifică fraza înainte de salvare.
Пт|||Fri|||Vi
Разрешить выполнять эту команду в цепочке с другими командами.|||Allow this command to run in a chain with other commands.|||Permite executarea acestei comenzi într-un șir cu alte comenzi.
С ИИ|||With AI|||Cu AI
Сб|||Sat|||Sâ
Связка с другими командами|||Chain with other commands|||Înlănțuire cu alte comenzi
Сочетание клавиш|||Keyboard shortcut|||Combinație de taste
Спрашивать перед выполнением|||Ask before running|||Cere confirmare înainte de executare
Ср|||Wed|||Mi
Фраза не подходит|||Phrase does not match|||Fraza nu corespunde
Фраза подходит|||Phrase matches|||Fraza corespunde
Фразы|||Phrases|||Fraze
Фразы: {count}|||Phrases: {count}|||Fraze: {count}
Чт|||Thu|||Jo
Что вы скажете Jarvis?|||What will you say to Jarvis?|||Ce îi vei spune lui Jarvis?
Что сказать|||What to say|||Ce să spui
Включена|||Enabled|||Activată
Выключена|||Disabled|||Dezactivată
Готовые команды|||Built-in commands|||Comenzi predefinite
Мои/выученные|||My / learned commands|||Comenzile mele / învățate
Недопустимая команда:|||Invalid command:|||Comandă nevalidă:
Не удалось включить горячую клавишу:|||Could not enable the keyboard shortcut:|||Nu am putut activa combinația de taste:
Ошибка проверки запуска команд:|||Command trigger check failed:|||Verificarea pornirii comenzilor a eșuat:
Настройте облачный AI в настройках.|||Configure cloud AI in Settings.|||Configurează AI cloud în setări.
Запустить команду:|||Run command:|||Execută comanda:
Команда отменена.|||Command cancelled.|||Comanda a fost anulată.
Добавить фотографии и файлы|||Add photos and files|||Adaugă fotografii și fișiere
Читаю прикреплённые файлы…|||Reading attached files…|||Se citesc fișierele atașate…
Очередь заполнена. Подождите завершения команды.|||The queue is full. Wait for the current command to finish.|||Coada este plină. Așteaptă terminarea comenzii curente.
Не удалось прочитать прикреплённые файлы.|||Could not read the attached files.|||Nu am putut citi fișierele atașate.
Ошибка сохранения config.json.|||Could not save config.json.|||Nu am putut salva config.json.
Дождитесь загрузки файлов.|||Wait for the files to finish loading.|||Așteaptă terminarea încărcării fișierelor.
Опиши прикреплённые файлы.|||Describe the attached files.|||Descrie fișierele atașate.
Обработка файлов отменена.|||File processing cancelled.|||Procesarea fișierelor a fost anulată.
Все файлы|||All files|||Toate fișierele
Изменения сохранены. Исходная копия сохранена в резервной папке.|||Changes saved. The original was kept in the backup folder.|||Modificările au fost salvate. Originalul a fost păstrat în dosarul de rezervă.
Для этой команды отключена связка с другими командами.|||Chaining with other commands is disabled for this command.|||Înlănțuirea cu alte comenzi este dezactivată pentru această comandă.
Фотографии и документы|||Photos and documents|||Fotografii și documente
Просмотреть изменения:|||Review changes:|||Verifică modificările:
Копия сохранена:|||Copy saved:|||Copia a fost salvată:
Достигнут предел действий записи.|||The recording action limit has been reached.|||A fost atinsă limita de acțiuni înregistrate.
Запись действий доступна в Windows.|||Action recording is available on Windows.|||Înregistrarea acțiunilor este disponibilă în Windows.
Не удалось запустить запись действий.|||Could not start recording actions.|||Nu am putut porni înregistrarea acțiunilor.
Записывать игровые клавиши (буквы и цифры)|||Record game keys (letters and digits)|||Înregistrează tastele de joc (litere și cifre)
Записывает буквы и цифры только в Dota 2, Counter-Strike 2, War Thunder и Undertale.|||Records letters and digits only in Dota 2, Counter-Strike 2, War Thunder and Undertale.|||Înregistrează litere și cifre numai în Dota 2, Counter-Strike 2, War Thunder și Undertale.
Запись: выполните действия в другом приложении. Esc или кнопка записи остановит запись.|||Recording: perform actions in another app. Press Esc or the record button to stop.|||Înregistrare: execută acțiunile în altă aplicație. Apasă Esc sau butonul de înregistrare pentru oprire.
Отменить чтение|||Cancel reading|||Anulează citirea
Некорректное сочетание клавиш.|||Invalid keyboard shortcut.|||Combinație de taste nevalidă.
Укажите букву, цифру или F1–F12 с модификаторами.|||Choose a letter, digit or F1–F12 with modifier keys.|||Alege o literă, o cifră sau F1–F12 cu taste modificatoare.
Для буквы или цифры добавьте Ctrl, Alt, Shift или Win.|||Add Ctrl, Alt, Shift or Win to a letter or digit.|||Adaugă Ctrl, Alt, Shift sau Win la o literă ori cifră.
Это системное сочетание нельзя назначить команде.|||This system shortcut cannot be assigned to a command.|||Această combinație de sistem nu poate fi atribuită unei comenzi.
Некорректное расписание.|||Invalid schedule.|||Programare nevalidă.
Время запуска должно быть в формате ЧЧ:ММ.|||The start time must use HH:MM format.|||Ora de pornire trebuie să aibă formatul OO:MM.
Выберите дату запуска.|||Choose a start date.|||Alege data de pornire.
Выберите корректную дату запуска.|||Choose a valid start date.|||Alege o dată de pornire validă.
Выберите хотя бы один день недели.|||Choose at least one weekday.|||Alege cel puțin o zi a săptămânii.
Некорректное событие.|||Invalid event.|||Eveniment nevalid.
Выберите поддерживаемое приложение или подключение наушников.|||Choose a supported app or headphone connection.|||Alege o aplicație acceptată sau conectarea căștilor.
Глобальные сочетания клавиш доступны в Windows.|||Global keyboard shortcuts are available on Windows.|||Combinațiile globale de taste sunt disponibile în Windows.
Это сочетание уже назначено другой команде.|||This shortcut is already assigned to another command.|||Această combinație este deja atribuită altei comenzi.
Файл команд был повреждён. Его копия сохранена:|||The commands file was damaged. A copy of it is kept:|||Fișierul comenzilor era deteriorat. O copie a lui e păstrată:
Файл команд не удалось прочитать — новые команды не сохранятся, пока он занят. Перезапустите Jarvis.|||The commands file could not be read — new commands will not be saved while it is locked. Restart Jarvis.|||Fișierul comenzilor nu a putut fi citit — comenzile noi nu se salvează cât e blocat. Repornește Jarvis.
Windows не удалось зарегистрировать сочетание. Возможно, оно уже используется.|||Windows could not register the shortcut. It may already be in use.|||Windows nu a putut înregistra combinația. Este posibil să fie deja folosită.
Некорректный параметр команды.|||Invalid command parameter.|||Parametru de comandă nevalid.
Некорректный список необязательных слов.|||Invalid optional word list.|||Listă nevalidă de cuvinte opționale.
Некорректное необязательное слово.|||Invalid optional word.|||Cuvânt opțional nevalid.
Запись поддерживает от 1 до 8 действий.|||Recording supports 1 to 8 actions.|||Înregistrarea acceptă între 1 și 8 acțiuni.
Управление Discord|||Manage Discord|||Control Discord
Голос и звонки|||Voice and calls|||Voce și apeluri
Серверы и каналы|||Servers and channels|||Servere și canale
Сообщения и чат|||Messages and chat|||Mesaje și chat
Приложение и навигация|||App and navigation|||Aplicație și navigare
Включить микрофон|||Unmute the microphone|||Pornește microfonul
Выключить звук (наушники)|||Deafen (headphones off)|||Oprește sunetul (căștile)
Включить звук (наушники)|||Undeafen (headphones on)|||Pornește sunetul (căștile)
Принять звонок|||Answer the call|||Răspunde la apel
Отклонить звонок|||Decline the call|||Respinge apelul
Перейти к текущему звонку|||Jump to the current call|||Treci la apelul curent
Следующий непрочитанный канал|||Next unread channel|||Următorul canal necitit
Предыдущий непрочитанный канал|||Previous unread channel|||Canalul necitit anterior
Следующий сервер|||Next server|||Serverul următor
Предыдущий сервер|||Previous server|||Serverul anterior
Следующий канал|||Next channel|||Canalul următor
Предыдущий канал|||Previous channel|||Canalul anterior
Отметить канал прочитанным|||Mark the channel read|||Marchează canalul ca citit
Отметить сервер прочитанным|||Mark the server read|||Marchează serverul ca citit
Личные сообщения|||Direct messages|||Mesaje directe
Вперёд|||Forward|||Înainte
Быстрый переход|||Quick switcher|||Comutare rapidă
Поиск по сообщениям|||Search messages|||Caută în mesaje
Закреплённые сообщения|||Pinned messages|||Mesaje fixate
Входящие и упоминания|||Inbox and mentions|||Mențiuni
Список участников|||Member list|||Lista de membri
Эмодзи|||Emoji|||Emoji
Стикеры|||Stickers|||Stickere
Загрузить файл|||Upload a file|||Încarcă un fișier
Звуковая панель|||Soundboard|||Soundboard
Скопировать ссылку на канал|||Copy the channel link|||Copiază linkul canalului
Создать группу|||Create a group|||Creează un grup
Пролистать чат вверх|||Scroll the chat up|||Derulează chatul în sus
Пролистать чат вниз|||Scroll the chat down|||Derulează chatul în jos
Настройки Discord|||Discord settings|||Setările Discord
Горячие клавиши Discord|||Discord shortcuts|||Scurtăturile Discord
Перевожу…|||Translating…|||Traduc…
Расширение не смогло выполнить запрос: |||An extension could not handle the request: |||O extensie nu a putut executa cererea: 
Ключи API не изменены.|||API keys were not changed.|||Cheile API nu au fost schimbate.
config.json был повреждён — настройки сброшены, копия сохранена: |||config.json was damaged — settings were reset, a copy was kept: |||config.json era deteriorat — setările au fost resetate, copia a fost păstrată: 
В config.json были неверные значения — они заменены значениями по умолчанию: |||config.json had wrong values — they were replaced by the defaults: |||config.json avea valori greșite — au fost înlocuite cu valorile implicite: 
Не удалось вернуть прежний ключ API — проверьте ключи в настройках.|||Could not put the previous API key back — check the keys in Settings.|||Nu am putut pune la loc cheia API anterioară — verifică cheile în Setări.
Одинаковая фраза|||Same phrase|||Aceeași frază
Эту же фразу уже использует другая команда; сработает только одна из них. Измените фразу:|||Another command already uses this phrase; only one of them will run. Change the phrase:|||Altă comandă folosește deja această frază; va rula doar una dintre ele. Schimbă fraza:
мс|||ms|||ms
раз|||times|||ori
+ Добавить слово|||+ Add word|||+ Adaugă cuvânt
+ Добавить фразу|||+ Add phrase|||+ Adaugă frază
+ клавиша|||+ key|||+ tastă
+ по расписанию|||+ on schedule|||+ după program
+ по событию|||+ on event|||+ la eveniment
Dota 2, Counter-Strike 2, War Thunder|||Dota 2, Counter-Strike 2, War Thunder|||Dota 2, Counter-Strike 2, War Thunder
Jarvis называет текущее время|||Jarvis says the current time|||Jarvis spune ora curentă
Jarvis спросит подтверждение при каждом запуске. Несохранённые данные будут потеряны.|||Jarvis asks for confirmation every time. Unsaved work will be lost.|||Jarvis cere confirmare de fiecare dată. Datele nesalvate se pierd.
Telegram, Discord, Steam, браузеры, Блокнот и другие|||Telegram, Discord, Steam, browsers, Notepad and more|||Telegram, Discord, Steam, browsere, Notepad și altele
Wikipedia → поиск @пользователя в Discord → черновик → подтверждение отправки|||Wikipedia → find the @user in Discord → draft → confirm sending|||Wikipedia → caută @utilizatorul în Discord → ciornă → confirmă trimiterea
Wikipedia → три подтверждённых предложения → Блокнот → копировать|||Wikipedia → three checked sentences → Notepad → copy|||Wikipedia → trei propoziții verificate → Notepad → copiere
X1,Y1, например 400,300|||X1,Y1, e.g. 400,300|||X1,Y1, de ex. 400,300
X2,Y2, например 900,300|||X2,Y2, e.g. 900,300|||X2,Y2, de ex. 900,300
Без фраз: запуск клавишей, по расписанию или событию|||No phrases: runs by key, schedule or event|||Fără fraze: pornește cu tastă, după program sau la eveniment
Безвозвратно удалить файлы из корзины только после явного подтверждения|||Permanently delete the Recycle Bin files, only after explicit confirmation|||Șterge definitiv fișierele din Coșul de reciclare, doar după confirmare
Блокирует Windows, вход снова по паролю|||Locks Windows; sign in again with your password|||Blochează Windows; intri din nou cu parola
Будит погасший экран|||Wakes a dark screen|||Trezește ecranul stins
Буквы, цифры, F1–F12 и стандартные клавиши|||Letters, digits, F1–F12 and standard keys|||Litere, cifre, F1–F12 și tastele obișnuite
Введите название команды|||Enter the command name|||Introdu numele comenzii
Ввести в поле|||Type into a field|||Scrie într-un câmp
Выберите файл|||Choose a file|||Alege un fișier
Выводит окно с этим названием на передний план|||Brings the window with this title to the front|||Aduce în față fereastra cu acest titlu
Выключить звук|||Mute the sound|||Oprește sunetul
Выключить компьютер|||Shut down the computer|||Închide computerul
Выполняет другую вашу команду как шаг этой|||Runs another of your commands as a step of this one|||Rulează altă comandă de-a ta ca pas al acesteia
Гасит экран, компьютер продолжает работать|||Turns the screen off; the computer keeps running|||Stinge ecranul; computerul merge mai departe
Дважды щёлкает по элементу с этой надписью|||Double-clicks the element with this caption|||Face dublu clic pe elementul cu această etichetă
Двойное нажатие по тексту|||Double-click on text|||Dublu clic pe text
Двойной щелчок левой кнопкой там, где курсор|||Double left click where the cursor is|||Dublu clic stânga acolo unde e cursorul
Делает звук Windows громче на заданный процент|||Makes Windows louder by the given percent|||Mărește volumul Windows cu procentul ales
Делает звук Windows тише на заданный процент|||Makes Windows quieter by the given percent|||Micșorează volumul Windows cu procentul ales
Держит левую кнопку нужное число секунд|||Holds the left button for the chosen seconds|||Ține butonul stâng apăsat câte secunde alegi
Держит правую кнопку нужное число секунд|||Holds the right button for the chosen seconds|||Ține butonul drept apăsat câte secunde alegi
Ждать исчезновения текста|||Wait for text to disappear|||Așteaptă să dispară textul
Ждать не дольше|||Wait at most|||Așteaptă cel mult
Ждать появления текста|||Wait for text to appear|||Așteaptă să apară textul
Ждёт 1–10 минут, окно Jarvis не зависает|||Waits 1–10 minutes; the Jarvis window stays responsive|||Așteaptă 1–10 minute; fereastra Jarvis nu se blochează
Ждёт, пока на экране появится элемент с этой надписью|||Waits until an element with this caption appears on screen|||Așteaptă să apară pe ecran un element cu această etichetă
Ждёт, пока пропадёт надпись, например «Загрузка…»|||Waits until a caption such as “Loading…” goes away|||Așteaptă să dispară o etichetă, de ex. „Se încarcă…”
Завершает работу Windows после подтверждения|||Shuts Windows down after confirmation|||Închide Windows după confirmare
Зажимает кнопку в одной точке и отпускает в другой|||Presses the button at one point and releases it at another|||Apasă butonul într-un punct și îl eliberează în altul
Закрывает все окна выбранной программы|||Closes every window of the chosen program|||Închide toate ferestrele programului ales
Закрывает только окно другой программы после подтверждения|||Closes only another program's window, after confirmation|||Închide doar fereastra altui program, după confirmare
Закрыть активное окно|||Close the active window|||Închide fereastra activă
Закрыть программу|||Close a program|||Închide un program
Запись|||Record|||Înregistrare
Запомнено окон: {count}|||Windows remembered: {count}|||Ferestre memorate: {count}
Запомнить окна сейчас|||Remember the windows now|||Memorează ferestrele acum
Запускает вашу команду в командной строке|||Runs your command in the Command Prompt|||Rulează comanda ta în Command Prompt
Запускает вашу команду или скрипт PowerShell|||Runs your PowerShell command or script|||Rulează comanda sau scriptul tău PowerShell
Запустить команду|||Run a command|||Rulează o comandă
Ищет программу по названию и запускает, путь знать не нужно|||Finds a program by name and starts it; no path needed|||Găsește un program după nume și îl pornește; nu trebuie calea
Какая команда сработает|||Which command will run|||Ce comandă va rula
Клик колесом|||Wheel click|||Clic pe rotiță
Команда|||Command|||Comandă
Короткая задержка между шагами|||A short delay between steps|||O pauză scurtă între pași
Крутит колесо вверх на нужное число щелчков|||Turns the wheel up by the chosen number of notches|||Rotește rotița în sus cu numărul ales de pași
Крутит колесо вниз на нужное число щелчков|||Turns the wheel down by the chosen number of notches|||Rotește rotița în jos cu numărul ales de pași
Куда|||To|||Până la
Меняет громкость одной программы, а не всей системы|||Changes the volume of one program, not the whole system|||Schimbă volumul unui singur program, nu al întregului sistem
Навести курсор на текст|||Hover over text|||Du cursorul pe text
Надпись|||Caption|||Etichetă
Надпись на кнопке, например «Сохранить»|||Caption on the button, e.g. “Save”|||Eticheta de pe buton, de ex. „Salvează”
Надпись элемента|||Element caption|||Eticheta elementului
Надпись, например «Загрузка»|||Caption, e.g. “Loading”|||Etichetă, de ex. „Se încarcă”
Нажать по тексту|||Click on text|||Clic pe text
Нажимает на колесо мыши|||Presses the mouse wheel|||Apasă rotița mouse-ului
Найти контакт по снимку, открыть и проверить заголовок чата|||Find the contact on a screenshot, open it and check the chat title|||Găsește contactul pe captură, deschide-l și verifică titlul chatului
Найти объект на снимке и нажать|||Find an object on a screenshot and click|||Găsește un obiect pe captură și dă clic
Найти факты и написать в Discord|||Find facts and write in Discord|||Găsește fapte și scrie în Discord
Найти человека в Discord и пересказать снимок|||Find a person in Discord and summarize the screenshot|||Găsește o persoană în Discord și rezumă captura
Напишите фразу вслух — покажем, откликнется ли эта команда.|||Type a phrase as you would say it — we will show whether this command answers.|||Scrie fraza cum ai spune-o — îți arătăm dacă răspunde această comandă.
Напишите фразу так, как скажете её вслух: Jarvis покажет, откликнется ли эта команда. Проверка ничего не выполняет.|||Type the phrase the way you will say it: Jarvis shows whether this command answers. The check runs nothing.|||Scrie fraza cum o vei spune: Jarvis arată dacă răspunde această comandă. Verificarea nu execută nimic.
Например Ctrl+C, Alt+Tab или Ctrl+Shift+Esc|||For example Ctrl+C, Alt+Tab or Ctrl+Shift+Esc|||De exemplu Ctrl+C, Alt+Tab sau Ctrl+Shift+Esc
Например: Telegram, Discord, Блокнот|||For example: Telegram, Discord, Notepad|||De exemplu: Telegram, Discord, Notepad
Например: открой телеграм|||For example: open telegram|||De exemplu: deschide telegram
Находит кнопку или пункт с этой надписью и нажимает|||Finds the button or item with this caption and clicks it|||Găsește butonul sau elementul cu această etichetă și dă clic
Находит поле по его подписи и печатает в него текст|||Finds a field by its caption and types text into it|||Găsește câmpul după eticheta lui și scrie textul în el
Нет действий|||No actions|||Nicio acțiune
Нет фраз — команду не сказать|||No phrases — it cannot be said|||Nicio frază — comanda nu poate fi rostită
Окна ещё не запомнены.|||No windows remembered yet.|||Încă nu sunt memorate ferestre.
Опускает курсор на заданное число пикселей|||Moves the cursor down by the given pixels|||Mută cursorul în jos cu numărul de pixeli ales
Открывает адрес сайта в браузере|||Opens the website address in the browser|||Deschide adresa site-ului în browser
Открывает выбранный на компьютере файл или приложение|||Opens a file or app chosen on this computer|||Deschide un fișier sau o aplicație aleasă de pe computer
Открывает меню элемента с этой надписью|||Opens the menu of the element with this caption|||Deschide meniul elementului cu această etichetă
Открывает системную корзину через Проводник|||Opens the Recycle Bin in Explorer|||Deschide Coșul de reciclare în Explorer
Открыть Discord → два локальных снимка → подтверждённый пользователь → резюме|||Open Discord → two local screenshots → confirmed user → summary|||Deschide Discord → două capturi locale → utilizator confirmat → rezumat
Открыть контакт Discord|||Open a Discord contact|||Deschide un contact Discord
Открыть корзину Windows|||Open the Recycle Bin|||Deschide Coșul de reciclare
Открыть приложение из списка|||Open an app from the list|||Deschide o aplicație din listă
Открыть программу|||Open a program|||Deschide un program
Откуда|||From|||De la
Отменить таймер сна|||Cancel the sleep timer|||Anulează temporizatorul de somn
Очистить корзину Windows|||Empty the Recycle Bin|||Golește Coșul de reciclare
Пауза в миллисекундах|||Pause in milliseconds|||Pauză în milisecunde
Перевести в сон|||Put to sleep|||Trece în somn
Перезагрузить компьютер|||Restart the computer|||Repornește computerul
Перезапускает Windows после подтверждения|||Restarts Windows after confirmation|||Repornește Windows după confirmare
Переключиться на окно|||Switch to a window|||Comută la o fereastră
Переместить курсор в координаты|||Move the cursor to coordinates|||Mută cursorul la coordonate
Перетащить из точки в точку|||Drag from point to point|||Trage dintr-un punct în altul
Перетащить от текущей точки|||Drag from the current point|||Trage din punctul curent
Печатает текст в активном окне|||Types text in the active window|||Scrie textul în fereastra activă
Плюс — вверх, минус — вниз|||Plus — up, minus — down|||Plus — în sus, minus — în jos
Повторяет правый щелчок 2–20 раз|||Repeats the right click 2–20 times|||Repetă clicul dreapta de 2–20 de ori
Подготовить Discord DM|||Prepare a Discord DM|||Pregătește un mesaj Discord
Поднимает курсор на заданное число пикселей|||Moves the cursor up by the given pixels|||Mută cursorul în sus cu numărul de pixeli ales
Подпись поля, например «Поиск»|||Field caption, e.g. “Search”|||Eticheta câmpului, de ex. „Căutare”
Подтверждает ввод в активном окне|||Confirms input in the active window|||Confirmă introducerea în fereastra activă
Пока нет ни одного действия|||No actions yet|||Încă nu există nicio acțiune
Поле|||Field|||Câmp
Поставить на паузу|||Pause playback|||Pune pe pauză
Правый клик несколько раз|||Right click several times|||Clic dreapta de mai multe ori
Правый клик по тексту|||Right click on text|||Clic dreapta pe text
Проверить адресата и черновик, затем спросить разрешение на отправку|||Check the recipient and the draft, then ask before sending|||Verifică destinatarul și ciorna, apoi cere voie la trimitere
Проигрывает выбранный файл MP3|||Plays the chosen MP3 file|||Redă fișierul MP3 ales
Проигрывает выбранный файл WAV|||Plays the chosen WAV file|||Redă fișierul WAV ales
Прокрутить вверх|||Scroll up|||Derulează în sus
Прокрутить вниз|||Scroll down|||Derulează în jos
Прокрутить колесо|||Turn the wheel|||Rotește rotița
Прячет окно Jarvis в область уведомлений|||Hides the Jarvis window in the notification area|||Ascunde fereastra Jarvis în zona de notificări
Работает на этом компьютере: Jarvis ищет надпись среди кнопок и полей открытых программ (сначала в окне впереди). Снимки никуда не отправляются.|||Works on this computer: Jarvis looks for the caption among the buttons and fields of open programs (the front window first). No screenshots are sent anywhere.|||Funcționează pe acest computer: Jarvis caută eticheta printre butoanele și câmpurile programelor deschise (întâi în fereastra din față). Nu se trimite nicio captură.
Размеры экранов|||Screen sizes|||Dimensiunile ecranelor
Раскладка|||Layout|||Aranjare
Расставить окна|||Arrange windows|||Aranjează ferestrele
Расставьте окна как нужно, затем нажмите «Запомнить окна сейчас».|||Place the windows as you want, then press “Remember the windows now”.|||Așază ferestrele cum vrei, apoi apasă „Memorează ferestrele acum”.
Реальные координаты и размеры виртуального рабочего стола|||Real coordinates and sizes of the virtual desktop|||Coordonatele și dimensiunile reale ale desktopului virtual
С AI|||With AI|||Cu AI
Сдвигает курсор влево на заданное число пикселей|||Moves the cursor left by the given pixels|||Mută cursorul la stânga cu numărul de pixeli ales
Сдвигает курсор вправо на заданное число пикселей|||Moves the cursor right by the given pixels|||Mută cursorul la dreapta cu numărul de pixeli ales
Сдвигает курсор на X,Y от его места|||Moves the cursor by X,Y from where it is|||Mută cursorul cu X,Y față de locul lui
Сдвинуть курсор|||Move the cursor by|||Deplasează cursorul
Сдвинуть курсор вверх|||Move the cursor up|||Mută cursorul în sus
Сдвинуть курсор влево|||Move the cursor left|||Mută cursorul la stânga
Сдвинуть курсор вниз|||Move the cursor down|||Mută cursorul în jos
Сдвинуть курсор вправо|||Move the cursor right|||Mută cursorul la dreapta
Сказать время|||Say the time|||Spune ora
Смещение X,Y, например 200,-50|||Offset X,Y, e.g. 200,-50|||Deplasare X,Y, de ex. 200,-50
Сначала сохраните хотя бы одну другую команду.|||Save at least one other command first.|||Salvează întâi cel puțin încă o comandă.
Снимает таймер сна, если он запущен|||Stops the sleep timer if one is running|||Oprește temporizatorul de somn, dacă rulează
Снимок окна, облачное зрение и 1–10 кликов после подтверждения|||A window screenshot, cloud vision and 1–10 clicks after confirmation|||Captura ferestrei, viziune în cloud și 1–10 clicuri după confirmare
Сохранить|||Save|||Salvează
Сохраняет документ в активном окне|||Saves the document in the active window|||Salvează documentul din fereastra activă
Ставит громкость Windows на точное значение|||Sets the Windows volume to an exact value|||Setează volumul Windows la o valoare exactă
Ставит курсор в точку X,Y на экране|||Puts the cursor at point X,Y on the screen|||Pune cursorul în punctul X,Y de pe ecran
Ставит курсор на элемент — для подсказок и меню|||Puts the cursor on the element — for tooltips and menus|||Pune cursorul pe element — pentru indicii și meniuri
Ставит окна по запомненной раскладке и открывает недостающие программы|||Puts the windows back as remembered and opens the missing programs|||Pune ferestrele la locul memorat și deschide programele care lipsesc
Таймер сна|||Sleep timer|||Temporizator de somn
Текст|||Text|||Text
Тема для трёх фактов|||Topic for three facts|||Tema pentru trei fapte
Три факта в Блокнот|||Three facts into Notepad|||Trei fapte în Notepad
Тянет от места курсора на заданное смещение|||Drags from the cursor by the given offset|||Trage de la cursor cu deplasarea aleasă
Установить громкость|||Set the volume|||Setează volumul
Усыпляет компьютер, открытые программы сохраняются|||Puts the computer to sleep; open programs are kept|||Pune computerul în somn; programele deschise rămân
Файл|||File|||Fișier
Часть названия окна, например «Telegram»|||Part of the window title, e.g. “Telegram”|||O parte din titlul ferestrei, de ex. „Telegram”
Через|||In|||Peste
Через заданное время ставит паузу, выключает звук, блокирует, усыпляет или выключает ПК|||After the chosen time pauses, mutes, locks, sleeps or shuts down the PC|||După timpul ales pune pauză, oprește sunetul, blochează, adoarme sau închide PC-ul
Читает текст голосом Jarvis|||Reads the text in the Jarvis voice|||Citește textul cu vocea Jarvis
Читает текст женским голосом Windows|||Reads the text in a female Windows voice|||Citește textul cu o voce feminină Windows
Что ввести|||What to type|||Ce să scrie
Что сделать|||What to do|||Ce să facă
Щелчок левой кнопкой там, где курсор|||Left click where the cursor is|||Clic stânga acolo unde e cursorul
Щелчок правой кнопкой, обычно открывает меню|||Right click; usually opens a menu|||Clic dreapta; de obicei deschide un meniu
Экран|||Screen|||Ecran
включено: {items}|||on: {items}|||activ: {items}
голосом|||by voice|||prin voce
меняет систему|||changes the system|||schimbă sistemul
новая команда|||new command|||comandă nouă
пользователь Discord||текст сообщения|||Discord user||message text|||utilizator Discord||textul mesajului
связка|||chaining|||înlănțuire
+ Действие|||+ Action|||+ Acțiune
спрашивать|||ask first|||întreabă
Нажать клавишу или сочетание|||Press a key or shortcut|||Apasă o tastă sau o combinație
Нажать одну клавишу|||Press one key|||Apasă o tastă
Последовательность клавиш|||Key sequence|||Secvență de taste
По очереди нажимает 2–24 буквы или цифры, например Q,W,E,R,D|||Presses 2–24 letters or digits one after another, e.g. Q,W,E,R,D|||Apasă pe rând 2–24 litere sau cifre, de ex. Q,W,E,R,D
Зажать левую кнопку|||Hold the left button|||Ține apăsat butonul stâng
Зажать правую кнопку|||Hold the right button|||Ține apăsat butonul drept
Левый клик|||Left click|||Clic stânga
Правый клик|||Right click|||Clic dreapta
Двойной клик|||Double click|||Dublu clic
Ищет на рабочем столе, в Документах или Загрузках и открывает через Windows|||Looks on the Desktop, in Documents or Downloads and opens it through Windows|||Caută pe Desktop, în Documente sau Descărcări și deschide prin Windows
Пауза в секундах|||Pause in seconds|||Pauză în secunde
Пауза в минутах|||Pause in minutes|||Pauză în minute
Ждёт 1–30 секунд до следующего действия|||Waits 1–30 seconds before the next action|||Așteaptă 1–30 de secunde până la următoarea acțiune
Свернуть Jarvis в трей|||Minimize Jarvis to the tray|||Minimizează Jarvis în tavă
Jarvis запустился|||Jarvis started|||Jarvis a pornit
Windows переключил звук на другое устройство.|||Windows switched the sound to another device.|||Windows a mutat sunetul pe alt dispozitiv.
Windows сообщает, что подключения к интернету нет.|||Windows reports there is no internet connection.|||Windows anunță că nu există conexiune la internet.
X Y, например 100 200|||X Y, e.g. 100 200|||X Y, de ex. 100 200
{date} в {time}|||{date} at {time}|||{date} la {time}
«Не чаще, чем раз в» — от 0 до 86400 секунд.|||“Not more often than once in” — 0 to 86400 seconds.|||„Nu mai des de o dată la” — între 0 și 86400 de secunde.
«Открой Telegram и сверни окна» — одной фразой|||“Open Telegram and minimize windows” — in one phrase|||„Deschide Telegram și minimizează ferestrele” — într-o singură frază
Активность|||Activity|||Activitate
Без ввода не меньше|||Without input for at least|||Fără activitate cel puțin
Без сохранения правки в карточке пропадут.|||Without saving, the changes on this card are lost.|||Fără salvare, modificările din această fișă se pierd.
Ближайший запуск: {date} в {time}|||Next run: {date} at {time}|||Următoarea rulare: {date} la {time}
Ближайший запуск: завтра в {time}|||Next run: tomorrow at {time}|||Următoarea rulare: mâine la {time}
Ближайший запуск: сегодня в {time}|||Next run: today at {time}|||Următoarea rulare: azi la {time}
Вы снова вошли в Windows после блокировки.|||You signed in to Windows again after it was locked.|||Ai intrat din nou în Windows după blocare.
Выберите программу.|||Choose a program.|||Alege un program.
Выберите событие из списка.|||Choose an event from the list.|||Alege un eveniment din listă.
Выберите файл…|||Choose a file…|||Alege un fișier…
Горячая клавиша|||Hotkey|||Tastă rapidă
Готово|||Done|||Gata
Для опасных команд: выключение, удаление|||For risky commands: shutting down, deleting|||Pentru comenzi riscante: oprire, ștergere
Если в это время Jarvis выключен, пропущенный запуск не выполняется — Jarvis только скажет о нём при следующем запуске.|||If Jarvis is off at that time, the missed run is not done — Jarvis only mentions it the next time it starts.|||Dacă Jarvis e oprit atunci, rularea pierdută nu se face — Jarvis doar o amintește la următoarea pornire.
Если событие повторится раньше, команда не запустится ещё раз.|||If the event happens again sooner, the command does not run again.|||Dacă evenimentul se repetă mai devreme, comanda nu mai rulează încă o dată.
Закрыта: |||Closed: |||Închis:
Запомнить окна|||Remember windows|||Memorează ferestrele
Запуск по расписанию|||Run on a schedule|||Rulare după program
Запуск по событию|||Run on an event|||Rulare la eveniment
Запущена: |||Started: |||Pornit:
Заряд батареи опустился ниже порога.|||The battery charge fell below the threshold.|||Bateria a scăzut sub prag.
Заряд упал ниже порога|||Battery fell below the threshold|||Bateria a scăzut sub prag
Каждые|||Every|||La fiecare
Каждые N минут|||Every N minutes|||La fiecare N minute
Каждый день|||Every day|||În fiecare zi
Клавиатурой и мышью никто не пользуется заданное время.|||Nobody has used the keyboard or mouse for the chosen time.|||Nimeni n-a folosit tastatura sau mouse-ul în timpul ales.
Команда выполнится сама, когда это случится на компьютере. Работает, пока запущен Jarvis.|||The command runs by itself when this happens on the computer. Works while Jarvis is running.|||Comanda rulează singură când se întâmplă asta pe computer. Funcționează cât timp rulează Jarvis.
Команда выполнится, когда выбранная программа закроется.|||The command runs when the chosen program closes.|||Comanda rulează când programul ales se închide.
Команда выполнится, когда выбранная программа откроется. Программы, которые уже работали, не считаются.|||The command runs when the chosen program opens. Programs that were already running do not count.|||Comanda rulează când programul ales se deschide. Programele care rulau deja nu se pun.
Команда запустится сама в нужное время, пока Jarvis работает.|||The command starts by itself at the right time while Jarvis is running.|||Comanda pornește singură la ora potrivită, cât timp rulează Jarvis.
Компьютер заблокирован|||Computer locked|||Computer blocat
Компьютер отключился от сети Wi-Fi.|||The computer disconnected from Wi-Fi.|||Computerul s-a deconectat de la Wi-Fi.
Компьютер подключился к сети Wi-Fi.|||The computer connected to Wi-Fi.|||Computerul s-a conectat la Wi-Fi.
Компьютер разблокирован|||Computer unlocked|||Computer deblocat
Кто-то снова взялся за клавиатуру или мышь после перерыва.|||Someone used the keyboard or mouse again after a break.|||Cineva a folosit din nou tastatura sau mouse-ul după o pauză.
Куда переместить курсор|||Where to move the cursor|||Unde să mute cursorul
Минуты без ввода — от 1 до 720.|||Minutes without input — 1 to 720.|||Minute fără activitate — între 1 și 720.
На этом компьютере нет батареи|||This computer has no battery|||Acest computer nu are baterie
Нажмите нужное сочетание — оно запустит команду из любой программы.|||Press the shortcut you want — it runs the command from any program.|||Apasă combinația dorită — va porni comanda din orice program.
Нажмите сочетание клавиш…|||Press a key combination…|||Apasă o combinație de taste…
Название программы или процесса, например chrome|||Program or process name, e.g. chrome|||Numele programului sau procesului, de ex. chrome
Например, вы отключили наушники или колонки.|||For example, you unplugged headphones or speakers.|||De exemplu, ai deconectat căștile sau boxele.
Например, вы подключили наушники или колонки.|||For example, you plugged in headphones or speakers.|||De exemplu, ai conectat căștile sau boxele.
Не сохранять|||Don't save|||Nu salva
Не чаще, чем раз в|||Not more often than once in|||Nu mai des de o dată la
Нет ввода (человек ушёл)|||No input (the person left)|||Fără activitate (omul a plecat)
Ноутбук отключили от зарядки.|||The laptop was unplugged from the charger.|||Laptopul a fost deconectat de la încărcător.
Ноутбук подключили к зарядке.|||The laptop was plugged into the charger.|||Laptopul a fost conectat la încărcător.
Один раз при каждом запуске Jarvis.|||Once every time Jarvis starts.|||O dată la fiecare pornire a lui Jarvis.
Отключили зарядку|||Charger unplugged|||Încărcător deconectat
Отключили устройство звука|||Sound device unplugged|||Dispozitiv audio deconectat
Отключились от Wi-Fi|||Disconnected from Wi-Fi|||Deconectat de la Wi-Fi
Перетащите, чтобы поменять порядок|||Drag to change the order|||Trage pentru a schimba ordinea
Питание|||Power|||Alimentare
По будням|||On weekdays|||În zilele lucrătoare
По дням|||On days|||În anumite zile
Подключение к интернету снова появилось.|||The internet connection is back.|||Conexiunea la internet a revenit.
Подключены наушники или гарнитура (по названию устройства).|||Headphones or a headset were connected (by the device name).|||S-au conectat căști sau o cască (după numele dispozitivului).
Подключили зарядку|||Charger plugged in|||Încărcător conectat
Подключили наушники|||Headphones plugged in|||Căști conectate
Подключили устройство звука|||Sound device plugged in|||Dispozitiv audio conectat
Подключились к Wi-Fi|||Connected to Wi-Fi|||Conectat la Wi-Fi
Порог заряда|||Charge threshold|||Pragul bateriei
Порог заряда — от 1 до 99%.|||Charge threshold — 1 to 99%.|||Pragul bateriei — între 1 și 99%.
Появился интернет|||Internet is back|||Internetul a revenit
Программа закрылась|||A program closed|||Un program s-a închis
Программа запустилась|||A program started|||Un program a pornit
Программы|||Programs|||Programe
Пропал интернет|||Internet lost|||Internetul a dispărut
Сеть|||Network|||Rețea
Сменилось устройство звука|||Sound device changed|||S-a schimbat dispozitivul audio
Сменить действие|||Change action|||Schimbă acțiunea
Событие|||Event|||Eveniment
Сохранить изменения?|||Save the changes?|||Salvezi modificările?
Сохранить новую команду?|||Save the new command?|||Salvezi comanda nouă?
Человек вернулся|||The person came back|||Omul s-a întors
Шаг {number}: {problem}|||Step {number}: {problem}|||Pasul {number}: {problem}
Щёлкните в нужном месте экрана · Esc — отмена|||Click the place on the screen · Esc — cancel|||Dă clic pe locul dorit de pe ecran · Esc — anulare
Экран Windows заблокирован (Win+L или сам).|||The Windows screen got locked (Win+L or by itself).|||Ecranul Windows s-a blocat (Win+L sau singur).
Это время уже прошло|||This time has already passed|||Ora aceasta a trecut deja
в|||at|||la
запущена|||running|||rulează
каждые {minutes} мин|||every {minutes} min|||la fiecare {minutes} min
каждый день в {time}|||every day at {time}|||în fiecare zi la {time}
куда X Y|||to X Y|||până la X Y
надпись, например «Загрузка»|||caption, e.g. “Loading”|||etichetă, de ex. „Se încarcă”
название программы (например: Telegram)|||program name (for example: Telegram)|||numele programului (de exemplu: Telegram)
откуда X Y|||from X Y|||de la X Y
по будням в {time}|||on weekdays at {time}|||în zilele lucrătoare la {time}
подпись поля|||field caption|||eticheta câmpului
сек.|||sec.|||sec.
часть названия окна|||part of the window title|||o parte din titlul ferestrei
что ввести|||what to type|||ce să scrie
Дата|||Date|||Data
Дни|||Days|||Zile
Время|||Time|||Ora
Один раз|||Once|||O dată
Нет ввода {minutes} мин|||No input {minutes} min|||Fără activitate {minutes} min
Заряд ниже {percent}%|||Battery below {percent}%|||Baterie sub {percent}%
Повторить|||Retry|||Reîncearcă
Прервать|||Abort|||Întrerupe
Пропустить|||Skip|||Sari peste
Крупное обновление|||Major update|||Actualizare majoră
Исправления и улучшения|||Fixes and improvements|||Corecturi și îmbunătățiri
Опубликовано|||Published|||Publicat
Ваша версия|||Your version|||Versiunea ta
Изменения Jarvis по версиям, самые новые сверху.|||Jarvis changes by version, the newest first.|||Schimbările Jarvis pe versiuni, cele mai noi primele.
Показать более ранние|||Show earlier ones|||Arată mai vechi
Список изменений не найден.|||The list of changes was not found.|||Lista de schimbări nu a fost găsită.
Окна и рабочий стол|||Windows and desktop|||Ferestre și desktop
Переключить окно|||Switch windows|||Comută între ferestre
Представление задач|||Task View|||Vizualizare activități
Прикрепить окно слева|||Snap window left|||Fixează fereastra la stânga
Прикрепить окно справа|||Snap window right|||Fixează fereastra la dreapta
Развернуть окно|||Maximize window|||Maximizează fereastra
Закрыть окно|||Close window|||Închide fereastra
Создать рабочий стол|||New virtual desktop|||Desktop virtual nou
Следующий рабочий стол|||Next virtual desktop|||Desktopul virtual următor
Предыдущий рабочий стол|||Previous virtual desktop|||Desktopul virtual anterior
Запуск и поиск|||Launch and search|||Lansare și căutare
Поиск Windows|||Windows Search|||Căutare Windows
Окно «Выполнить»|||Run dialog|||Fereastra Executare
Параметры Windows|||Windows Settings|||Setări Windows
Диспетчер задач|||Task Manager|||Manager de activități
Меню «Пуск»|||Start menu|||Meniul Start
Системное меню «Пуск»|||Quick Link menu|||Meniul de sistem Start
Центр уведомлений Windows|||Windows notifications|||Notificări Windows
Быстрые настройки Windows|||Windows Quick Settings|||Setări rapide Windows
Виджеты Windows|||Windows Widgets|||Widgeturi Windows
Клавиатура и ввод|||Keyboard and input|||Tastatură și introducere
Смена раскладки|||Switch keyboard layout|||Schimbă aranjamentul tastaturii
Голосовой ввод Windows|||Windows voice typing|||Tastare vocală Windows
Включить экранную лупу|||Open Magnifier|||Pornește Lupa
Выключить экранную лупу|||Close Magnifier|||Oprește Lupa
Экранный диктор Windows|||Windows Narrator|||Narator Windows
Снимки экрана и буфер обмена|||Screenshots and clipboard|||Capturi de ecran și clipboard
Снимок области экрана|||Capture screen region|||Capturează o zonă a ecranului
Снимок всего экрана|||Capture full screen|||Capturează întregul ecran
История буфера Windows|||Windows clipboard history|||Istoric clipboard Windows
Панель эмодзи Windows|||Windows emoji picker|||Panou emoji Windows
Вставить|||Paste|||Lipește
Вырезать|||Cut|||Decupează
Отменить правку|||Undo edit|||Anulează editarea
Повторить правку|||Redo edit|||Refă editarea
Выделить всё|||Select all|||Selectează tot
Звук и экран|||Sound and display|||Sunet și afișaj
Сделать громче|||Volume up|||Mărește volumul
Сделать тише|||Volume down|||Redu volumul
Громкость 50%|||Volume 50%|||Volum 50%
Проекция экрана|||Project display|||Proiecție ecran
Питание компьютера|||Power|||Alimentare
Заблокировать компьютер|||Lock computer|||Blochează calculatorul
Инструменты Jarvis|||Jarvis tools|||Instrumente Jarvis
Команда Windows|||Windows command|||Comandă Windows
Выполняет выбранную встроенную команду Windows|||Runs the selected built-in Windows command|||Execută comanda Windows încorporată aleasă
Неизвестная команда Windows.|||Unknown Windows command.|||Comandă Windows necunoscută.
Сначала выберите окно другой программы.|||Select a window from another app first.|||Selectează mai întâi fereastra altei aplicații.
Не удалось активировать целевое окно.|||Could not focus the target window.|||Fereastra vizată nu a putut fi activată.
Активное окно изменилось.|||The active window changed.|||Fereastra activă s-a schimbat.
Windows не приняла команду.|||Windows rejected the command.|||Windows a respins comanda.
Панель виджетов доступна в Windows 11.|||The Widgets panel requires Windows 11.|||Panoul de widgeturi este disponibil în Windows 11.
Команда передана Windows.|||Command sent to Windows.|||Comanda a fost trimisă către Windows.
Закрыть окно другой программы?|||Close the other app's window?|||Închizi fereastra celeilalte aplicații?
Звук выключен.|||Sound muted.|||Sunetul este oprit.
Это действие поддерживается только на Windows|||This action is supported on Windows only.|||Această acțiune este disponibilă doar pe Windows.
Управление Microsoft Office|||Microsoft Office|||Control Microsoft Office
Файлы Office|||Files|||Fișiere
Редактирование Office|||Editing|||Editare
Форматирование Word|||Formatting|||Formatare
Листы и данные|||Worksheets and data|||Foi și date
Слайды и показ|||Slides and slideshow|||Diapozitive și prezentare
Документы с AI|||Work with AI|||Lucru cu AI
Команда Microsoft Office|||Microsoft Office command|||Comandă Microsoft Office
Отправляет выбранное сочетание в окно Word, Excel или PowerPoint|||Sends a shortcut to the Word, Excel or PowerPoint window|||Trimite o scurtătură către fereastra Word, Excel sau PowerPoint
Файл Office с AI|||Office file with AI|||Fișier Office cu AI
Готовит создание или правку файла Office в чате|||Starts drafting or editing an Office file in chat|||Pregătește crearea sau editarea unui fișier Office în chat
Неизвестная команда Microsoft Office.|||Unknown Office command.|||Comandă Office necunoscută.
Выберите окно нужного приложения Microsoft Office.|||Focus the correct Microsoft Office window.|||Selectează fereastra aplicației Microsoft Office potrivite.
Команда передана Microsoft Office.|||Command sent to Microsoft Office.|||Comanda a fost trimisă către Microsoft Office.
Откройте чат Jarvis на компьютере для работы с Office.|||Open the Jarvis chat on the PC to work with Office.|||Deschide chatul Jarvis pe calculator ca să lucrezi cu Office.
Создай документ Word на тему|||Create a Word document about|||Creează un document Word despre
Создай таблицу Excel на тему|||Create an Excel workbook about|||Creează un registru Excel despre
Создай презентацию PowerPoint на тему|||Create a PowerPoint presentation about|||Creează o prezentare PowerPoint despre
Выберите файл Office|||Choose an Office file|||Alege un fișier Office
Измени прикреплённый файл:|||Edit the attached file:|||Modifică fișierul atașat astfel:
Дополните запрос в чате и отправьте его.|||Complete your request in the chat and send it.|||Completează cererea în chat și trimite-o.
Готовлю черновик Office…|||Preparing an Office draft…|||Pregătesc o ciornă Office…
Просмотреть черновик:|||Review draft:|||Verifică ciorna:
Документ сохранён:|||Document saved:|||Document salvat:
Просмотр черновика Office|||Review Office draft|||Verifică ciorna Office
Проверьте черновик перед сохранением.|||Review the draft before saving.|||Verifică ciorna înainte de salvare.
Сохранить файл Office…|||Save Office file…|||Salvează fișierul Office…
Проверьте изменения и сохраните новую копию Office.|||Review the changes and save a new Office copy.|||Verifică modificările și salvează o copie Office nouă.
Создать документ Word с AI|||Draft a Word document with AI|||Redactează un document Word cu AI
Изменить прикреплённый документ Word|||Edit an attached Word document|||Editează un document Word atașat
Создать пустой документ|||New blank document|||Document gol nou
Microsoft Word · Создать пустой документ|||Microsoft Word · New blank document|||Microsoft Word · Document gol nou
Открыть документ|||Open document|||Deschide un document
Microsoft Word · Открыть документ|||Microsoft Word · Open document|||Microsoft Word · Deschide un document
Сохранить документ|||Save document|||Salvează documentul
Microsoft Word · Сохранить документ|||Microsoft Word · Save document|||Microsoft Word · Salvează documentul
Сохранить документ как|||Save document as|||Salvează documentul ca
Microsoft Word · Сохранить документ как|||Microsoft Word · Save document as|||Microsoft Word · Salvează documentul ca
Открыть параметры печати|||Open print settings|||Deschide opțiunile de imprimare
Microsoft Word · Открыть параметры печати|||Microsoft Word · Open print settings|||Microsoft Word · Deschide opțiunile de imprimare
Закрыть документ|||Close document|||Închide documentul
Microsoft Word · Закрыть документ|||Microsoft Word · Close document|||Microsoft Word · Închide documentul
Вставить разрыв страницы|||Insert page break|||Inserează un sfârșit de pagină
Microsoft Word · Вставить разрыв страницы|||Microsoft Word · Insert page break|||Microsoft Word · Inserează un sfârșit de pagină
Microsoft Word · Отменить правку|||Microsoft Word · Undo edit|||Microsoft Word · Anulează editarea
Microsoft Word · Повторить правку|||Microsoft Word · Redo edit|||Microsoft Word · Refă editarea
Microsoft Word · Копировать|||Microsoft Word · Copy|||Microsoft Word · Copiază
Microsoft Word · Вставить|||Microsoft Word · Paste|||Microsoft Word · Lipește
Microsoft Word · Вырезать|||Microsoft Word · Cut|||Microsoft Word · Decupează
Microsoft Word · Выделить всё|||Microsoft Word · Select all|||Microsoft Word · Selectează tot
Найти в документе|||Find in document|||Caută în document
Microsoft Word · Найти в документе|||Microsoft Word · Find in document|||Microsoft Word · Caută în document
Открыть поиск и замену|||Open find and replace|||Deschide căutarea și înlocuirea
Microsoft Word · Открыть поиск и замену|||Microsoft Word · Open find and replace|||Microsoft Word · Deschide căutarea și înlocuirea
Вставить гиперссылку|||Insert hyperlink|||Inserează un hyperlink
Microsoft Word · Вставить гиперссылку|||Microsoft Word · Insert hyperlink|||Microsoft Word · Inserează un hyperlink
Добавить комментарий|||Add comment|||Adaugă un comentariu
Microsoft Word · Добавить комментарий|||Microsoft Word · Add comment|||Microsoft Word · Adaugă un comentariu
Полужирный шрифт|||Bold|||Aldin
Microsoft Word · Полужирный шрифт|||Microsoft Word · Bold|||Microsoft Word · Aldin
Курсив|||Italic|||Cursiv
Microsoft Word · Курсив|||Microsoft Word · Italic|||Microsoft Word · Cursiv
Подчёркивание|||Underline|||Subliniază
Microsoft Word · Подчёркивание|||Microsoft Word · Underline|||Microsoft Word · Subliniază
Выровнять по центру|||Align center|||Centrează textul
Microsoft Word · Выровнять по центру|||Microsoft Word · Align center|||Microsoft Word · Centrează textul
Выровнять по левому краю|||Align left|||Aliniază la stânga
Microsoft Word · Выровнять по левому краю|||Microsoft Word · Align left|||Microsoft Word · Aliniază la stânga
Выровнять по правому краю|||Align right|||Aliniază la dreapta
Microsoft Word · Выровнять по правому краю|||Microsoft Word · Align right|||Microsoft Word · Aliniază la dreapta
Выровнять по ширине|||Justify text|||Justifică textul
Microsoft Word · Выровнять по ширине|||Microsoft Word · Justify text|||Microsoft Word · Justifică textul
Увеличить шрифт|||Increase font size|||Mărește fontul
Microsoft Word · Увеличить шрифт|||Microsoft Word · Increase font size|||Microsoft Word · Mărește fontul
Уменьшить шрифт|||Decrease font size|||Micșorează fontul
Microsoft Word · Уменьшить шрифт|||Microsoft Word · Decrease font size|||Microsoft Word · Micșorează fontul
Очистить формат символов|||Clear character formatting|||Șterge formatarea caracterelor
Microsoft Word · Очистить формат символов|||Microsoft Word · Clear character formatting|||Microsoft Word · Șterge formatarea caracterelor
Применить заголовок первого уровня|||Apply Heading 1|||Aplică Titlu 1
Microsoft Word · Применить заголовок первого уровня|||Microsoft Word · Apply Heading 1|||Microsoft Word · Aplică Titlu 1
Применить заголовок второго уровня|||Apply Heading 2|||Aplică Titlu 2
Microsoft Word · Применить заголовок второго уровня|||Microsoft Word · Apply Heading 2|||Microsoft Word · Aplică Titlu 2
Включить маркированный список|||Apply bullets|||Adaugă listă cu marcatori
Microsoft Word · Включить маркированный список|||Microsoft Word · Apply bullets|||Microsoft Word · Adaugă listă cu marcatori
Переключить запись исправлений|||Toggle Track Changes|||Comută Urmărire modificări
Microsoft Word · Переключить запись исправлений|||Microsoft Word · Toggle Track Changes|||Microsoft Word · Comută Urmărire modificări
Создать книгу Excel с AI|||Draft an Excel workbook with AI|||Creează un registru Excel cu AI
Изменить прикреплённую книгу Excel|||Edit an attached Excel workbook|||Editează un registru Excel atașat
Создать пустую книгу|||New blank workbook|||Registru gol nou
Microsoft Excel · Создать пустую книгу|||Microsoft Excel · New blank workbook|||Microsoft Excel · Registru gol nou
Открыть книгу Excel|||Open workbook|||Deschide un registru
Microsoft Excel · Открыть книгу Excel|||Microsoft Excel · Open workbook|||Microsoft Excel · Deschide un registru
Сохранить книгу|||Save workbook|||Salvează registrul
Microsoft Excel · Сохранить книгу|||Microsoft Excel · Save workbook|||Microsoft Excel · Salvează registrul
Сохранить книгу как|||Save workbook as|||Salvează registrul ca
Microsoft Excel · Сохранить книгу как|||Microsoft Excel · Save workbook as|||Microsoft Excel · Salvează registrul ca
Добавить лист Excel|||Add worksheet|||Adaugă o foaie
Microsoft Excel · Добавить лист Excel|||Microsoft Excel · Add worksheet|||Microsoft Excel · Adaugă o foaie
Следующий лист Excel|||Next worksheet|||Foaia următoare
Microsoft Excel · Следующий лист Excel|||Microsoft Excel · Next worksheet|||Microsoft Excel · Foaia următoare
Предыдущий лист Excel|||Previous worksheet|||Foaia anterioară
Microsoft Excel · Предыдущий лист Excel|||Microsoft Excel · Previous worksheet|||Microsoft Excel · Foaia anterioară
Создать таблицу Excel|||Create an Excel table|||Transformă selecția în tabel
Microsoft Excel · Создать таблицу Excel|||Microsoft Excel · Create an Excel table|||Microsoft Excel · Transformă selecția în tabel
Переключить фильтр Excel|||Toggle Excel filters|||Comută filtrele
Microsoft Excel · Переключить фильтр Excel|||Microsoft Excel · Toggle Excel filters|||Microsoft Excel · Comută filtrele
Открыть формат ячеек|||Format cells|||Formatează celulele
Microsoft Excel · Открыть формат ячеек|||Microsoft Excel · Format cells|||Microsoft Excel · Formatează celulele
Вставить автосумму|||Insert AutoSum|||Inserează AutoSum
Microsoft Excel · Вставить автосумму|||Microsoft Excel · Insert AutoSum|||Microsoft Excel · Inserează AutoSum
Найти в книге Excel|||Find in workbook|||Caută în registru
Microsoft Excel · Найти в книге Excel|||Microsoft Excel · Find in workbook|||Microsoft Excel · Caută în registru
Перейти к ячейке|||Go to cell|||Mergi la o celulă
Microsoft Excel · Перейти к ячейке|||Microsoft Excel · Go to cell|||Microsoft Excel · Mergi la o celulă
Отменить правку Excel|||Undo in Excel|||Anulează editarea în Excel
Microsoft Excel · Отменить правку Excel|||Microsoft Excel · Undo in Excel|||Microsoft Excel · Anulează editarea în Excel
Создать презентацию PowerPoint с AI|||Draft a PowerPoint presentation with AI|||Creează o prezentare PowerPoint cu AI
Изменить прикреплённую презентацию PowerPoint|||Edit an attached PowerPoint presentation|||Editează o prezentare PowerPoint atașată
Создать пустую презентацию|||New blank presentation|||Prezentare goală nouă
Microsoft PowerPoint · Создать пустую презентацию|||Microsoft PowerPoint · New blank presentation|||Microsoft PowerPoint · Prezentare goală nouă
Открыть презентацию|||Open presentation|||Deschide o prezentare
Microsoft PowerPoint · Открыть презентацию|||Microsoft PowerPoint · Open presentation|||Microsoft PowerPoint · Deschide o prezentare
Сохранить презентацию|||Save presentation|||Salvează prezentarea
Microsoft PowerPoint · Сохранить презентацию|||Microsoft PowerPoint · Save presentation|||Microsoft PowerPoint · Salvează prezentarea
Сохранить презентацию как|||Save presentation as|||Salvează prezentarea ca
Microsoft PowerPoint · Сохранить презентацию как|||Microsoft PowerPoint · Save presentation as|||Microsoft PowerPoint · Salvează prezentarea ca
Добавить слайд|||Add slide|||Adaugă un diapozitiv
Microsoft PowerPoint · Добавить слайд|||Microsoft PowerPoint · Add slide|||Microsoft PowerPoint · Adaugă un diapozitiv
Дублировать слайд|||Duplicate slide|||Duplică diapozitivul
Microsoft PowerPoint · Дублировать слайд|||Microsoft PowerPoint · Duplicate slide|||Microsoft PowerPoint · Duplică diapozitivul
Следующий слайд|||Next slide|||Diapozitivul următor
Microsoft PowerPoint · Следующий слайд|||Microsoft PowerPoint · Next slide|||Microsoft PowerPoint · Diapozitivul următor
Предыдущий слайд|||Previous slide|||Diapozitivul anterior
Microsoft PowerPoint · Предыдущий слайд|||Microsoft PowerPoint · Previous slide|||Microsoft PowerPoint · Diapozitivul anterior
Начать показ с начала|||Start slideshow from beginning|||Prezintă de la început
Microsoft PowerPoint · Начать показ с начала|||Microsoft PowerPoint · Start slideshow from beginning|||Microsoft PowerPoint · Prezintă de la început
Начать показ с текущего слайда|||Start slideshow from current slide|||Prezintă de la diapozitivul curent
Microsoft PowerPoint · Начать показ с текущего слайда|||Microsoft PowerPoint · Start slideshow from current slide|||Microsoft PowerPoint · Prezintă de la diapozitivul curent
Завершить показ слайдов|||End slideshow|||Oprește prezentarea
Microsoft PowerPoint · Завершить показ слайдов|||Microsoft PowerPoint · End slideshow|||Microsoft PowerPoint · Oprește prezentarea
Найти в презентации|||Find in presentation|||Caută în prezentare
Microsoft PowerPoint · Найти в презентации|||Microsoft PowerPoint · Find in presentation|||Microsoft PowerPoint · Caută în prezentare
Отменить правку PowerPoint|||Undo in PowerPoint|||Anulează editarea în PowerPoint
Microsoft PowerPoint · Отменить правку PowerPoint|||Microsoft PowerPoint · Undo in PowerPoint|||Microsoft PowerPoint · Anulează editarea în PowerPoint
"""

# Every entry is a Russian source string and an English/Romanian translation.
TRANSLATIONS = {}
for _line in _DATA.splitlines():
    if not _line.strip():
        continue
    _ru, _en, _ro = _line.split("|||", 2)
    TRANSLATIONS[" ".join(_ru.split())] = (_en, _ro)

_language = "ru"

# Model health is also used by non-Qt diagnostics, whose source remains
# English. Only these exact application-owned phrases are localized here;
# arbitrary model filenames and user text are never reverse-translated.
_LEGACY_UI_SOURCES = {
    "No model selected or model file missing. Place a .gguf in models/.": "Модель не выбрана или файл не найден. Поместите файл .gguf в папку models.",
    "GGUF file is invalid or incomplete. Download/copy it again.": "Файл GGUF повреждён или загружен не полностью. Скачайте или скопируйте его заново.",
    "The local AI engine is being prepared automatically. Refresh models after setup.": "Локальный движок ИИ подготавливается автоматически. Обновите список моделей после завершения.",
    "The local AI engine is prepared automatically at startup/update. If unavailable, check logs/local_ai_install.log and retry Update.bat online.": "Локальный движок ИИ подготавливается автоматически при запуске и обновлении. Если он недоступен, проверьте logs/local_ai_install.log и повторите Update.bat с интернетом.",
    "GGUF found and local backend installed. Actual load depends on available RAM.": "GGUF найден, локальный движок установлен. Загрузка модели зависит от свободной памяти.",
}

TRANSLATIONS["Голоса со значком загрузки загрузятся при первом использовании. Голос выбирается по языку ответа, а не по языку интерфейса."] = (
    "Voices with a download icon download on first use. Voice follows reply language, not interface language.",
    "Vocile cu pictograma de descărcare se descarcă la prima utilizare. Vocea urmează limba răspunsului, nu limba interfeței.",
)


def get_ui_language():
    return _language


def set_ui_language(language):
    global _language
    _language = normalize_language(language)


_TEXT_AUTHORS = frozenset({"Tu", "You", "Вы"})
_VOICE_AUTHORS = frozenset({"Tu (voce)", "You (voice)", "Вы (голос)"})


def is_user_author(who):
    """Recognize only application-owned user labels, never an arbitrary name."""
    return who in _TEXT_AUTHORS or who in _VOICE_AUTHORS


def chat_author(who, language=None):
    """Render history roles in the interface language without editing data."""
    code = normalize_language(language if language is not None else _language)
    if who in _VOICE_AUTHORS:
        return {"ru": "Вы (голос)", "en": "You (voice)", "ro": "Tu (voce)"}[code]
    if who in _TEXT_AUTHORS:
        return {"ru": "Вы", "en": "You", "ro": "Tu"}[code]
    return str(who)


def tr(source, language=None):
    """Translate only known interface phrases; preserve arbitrary user data."""
    if not isinstance(source, str):
        return source
    source = _LEGACY_UI_SOURCES.get(source, source)
    code = normalize_language(language if language is not None else _language)
    if code == "ru":
        return source
    prefix = re.match(r"^(\s*[◉◌●▣▤⌂☷▦▣▶＋↑↓✓✕]*\s*)", source)
    start = prefix.group(0) if prefix else ""
    # The metadata prefix is formatting; the rest is a source-language phrase.
    phrase = source[len(start):]
    normalized = " ".join(phrase.split())
    values = TRANSLATIONS.get(normalized)
    if values is None:
        return source
    return start + values[0 if code == "en" else 1]


def _translate_property(obj, attribute, getter, setter, language):
    old_original = obj.property("_i18n_original_" + attribute)
    previous = obj.property("_i18n_display_" + attribute)
    current = getter()
    if not isinstance(current, str) or not current:
        return
    # Handle dynamic label changes after the last translation without
    # mistaking translated strings for new Russian source text.
    source = old_original if old_original is not None and current == previous else current
    obj.setProperty("_i18n_original_" + attribute, source)
    output = tr(source, language)
    if current != output:
        setter(output)
    obj.setProperty("_i18n_display_" + attribute, output)


def translate_widgets(root: QWidget, language=None):
    """Reapply translated UI labels without reconstructing live widgets.

    This preserves values, signals, microphone workers and unsaved settings.
    """
    language = normalize_language(language or _language)
    for widget in [root] + root.findChildren(QWidget):
        if widget.property("i18n_skip"):
            continue  # Filenames, phrase chips and other user-owned display text.
        if isinstance(widget, QAbstractButton):
            _translate_property(widget, "text", widget.text, widget.setText, language)
        elif isinstance(widget, QLabel):
            _translate_property(widget, "text", widget.text, widget.setText, language)
        elif isinstance(widget, QGroupBox):
            _translate_property(widget, "title", widget.title, widget.setTitle, language)
        if isinstance(widget, (QLineEdit, QPlainTextEdit, QTextEdit)):
            _translate_property(widget, "placeholder", widget.placeholderText, widget.setPlaceholderText, language)
        if isinstance(widget, QComboBox) and widget.objectName() != "UiLanguageCombo":
            for index in range(widget.count()):
                source = widget.itemData(index, 0x0100 + 18)  # Qt.UserRole + 18
                if not isinstance(source, str):
                    source = widget.itemText(index)
                    widget.setItemData(index, source, 0x0100 + 18)
                translated = tr(source, language)
                if translated != widget.itemText(index):
                    widget.setItemText(index, translated)
        if isinstance(widget, QTreeWidget):
            for column in range(widget.columnCount()):
                header = widget.headerItem()
                if header is None:
                    break
                source = header.data(column, 0x0100 + 18)
                if not isinstance(source, str):
                    source = header.text(column)
                    header.setData(column, 0x0100 + 18, source)
                header.setText(column, tr(source, language))
        if isinstance(widget, (QSpinBox, QDoubleSpinBox)):
            # Preserve digits, only translate the unit suffix.
            suffix = widget.suffix()
            if suffix.strip() in ("сек", "sec", "s"):
                widget.setSuffix(" sec" if language == "en" else (" s" if language == "ro" else " сек"))
            elif suffix.strip() in ("мин", "min"):
                widget.setSuffix(" мин" if language == "ru" else " min")
            elif suffix.strip() in ("шага", "steps", "pași"):
                widget.setSuffix({"ru": " шага", "en": " steps", "ro": " pași"}[language])
            elif suffix.strip() in ("мс", "ms"):
                widget.setSuffix(" мс" if language == "ru" else " ms")
            elif suffix.strip() in ("раз", "times", "ori"):
                widget.setSuffix({"ru": " раз", "en": " times", "ro": " ori"}[language])
        _translate_property(widget, "tooltip", widget.toolTip, widget.setToolTip, language)
        _translate_property(widget, "accessible", widget.accessibleName, widget.setAccessibleName, language)
        # Only local dialogs have translated window titles, not dynamic content.
        if widget.isWindow():
            _translate_property(widget, "windowtitle", widget.windowTitle, widget.setWindowTitle, language)
