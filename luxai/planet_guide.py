"""Offline data for the Solar System chapter set. Facts and measurements, not live telemetry.

Mean radii (km), sidereal years (Earth years), equatorial gravity and mean density
from https://ssd.jpl.nasa.gov/planets/phys_par.html (rounded for display).
The reader links to each NASA Science fact sheet as well as the common table.
"""
from __future__ import annotations


# Identifier, accent, mean radius, orbital period, equatorial gravity, density.
BODIES = (
    ("mercury", "#ffbc87", 2439.4, .2408467, 3.70, 5.4289),
    ("venus", "#ffbc65", 6051.8, .61519726, 8.87, 5.243),
    ("earth", "#74d9ff", 6371, 1.0000174, 9.80, 5.5134),
    ("mars", "#ff9067", 3389.5, 1.8808476, 3.71, 3.934),
    ("jupiter", "#ffc89c", 69911, 11.862615, 24.79, 1.3262),
    ("saturn", "#f6d18c", 58232, 29.447498, 10.44, .6871),
    ("uranus", "#74e1da", 25362, 84.016846, 8.87, 1.270),
    ("neptune", "#90aeff", 24622, 164.79132, 11.15, 1.638),
)

WORDS = {
    "ru": ("Солнечная система", "Обзор", "В деталях", "Вопрос", "Сравнение",
           "Диаметр", "Год в земных сутках", "Гравитация", "км", "м/с²", "Средняя плотность", "г/см³",
           "Диаметр Земли для сравнения", "Характеристики планет", "Подробнее на сайте NASA"),
    "ro": ("Sistemul Solar", "Prezentare", "Detalii", "Întrebare", "Comparație",
           "Diametru", "An în zile terestre", "Gravitație", "km", "m/s²", "Densitate medie", "g/cm³",
           "Diametrul Pământului", "Datele planetelor", "Mai multe pe site-ul NASA"),
    "en": ("Solar System", "Overview", "In depth", "Question", "Compare",
           "Diameter", "Year in Earth days", "Gravity", "km", "m/s²", "Mean density", "g/cm³",
           "Earth’s diameter for comparison", "Planetary data", "Read more at NASA"),
}

# Planet, introduction, feature heading, explanation, question, correct answer, two distractors.
GUIDE = {
    "ru": (
        ("Меркурий", "Самая маленькая планета ближе всех к Солнцу. Пока на Земле проходит один год, "
         "Меркурий успевает облететь Солнце больше четырёх раз.",
         "Лёд у Солнца", "На дне глубоких полярных кратеров есть участки, куда никогда не заглядывает Солнце. "
         "В этой постоянной тени даже на Меркурии может сохраняться водяной лёд.",
         "Где на Меркурии может сохраниться лёд?", "В тени полярных кратеров", "На экваторе в полдень", "В облаках"),
        ("Венера", "Под светлыми облаками скрывается самая горячая поверхность среди планет Солнечной системы. "
         "По размеру Венера лишь немного уступает Земле.",
         "Ловушка для тепла", "Поверхность излучает тепло, но плотная атмосфера с большим количеством углекислого газа "
         "замедляет его уход в космос. Поэтому на Венере жарче, чем на Меркурии.",
         "Почему Венера горячее Меркурия?", "Она удерживает тепло атмосферой", "Она ближе к Солнцу", "У неё нет атмосферы"),
        ("Земля", "Наш дом выглядит голубым из космоса. Это единственная известная планета, где есть жизнь "
         "и обширные океаны жидкой воды на поверхности.",
         "Один океан", "На картах у океанов разные названия, но они соединены между собой. Вместе их воды "
         "покрывают примерно 71% поверхности Земли и переносят тепло от экватора к полюсам.",
         "Какую часть поверхности Земли занимает океан?", "Около 71%", "Около 30%", "Около 98%"),
        ("Марс", "Красноватый цвет Марсу придаёт окисленное железо в пыли. На поверхности сохранились русла, "
         "по которым когда-то текла вода.",
         "Гора Олимп", "На Марсе находится крупнейший вулкан Солнечной системы. Многократные излияния лавы "
         "создали широкую гору с пологими склонами, похожую на лежащий щит.",
         "Что придаёт пыли Марса красный цвет?", "Оксиды железа", "Солнечные блики", "Лёд из углекислого газа"),
        ("Юпитер", "Крупнейшая планета Солнечной системы состоит в основном из водорода и гелия. "
         "Светлые и тёмные полосы возникают в её облачном покрове.",
         "Большое Красное Пятно", "Этот овал в южном полушарии — огромный атмосферный вихрь. Данные аппарата "
         "«Юнона» показывают, что буря уходит на сотни километров под верхушки облаков.",
         "Что такое Большое Красное Пятно?", "Атмосферный вихрь", "Остров из камня", "Тень спутника"),
        ("Сатурн", "Сатурн окружён широкой системой колец. Его средняя плотность ниже плотности воды, "
         "хотя по размеру среди планет он уступает только Юпитеру.",
         "Из чего состоят кольца", "С Земли кольца кажутся сплошными. Вблизи видны отдельные частицы льда "
         "с примесью камня и пыли. Каждая частица движется по собственной орбите.",
         "Чего больше всего в кольцах Сатурна?", "Водяного льда", "Жидкой воды", "Горячего газа"),
        ("Уран", "Планета вращается почти лёжа на боку. На один оборот вокруг Солнца этому ледяному гиганту "
         "нужно около 84 земных лет.",
         "Долгие сезоны", "Ось вращения наклонена примерно на 98°. Вблизи солнцестояния один полюс обращён "
         "к Солнцу, а другой надолго погружается в темноту.",
         "Почему полярные сезоны Урана так необычны?", "Из-за наклона оси", "Из-за цвета облаков", "Из-за тени Земли"),
        ("Нептун", "Самая дальняя из восьми планет получает мало солнечного света. "
         "Несмотря на холод, её атмосферу пересекают чрезвычайно быстрые ветры.",
         "Скорость ветра", "По движению облаков астрономы измеряют ветры. На Нептуне их скорость может "
         "превышать 2 000 км/ч. Это самые быстрые ветры среди планет Солнечной системы.",
         "Как астрономы оценивают скорость ветра?", "Следят за движением облаков", "Считают спутники", "Измеряют диаметр"),
    ),
    "ro": (
        ("Mercur", "Cea mai mică planetă este și cea mai apropiată de Soare. Într-un an terestru, Mercur "
         "încheie peste patru orbite.",
         "Gheață lângă Soare", "Lumina nu ajunge niciodată pe fundul unor cratere adânci de la poli. "
         "La umbră permanentă, apa poate rămâne înghețată chiar și pe Mercur.",
         "Unde s-ar putea păstra gheața pe Mercur?", "În craterele umbrite de la poli", "La ecuator, la prânz", "În nori"),
        ("Venus", "Norii luminoși ascund cea mai fierbinte suprafață planetară din Sistemul Solar. "
         "Ca dimensiune, Venus este puțin mai mică decât Pământul.",
         "Căldura captivă", "Atmosfera densă, bogată în dioxid de carbon, încetinește pierderea căldurii "
         "în spațiu. Astfel, pe Venus este mai cald decât pe Mercur.",
         "De ce este Venus mai fierbinte decât Mercur?", "Atmosfera reține căldura", "E mai aproape de Soare", "Nu are atmosferă"),
        ("Pământ", "Oceanele îi dau culoarea albastră privită din spațiu. Pământul este singura planetă "
         "pe care cunoaștem viață și oceane întinse de apă lichidă la suprafață.",
         "Un singur ocean", "Oceanele au nume diferite pe hartă, dar comunică între ele. Acoperă împreună "
         "aproximativ 71% din suprafața planetei și transportă căldura de la ecuator spre poli.",
         "Cât din suprafața Pământului acoperă oceanul?", "Circa 71%", "Circa 30%", "Circa 98%"),
        ("Marte", "Fierul oxidat din praf îi dă nuanța roșiatică. Pe suprafața rece se văd încă albiile "
         "unor râuri străvechi.",
         "Muntele Olimp", "Pe Marte se înalță cel mai mare vulcan din Sistemul Solar. Straturi succesive de lavă "
         "au construit un munte lat cu pante domoale, asemănător unui scut.",
         "De unde vine culoarea roșiatică?", "Din oxizii de fier", "Din reflexia Soarelui", "Din gheața carbonică"),
        ("Jupiter", "Cea mai mare planetă este formată în principal din hidrogen și heliu. Benzile deschise "
         "și închise la culoare se formează în norii săi.",
         "Marea Pată Roșie", "Ovalul din emisfera sudică este o furtună uriașă. Sonda Juno a arătat că "
         "vârtejul se întinde sute de kilometri sub vârful norilor.",
         "Ce este Marea Pată Roșie?", "Un vârtej atmosferic", "O insulă de piatră", "Umbra unui satelit"),
        ("Saturn", "Inelele înconjoară o lume cu densitatea medie mai mică decât a apei. Doar Jupiter "
         "îl depășește în dimensiune.",
         "Inelele de aproape", "Inelele par continue privite de la distanță. De aproape se văd particule "
         "de gheață cu urme de rocă și praf. Fiecare își urmează propria orbită.",
         "Ce predomină în inelele lui Saturn?", "Gheața de apă", "Apa lichidă", "Gazul fierbinte"),
        ("Uranus", "Acest gigant de gheață se rotește aproape culcat pe o parte. Parcurge o orbită în "
         "aproximativ 84 de ani tereștri.",
         "Anotimpuri lungi", "Axa de rotație este înclinată la aproape 98°. La solstițiu un pol "
         "este orientat spre Soare, iar celălalt rămâne mult timp în întuneric.",
         "Ce explică anotimpurile polare neobișnuite?", "Înclinarea axei", "Culoarea norilor", "Umbra Pământului"),
        ("Neptun", "Cea mai îndepărtată dintre cele opt planete primește puțină lumină de la Soare. "
         "Chiar și la aceste temperaturi joase, prin atmosferă trec vânturi intense.",
         "Viteza vântului", "Astronomii urmăresc mișcarea norilor pentru a măsura vântul. Pe Neptun "
         "vitezele pot depăși 2 000 km/h, cele mai mari dintre planetele Sistemului Solar.",
         "Cum estimează astronomii viteza vântului?", "Urmăresc norii", "Numără sateliții", "Măsoară diametrul"),
    ),
    "en": (
        ("Mercury", "The smallest planet is also the closest to the Sun. Mercury completes more than "
         "four orbits in the time it takes Earth to go around once.",
         "Ice near the Sun", "Sunlight never reaches the floors of some deep craters near the poles. "
         "Water ice can survive in those permanently shaded places even on Mercury.",
         "Where could ice survive on Mercury?", "In shaded polar craters", "At the equator at noon", "In clouds"),
        ("Venus", "Bright clouds hide the hottest planetary surface in our solar system. "
         "Venus is just a little smaller than Earth.",
         "Trapped heat", "A dense atmosphere rich in carbon dioxide slows the escape of heat to space. "
         "That makes Venus hotter than Mercury, even though Mercury is closer to the Sun.",
         "Why is Venus hotter than Mercury?", "Its atmosphere traps heat", "It is closer to the Sun", "It has no atmosphere"),
        ("Earth", "Oceans give our home its blue appearance from space. Earth is the only planet "
         "known to have life and vast oceans of liquid water on its surface.",
         "One ocean", "The oceans have different names on maps, but they connect. Together they cover "
         "about 71% of the surface and move heat from the equator toward the poles.",
         "How much of Earth does the ocean cover?", "About 71%", "About 30%", "About 98%"),
        ("Mars", "Oxidized iron in the dust gives the planet its reddish color. Ancient river channels "
         "are still visible on its cold surface.",
         "Olympus Mons", "The largest volcano in our solar system stands on Mars. Successive flows of lava "
         "built a wide mountain with gentle slopes, shaped like a shield.",
         "What gives the dust its red color?", "Iron oxides", "Reflected sunlight", "Dry ice"),
        ("Jupiter", "The largest planet is made mostly of hydrogen and helium. Its light and dark bands "
         "take shape in layers of clouds.",
         "The Great Red Spot", "The oval in the southern hemisphere is an enormous storm. Measurements "
         "by Juno reveal that the vortex extends hundreds of kilometers below the cloud tops.",
         "What is the Great Red Spot?", "An atmospheric vortex", "A rocky island", "A moon’s shadow"),
        ("Saturn", "A broad ring system surrounds a world less dense on average than water. "
         "Jupiter is the only planet larger than Saturn.",
         "Inside the rings", "From a distance the rings look solid. Up close they resolve into particles "
         "of water ice mixed with dust and rock. Each follows its own orbit.",
         "What are Saturn’s rings mostly made of?", "Water ice", "Liquid water", "Hot gas"),
        ("Uranus", "This ice giant spins nearly on its side. One trip around the Sun takes "
         "about 84 Earth years.",
         "Long seasons", "Its spin axis tilts by about 98°. Near a solstice one pole points toward "
         "the Sun while the opposite pole experiences a long stretch of darkness.",
         "What makes its polar seasons unusual?", "The tilt of its axis", "Cloud color", "Earth’s shadow"),
        ("Neptune", "The most distant of the eight planets receives little sunlight. Even in the cold, "
         "powerful winds sweep its atmosphere.",
         "Measuring the wind", "Astronomers track clouds to measure wind speeds. On Neptune they can "
         "exceed 2,000 km/h, faster than on any other planet in our solar system.",
         "How do astronomers estimate wind speeds?", "By tracking clouds", "By counting moons", "By measuring diameter"),
    ),
}
