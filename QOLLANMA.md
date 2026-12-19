# Kamerachi — o'rnatish va foydalanish qo'llanmasi (Windows)

Kamerachi markazdagi kameralar va sinf kompyuterlaridan ma'lumot olib, har bir dars bo'yicha
quyidagilarni aniqlaydi:

- o'qituvchi darsga **vaqtida keldimi**, erta ketmadimi, darsdan chiqib ketmadimi;
- dars zonasidagi odam **aynan jadvaldagi o'qituvchimi** (yuzidan taniydi);
- **tik turib** dars o'tdimi yoki o'tirib;
- **bedjik** taqqanmi;
- **prezentatsiya, video, PDF** ishlatdimi (sinf kompyuteri orqali).

Natija: har kuni 21:00 da Telegram'ga hisobot, dushanba kuni haftalik reyting va brauzerda
**dashboard** (kunlik jadval va o'qituvchilar reytingi).

O'rnatish bitta fayl orqali: **`KAMERACHI.bat`** → 1. Shundan keyin hamma sozlash
**boshqaruv panelida** — brauzerda ochiladigan oddiy sahifa: **http://localhost:8070**
(`KAMERACHI.bat` → 12). Fayllarni Notepad'da tahrirlash shart emas.

> **Tez yo'l (panel bilan):** 1) `KAMERACHI.bat` → 1 (o'rnatish) — panel o'zi ochiladi;
> 2) panel uchun parol o'ylab toping; 3) **Kameralar → Tarmoqdan qidirish** — IP oralig'i,
> login, parol → topilgan har bir kamerani "Xona sifatida qo'shish"; 4) har kamerada **Zona** —
> surat ustida doska oldini belgilang; 5) **O'qituvchilar** — har biriga 3–10 ta foto;
> 6) **Jadval** — darslarni kiriting; 7) **Sozlamalar** — Telegram bot token va chat id,
> "Telegram'ni sinash"; 8) **Umumiy → Yoqish**. Quyidagi 3–8-bo'limlar xuddi shu ishlarni
> qo'lda (menyu va fayllar orqali) qilish yo'lini tushuntiradi.

---

## 0. Tayyorgarlik

### Monoblok
- Windows 10 yoki 11.
- Protsessor kamida 4 yadroli (Intel Core i5 yoki undan yuqori), RAM 8 GB. 30 xona uchun 16 GB.
- Kun-u tun yoqiq turadi. Elektr o'chib qolsa yoqilib turishi uchun **UPS** tavsiya etiladi.
- O'rnatish paytida internet kerak (~300 MB yuklanadi). Keyin internet faqat Telegram uchun.

### Kamerachilardan so'rab oling
1. **Kameralarning IP manzillari** (yoki NVR'ning IP manzili).
2. **Login va parol.** Yaxshisi har bir kamerada (yoki NVR'da) alohida foydalanuvchi ochib berishsin:
   nomi `kamerachi`, huquqi faqat **Live View** (ko'rish). Admin parolini bermang.
3. Kameralarda **HTTP (ISAPI)** va **RTSP** yoqilgan bo'lsin. Odatda ular yoqilgan bo'ladi.
4. Kameralarning **IP manzili doimiy (statik)** bo'lsin, o'zgarib qolmasin.

### Monoblokning IP manzili ham doimiy bo'lsin
Sinf kompyuterlari monoblokni IP manzili orqali topadi. Router qayta yoqilganda monoblokning
IP manzili o'zgarib qolmasligi uchun routerda unga doimiy manzil berib qo'ying
("DHCP reservation", "Address reservation"). Buni kamerachilar 2 daqiqada qilib beradi.

### O'qituvchilardan yozma rozilik
Yuzni tanish biometrik ma'lumot hisoblanadi. Har bir o'qituvchidan kamera tahlili va kompyuter
monitoringi uchun yozma rozilik oling (masalan, mehnat shartnomasiga qo'shimcha band).

---

## 1. Fayllarni monoblokka ko'chirish

1. `kamerachi-windows.zip` faylini monoblokka ko'chiring (fleshka yoki Telegram orqali).
2. Arxiv ustida sichqonchaning o'ng tugmasini bosing → **"Извлечь все" / "Extract All"**.
3. Papka manzili sifatida **`C:\`** ni tanlang. Natijada **`C:\kamerachi`** papkasi paydo bo'ladi,
   uning ichida `KAMERACHI.bat`, `QOLLANMA.html` va boshqa fayllar turadi.

> Muhim: papka aynan `C:\kamerachi` bo'lsin. "Рабочий стол" yoki "Загрузки" papkasida
> qoldirmang, nomida bo'sh joy va kirill harflari bo'lmasin.

---

## 2. O'rnatish

1. `C:\kamerachi\KAMERACHI.bat` ni ikki marta bosing.
2. "Разрешить этому приложению вносить изменения?" degan oyna chiqsa → **"Да" / "Yes"**.
3. Menyuda **`1`** ni yozib, Enter bosing.

Birinchi marta 5–10 daqiqa davom etadi: Python va kerakli kutubxonalar yuklanadi.
Oxirida quyidagi yozuv chiqadi:

```
O'rnatish tayyor. Endi sozlang ...
```

Bu yozuv chiqsa, hammasi joyida. Endi kameralarni ulaymiz.

---

## 3. Kameralarni topish

Menyuda **`3`** ni tanlang. Dastur sizdan ketma-ket so'raydi:

| Savol | Javob |
|---|---|
| Monoblok qanday ulangan? | Wi-Fi bo'lsa **2**, kabel bo'lsa **1** |
| Kameralar qayerdan olinadi? | Kameralarning o'zidan — **1**. NVR orqali — **2** |
| Kamera login | kamerachilar bergan login (masalan `kamerachi`) |
| Boshlang'ich va oxirgi IP | ekranda ko'rsatilgan monoblok IP manziliga qarab, masalan `192.168.1.2` va `192.168.1.254` |
| Parol | kamera paroli (yozayotganda ekranda ko'rinmaydi) |

**Wi-Fi haqida.** Monoblok Wi-Fi orqali ulangan bo'lsa, Kamerachi video o'rniga har 5 soniyada
bitta surat oladi. Wi-Fi buni ko'taradi va yuz tanish ham ishlayveradi. Lekin kabel baribir
ishonchliroq: router uzoq bo'lsa, **Powerline adapter** (internet elektr simlari orqali o'tadi)
yoki USB–Ethernet adapter ishlatsa bo'ladi.

**Natija.** Ikkita oyna ochiladi:

- **`data\scan` papkasi**: har bir kameradan bitta surat, ustida IP manzili yozilgan;
- **`rooms.yaml`** fayli Notepad'da: topilgan har bir kamera uchun tayyor yozuv.

### rooms.yaml ni to'ldirish

Har bir suratni ochib, qaysi xona ekanini aniqlang va `rooms.yaml` da shu kameraning
`id` va `name` qatorlarini o'zgartiring:

```yaml
  - id: f2-201                       # 2-filial, 201-xona (faqat lotin harf, raqam, chiziqcha)
    name: "2-filial 201-xona"        # hisobotda shu nom ko'rinadi
    camera_url: "http://kamerachi:${CAM_PASSWORD}@192.168.1.21/ISAPI/..."   # o'zgartirmang
    teacher_zone: [[0.1, 0.1], [0.9, 0.1], [0.9, 0.6], [0.1, 0.6]]          # 4-qadamda
    agent_token: "Xk3...q9"          # o'zgartirmang - sinf kompyuteri uchun
```

- **Xona id**: 1-filial uchun `f1-...`, 2-filial uchun `f2-...` deb nomlash qulay.
- Koridor, ko'cha va kassa kameralarini **butunlay o'chiring** (`- id:` dan keyingi bo'sh qatorgacha).

### config.yaml ga ko'chirish

1. Menyuda **`2`** ni tanlang: `config.yaml`, `.env` va `schedule.csv` Notepad'da ochiladi.
2. `config.yaml` ning eng pastidagi **`rooms:`** bo'limini (namuna xonalarni) o'chirib, o'rniga
   `rooms.yaml` dagi matnni qo'ying.
3. `.env` faylida kamera parolini yozing:
   ```
   CAM_PASSWORD=parolingiz
   ```
   Parolda `@`, `#` yoki `/` belgilari bo'lsa, ularni almashtiring: `@` → `%40`, `#` → `%23`, `/` → `%2F`.
4. Ikkala faylni ham saqlang (**Ctrl+S**).

---

## 4. Har bir xona uchun zona chizish

Zona — o'qituvchi dars paytida turadigan joy (doska oldi). Faqat shu joydagi odam
"o'qituvchi" deb hisoblanadi, o'quvchilar hisobga olinmaydi.

1. Menyuda **`4`** ni tanlang va xona id'sini yozing (masalan `f2-201`).
2. Surat ochiladi. Unda:
   - **to'r** chizilgan: chiziqlar har 0.1 qadamda, chap-yuqori burchak `0, 0`, o'ng-past burchak `1, 1`;
   - **sariq chiziq** — hozirgi zona;
   - **yashil to'rtburchak** — zonadagi odam, **ko'k** — zonadan tashqaridagi odam.
3. Doska oldidagi joyning to'rt burchagini to'r bo'yicha o'qing va `config.yaml` da shu xonaning
   `teacher_zone` qatoriga yozing. Masalan, doska oldi kadrning yuqori yarmida, chapdan 0.2 dan
   0.8 gacha bo'lsa:
   ```yaml
   teacher_zone: [[0.2, 0.1], [0.8, 0.1], [0.8, 0.5], [0.2, 0.5]]
   ```
4. Saqlang va **`4`** ni qayta bosib tekshiring: sariq chiziq doska oldini o'rab turishi kerak.

**Yuz o'lchami.** `4`-band ekranda yuzlar o'lchamini ham yozadi, masalan:
`Yuzlar: 2 ta topildi, 1 tasi tanish uchun yetarli (>= 40 px). O'lchamlari: [31, 52]`.
Yuz topilishi uchun suratga olish paytida kimdir doska oldida kameraga qarab tursin.
Yuz tanish uchun yuz kamida **40 piksel** bo'lishi kerak. Yuz kichik bo'lsa, kamera juda keng
burchakli (2.8 mm linza) yoki uzoqda turibdi. Bunday holatda kamerachilar bilan 4–6 mm linzali
kamera qo'yish masalasini gaplashing. Odam sanash va tik turish baribir ishlaydi.

---

## 5. Telegram (kunlik hisobot uchun)

1. Telegram'da **@BotFather** ni oching → `/newbot` → bot uchun nom va username yozing.
   BotFather token beradi (masalan `7012345678:AAH...`). Uni nusxalang.
2. Telegram'da guruh yarating (masalan "Kamerachi hisobot") va botni unga qo'shing.
3. Guruhga istalgan xabar yozing.
4. Brauzerda quyidagi manzilni oching (TOKEN o'rniga botingiz tokenini qo'ying):
   `https://api.telegram.org/botTOKEN/getUpdates`
   Ochilgan sahifadan `"chat":{"id":-100...` qismini toping. Minus belgisi bilan birga shu son —
   guruh **chat id**'si.
5. Menyuda **`2`** ni tanlang va `.env` ga yozing:
   ```
   TELEGRAM_BOT_TOKEN=7012345678:AAH...
   TELEGRAM_CHAT_ID=-1001234567890
   ```

Telegram'ni keyinroq ham sozlash mumkin: ungacha qolgan hamma narsa ishlaydi, faqat hisobot
yuborilmaydi.

---

## 6. Dars jadvali

`schedule.csv` — har bir dars uchun bitta qator (menyu **`2`** da ochiladi):

```
room_id,weekday,start,end,teacher,group
f2-201,du,14:00,15:30,Aliyev Anvar,IELTS-3
f2-201,ch,14:00,15:30,Aliyev Anvar,IELTS-3
f1-101,se,09:00,10:30,Karimova Dilnoza,General-2
```

| Ustun | Ma'nosi |
|---|---|
| `room_id` | `config.yaml` dagi xona id'si |
| `weekday` | `du se ch pa ju sh ya` (yoki 1–7) |
| `start`, `end` | dars vaqti, `14:00` ko'rinishida |
| `teacher` | o'qituvchi ismi — **5-bandda ro'yxatdan o'tkazilgan ism bilan aynan bir xil** |
| `group` | guruh nomi (ixtiyoriy) |

**Excel'da tayyorlash.** Jadvalni Excel'da tayyorlab, **"Файл → Сохранить как → CSV UTF-8
(разделитель — запятая)"** qilib saqlash mumkin. Oddiy "CSV" emas, aynan **UTF-8** variantini
tanlang. Agar Excel ustunlarni nuqtali vergul (`;`) bilan ajratsa, faylni Notepad'da ochib,
`;` larni `,` ga almashtiring (Ctrl+H).

---

## 7. To'liq ishga tushirish

Menyuda yana **`1`** ni tanlang. Bu safar o'rnatish oxirigacha boradi:

- sozlamalar tekshiriladi (xato bo'lsa, qaysi qatorda ekani yoziladi);
- uyqu rejimi o'chiriladi;
- sinf kompyuterlari uchun 8080 port ochiladi;
- Kamerachi **fonda ishlaydigan** qilib o'rnatiladi va Windows har yoqilganda o'zi ishga tushadi
  (hech kim kirmasa ham). To'xtab qolsa, 1 daqiqada qayta ishga tushadi.

Oxirida `Tayyor. Holat: Running` chiqishi kerak.

**Tekshirish.** Menyuda **`8`** ni tanlang. Har bir xona uchun `kamera ONLAYN` yozuvi
ko'rinishi kerak. `OFLAYN` yoki `login/parol noto'g'ri` yozuvi bo'lsa, 13-bo'limga qarang.

---

## 8. O'qituvchilarni ro'yxatdan o'tkazish (yuz)

Ro'yxatdan o'tmagan odam "o'qituvchi" deb hisoblanmaydi: doskaga chiqqan o'quvchi
o'qituvchi o'rniga sanalmaydi.

1. Menyuda **`5`** ni tanlang.
2. O'qituvchi ismini **jadvaldagi bilan aynan bir xil** yozing (masalan `Aliyev Anvar`).
3. Kamerani tanlang:
   - **1 — monoblokning o'z kamerasi.** O'qituvchi monoblok oldiga o'tiradi. Tez va qulay.
   - **2 — xona kamerasi.** O'qituvchi doska oldida kameraga qarab turadi. Bu aniqroq, chunki
     tizim aynan shu kamerada taniydi.
4. O'qituvchi kameraga qarab, boshini sekin chapga-o'ngga buradi (~15–20 soniya).

Maslahatlar:
- Yuz yaxshi yoritilgan bo'lsin, orqada yorug' deraza bo'lmasin.
- Ko'zoynak taqadigan o'qituvchi ko'zoynakda ro'yxatdan o'tsin.
- Tekshirish: menyu **`10`** (jonli monitor) da o'qituvchi yuzi ustida uning ismi chiqadi.
  "Notanish" chiqsa, `2` (xona kamerasi) bilan qayta ro'yxatdan o'tkazing.
- O'qituvchi ishdan ketsa: menyu **`6`** → ismini yozib o'chiring.

Rasm saqlanmaydi: faqat yuzning raqamli izi (128 ta son) saqlanadi.

---

## 9. Bedjik

Kamera kichik oq plastik bedjikni 5–8 metr masofadan ajrata olmaydi. Shuning uchun bedjikni
**yorqin rangli lenta** (bo'yinga osiladigan) yoki **rangli bedjik** qiling: kaft kattaligida,
kiyimda kam uchraydigan rangda. Neon-sariq eng yaxshi natija beradi.

`config.yaml` da rangni tanlang:
```yaml
badge:
  enabled: true
  color: yellow     # yellow orange green blue pink red
```
Saqlang → menyu **`7`**. Tekshirish: menyu **`10`** (jonli monitor) da o'qituvchi gavdasi
atrofida `BEDJIK: BOR` yoki `BEDJIK: YO'Q` yozuvi chiqadi.

Agar biror o'qituvchi shu rangdagi kiyim kiysa, tizim kiyimni bedjik deb hisoblaydi. Bunday
holatda bedjik rangini almashtiring.

---

## 10. Sinf kompyuterlari (prezentatsiya / video)

Har bir sinf kompyuteriga kichik agent o'rnatiladi. U har 15 soniyada **faqat** ochiq turgan
dastur nomini va oyna sarlavhasini yuboradi (masalan `POWERPNT.EXE — Lesson 5.pptx`).
Ekran, fayllar va klaviatura yozilmaydi.

1. `C:\kamerachi\sinf-agenti` papkasini fleshkaga ko'chiring.
2. Monoblokning IP manzilini bilib oling: monoblokda `cmd` oching → `ipconfig` → "IPv4".
3. Har bir sinf kompyuterida:
   - fleshkadagi `sinf-agenti\ORNATISH.bat` ni ikki marta bosing → "Да";
   - so'raladi: **monoblok IP manzili**, **xona id'si** (masalan `f2-201`), **agent_token**
     (`config.yaml` da shu xonaning `agent_token` qatoridagi qiymat, qo'shtirnoqsiz);
   - `OK - monoblok qabul qildi` chiqsa, tayyor.

Agentni o'chirish uchun `sinf-agenti\OCHIRISH.bat` ni ishga tushiring.

---

## 11. Kundalik foydalanish

| Nima | Qayerda |
|---|---|
| Kunlik hisobot | Telegram, har kuni 21:00 |
| Haftalik reyting | Telegram, har dushanba 21:00 |
| Dashboard | menyu **`9`**, yoki istalgan kompyuterdan `http://MONOBLOK_IP:8080/dashboard` |
| Jonli monitor | menyu **`10`** (faqat monoblokning o'zida) |
| Bugungi hisobot hozir | menyu **`11`** |

**Dashboard paroli** — `.env` faylidagi `DASHBOARD_TOKEN` qatori (o'rnatishda avtomatik
yaratiladi). Brauzer uni 7 kun eslab qoladi.

Monoblok kechqurun o'chirib qo'yilsa, ertasi kuni yoqilganda kechagi hisobot yuboriladi.

### Baho qanday hisoblanadi (0–100)

| Mezon | Ball |
|---|---|
| Vaqtida kelish va tugatish (15 daqiqa kechikish + erta ketish = 0) | 25 |
| Dars zonasida bo'lish | 25 |
| Tik turib dars o'tish (60% va undan ko'p = to'liq ball) | 15 |
| Bedjik | 10 |
| Prezentatsiya/video (dars vaqtining 30% va undan ko'p = to'liq ball) | 15 |

O'lchanmagan mezon (masalan, oyoqlar parta ortida ko'rinmagan yoki agent o'rnatilmagan)
bahoga kirmaydi: o'qituvchi tizim cheklovi uchun ball yo'qotmaydi. Dashboard'dagi `*`
belgili foiz bahoga kirmaganini bildiradi.

---

## 12. Sozlamani o'zgartirish

1. Menyu **`2`** → kerakli faylni o'zgartiring → saqlang (Ctrl+S).
2. Menyu **`7`** — qayta ishga tushirish. Avval sozlamalar tekshiriladi: xato bo'lsa,
   Kamerachi to'xtatilmaydi va xato qayerda ekani yoziladi.

Yangi xona qo'shish: 3 → 4 → 2 → 7. Yangi o'qituvchi: jadvalga qo'shing (2) va
ro'yxatdan o'tkazing (5).

---

## 13. Muammolar va yechimlar

| Belgi | Sabab va yechim |
|---|---|
| 3-bandda "Hech narsa topilmadi" | IP oralig'i noto'g'ri yoki monoblok kameralar tarmog'ida emas. `cmd` → `ping KAMERA_IP` javob berishi kerak. |
| `login/parol noto'g'ri` | `.env` dagi `CAM_PASSWORD` ni tekshiring. Parolda `@ # /` bo'lsa — 3-bo'limga qarang. |
| `HTTP 403` yoki `HTTP 404` | Kamerada HTTP/ISAPI o'chirilgan. Kamerachilardan yoqib berishni so'rang yoki kabel ulab, video rejimini (3-band, "1 — Kabel") ishlating. |
| `kamera OFLAYN` | Kamera o'chgan, IP o'zgargan yoki Wi-Fi uzilgan. Kamera qayta paydo bo'lsa, Kamerachi o'zi ulanadi. |
| O'qituvchi tanilmayapti | Yuz kichik (4-bo'lim) yoki yorug'lik yomon. Xona kamerasi orqali qayta ro'yxatdan o'tkazing (8-bo'lim). |
| "O'qituvchi zonada ko'rinmadi", lekin u bor edi | Zona noto'g'ri — 4-bo'limda qayta chizing. Jadvaldagi vaqt va ism ham to'g'riligini tekshiring. |
| Hisobotda "Kompyuter agentidan ma'lumot yo'q" | Shu xonaga agent o'rnatilmagan yoki monoblok IP manzili o'zgargan (0-bo'lim, doimiy IP). |
| Telegram'ga kelmayapti | `.env` dagi token va chat id. Bot guruhga qo'shilganmi? Menyu 8 dagi log'da xato yoziladi. |
| Sozlamada xato | Menyu 7 aniq qatorni ko'rsatadi. Ko'p uchraydigani: `config.yaml` da bo'sh joylar (indentatsiya) buzilgan. |
| `.env faylini o'qishga ruxsat yo'q` | KAMERACHI.bat'ni "Ha" bilan (Administrator) ishga tushiring. |

Hal bo'lmasa: menyu **`8`** dagi oxirgi xabarlarni rasmga olib yuboring.

---

## 14. Xavfsizlik

- Video **saqlanmaydi**, faqat raqamlar saqlanadi (bor/yo'q, tik/o'tir, baho). Yuzdan faqat
  raqamli iz saqlanadi.
- Parollar faqat `.env` faylida turadi va uni faqat Administrator ocha oladi.
- Dashboard paroli bilan himoyalangan. Uni faqat markaz tarmog'ida ishlating,
  internetga ochmang (router'da "port forwarding" qilmang).
- Barcha ma'lumot markazning o'z monoblokida saqlanadi, tashqariga faqat Telegram hisoboti ketadi.

## 15. Boshqaruv paneli

Brauzerda **http://localhost:8070** (yoki `KAMERACHI.bat` → 12). Windows yoqilganda o'zi
ishga tushadi ("KamerachiPanel" vazifasi). Birinchi kirishda parol o'rnatiladi; parol
`data\panel_auth.json` da faqat xesh ko'rinishida saqlanadi. Parolni unutsangiz — shu faylni
o'chiring va panelni qayta oching.

| Bo'lim | Nima qilinadi |
|---|---|
| Umumiy | Kuzatuv xizmati holati, **Yoqish / Qayta ishga tushirish / O'chirish**, kameralar onlaynmi, zonada kim bor, ogohlantirishlar |
| Kameralar | Tarmoqdan qidirish (IP oralig'i yoki NVR), qo'lda qo'shish, **Tekshirish** (surat va o'lcham), tahrirlash, o'chirish, **Zona** chizish |
| O'qituvchilar | Fotodan yuz qo'shish (3–10 ta), ro'yxat, o'chirish |
| Jadval | Darslar jadvali — xona, kun, vaqt, o'qituvchi, guruh. Saqlashdan oldin tekshiriladi |
| Sozlamalar | Yuz tanish, tik turish, bedjik va rangi, Telegram, hisobot vaqti, dashboard paroli, panel paroli |
| Log | Xizmatning oxirgi xabarlari (parollar yashirilgan) |

- Kamera paroli `.env` faylida (`CAM_<XONA>_PASSWORD`) saqlanadi, `config.yaml`ga yozilmaydi va
  brauzerga qaytarilmaydi.
- Har saqlashda oldingi nusxa `config.yaml.bak` / `schedule.csv.bak` ga yoziladi. Panel
  config.yaml'ni qayta yozganda fayldagi izohlar yo'qoladi.
- O'zgarish kuchga kirishi uchun **Umumiy → Qayta ishga tushirish** ni bosing.
- Panel standart holda faqat shu kompyuterdan ochiladi. Boshqa kompyuterdan ochish kerak bo'lsa:
  `kamerachi panel --host 0.0.0.0` (avval parol o'rnatilgan bo'lishi shart) va firewall'da 8070 port.
### O'rnatish qadamlari (usta)

Yangi o'rnatishda **Umumiy** bo'limining tepasida "🧭 O'rnatish qadamlari" chiqadi: soha → nom va ish
vaqti → kamera → zonalar → (xodimlar) → Telegram → sinov xabari → kuzatuvni yoqish. Har qadam
bajarilganini panel o'zi aniqlaydi (✓), keyingisi ko'k bilan ajratiladi, "Ochish" — kerakli bo'limga
o'tadi. Hammasi bajarilgach karta yo'qoladi. Mijoz joyida shu ro'yxat bo'yicha yursangiz hech narsa
esdan chiqmaydi.

### Soha tanlash

Birinchi ochilishda (yoki **Sozlamalar → Soha**) biznes turini tanlang:

| Soha | Tayyor zona shablonlari |
|---|---|
| 🎓 O'quv markaz | Xona + o'qituvchi zonasi, dars jadvali, yuz tanish (yuqoridagi 1–14-bo'limlar) |
| 🛒 Do'kon / market | Kassa (5 daq. bo'sh → xabar), Navbat (4+ kishi), Savdo zali |
| 💊 Apteka | Prilavka (3 daq.), Navbat (3+), Zal |
| 🍽 Restoran / kafe | Kassa, Tarqatish (5 daq.), Navbat (5+), Zal |
| 🔧 Avtoservis / moyka | Post (15 daq. usta yo'q → xabar), Qabul, Kutish joyi |
| 🏥 Klinika / qabulxona | Registratura (5 daq.), Kutish zali (8+), Koridor |
| 🏭 Sklad / ishlab chiqarish | Ish joyi (10 daq. ishchi yo'q → xabar), Yuklash joyi, Kirish |

O'quv markazdan boshqa sohada:
- **Kameralar → Zonalar:** bitta kamerada bir nechta zona. O'ngdagi shablon tugmasi
  ("+ Kassa", "+ Navbat"...) bilan qo'shasiz, "Chizish" ni bosib rasm ustida chegarasini belgilaysiz.
  Har zonaning turi bor: *joyida odam bo'lsin* (bo'sh qolsa xabar), *navbat* (uzaysa xabar) yoki
  *gavjumlik* (faqat hisobot).
- **Ish vaqti** bo'limi (o'quv markazdagi "Jadval" o'rnida): ochilish/yopilish vaqti va dam olish
  kunlari. Ogohlantirishlar faqat ish vaqtida yuboriladi.
- Kunlik hisobot va xabarlar sohaning so'zlari bilan chiqadi ("Farmatsevt joyida: 92% vaqt",
  "usta joyiga qaytdi").
- Sohani almashtirganda o'quv markaz xonalari o'chmaydi — qaytib o'tish mumkin.

### Kirish eshigi: necha kishi kirdi (anonim)

**Kameralar → Zonalar → "+ Kirish"** (yoki zona turi "Kirish eshigi"):
1. Zonani eshik ustiga, eshikdan biroz kengroq chizing.
2. "Ichkariga" yo'nalishini tanlang — rasmda qizil strelka chiqadi. Qizil uzuq chiziqdan to'liq
   o'tgan odam sanaladi: strelka tomonga — **kirdi**, teskarisiga — **chiqdi**.
3. Natija: kunlik hisobotda "🚪 Kirdi: 342 kishi, chiqdi: 330, eng ko'p kirilgan soat",
   haftalik/oylikda o'tgan davr bilan solishtirish, `/hozir` da "bugun N kishi kirdi".

- Yuz ishlatilmaydi — faqat odam ramkasining harakati. Hech kim tanilmaydi va saqlanmaydi.
- Eshik kamerasi sekundiga 4 marta tahlil qilinadi (boshqalari — har 2 soniyada), shuning uchun
  kompyuter biroz ko'proq yuklanadi.
- Eng yaxshi natija: kamera eshikka yaqin, tepadan-yondan qarasin, odamlar bir-birini to'smasin.
- **Taxminiy hisob**: guruh bo'lib zich kirganda kam sanaydi. Real eshikda hali sinalmagan —
  birinchi kunlarda qo'lda sanash bilan solishtirib ko'ring.

### Xavfsizlik xabarlari va rasm

**Ish vaqti** bo'limidagi "Ogohlantirishlar" qismi:

| Xabar | Qachon |
|---|---|
| 📷 Rasm bilan | Har ogohlantirish (kassa bo'sh, navbat, yopiq vaqtda odam) bilan o'sha kadr keladi: zona sariq, odamlar yashil ramkada. O'chirish mumkin. |
| 🚨 Yopiq vaqtda odam | Yopiq vaqtda yoki dam olish kunida kadrda odam 20 soniyadan ko'p ko'rinsa. "Tinch vaqt" (standart 30 daq.) — ochilishdan oldin va yopilgandan keyin xodim kelib-ketishi uchun signal bermaydigan oraliq. |
| 📵 Kamera uzildi | Kamera 3 daqiqa kadr bermasa; qayta ulanganda ✅ xabar. O'quv markaz rejimida ham ishlaydi. |
| 🌑 Kadr qop-qora | Ish vaqtida kadr 2 daqiqa qop-qora yoki bir xil rang bo'lsa (linza yopilgan, kamera devorga burilgan, chiroq o'chgan). |

| 🎞 Klip | "Yopiq vaqtda odam" signali bilan oxirgi ~10 soniya (Telegram'da ovozsiz video bo'lib o'ynaydi, ~3 MB). |

**Yuzlarni xiralashtirish** (Sozlamalar → Telegram, standart yoqilgan): Telegram'ga ketadigan har
rasm va klipda odamlar boshi piksellanadi — mijoz va o'quvchilar yuzi chiqmaydi. Buning uchun
odam detektori sezgir rejimda ishlaydi (real sinf kadrida 13 kishidan 12 tasi topildi). Juda kichik
yoki deyarli to'liq to'silgan odam topilmay qolishi mumkin — shuning uchun guruhga baribir faqat
ishonchli odamlarni qo'shing. Detektor ishlamasa, xiralashtirilmagan rasm yuborilmaydi (faqat matn).

Rasm va klip faqat Telegram'ga yuboriladi, kompyuterda saqlanmaydi.

### Hisobot bo'limi (panelda)

O'quv markazdan boshqa sohalarda panelda **"Hisobot"** bo'limi bor (o'quv markazda — dashboard):
- **Kun** — soatlar bo'yicha grafik: kassada odam bo'lgan vaqt (%), navbatdagi eng ko'p odam,
  zal gavjumligi, eshikdan kirganlar soni.
- **Hafta / Oy** — kunlar bo'yicha grafik va yuqorida asosiy raqamlar, o'tgan davr bilan
  solishtirib (▲ yaxshilandi / ▼ yomonlashdi). Bugun tugamagani uchun hafta/oyga kirmaydi.
- **Xodimlar jadvali** (yuzidan tanish yoqilgan bo'lsa): kelgan kunlar, kechikish, postda vaqt.
- Ustun ustiga sichqonchani olib borsangiz — aniq qiymat; har grafik ostida "Jadval ko'rinishi".
- "—" — o'sha soat/kun ma'lumot yo'q (kamera o'chiq yoki yopiq), 0 emas.

### Haftalik va oylik hisobot

**Sozlamalar → Telegram → "Haftalik va oylik hisobot"** (standart yoqilgan):
- **Har dushanba** — oxirgi 7 kun; **har oyning 1-kuni** — o'tgan oy.
- Har zona bo'yicha davr natijasi va **o'tgan davr bilan solishtirish**: 🟢 yaxshilandi, 🔴 yomonlashdi
  ("Kassir joyida: 82% vaqt (🟢 ↑32%)").
- **Eng yomon kun** (kassa eng ko'p bo'sh qolgan, navbat eng uzun bo'lgan kun).
- **Xodimlar reytingi** (yuzidan tanish yoqilgan bo'lsa): necha kun keldi, necha marta kechikdi,
  postda qancha turdi.
- Dam olish kunlari va kamera o'chiq kunlar o'rtachaga kirmaydi.
- O'quv markazda: haftalik va oylik o'qituvchilar reytingi.

### Xabarlar tili (o'zbekcha / ruscha)

**Sozlamalar → Telegram hisobot → Xabarlar tili**: "Русский" tanlansa, Telegram'ga keladigan hamma narsa
ruscha bo'ladi — ogohlantirishlar, kunlik/haftalik/oylik hisobot, bot javoblari. Panel o'zbekcha qoladi.
- Ruscha rejimda bot buyruqlari: `/now`, `/today`, `/week`, `/month`, `/help` (o'zbekchalari ham ishlaydi).
- Kamera va zona **nomlari** siz yozgandek chiqadi — ruscha xabar kerak bo'lsa, ularni ham ruscha
  nomlang (masalan "Касса", "Вход").
- O'zgarish kuzatuv qayta ishga tushgach kuchga kiradi.

### Telegram buyruqlari

Botga (yoki bot qo'shilgan guruhga) yozing:

| Buyruq | Javob |
|---|---|
| `/hozir` | Har kamera holati (🟢 ishlayapti / 🔴 uzilgan), zonalardagi odam soni va har kameradan hozirgi kadr (zonalar nomi bilan chizilgan, 6 tagacha rasm). O'quv markazda: xonadagi odamlar soni va tanilgan o'qituvchi. |
| `/bugun` | Bugungi hisobot — hozirgi daqiqagacha (kun tugamagan, raqamlar o'zgaradi). |
| `/hafta` | Oxirgi 7 kun, o'tgan hafta bilan solishtirib. |
| `/oy` | Joriy oy boshidan bugungacha. |
| `/yordam` | Buyruqlar ro'yxati. |

- Faqat **Sozlamalar → Chat id** dagi chatdan kelgan buyruqqa javob beriladi. Bot tokenini
  bilgan begona odam ham kameralarni ko'ra olmaydi.
- Bir buyruq 10 soniyada ko'pi bilan bir marta bajariladi.
- Xizmat o'chiq paytda yozilgan buyruqlar keyin bajarilmaydi.
- O'chirish: **Sozlamalar → "Bot buyruqlari"** belgisini olib tashlang.
- Buyruqlar faqat Windows xizmati (`kamerachi run`) ishlayotganda javob beradi.

### Xodimlarni yuzidan tanish (ixtiyoriy)

1. **Xodimlar** bo'limida har xodimning 3–10 ta toza, yuzi to'g'ri ko'rinadigan fotosini yuklang.
   Har xodimdan **yozma rozilik** oling (mehnat shartnomasiga ilova) — yuz izi biometrik ma'lumot.
2. **Kameralar → Zonalar** da kerakli zonaga **"Yuzidan tanish (xodim)"** belgisini qo'ying
   (masalan Kassa yoki Kirish). Xizmatni qayta ishga tushiring.
3. Natija:
   - xabarda ism: "⚠️ Kassa: Dilnoza 5 daqiqadan beri joyida yo'q", "✅ Dilnoza joyiga qaytdi";
   - kunlik hisobotda "👤 Xodimlar": birinchi va oxirgi tanilgan vaqt (kelish-ketish taxmini),
     kechikish (ochilishdan 5+ daqiqa keyin), har postda qancha turgani, bugun ko'rinmaganlar.

Shartlar va cheklovlar:
- Kamera yuzga yaqin bo'lsin — yuz kadrda kamida ~40 piksel. Butun zalni oladigan keng kamera
  yuzni tanimaydi, faqat odam sanaydi.
- Yuz **faqat belgilangan zona ichida** va faqat u yerda odam bo'lsa tekshiriladi. Mijozlar
  yuzi tanilmaydi va saqlanmaydi — buni ataylab qo'shmadik (rozilik olib bo'lmaydi).
- Yangi qo'shilgan xodim 5 daqiqa ichida, xizmatni qayta ishga tushirmasdan tanila boshlaydi.
- "Kelgan vaqt" — kamera yuzini birinchi ko'rgan payt, aniq turniket emas.
- Jonli monitor va dashboard hozircha faqat o'quv markaz rejimida bor.

## 16. Do'kon rejimi

Kamerachi faqat o'quv markaz uchun emas. Do'konda u **kassa va prilavka bo'sh qolmasligini**, **navbatni** va **zal gavjumligini** kuzatadi. Bu rejimda dars jadvali, o'qituvchi yuzi va bedjik ishlatilmaydi.

**Sozlash:**
1. `config.shop.example.yaml` faylidan nusxa olib, uni `config.yaml` deb saqlang.
2. `shop:` bo'limida do'kon nomini va ish vaqtini (`open_at`, `close_at`) yozing.
3. Har bir kamera uchun zonalarni belgilang. Kamera manzilini 3-bo'limdagidek toping.
   - **post** — xodim doim turishi kerak bo'lgan joy: kassa yoki prilavka. Belgilangan vaqtdan (`max_empty_min`, odatda 5 daqiqa) ko'p bo'sh qolsa, Telegram'ga xabar keladi. Xodim qaytganda yana xabar keladi.
   - **queue** — navbat joyi. Unda `max_people` va undan ko'p odam 2 daqiqadan uzoq tursa, xabar keladi.
   - **traffic** — savdo zali. Bu zona bo'yicha xabar kelmaydi, faqat kunlik hisobotda zal qaysi soatda eng gavjum bo'lgani ko'rsatiladi.
4. Zonani tekshirish uchun `kamerachi check-camera --room kassa-cam` buyrug'ini bering. Natija `data\snapshots\kassa-cam.jpg` faylida chiqadi:
   - zona chegaralari rangli chiziq bilan chiziladi (kassa — sariq, navbat — pushti, zal — havorang);
   - zonadagi odamlar yashil, zonadan tashqaridagilar ko'k ramkada bo'ladi.
5. Kuzatuvni `kamerachi run` buyrug'i bilan ishga tushiring (`KAMERACHI.bat` orqali ham bo'ladi).

**Kundalik ish:**
- Ogohlantirishlar faqat ish vaqtida keladi. Dam olish kunlarini `closed_weekdays` da belgilasangiz, u kunlari ham kelmaydi.
- Kunlik hisobot `autoreport.daily_at` da belgilangan vaqtda keladi. Uni qo'lda olish ham mumkin: `kamerachi report --date 2026-11-12 --send`.
- Kamera uzilib qolsa, kamera ishlamagan vaqt xodimning aybi deb yozilmaydi: kamera qayta ulangach, hisob boshidan boshlanadi.

**Cheklovlar:**
- "Zaldagi odamlar" — bu bir paytda kadrda ko'ringan odamlar soni. Bu kunlik xaridorlar soni emas: bitta xaridor 10 daqiqa yursa, u ko'p kadrda qayta-qayta ko'rinadi.
- `post` zonasi faqat "u yerda odam bormi" degan savolga javob beradi, odamning kimligini aniqlamaydi. Kassada xodim emas, xaridor tursa ham, kassa band hisoblanadi.
- Kamerani zonalar to'liq ko'rinadigan qilib o'rnating. Kassa ustidan, biroz yondan qaraydigan joy eng yaxshisi.
- Do'kon rejimida jonli monitor, sinf kompyuteri agenti va o'qituvchilar reytingi ishlamaydi.

## 16. Demo — mijozga ko'rsatish

Kamera ulamasdan, 5 daqiqada mahsulotni ko'rsatish uchun. **Haqiqiy sozlamalar va bazaga tegmaydi** —
alohida `kamerachi-demo/` papkasida ishlaydi.

- Windows: `KAMERACHI.bat` → **13 — DEMO** → sohani tanlang. Brauzerda http://localhost:8071 ochiladi,
  parol: `demo1234`.
- Terminal: `kamerachi demo --sector restaurant` (`shop`, `pharmacy`, `autoservice`, `clinic`, `warehouse`).

Ichida nima bor:
- 3 ta sun'iy kamera (kassa, zal, kirish eshigi) — chizilgan sxematik rasm, real odam surati yo'q.
- Oxirgi 2 haftalik tayyor ma'lumot: "Hisobot" bo'limida grafiklar, xodimlar (Dilnoza, Sardor) reytingi.
- **Umumiy → Demo ssenariy** tugmalari: "Xodim joyida yo'q", "Uzun navbat", "Yopiq vaqtda odam (video)",
  "Kamera uzildi", "Kunlik hisobot", "Haftalik hisobot". Xabar matni haqiqiy ishdagi bilan aynan bir xil.

Mijoz telefonida ko'rsatish (eng ta'sirli): **Sozlamalar → Telegram** ga demo uchun alohida bot tokeni va
chat id ni kiriting (o'zingizning sinov guruhingiz yoki mijozning o'zi qo'shilgan guruh). Shunda tugma
bosilganda xabar, rasm va video telefonga keladi. Ruscha mijozga — "Xabarlar tili: Русский".

- Demo kuzatuvni ishga tushirmaydi (kamera sun'iy). Haqiqiy o'rnatish — 15-bo'lim.
- Sanalar demo yaratilgan kunga bog'liq. Bir necha kundan keyin "kechagi hisobot" eskirgan bo'lsa,
  BAT menyusi uni har safar yangilaydi; terminalda — `kamerachi demo --reset`.
