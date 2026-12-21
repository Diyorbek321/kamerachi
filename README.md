# Kamerachi — sinf kameralari tahlili

O'quv markaz xonalaridagi kameralar va sinf kompyuterlaridan ma'lumot olib,
har bir dars bo'yicha kunlik hisobotni Telegram'ga yuboradi:

- **O'qituvchi dars zonasida bormi** (doska oldi) — daqiqama-daqiqa
- **Kechikish / erta tugatish** — dars jadvali bilan solishtiriladi
- **Darsdan chiqib ketish** — eng uzoq yo'qlik
- **Prezentatsiya / video / PDF ishlatildimi** — sinf kompyuteridagi agent orqali
- Taxminiy o'quvchilar soni

**Do'kon rejimi** (`business: shop`, namuna: `config.shop.example.yaml`):
kassa/prilavka bo'sh qolsa yoki navbat uzaysa — darhol Telegram xabari;
kunlik hisobotda kassa band bo'lgan vaqt, bo'sh qolishlar, navbat va zalning
eng gavjum soati. Batafsil: QOLLANMA, 16-bo'lim. Kod: `src/kamerachi/shop/`.

**Boshqaruv paneli:** `uv run kamerachi panel --open` → http://localhost:8070 — kameralarni
tarmoqdan topish, qo'shish/tekshirish, zona chizish, o'qituvchini fotodan qo'shish, jadval,
Telegram va xizmatni yoqish-o'chirish brauzerda. Kod: `src/kamerachi/panel/`.
config.yaml hali yo'q bo'lsa ham ochiladi (birinchi o'rnatish).

```
Hikvision kamera (RTSP) ──► worker ──► SQLite ◄── server ◄── sinf kompyuteri agenti
                                         │
                       dars jadvali ──► report ──► Telegram
```

## Yuz tanish (2-bosqich)

Zonada 100 ta o'quvchi bo'lsa ham, faqat **ro'yxatdan o'tgan o'qituvchi** hisobga olinadi:

```bash
uv run kamerachi enroll --name "Aliyev Anvar"               # noutbuk kamerasi
uv run kamerachi enroll --name "Aliyev Anvar" --room room-101  # sinf kamerasi oldida
uv run kamerachi teachers                                   # ro'yxat
uv run kamerachi teachers --delete "Aliyev Anvar"           # o'chirish (ishdan ketganda)
```

- Ism **dars jadvalidagi bilan bir xil** bo'lishi kerak.
- Rasm saqlanmaydi — faqat 128 sonli raqamli iz (embedding).
- Yuzlar **faqat dars zonasida** tekshiriladi: o'quvchilar yuzi qayta ishlanmaydi.
- Daqiqa "o'qituvchi bor" = zonada odam **va** yuzi ±`identity_window_min` daqiqa ichida tanilgan.
  O'qituvchi doskaga o'girilganda yuzi ko'rinmasa ham hisob buzilmaydi.
- Jadvaldagi emas, boshqa ro'yxatdagi o'qituvchi tanilsa — "Darsda boshqa o'qituvchi tanildi".
- **Kamera talabi:** yuz kamida ~40 piksel bo'lishi kerak. Asosiy oqim (`.../101`) ishlating;
  `check-camera` yuz o'lchamlarini ko'rsatadi. Taxminiy hisob (4MP, 2560 px eni, yuz ~15 sm,
  doskagacha 8 m): 2.8 mm keng linza → ~20 px (**yetmaydi**), 4 mm → ~30 px (chegarada),
  6 mm → ~45 px (**yetadi**). Ya'ni orqa devorga doska tomonga qaratilgan 6 mm linzali kamera
  kerak bo'ladi — mavjud keng burchakli kamera odam sanash uchun yetadi, yuz uchun emas.
- Modellar: YuNet (MIT) + SFace (Apache-2.0) — tijoratda erkin.

## Tik turish / o'tirish

`posture.enabled: true` — o'qituvchining (zonadagi, yuzi tanilgan odam) tana nuqtalari
RTMPose (OpenMMLab, Apache-2.0) bilan topiladi; son va tizza burchagidan holat aniqlanadi.
Hisobotda: `🧍 Tik turib: 72% · O'tirib: 28%`; tik turish `standing_alert_pct` dan kam bo'lsa — ogohlantirish.
Oyoqlar ko'rinmasa (parta ortida) — holat "noma'lum", foizga qo'shilmaydi.

## Bedjik

`badge.enabled: true` — o'qituvchi gavdasida (yelka–tos oralig'i) belgilangan rangdagi dog' qidiriladi.
Model kerak emas, lekin **shart**: markaz bedjik lentasi (yoki bedjik orqasi) uchun kiyimda kam
uchraydigan bitta yorqin rang tanlaydi — neon-sariq (`yellow`), to'q sariq (`orange`), yashil, ko'k,
pushti, qizil. Kichik oq plastik bedjik kameradan 8 m da ajratib bo'lmaydi; rangli lenta (kaft kattaligida) — bo'ladi.
Hisobotda: `🏷 Bedjik: 85% vaqtda ko'rindi`; `badge_alert_pct` dan kam bo'lsa — "Bedjik taqilmagan".
Sozlash: jonli monitorda gavda atrofida binafsha ramka va `BEDJIK: BOR/YO'Q` chiqadi;
o'qituvchi bir xil rangli kiyim kiysa, rangni almashtiring.

## Modullar — har biznesga o'z funksiyalari

Panel → **Modullar**. Asosiy tahlil (odam aniqlash + zona) doim ishlaydi; qolgan har funksiya alohida
modul va faqat yoqilgani yuklanadi (o'chirilgan modelning xotira va CPU narxi nol).

| Modul | Og'irligi | Soha | Config |
|---|---|---|---|
| Aniq zona tahlili | o'rta | o'quv markaz | `quality.zone_focus` |
| Yuzidan tanish | o'rta | o'quv markaz | `faces.enabled` |
| Tik turish / o'tirish | o'rta | o'quv markaz | `posture.enabled` |
| Bedjik nazorati | yengil | o'quv markaz | `badge.enabled` |
| Jonli monitor | og'ir | o'quv markaz | `live.enabled` |
| Rahbar dashboardi | yengil | o'quv markaz | `dashboard.enabled` |
| Rasmli ogohlantirish / Video klip / Yopiq vaqt | yengil / o'rta / yengil | do'kon va b. | `shop.alert_photos`, `shop.alert_clips`, `shop.after_hours_alert` |
| Mijoz kutyapti | yengil | do'kon va b. | `shop.waiting_alert`, `shop.waiting_alert_sec` |
| Avtomatik hisobot, Yuzlarni xiralashtirish | yengil | hammasi | `autoreport.enabled`, `privacy.blur_faces` |

Tayyor to'plamlar: **Minimal**, **Tavsiya**, **To'liq**. Sahifa kamera soni va tahlil oralig'iga qarab
taxminiy CPU/RAM yuklamasini ko'rsatadi (o'rtacha i5 noutbukda o'lchangan qiymatlar, kod: `modules.py`).
O'chirilgan modulning ustuni hisobot va dashboardda ko'rinmaydi. O'zgarish xizmat qayta ishga tushganda kuchga kiradi.

## Aniqlikni o'lchash

**Aniq zona tahlili** (`quality.zone_focus: true`): detektor kadrni 640 px ga kichraytiradi, shuning uchun
2560 px kadrda uzoqdagi odam yo'qolib qoladi. Bu modul dars zonasini asl o'lchamda kesib, uni qo'shimcha
tekshiradi, keyin natijalarni birlashtiradi (bir odam ikki marta sanalmaydi). Zona kadrning 60% idan katta
bo'lsa, kesishdan foyda yo'q va o'tkazib yuboriladi.

Yaxshilanishni raqam bilan tasdiqlash uchun:

```bash
uv run kamerachi eval-capture --room room-101 --count 100 --every 30   # data/eval/room-101/*.jpg + labels.csv
# labels.csv: har kadrga teacher=1 (zonada o'qituvchi bor) yoki 0
uv run kamerachi eval --room room-101                                   # oddiy va aniq zona tahlilini solishtiradi
```

## Baho va reyting

Har bir darsga 0–100 baho: vaqtida kelish/tugatish 25, zonada bo'lish 25, tik turish 15
(60%+ = to'liq), bedjik 10, material 15 (dars vaqtining 30%+ = to'liq). Og'irliklar — `scoring:`.
O'lchanmagan mezon (bedjik o'chirilgan, agent yo'q, oyoqlar ko'rinmagan) **hisobga olinmaydi** va
qolganlari normallashtiriladi — o'qituvchi tizim cheklovi uchun ball yo'qotmaydi.
Kamera ishlamagan darsga baho qo'yilmaydi.

```bash
uv run kamerachi rating --days 7 --send     # haftalik reyting -> Telegram
```
`kamerachi run` ishlayotgan bo'lsa, haftalik reyting dushanba kuni o'zi yuboriladi.
Reytingda har o'qituvchi yonida o'tgan davr bilan farq (`🟢 ↑6`, `🔴 ↓4`, `=`) va umumiy o'rtacha ball
chiqadi (haftalikda — o'tgan hafta, oylikda — o'tgan oy bilan).

## Mijoz kutyapti (do'kon va b.)

Post zonasi (kassa) bo'sh, unga bog'langan navbatda esa odam `waiting_alert_sec` (standart 60) soniya
ketma-ket tursa — rasmli xabar: `🛎 Kassa: kassir yo'q, navbatda 2 kishi kutyapti`. Bir xil xabar
`alert_cooldown_min` ichida takrorlanmaydi. Kunlik hisobotda: `🛎 Mijoz kassirsiz kutdi: 7 daqiqa`.

Bog'lanish: kamerada bitta post bo'lsa — o'sha kameradagi barcha navbat zonalari avtomatik. Bir nechta
post bo'lsa (masalan, restoranda Kassa va Tarqatish), qaysi biri navbatga xizmat qilishini yozing:

```yaml
- {id: kassa, name: Kassa, kind: post, polygon: [...], serves: [navbat]}
```

## Kamera nazorati

Telegram'ga o'zi xabar beradi (do'kon va o'quv markaz):

| Holat | Qachon | Xabar |
|---|---|---|
| Uzildi | 3 daqiqa kadr yo'q | 📵 … / ✅ qayta ulandi |
| Qop-qora | ochiq vaqtda 2 daqiqa (faqat do'kon) | 🌑 … |
| Burilgan | ko'rinish 5 daqiqa asosdan boshqacha | 📐 … zonalarni panelda tekshiring (do'konda kadr rasmi bilan) |
| Xira | tiniqlik 10 daqiqa asosning ~⅓ idan past | 🌫 … linzani arting |

Asos ko'rinish ishga tushganda birinchi kadrdan olinadi va kun bo'yi sekin yangilanadi. Qorong'i va
tungi IK (oq-qora) kadrlar tekshirilmaydi. Kamera ataylab burilgan bo'lsa, 1 soatdan keyin yangi ko'rinish
asos bo'ladi (zonalarni qayta chizishni unutmang). Kod: `view_guard.py`.

## Dashboard

**Panelda (tavsiya):** `kamerachi panel` → **Hisobot** bo'limi (o'quv markaz rejimida):
*Kunlik* (darslar jadvali), *Reyting* (7/30/90 kun, o'tgan davr bilan solishtirish) va
*O'qituvchi* sahifasi (kunlik baho grafigi, mezonlar bo'yicha kuchli/zaif tomonlar, darslar tarixi).
**Excel (CSV)** tugmasi — `;` ajratgichli UTF-8 fayl; **Chop etish / PDF** — brauzerning
"PDF sifatida saqlash" orqali A4 yotiq varaq. Kod: `edu_report.py`, `panel/routes_edu.py`, `panel/static/edu.js`.

Eski alohida sahifa (token bilan, panel parolisiz):
`dashboard.enabled: true` + `dashboard.token` — `server` ishlaganda **http://SERVER:8080/dashboard**:
kunlik darslar jadvali (kechikish, zonada, tik turib, bedjik, material, baho, ogohlantirishlar)
va 7/30/90 kunlik reyting. Kirish — token bilan (brauzerda 7 kun eslab qoladi).
`*` belgili foiz — namuna kam, bahoga kirmagan. Hisob jadval va bazadagi namunalardan
har safar qayta qilinadi, shuning uchun `prune --days` reyting tarixini ham qisqartiradi.

## Jonli monitor

`live.enabled: true` — worker ishlaganda brauzerda: **http://127.0.0.1:8090**.
Video ustida: zona (sariq), o'qituvchi (yashil ramka + skelet + TIK TURIBDI/O'TIRIBDI),
yuz ustida ism va o'xshashlik (notanish — qizil), yonida holat paneli.
Sinf videosi maxfiy: standart faqat shu kompyuterdan ochiladi; tarmoqqa ochish uchun
`host: 0.0.0.0` va `token` majburiy (`http://IP:8090/?token=...`).

## Markaz monoblokiga o'rnatish (Windows 10/11)

To'liq qo'llanma: **QOLLANMA.md** (zip ichida `QOLLANMA.html`). Qisqacha:

1. `uv run --with markdown python tools/build_windows_zip.py` → `dist/kamerachi-windows.zip`
   (modellar ichida, `.bat`/`.ps1` Windows formatida).
2. Monoblokda `C:\kamerachi` ga oching → **`KAMERACHI.bat`** (menyu, Administrator so'raydi):
   1 o'rnatish → 3 kameralarni topish → 2 sozlamalar → 4 zona → 1 to'liq ishga tushirish →
   5 o'qituvchilar.
3. Kamerachi Task Scheduler'da `SYSTEM` nomidan, Windows yoqilganda ishga tushadi
   (`python -m kamerachi.cli --log-file data\kamerachi.log run`), yiqilsa 1 daqiqada qayta.
4. Sinf kompyuterlari: `sinf-agenti\ORNATISH.bat` — PowerShell agenti (o'rnatish shart emas),
   har kirishda yashirin ishga tushadi. Python agenti (`agent/classroom_agent.py`) ham ishlaydi.

## Markaz kameralarini ulash

1. **Kamerachilardan oling:** NVR (yozuvchi) IP manzili, login/parol, qaysi kanal qaysi xona.
   Tahlil uchun alohida foydalanuvchi oching (NVR → Configuration → User Management,
   huquqi faqat "Live View") — admin parolini bermang.
2. **NVR'da RTSP yoqiq bo'lsin:** Configuration → Network → Advanced → Integration Protocol
   (ba'zi modellarda "Enable RTSP"); RTSP port odatda 554.
3. **Monoblok shu tarmoqda bo'lsin:** `ping 192.168.1.64` (NVR IP) javob berishi kerak.
4. **Kanallarni tekshiring** (config.yaml hali kerak emas):
   ```powershell
   .venv\Scripts\kamerachi.exe scan-nvr --host 192.168.1.64 --user kamerachi --channels 1-32
   ```
   `data\scan\kanal-01.jpg ...` — har kanaldan surat; `data\scan\rooms.yaml` — config.yaml
   uchun tayyor shablon. Suratga qarab har kanalga xona nomi va id yozing.
5. Har xona uchun `check-camera --room room-101` → zonani chizing (yuqoridagi "Sozlash tartibi").

**NVR'siz — kameralarning o'zidan** (monoblok kameralar bilan bitta routerda tursa, masalan
boshqa filialda): video filiallar orasidagi kabeldan o'tmaydi, NVR o'chsa ham tahlil davom etadi.
```powershell
.venv\Scripts\kamerachi.exe scan-cameras --from 192.168.1.2 --to 192.168.1.254 --user kamerachi
```
IP oralig'idagi har bir kamerani topadi (RTSP port 554), suratini `data\scan\kamera-*.jpg` ga
va shablonni `rooms.yaml` ga yozadi. Kameralar IP'sini NVR'dagi Camera Management ro'yxatida
yoki SADP dasturida ham ko'rish mumkin. Login/parol — kameraning o'ziniki (NVR'niki emas
bo'lishi mumkin); hamma kamerada bir xil foydalanuvchi bo'lsa, `.env` da bitta `CAM_PASSWORD` yetadi.

**Monoblok faqat Wi-Fi orqali ulansa — surat rejimi.** Video o'rniga har `sample_interval_sec`
da bitta to'liq o'lchamli JPEG olinadi (Hikvision ISAPI, Digest kirish):
```yaml
camera_url: "http://kamerachi:${CAM_PASSWORD}@192.168.1.20/ISAPI/Streaming/channels/101/picture"
```
Tarmoq yuki: 30 kamera × ~0.5 MB / 5 s ≈ **25 Mbit/s** (video bilan ~150 Mbit/s). Yuz tanish
ishlaydi (o'lcham to'liq), CPU ham tejaladi; jonli monitor esa har 5 s yangilanadi.
`scan-cameras ... --snapshot` shablonni shu ko'rinishda beradi. NVR kanallari uchun ham ishlaydi
(`http://NVR_IP/ISAPI/Streaming/channels/101/picture`). Baribir kabel ishonchliroq:
USB–Ethernet adapter yoki elektr tarmog'i orqali adapter (Powerline) bilan.

Kodek: kamera oqimi **H.264** yoki H.265 bo'lsin; "H.264+/H.265+" (Smart Codec) ba'zan
kadrlarni buzadi — muammo bo'lsa o'chiring. NVR orqali 30 ta asosiy oqim NVR'ning tarmoq
chegarasiga yetishi mumkin — kameralar monoblokdan to'g'ridan-to'g'ri ko'rinsa, ularning
o'z IP manzilidan ulaning (`rtsp://...@KAMERA_IP:554/Streaming/Channels/101`).

## Boshqa kompyuterda ishga tushirish (bitta buyruq)

Do'konga joyida o'rnatish: **DOKON-ORNATISH.md** (Windows va Linux).

```bash
./setup.sh          # o'rnatadi va panelni ochadi: http://localhost:8070
./setup.sh demo     # demo panel: http://localhost:8071 (parol demo1234)
./setup.sh install  # faqat o'rnatish
./setup.sh service  # do'kon/markaz uchun: kompyuter yoqilganda o'zi ishga tushadi (systemd)
```

Har kompyuterda aynan bir xil narsa o'rnatiladi: Python `.python-version` bo'yicha, kutubxonalar
`uv.lock` bo'yicha (`--frozen`), modellar `models/SHA256SUMS` bo'yicha tekshiriladi.
Windows'da shu ishni `windows/install.ps1` qiladi. Repoga **kirmaydi** (qo'lda ko'chiriladi):
`.env`, `config.yaml`, `schedule.csv`, `data/` (baza va o'qituvchilar yuz izlari).

## O'rnatish (Linux server)

```bash
uv sync
cp config.example.yaml config.yaml
cp schedule.example.csv schedule.csv
cp .env.example .env            # parollar va tokenlarni to'ldiring (config.yaml yonidagi .env o'zi o'qiladi)
uv run kamerachi download-model # YOLOX odam aniqlash modeli (~36 MB, Apache-2.0)
```

## Sozlash tartibi

1. **Kamera manzili.** Hikvision: `rtsp://admin:PAROL@IP:554/Streaming/Channels/102`
   (`102` = 1-kanal substream; NVR'da 3-kanal → `302`). Parolda `@`, `#`, `/` bo'lsa,
   URL-kodlang: `@` → `%40`, `#` → `%23`, `/` → `%2F`.
2. **Kamerani tekshirish va zona chizish:**
   ```bash
   uv run kamerachi check-camera --room room-101
   ```
   `data/snapshots/room-101.jpg` da 0.1 qadamli to'r chiziladi. Doska oldidagi
   joyni to'r bo'yicha o'qib, `teacher_zone` ga yozing va qayta tekshiring.
   Yashil to'rtburchak — zonadagi odam, ko'k — zonadan tashqari.
3. **Dars jadvali** — `schedule.csv` (Excel'dan "CSV UTF-8" qilib saqlash mumkin):
   `room_id,weekday,start,end,teacher,group`; hafta kuni `du se ch pa ju sh ya` yoki `1..7`.
   ```bash
   uv run kamerachi check-schedule
   ```
4. **Ishga tushirish:**
   ```bash
   uv run kamerachi run      # hammasi birga: tahlil + server + avtomatik hisobot
   # yoki alohida: kamerachi worker / kamerachi server
   uv run kamerachi report --send            # bugungi hisobot -> Telegram
   uv run kamerachi report --date 2026-11-09 # istalgan kun
   ```
   `run` ishlayotganda kunlik hisobot (21:00) va dushanba kungi reyting o'zi yuboriladi
   (`autoreport:` bo'limi) — cron kerak emas.

## Sinf kompyuteri agenti (Python varianti)

`agent/classroom_agent.py` — faqat standart Python kutubxonasi. Bitta `.exe` qilish:

```bat
pip install pyinstaller
pyinstaller --onefile --noconsole agent\classroom_agent.py
```

Har bir kompyuterda Task Scheduler → "At log on":

```bat
classroom_agent.exe --server http://192.168.1.10:8080 --room room-101 --token <AGENT_TOKEN_101>
```

Agent har 15 soniyada faol oynaning dastur nomi va sarlavhasini (200 belgigacha) yuboradi.
Server uni toifaga ajratadi: PowerPoint/Google Slides → prezentatsiya, YouTube/VLC → video,
PDF/Word → hujjat. Qoidalar: `src/kamerachi/agent_rules.py`.

## Unumdorlik

O'lchangan (Intel i5-1155G7, CPU): odam aniqlash ~65 ms, yuz ~7 ms + ~5 ms, holat ~10 ms,
bedjik ~1 ms — bitta xona kadri jami **~0.1 s**. Bitta yadro taxminan `0.1 × xonalar soni / sample_interval_sec`
band bo'ladi. Tavsiya: `sample_interval_sec: 5` (daqiqada 12 namuna — hisob aniqligi uchun yetarli).
Bundan tashqari har bir kamera oqimini o'qish (dekodlash) ham CPU oladi — substream (`...02`) arzonroq,
asosiy oqim (yuz uchun kerak) qimmatroq. 15+ xona uchun alohida mini-PC yoki NVIDIA GPU.
10+ xona uchun NVIDIA GPU (`onnxruntime-gpu`) yoki yengilroq model tavsiya etiladi.

## Huquqiy talablar

- Har bir o'qituvchidan kamera tahlili va kompyuter monitoringi uchun **yozma rozilik**
  oling (mehnat shartnomasiga qo'shimcha band).
- Ma'lumot faqat markaz serverida saqlanadi; video saqlanmaydi, faqat raqamlar saqlanadi.

## Ishlab chiquvchi uchun

```bash
uv run pytest            # testlar + qamrov
```

| Modul | Vazifasi |
|---|---|
| `config.py` | YAML + `${ENV}` o'qish, tekshirish |
| `camera.py` | RTSP o'qish, qayta ulanish, eng so'nggi kadr |
| `detector.py` | YOLOX ONNX, odam aniqlash |
| `geometry.py` | zona ichidami |
| `worker.py` | asosiy sikl |
| `server.py` | agent API (token, rate limit) |
| `analyzer.py` | dars bo'yicha tahlil |
| `frame_analysis.py` | bitta kadr: odamlar, zona, yuz, holat |
| `faces.py`, `enroll.py` | yuz topish/tanish, ro'yxatdan o'tkazish |
| `posture.py` | tana nuqtalari va tik/o'tir |
| `live.py`, `live_server.py` | jonli monitor (MJPEG) |
| `badge.py` | bedjik (rang bo'yicha) |
| `scoring.py`, `daily.py` | baho, reyting, kunlik hisob |
| `dashboard.py`, `dashboard_html.py` | dashboard (login, kunlik, reyting) |
| `report.py`, `telegram.py` | hisobot va yuborish |
| `autoreport.py` | avtomatik kunlik hisobot va haftalik reyting |
| `env_file.py` | `.env` o'qish (Windows uchun) |
| `snapshot.py` | surat rejimi (ISAPI JPEG, Wi-Fi uchun) |
| `scan.py` | NVR kanallari / IP oralig'idagi kameralarni topish (`scan-nvr`, `scan-cameras`) |
| `windows/` | monoblokka o'rnatish skriptlari |
