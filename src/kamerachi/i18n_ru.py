"""Ruscha tarjimalar: kalit — o'zbekcha shablon (aynan), qiymat — ruscha. {nom} lar bir xil bo'lishi shart
(tests/test_i18n.py tekshiradi)."""

from __future__ import annotations

RU: dict[str, str] = {
    # --- real vaqt ogohlantirishlari ---
    "✅ {label}: {who} joyiga qaytdi ({minutes} daqiqa bo'sh turdi)": "✅ {label}: {who} снова на месте (пусто было {minutes} мин)",
    "⚠️ {label}: {who} {minutes} daqiqadan beri joyida yo'q": "⚠️ {label}: {who} отсутствует на месте уже {minutes} мин",
    "⚠️ {label}: {minutes} daqiqadan beri hech kim yo'q": "⚠️ {label}: никого нет уже {minutes} мин",
    "🧾 {label}: navbatda {count} kishi, {minutes} daqiqadan beri": "🧾 {label}: в очереди {count} чел., уже {minutes} мин",
    "🚨 {camera}: yopiq vaqtda odam ko'rindi ({persons} kishi, {time})": "🚨 {camera}: человек в нерабочее время ({persons} чел., {time})",
    "📵 {camera}: kamera {minutes} daqiqadan beri uzilgan": "📵 {camera}: камера не на связи уже {minutes} мин",
    "✅ {camera}: kamera qayta ulandi ({minutes} daqiqa uzilgan edi)": "✅ {camera}: камера снова на связи (не было {minutes} мин)",
    "📐 {camera}: kamera burilgan yoki ko'rinishi o'zgargan — zonalarni panelda tekshiring":
        "📐 {camera}: камеру повернули или изменился вид — проверьте зоны в панели",
    "✅ {camera}: kamera ko'rinishi joyiga qaytdi": "✅ {camera}: вид камеры вернулся на место",
    "🌫 {camera}: kadr xira — linzani arting yoki fokusni tekshiring":
        "🌫 {camera}: кадр размыт — протрите объектив или проверьте фокус",
    "✅ {camera}: kadr yana tiniq": "✅ {camera}: кадр снова чёткий",
    "🛎 {label}: {who} yo'q, navbatda {count} kishi kutyapti": "🛎 {label}: {who} нет на месте, в очереди ждут {count} чел.",
    "   🛎 Mijoz {worker}siz kutdi: {n} daqiqa": "   🛎 Клиенты ждали, пока не было: {worker} — {n} мин",
    "   Mijoz {worker}siz kutmadi ✅": "   Клиенты не ждали без: {worker} ✅",
    "📊 O'rtacha: {now} ball (o'tgan davr: {before}){trend}": "📊 Средний: {now} балл. (прошлый период: {before}){trend}",
    "🌑 {camera}: kadr qop-qora — kamera yopilgan, burilgan yoki chiroq o'chgan":
        "🌑 {camera}: кадр полностью тёмный — камеру закрыли, повернули или выключили свет",
    "✅ {camera}: kadr yana ko'rinyapti": "✅ {camera}: изображение снова видно",
    # --- soha so'zlari (sectors.py: worker / present_label) ---
    "xodim": "сотрудник", "kassir": "кассир", "farmatsevt": "фармацевт", "usta": "мастер",
    "registrator": "регистратор", "ishchi": "рабочий",
    "Xodim joyida": "Сотрудник на месте", "Kassir joyida": "Кассир на месте",
    "Farmatsevt joyida": "Фармацевт на месте", "Postda usta bor": "Мастер на посту",
    "Registrator joyida": "Регистратор на месте", "Ishchi joyida": "Рабочий на месте",
    # --- kunlik hisobot (zona rejimi) ---
    "{icon} {name} — {day} kunlik hisobot": "{icon} {name} — отчёт за {day}",
    "Bugun dam olish kuni — kuzatuv o'tkazilmadi.": "Сегодня выходной — наблюдение не велось.",
    "Ish vaqti: {hours}": "Время работы: {hours}",
    "ma'lumot yo'q": "нет данных",
    "   {label}: {pct}% vaqt": "   {label}: {pct}% времени",
    "   ⚠️ Bo'sh qoldi: {n} marta ({limit}+ daqiqa), eng uzuni {longest} daqiqa":
        "   ⚠️ Пустовало: {n} раз ({limit}+ мин), самое долгое {longest} мин",
    "   Uzoq bo'sh qolmadi ✅ ({limit}+ daqiqa)": "   Долго не пустовало ✅ ({limit}+ мин)",
    "   Navbat uzun ({limit}+ kishi): {minutes} daqiqa, eng ko'p {peak} kishi":
        "   Длинная очередь ({limit}+ чел.): {minutes} мин, максимум {peak} чел.",
    "   Navbat uzun bo'lmadi ✅ (eng ko'p {peak} kishi)": "   Длинной очереди не было ✅ (максимум {peak} чел.)",
    "   Eng gavjum soat: {hours} (o'rtacha {avg} kishi)": "   Самый загруженный час: {hours} (в среднем {avg} чел.)",
    "   Bir vaqtda eng ko'p: {peak} kishi": "   Максимум одновременно: {peak} чел.",
    "   Kirdi: {entered} kishi, chiqdi: {exited}": "   Вошло: {entered} чел., вышло: {exited}",
    "   Eng ko'p kirilgan soat: {hours} ({avg} kishi)": "   Больше всего входили: {hours} ({avg} чел.)",
    "Odam soni kamera ko'rgan vaqt bo'yicha; kamera o'chgan vaqt hisobga kirmaydi.":
        "Подсчёт — по времени, когда камера работала; время без камеры не учитывается.",
    # --- xodimlar ---
    "👤 Xodimlar (yuzidan tanilgan)": "👤 Сотрудники (распознаны по лицу)",
    " ⚠️ kechikdi ~{m} daq": " ⚠️ опоздал(а) ~{m} мин",
    "   Bugun tanilmadi: {names}": "   Сегодня не распознаны: {names}",
    "   Vaqt — birinchi va oxirgi marta yuzi tanilgan payt (kelish-ketishning taxmini).":
        "   Время — первое и последнее распознавание лица (примерно приход и уход).",
    "{h} soat {m} daq": "{h} ч {m} мин",
    "{m} daq": "{m} мин",
    " daq": " мин",
    " kishi": " чел.",
    # --- haftalik / oylik ---
    "haftalik hisobot": "недельный отчёт",
    "oylik hisobot": "месячный отчёт",
    "Ish kunlari: {n}": "Рабочих дней: {n}",
    " (o'tgan davr bilan bir xil)": " (как в прошлом периоде)",
    "   Uzoq bo'sh qolish: {n} marta": "   Долго пустовало: {n} раз",
    "   Eng yomon kun: {day} — {pct}%": "   Худший день: {day} — {pct}%",
    "   Kirdi: {n} kishi (kuniga o'rtacha {avg})": "   Вошло: {n} чел. (в среднем {avg} в день)",
    "   Eng ko'p kelgan kun: {day} — {n} kishi": "   Самый посещаемый день: {day} — {n} чел.",
    "   Uzun navbat jami: {n} daqiqa": "   Длинная очередь всего: {n} мин",
    "   Eng og'ir kun: {day} — {n} daqiqa, eng ko'p {peak} kishi": "   Самый тяжёлый день: {day} — {n} мин, максимум {peak} чел.",
    "   Eng gavjum kun: {day} (soatlik o'rtacha {n} kishi)": "   Самый загруженный день: {day} (в среднем {n} чел. в час)",
    "👤 Xodimlar reytingi (yuzidan tanilgan)": "👤 Рейтинг сотрудников (распознаны по лицу)",
    "{mark} {name}: {seen}/{days} kun": "{mark} {name}: {seen}/{days} дн.",
    ", kechikdi {n} marta (o'rtacha {m} daq)": ", опаздывал(а) {n} раз (в среднем {m} мин)",
    ", postda {h} soat": ", на посту {h} ч",
    ", postda {m} daq": ", на посту {m} мин",
    "Solishtirish: {range} bilan. 🟢 yaxshilandi, 🔴 yomonlashdi.": "Сравнение с {range}. 🟢 лучше, 🔴 хуже.",
    "Du": "Пн", "Se": "Вт", "Ch": "Ср", "Pa": "Чт", "Ju": "Пт", "Sh": "Сб", "Ya": "Вс",
    "📅 Oylik": "📅 За месяц",
    # --- o'quv markaz ---
    "📊 {day} — darslar hisoboti": "📊 {day} — отчёт по урокам",
    "Bu kun uchun jadvalda dars yo'q.": "На этот день в расписании нет уроков.",
    "Darslar: {n} · Ogohlantirishli: {flagged}": "Уроков: {n} · С замечаниями: {flagged}",
    "⏱ Kechikish: {late} · Erta ketish: {early}": "⏱ Опоздание: {late} · Ранний уход: {early}",
    "👤 Zonada: {presence} · Eng uzoq yo'qlik: {m} daq": "👤 В зоне: {presence} · Дольше всего отсутствовал(а): {m} мин",
    " · O'quvchilar ~{n}": " · Учеников ~{n}",
    "🪪 Yuzi tanildi: {m} daqiqada": "🪪 Лицо распознано: в {m} мин",
    "🧍 Tik turib: {up}% · O'tirib: {down}%": "🧍 Стоя: {up}% · Сидя: {down}%",
    "🏷 Bedjik: {pct}% vaqtda ko'rindi": "🏷 Бейдж: виден {pct}% времени",
    "🖥 Ekran: ma'lumot yo'q": "🖥 Экран: нет данных",
    "🖥 Material: {m} daq ({pct}%) · {parts}": "🖥 Материал: {m} мин ({pct}%) · {parts}",
    "⭐ Baho: {score}/100": "⭐ Оценка: {score}/100",
    "🏆 O'qituvchilar reytingi · {range}": "🏆 Рейтинг преподавателей · {range}",
    "Bu davrda dars yo'q.": "За этот период уроков нет.",
    "baholanmadi": "без оценки",
    "{n} ball": "{n} баллов",
    "{mark} {teacher} — {score} · darslar {scored}/{lessons} · kechikish ~{late} · tik {standing} · bedjik {badge}":
        "{mark} {teacher} — {score} · уроков {scored}/{lessons} · опоздание ~{late} · стоя {standing} · бейдж {badge}",
    "Prezentatsiya": "Презентация", "Video": "Видео", "Hujjat/PDF": "Документ/PDF", "Brauzer": "Браузер",
    "Boshqa dastur": "Другая программа", "Ekran qulf/bo'sh": "Экран заблокирован/пуст",
    "Bedjik taqilmagan (ko'rindi: {pct}%)": "Бейдж не надет (виден: {pct}%)",
    "Darsning ko'p qismida o'tirdi (tik turib: {pct}%)": "Большую часть урока сидел(а) (стоя: {pct}%)",
    "Kamera ma'lumoti yo'q": "Нет данных с камеры",
    "Darsda boshqa o'qituvchi tanildi: {name}": "На уроке распознан другой преподаватель: {name}",
    "O'qituvchi yuzi tanilmadi — zonada boshqa odam bo'lgan": "Лицо преподавателя не распознано — в зоне был другой человек",
    "O'qituvchi dars zonasida ko'rinmadi": "Преподаватель не появлялся в зоне урока",
    "{m} daqiqa kechikdi": "Опоздание {m} мин",
    "{m} daqiqa erta tugatdi": "Закончил(а) раньше на {m} мин",
    "Darsda {m} daqiqa yo'q bo'ldi": "Отсутствовал(а) на уроке {m} мин",
    "Kamera ma'lumoti to'liq emas ({got}/{total} daq)": "Данные с камеры неполные ({got}/{total} мин)",
    "Kompyuter agentidan ma'lumot yo'q": "Нет данных от агента на компьютере",
    "Prezentatsiya/video ishlatilmadi": "Презентация/видео не использовались",
    # --- Telegram buyruqlari ---
    "Kamerachi buyruqlari:\n"
    "/hozir — kameralar holati va hozirgi kadr\n"
    "/bugun — bugungi hisobot (hozirgacha)\n"
    "/hafta — oxirgi 7 kun (o'tgan hafta bilan solishtirish)\n"
    "/oy — joriy oy (hozirgacha)\n"
    "/yordam — shu ro'yxat":
        "Команды Kamerachi:\n"
        "/now — состояние камер и текущий кадр\n"
        "/today — отчёт за сегодня (на текущий момент)\n"
        "/week — последние 7 дней (сравнение с прошлой неделей)\n"
        "/month — текущий месяц (на текущий момент)\n"
        "/help — этот список",
    "Noma'lum buyruq: /{command}": "Неизвестная команда: /{command}",
    "Xatolik: buyruqni bajarib bo'lmadi. Logni ko'ring.": "Ошибка: не удалось выполнить команду. Смотрите лог.",
    "ochiq": "открыто", "yopiq": "закрыто",
    "📡 {name} — hozir ({time}, {state})": "📡 {name} — сейчас ({time}, {state})",
    "📡 Xonalar — hozir ({time})": "📡 Кабинеты — сейчас ({time})",
    "🔴 {name}: kadr yo'q (uzilgan)": "🔴 {name}: нет кадра (не на связи)",
    "{zone} — bugun {n} kishi kirdi": "{zone} — сегодня вошло {n} чел.",
    "{zone} — {n} kishi": "{zone} — {n} чел.",
    "🟢 {name}: {n} kishi": "🟢 {name}: {n} чел.",
    ", o'qituvchi: {name}": ", преподаватель: {name}",
    ", dars zonasida odam bor": ", в зоне урока кто-то есть",
    ", dars zonasi bo'sh": ", зона урока пуста",
    "🟢 {name}: kamera ishlayapti, sanoq hali yo'q": "🟢 {name}: камера работает, подсчёта пока нет",
    "⏱ Hozirgacha ({time}) — kun tugamagan, raqamlar o'zgaradi.": "⏱ На {time} — день не закончен, цифры изменятся.",
}
