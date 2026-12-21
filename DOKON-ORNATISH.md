# Kamerachi — do'konga o'rnatish qo'llanmasi (Windows va Linux)

Bu qisqa qo'llanma joyida, bitta do'konga o'rnatish uchun. Batafsil ma'lumot `QOLLANMA.md` da.

**Natija:** kassa yoki prilavka bo'sh qolsa, navbat uzaysa, yopiq vaqtda odam ko'rinsa yoki kamera uzilsa, Telegram'ga darhol xabar keladi. Har kuni kechqurun hisobot keladi. Kompyuter qayta yoqilganda hammasi o'zi ishga tushadi.

---

## 0. Chiqishdan oldin (uyda, 10 daqiqa)

- [ ] **Fayllar fleshkada:**
  - Windows uchun: `dist/kamerachi-windows.zip` (97 MB, modellar ichida).
  - Linux uchun: `kamerachi` papkasi. `.venv`, `data`, `.env`, `config.yaml` kerak emas.
- [ ] **Telegram bot:**
  1. Telegram'da **@BotFather** → `/newbot` → nom bering va **token**ni nusxalang (`7012345678:AAH...`).
  2. Guruh yarating (masalan "Do'kon nazorati"), botni guruhga qo'shing va guruhga istalgan xabar yozing.
  3. Brauzerda oching: `https://api.telegram.org/botTOKEN/getUpdates` (TOKEN o'rniga o'z tokeningizni qo'ying).
  4. `"chat":{"id":-100...}` dagi son, minus belgisi bilan birga, sizning **chat id**ingiz.
- [ ] **Kamerachidan so'rang:** kamera yoki NVR'ning **IP manzili**, **login va parol**. Eng yaxshisi faqat ko'rish huquqi (Live View) bor alohida foydalanuvchi bo'lsin.

## Kompyuterga talablar

| | Minimal |
|---|---|
| Tizim | Windows 10/11 **yoki** Linux (Ubuntu 22.04+) |
| Protsessor / RAM | 4 yadro (i5), 8 GB |
| Tarmoq | Kameralar bilan **bitta lokal tarmoqda** (iloji bo'lsa LAN kabel) |
| Internet | **O'rnatishda shart** (~300 MB). Keyin faqat Telegram uchun |
| Elektr | Doim yoqiq. UPS bo'lsa yaxshi |

> Do'konda internet yo'q bo'lsa, o'rnatish vaqtida telefondan **hotspot** yoqing.
> Eng qulay sxema: **LAN kabel** kameralar switch'iga yoki NVR'ga ulanadi, **Wi-Fi** esa internetga (Telegram uchun).

---

## 1-A. Windows'ga o'rnatish

1. `kamerachi-windows.zip` ni **`C:\kamerachi`** ga oching. Yo'lda bo'sh joy va kirill harflari bo'lmasin.
2. `C:\kamerachi\KAMERACHI.bat` ni ikki marta bosing va "Administrator ruxsati"ga **Ha** deng.
3. Menyuda **`1`** ni tanlang (O'rnatish). Birinchi marta 5–10 daqiqa davom etadi. O'rnatuvchi:
   - Python va kutubxonalarni **aynan sinalgan versiyada** o'rnatadi;
   - modellarni tekshiradi (SHA256);
   - kompyuterning uyqu rejimini o'chiradi;
   - kuzatuv va panelni **Windows yoqilganda o'zi ishga tushadigan** qilib qo'yadi.
4. Brauzerda panel ochiladi: **http://localhost:8070**. Ochilmasa, menyudan `12` ni tanlang.

Keyin **2-bo'lim**ga o'ting.

## 1-B. Linux'ga o'rnatish

1. Papkani ko'chiring, masalan `~/kamerachi` ga (yo'lda bo'sh joy bo'lmasin).
2. Terminalda:
   ```bash
   cd ~/kamerachi
   chmod +x setup.sh
   ./setup.sh service
   ```
   Bu buyruq:
   - `uv`, Python, kutubxonalar va modellarni o'rnatadi (versiyalar qotirilgan, modellar SHA256 bilan tekshiriladi);
   - **kuzatuv** (`kamerachi.service`) va **panel** (`kamerachi-panel.service`) xizmatlarini yaratadi. Ular kompyuter yoqilganda o'zi ishga tushadi.
3. Agar ekranda `sudo loginctl enable-linger ...` qatori chiqsa, o'sha qatorni bir marta bajaring. Bu kompyuter yoqilishi bilan, tizimga kirilmasa ham, Kamerachi ishlashi uchun kerak.
4. Brauzerda oching: **http://localhost:8070**

Foydali buyruqlar:
```bash
systemctl --user status kamerachi           # kuzatuv holati
journalctl --user -u kamerachi -f           # jonli log
systemctl --user restart kamerachi          # qayta ishga tushirish
./setup.sh demo                             # mijozga demo (port 8071, parol demo1234)
```

---

## 2. Panelda sozlash (Windows va Linux uchun bir xil)

Panel: **http://localhost:8070**

1. **Parol o'rnating.** Birinchi ochilishda panel o'zi so'raydi. Parolni do'kon egasiga yozib bering.
2. **Soha:** **Do'kon** ni tanlang. Dorixona, restoran, avtoservis, klinika va ombor ham bor.
3. **Kameralar → Kameralarni tarmoqdan qidirish:**
   - Tepada kompyuter ulangan tarmoqlar tugma bo'lib chiqadi: `🔌 LAN (kabel)` yoki `📶 Wi-Fi`. **Kameralar turgan tarmoqni** bosing, shunda IP oraliq o'zi to'ldiriladi.
   - Kamera NVR orqali ulangan bo'lsa: "Qayerdan" → **NVR / registrator orqali**, NVR IP manzili va kanallar (`1-16`).
   - Login va parolni kiriting → **Qidirish**. Topilgan kameralar rasmi bilan chiqadi → **Xona sifatida qo'shish**.
4. **Zonalar** (har bir kamera uchun rasm ustida chiziladi):
   | Zona | Qayer | Xabar qachon keladi |
   |---|---|---|
   | **post** | kassa / prilavka | belgilangan daqiqadan (odatda 5) ko'p bo'sh qolsa |
   | **queue** | navbat joyi | belgilangan sondan (odatda 4) ko'p odam 2 daqiqadan uzoq tursa |
   | **traffic** | savdo zali | xabar kelmaydi, faqat hisobotda "eng gavjum soat" |
   | **door** | kirish eshigi | xabar kelmaydi, kirganlar soni hisoblanadi |

   **Muhim:** kassa (post) va navbat (queue) zonasini **bitta kamerada** chizing. Shunda kassa bo'sh, navbatda esa
   mijoz turgan bo'lsa, 1 daqiqada "🛎 kassir yo'q, navbatda N kishi kutyapti" xabari keladi.
5. **Ish vaqti:** ochilish va yopilish vaqti, dam olish kunlari. Ogohlantirishlar faqat ish vaqtida keladi. "Yopiq vaqtda odam" xabari esa faqat yopiq vaqtda keladi.
6. **Sozlamalar → Telegram hisobot:** **Bot token** va **Chat id** ni kiriting, tilni tanlang (o'zbekcha yoki ruscha). "Bot buyruqlari"ni yoqing → **Telegram'ni sinash** tugmasini bosing. Guruhga sinov xabari kelishi kerak.
7. **Umumiy → Kuzatuv xizmati → Yoqish.**

---

## 3. Joyida sinov (ketishdan oldin albatta)

- [ ] Panelda **Kameralar holati** yashil (onlayn).
- [ ] Botga **`/hozir`** yozing. Kadr va zonadagi odamlar soni kelishi kerak.
- [ ] Kassadan **uzoqlashing** va belgilangan vaqtni kuting. **"Kassa bo'sh"** xabari kelishi kerak. Qaytganingizda yana xabar keladi.
- [ ] Kassaga odam turgan kadrda odam ramkasi kassa zonasi ichida bo'lishi kerak (zonani tekshirish uchun panelda rasmni yangilang).
- [ ] **Kompyuterni qayta yoqing.** Panel va kuzatuv o'zi ishga tushganini tekshiring (`/hozir`).
- [ ] Do'kon egasiga panel parolini va Telegram guruhini topshiring.

---

## 4. Muammo bo'lsa

| Belgi | Sabab va yechim |
|---|---|
| Qidiruv kamera topmayapti | Kompyuter kameralar bilan bitta tarmoqdami? Paneldagi tarmoq tugmasidan to'g'ri tarmoqni tanlang. Login va parolni tekshiring |
| "LAN va Wi-Fi bir xil tarmoqda" ogohlantirishi | Bittasini o'chiring yoki kameralarni alohida tarmoqqa qo'ying |
| Parolda `@ # /` belgilari bor | Panel o'zi kodlaydi. `.env`ga qo'lda yozilsa: `@`→`%40`, `#`→`%23`, `/`→`%2F` |
| Kadr buzilgan yoki yashil | Hikvision H.265: kadr ISAPI orqali olinadi. Kamerada **HTTP/ISAPI** yoqilganmi? |
| Telegram xabar kelmayapti | Internet bormi? Token va chat id to'g'rimi? Bot guruhga qo'shilganmi? "Telegram'ni sinash" tugmasi bilan tekshiring |
| "Kamera uzildi" xabari tez-tez keladi | Wi-Fi beqaror, **LAN kabel**ga o'ting |
| O'rnatish yarmida to'xtadi | Internetni tekshiring va qayta ishga tushiring (Windows: menyu `1`, Linux: `./setup.sh service`). Davom etaveradi |
| Linux: panel ochilmayapti | `systemctl --user status kamerachi-panel`, `journalctl --user -u kamerachi-panel` |
| Windows: holat va log | `KAMERACHI.bat` → `8` |

> **Eslatma:** `post` zonasi faqat "u yerda odam bormi" degan savolga javob beradi. Kassada xaridor tursa ham, kassa band hisoblanadi. Kamerani kassa ustidan, biroz yondan qaraydigan qilib o'rnating.
