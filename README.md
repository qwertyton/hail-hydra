# Ragnarok: The New World Bot (MuMu Player)

บอทช่วยเล่น **Ragnarok: The New World (SEA)** บนโปรแกรมจำลอง **MuMu Player** ผ่าน ADB + การมองภาพบนจอ (OpenCV template matching)
ตอนนี้รองรับ:

- **เดินเควสออโต้** — คลิกแผงเควสซ้ายบนให้ตัวละครวิ่งตามเป้าหมาย + จัดการสิ่งที่ขวางอยู่ระหว่างทาง
- **คลิก "แตะเพื่อข้าม" อัตโนมัติ** — ทั้งแบบตัวอักษรสีขาว (white_text) และแบบป้ายสีขาวมุมขวาบน + ลูกศรบทสนทนากลางจอ
- **ปุ่มโต้ตอบลอย ๆ** — เปิดหีบ / เก็บของ / พูดคุย (`interact_pill`) โดยคลิกส่วนหัวปุ่มที่เจอบนจอ
- **ปิดป็อปอัป / ใช้ไอเทม** — การ์ดไอเทมที่เด้งขึ้นมาให้กดปุ่ม "ใช้" สีน้ำเงิน (`item_use_btn`) ก่อนเสมอ ถ้าไม่มีค่อยกดปุ่ม X แดง (`popup_x_red`) รวมถึงปุ่ม X หัวหน้าต่างสีน้ำเงิน (`popup_close`)
- **ตามมือสอนการเล่น (มาก่อนแผงเควสเสมอ)** — เจอรูปมือชี้ (`tutorial_hand*` ใน `ALWAYS_CLICK_TEMPLATES`) ให้คลิกตำแหน่งที่มือชี้ทันที *ก่อน* จะไปคลิกแผงเควส เช่น `tutorial_hand_autopotion` (มือชี้ช่องไอเทม "เปิดอุปกรณ์ฟื้นฟูอัตโนมัติ" ในกระเป๋า — sidecar มี `click_offset` ชี้ที่ช่องไอเทม)
- **ปิดหน้าต่างเพิ่มเติมที่ไม่ใช่เควส** — หน้าช่องเก็บของ (`inventory_title`) และแผนที่โลก (`map_title`) ถ้าไม่มีมือแนะนำแล้วจะกดลูกศรย้อนกลับมุมซ้ายบนเพื่อกลับเข้าเกม
- **ปิดการติดตามเควส “แนวทางการเล่น” / “[ไกด์]”** — ถ้าเห็นแท็ก `[แนวทางการเล่น]` หรือ `[ไกด์]` บนแผงเควสหน้าเกม บอทจะเปิดหน้าเควสให้เอง (`handle_quest_guide_hud`) แล้วปิดเฉพาะรายการที่เกี่ยวข้อง: แท็บ “การเดินทาง” ถ้าเจอแท็ก `[งานมอบหมาย]` (`quest_board_assigned_label`) ในรายการจะคลิกเลือกแถวนั้นก่อนเป็นอันดับแรก (ไม่กด “ไป”) จากนั้นปิดเฉพาะแถว “แนวทางการเล่น” (`quest_howto_label`) ส่วนแท็บ “ไกด์” จะปิดเควส `[ไกด์]` ทุกแถวที่ยังเป็นไอคอนตาเขียว (`quest_track_on`) โดยคลิกเลือกแถวแล้วกดตาที่แผงรายละเอียดมุมขวาบน — ถ้ามีหลายรายการจะเลื่อนรายการในแท็บไกด์ดูจนสุดแล้วเลื่อนกลับขึ้นบน (`handle_quest_guide_tracking`) และไม่แตะเควสอื่นในแท็บการเดินทาง
- **เควส "ลองขัดขืนดู" (วันอันแสนธรรมดา - ภาคต้น)** — เจอข้อความ "ลองขัดขืนดู" (`quest_resist_soldier`) บนแผงเควส -> เปิดกระเป๋าด้วยไอคอนกระเป๋ามุมขวาบน (`inventory_open_btn`) -> ไปแท็บ Gear -> แตะไอเทมธนู "เคปซิโบว์" (`inventory_bow_kepchi`) -> กด "แทนที่" (`inventory_equip_replace`) -> ปิดกระเป๋า -> **กดปุ่มสกิลรูปธนูมุมขวาล่างเองซ้ำ ๆ** (`RESIST_SKILL_BTN_POINT` = `(868, 427)`) จนจบขั้น (ไม่ใช้ auto battle เพราะมีแผงเควส) — ถ้าสวมธนูอยู่แล้ว (`inventory_bow_equipped`) จะข้ามการเลือกไอเทมแล้วไปกดสกิลต่อทันที
- **กันค้าง (stuck timeout)** — ถ้าหน้าจอเหมือนเดิมไม่เปลี่ยนเลยติดกันนานเกิน `stuck_timeout` วินาที (ค่าเริ่มต้น 60) บอทจะ log warning แล้ว **ปิด/เปิดเกมใหม่** (`am force-stop` + `start_app`) จากนั้นเล่นต่อเอง (รวมถึงหน้าล็อกอิน/title ถ้าจำเป็นต้องล็อกอินใหม่) — ตั้ง 0 เพื่อปิดฟีเจอร์
- **กันคลิกผิดแอปตอนเกมยังไม่เปิด** — ก่อนแตะ/ปัด/พิมพ์ทุกครั้งบอทจะเช็คว่าแอปที่อยู่หน้าจอตรงกับ `package` ใน `config.json` ไหม ถ้ายังไม่เปิดเกมหรือหลุดไปหน้า Home/แอปอื่น บอทจะ **สั่งเปิดเกมแล้วรอจนขึ้นหน้าเกมก่อน โดยไม่แตะหน้าจออื่นเลย** (กันเผลอเข้าแอปอื่นจากหน้า Home)
- **เลือกอาชีพตอนเปลี่ยนคลาส**
  - ทดลองอาชีพ (Lv.10): เลือก **Archer (นักธนู)** — `class_option_archer`
  - หน้าเปลี่ยน **Class T1**: เลือกการ์ด Archer -> กด "รับเคส" -> ยืนยันในกล่องยืนยัน (`class_t1_archer*`, `class_t1_accept`, `class_confirm_yes`)
  - หน้า **Class T2** ("สาย Class" ของ Archer): เลือก **Bard (นักดนตรี)** — `class_t2_bard` (sidecar มี `click_offset` ชี้ปุ่ม "เลือก" ฝั่ง Bard) → กล่องยืนยันใช้ `class_confirm_yes` ตัวเดียวกับ T1
  - เควสเปลี่ยนอาชีพ Bard ที่เมือง Lutie: ตอบข้อสอบกับ Aiello (`choice_aiello_yes`, `quiz_bard_idun`, `quiz_bard_assassin_buff`) → ยืนยันเปลี่ยนอาชีพ (`choice_bard_confirm`)
- **ตอบคำถาม/ข้อสอบเปลี่ยนอาชีพ**
  - สาย Archer (T1): `quiz_vultures_eye`, `quiz_falcon`, `quiz_blitz_beat`
  - ข้อสอบก่อนเลือก Class 2: `quiz_t2_alchemist`, `quiz_t2_double_strafe`, `quiz_t2_adl_hunter`
- **เลือกคำตอบในบทสนทนา** — `choice_ready`, `choice_ask_eden`, `choice_bard_confirm`, `choice_aiello_yes`
- **อัปเกรดสกิลอัตโนมัติ** — เมนูสกิลแท็บพื้นฐาน (กด `+` แล้ว `✓`) และแท็บ T1 (กด "อัปแต้มทั้งหมด" แล้ว `✓`)
- **อัปแต้ม Stats อัตโนมัติ** — ติ๊ก "อัปแต้มอัตโนมัติ" -> ยืนยัน -> ปิดหน้าจอ
- **ป็อปอัปเลือกเอฟเฟกต์อาชีพ** — เลือกการ์ดแล้วกดยืนยัน (`effect_confirm_*`)
- **Auto battle** — กดปุ่ม "อัตโนมัติ" -> เลือก "มอนสเตอร์ทั้งหมด" (`auto_label_off` / `auto_target_all`) **เฉพาะตอนที่ไม่มีแผงเควสบนจอ** (ถ้ามีเควส บอทจะไม่แตะปุ่มอัตโนมัติเลย)
- **ตัวละครตาย** — เจอข้อความ "กลับไปยังจุดบันทึก" บนหน้าจอตาย (`death_savepoint_btn` white_text) -> กดปุ่มกลับไปยังจุดบันทึกเพื่อฟื้นคืนชีพที่จุดเซฟทันที (`handle_death_screen`)
- **Brave Trials (Pet)** — เริ่มด่าน -> ส่ง Pet ลงสนาม -> เริ่มท้าทาย (ปุ่ม "การต่อสู้") แล้วปล่อยให้ auto battle ต่อสู้ในสนาม (ไม่กดปุ่มถ้าติดเลเวลและจะกดย้อนกลับออกมา)
- **บอร์ดเควส (Quest Board)** — เจอการ์ดกิจกรรม "บอร์ดเควส" (`board_quest_activity`) -> กด "ไป" -> หน้า `board_title` -> กด "เริ่มงานมอบหมาย" (`board_start_button`) แล้วเควสจะเข้าสู่รายการเป้าหมายให้บอทเดินทำต่อตามปกติ
- **โหมดกล้องถ่ายรูป (เควสที่ต้องกดถ่ายรูป)** — เจอหัว "กล้อง" (`camera_mode_title`) -> กดปุ่มชัตเตอร์รูปกล้องมุมขวาล่าง (`photo_shutter_btn`) -> ปิดภาพตัวอย่างด้วย X (`photo_preview_close`) -> ย้อนกลับออกจากโหมดกล้อง (ลูกศรซ้ายบน `(35, 28)`)
- **เกมจิ๊กซอว์ (เควส "ปะติดปะต่อคำสั่งรับสมัคร")** — เจอหัวข้อ "เกมจิ๊กซอว์" (`jigsaw_title`) -> ลากสลับช่อง 1↔9 `(520,155)->(744,382)` แล้ว 2↔8 `(631,155)->(631,382)` (ตัวต่อชุดนี้ shuffle แบบเดิมทุกครั้ง แก้แล้วเกมปิดหนังสือเอง) -> ถ้ายังเปิดอยู่กดปิดที่ `(919, 42)` (`handle_jigsaw`)
- **หน้า Forge (เควส Build Master "Forge Gear 1 ชิ้น")** — เจอหัว "Forge" (`forge_title`) -> เปิด Wishlist (`forge_wishlist_btn`) -> เลือกการ์ดสกิลแรก -> ปิด Wishlist (`forge_popup_checked` = เลือกแล้ว) -> กด Forge (`forge_wishlist_selected` = เลือกสกิลแล้ว) -> หน้าผลลัพธ์ "สร้างสำเร็จ" (`forge_result_replace`) กด "แทนที่" -> กดย้อนกลับออกจากหน้า Forge (`handle_forge`)
- **หน้า Wish (เควส "Pet แสนพิเศษ: ได้รับ Pet 1 ตัว" / เควส "อธิษฐาน 10 ครั้ง")** — เจอหัว "Wish" (`wish_title`) -> กด "ฟรี อธิษฐาน 1 ครั้ง" (`wish_free_btn`) -> ป็อปอัป Wishlist Pet (`wishlist_popup_title`) เลือกการ์ด Sohee `(699,183)` + Garm Baby `(462,270)` แล้วแตะพื้นที่ว่างเพื่อปิด -> กดฟรีอธิษฐานอีกครั้ง -> กด "รับ" (`wish_receive_btn` / `wish_result_claim`) -> ออกจากหน้า Wish ด้วยลูกศรย้อนกลับ; **ถ้าเควสต้องอธิษฐาน 10 ครั้ง** จะกดปุ่ม "x10 อธิษฐาน 10 ครั้ง" (`wish_x10_btn`) **ครั้งเดียวต่อการเข้าใช้ Wish 1 ครั้ง** (กันเผาตั๋วซ้ำระหว่างที่ยังอยู่ในหน้า Wish) -> กด "รับ" ผลลัพธ์ (`wish_result_claim`) -> ออกจากหน้า Wish (`handle_wish`)
- **เปลี่ยน Class 2 (Bard) เสร็จแล้วสลับ id อัตโนมัติ (login list)** — เมื่อกดยืนยัน `choice_bard_confirm` และกลับเข้าหน้าเกมปกติ (เห็นแผงเควส) บอทจะบันทึกว่า id นี้เปลี่ยน Class 2 เสร็จแล้ว -> กลับสู่หน้าล็อกอินผ่านเมนูในเกม (≡ -> ตั้งค่า -> กลับสู่หน้าล็อกอิน -> ยืนยัน) -> หน้า title -> ไอคอน "บัญชี" -> "เปลี่ยนบัญชี" -> กรอก id/pass ของบัญชีถัดไปจาก `accounts.txt` -> ล็อกอิน -> เลือกเซิร์ฟเวอร์ -> "ผจญภัยต่อ" -> ทำเควสต่อ (ข้าม id ที่อยู่ใน `done_ids` แล้ว; ถ้าทุก id เสร็จหมดจะไม่สลับต่อ) — จะปิด/เปิดเกมใหม่เฉพาะตอนค้าง (`stuck_timeout`) เท่านั้น ? when the last account in accounts.txt is done, the bot force-stops the game and stops immediately; it never wraps back to account #1.
  - **ตรวจอาชีพอัตโนมัติ** — หลังเข้าเกม บอทจะเปิดหน้า "ข้อมูลตัวละคร" (`stats_screen_title`) ดูป้ายอาชีพ (`class_bard_badge`) ถ้าเป็น **Bard อยู่แล้ว** จะบันทึกว่า id นี้เสร็จแล้วและเปลี่ยน id ถัดไปทันที (ไม่ต้องเล่นเควสต่อ); ถ้ายังไม่ใช่ Bard จะปิดหน้าแล้วเล่นต่อ (ตรวจบัญชีละครั้ง)
  - **รันครั้งแรก** (state ยังเป็น `current_index = -1` คือยังไม่เคยเริ่มด้วยรายการบัญชี) บอทจะเริ่มที่ **บัญชีแรก (id 1, บรรทัดแรกของ `accounts.txt`) เสมอ** โดยรีสตาร์ทเกมแล้วล็อกอินให้ก่อน แล้วค่อยเล่น; ครั้งต่อ ๆ ไปจะใช้บัญชีที่ค้างอยู่ใน `state.json` ต่อ ไม่ย้อนกลับไป id 1
- **เข้าเกมจากหน้า title / เลือกตัวละครอัตโนมัติ** — ปิดป็อปอัป (อีเวนต์/โปรโมชัน LINE `promo_popup_close`) -> แตะหน้าจอ (`title_tap_text`) -> กด "ผจญภัยต่อ" (`char_continue_btn`)
- **โครงไฟล์บัญชี `accounts.json`** — เตรียมไว้สำหรับฟีเจอร์สลับบัญชีอัตโนมัติ (ยังไม่ต่อขั้นตอนล็อกอินจริง)

> ⚠️ การใช้บอท/สคริปต์อัตโนมัติในเกมออนไลน์อาจผิดข้อตกลงการใช้งานและเสี่ยงถูกแบน ควรใช้กับบัญชีของคุณเองและรับความเสี่ยงเอง

---

---

## Windows executable (release)

> **v2.0.0** — native **960x540** (เร็วขึ้นเพราะไม่ขยาย/ย่อภาพตอนรัน), template ใหม่จากภาพจริง 960x540 + fallback template เดิมย่อ ×0.6, threshold ห้ามต่ำกว่าเดิม

Release asset `hail-hydra-windows-x64.zip` contains the `hail-hydra/` folder with `hail-hydra-gui.exe`, `hail-hydra.exe`, **`Run-Hail-Hydra.bat` (double-click to start)**, required DLLs, `templates/`, `config.json`, `accounts.example.txt`, `accounts.example.json`, `README.md` and `bot/ocr.ps1`. Extract the whole folder, edit `accounts.txt` when prompted, then double-click `Run-Hail-Hydra.bat` for normal use (it opens the GUI window `hail-hydra-gui.exe`); or run from inside it:

```powershell
cd D:\project\hail-hydra\dist\hail-hydra
.\hail-hydra-gui.exe        # เปิดหน้าต่าง GUI
.\hail-hydra.exe info       # CLI เดิม (สำหรับผู้ที่ถนัดคำสั่ง)
.\hail-hydra.exe shot
.\hail-hydra.exe run --task quest
```

- MuMu Player and the game are separate installations. Double-clicking `Run-Hail-Hydra.bat` creates `accounts.txt` from `accounts.example.txt` and opens Notepad on first run only; release files never include private accounts or `state.json`. After that it launches the GUI (if `hail-hydra-gui.exe` is missing it falls back to the old console mode).
- ในโปรเจกต์ (ที่ไม่มี `hail-hydra-gui.exe` วางไว้) `Run-Hail-Hydra.bat` จะหา `gui.py` แล้วเปิดด้วย `pythonw gui.py` แทน — ใช้ข้อมูลจริงในโปรเจกต์ได้เลย ไม่ต้องคัดลอกไป `dist`
- แก้ `config.json`/`accounts.txt` ผ่านแท็บ **ตั้งค่า** และ **บัญชี** ใน GUI ได้ (หรือแก้ไฟล์ข้าง exe ตรงๆ ก็ได้) — การบันทึกจาก GUI เป็นแบบ atomic (เขียนไฟล์ชั่วคราวแล้วแทนที่ไฟล์เดิม)

Rebuild from the project folder:

```powershell
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --clean --onedir --console --contents-directory . --name hail-hydra --icon assets\icon_hz.ico --add-data "bot/ocr.ps1;bot" bot.py
python -m PyInstaller --noconfirm --clean --onefile --windowed --name hail-hydra-gui --icon assets\icon_hz.ico --add-data "bot/ocr.ps1;bot" --add-data "assets;assets" --hidden-import PIL._tkinter_finder --workpath build\gui gui.py
Copy-Item dist\hail-hydra-gui.exe dist\hail-hydra\ -Force
Copy-Item config.json,accounts.example.json,accounts.example.txt,Run-Hail-Hydra.bat,README.md,requirements.txt dist\hail-hydra -Force
Copy-Item templates,assets dist\hail-hydra -Recurse -Force
Copy-Item dist\hail-hydra-gui.exe . -Force   # ใช้เองจาก root โปรเจกต์ (แชร์ accounts/config/state เดียวกัน)
Compress-Archive -Path dist\hail-hydra -DestinationPath dist\hail-hydra-windows-x64.zip -Force
```

## GUI สำหรับผู้ใช้ทั่วไป (`gui.py` / `hail-hydra-gui.exe`)

เปิดด้วย `python gui.py` หรือดับเบิลคลิก `Run-Hail-Hydra.bat` (ใช้ `hail-hydra-gui.exe`) — ไม่ต้องพิมพ์คำสั่ง หน้าต่างเดียวมี 4 แท็บ:

- **หน้าหลัก** — ปุ่ม ▶ เริ่มบอท / ■ หยุด (หยุดภายในไม่กี่วินาที), เลือกรันต่อเนื่องหรือระบุจำนวนรอบ (task `quest` เท่านั้น), การ์ดสถานะบัญชีปัจจุบัน/ความคืบหน้า (`state.json`)/ขั้นตอนล่าสุด/เวลาที่รัน
- **บัญชี** — ตาราง `accounts.txt` (ซ่อนรหัสผ่าน): เพิ่ม/แก้ไข/ลบ/เลื่อนลำดับ (ลำดับ = ลำดับ login), บันทึกเป็น `id,pass,note`, เปิดใน Notepad แล้วกดโหลดใหม่; แก้ไขได้เมื่อบอทหยุด
- **ตั้งค่า** — แก้ค่าใน `config.json` (MuMu instance, ADB port, server, ความเร็ว ฯลฯ) พร้อมตรวจสอบค่า บันทึกแล้วมีผลเมื่อเริ่มบอทรอบถัดไป
- **เครื่องมือ** — ตรวจสอบระบบ, เปิด MuMu, เปิดเกม, แคปหน้าจอ (+ ตัวอย่างภาพ), เปิด/ล้างโฟลเดอร์ `screenshots`, รีเซ็ต `state.json`, สลับบัญชี manual (ใช้ได้เมื่อบอทหยุด)
- **แถบ Log ล่าสุด** ด้านล่างเห็นทุกแท็บ (ยังเขียนไฟล์ `logs/bot_YYYYMMDD.log` เหมือนเดิม)

รันชุดทดสอบ (ไม่ต้องใช้ MuMu): `python -m unittest discover -s tests -v`

## ความต้องการของระบบ

- Windows + **MuMu Player** (ทดสอบกับ MuMuPlayer 6.8.9, Android 15 ที่ `C:\Program Files\Netease\MuMuPlayer`)
- Python 3.10+ (ทดสอบกับ 3.14) และแพ็กเกจใน `requirements.txt`:
  ```powershell
  pip install -r requirements.txt
  ```
- เปิด MuMu instance ที่ลงเกมไว้ (ค่าเริ่มต้นใน `config.json` คือ instance `0`, แพ็กเกจ `com.ggv.roworldsea.aos`)
- ขนาดจอภาพที่แคปได้คือ **960x540** (v2.0.0 native — ประมวลผลภาพตรงความละเอียด ไม่มี resize/upscale) — พิกัดและ template ทั้งหมดอิงความละเอียดนี้ ถ้าเปลี่ยนขนาดจอใน MuMu ต้องสร้าง template ใหม่; ถ้าความละเอียดไม่ใช่ 960x540 บอทจะแจ้ง error ชัดเจนและไม่คลิกผิดตำแหน่ง
- **Template v2**: template ที่แคปใหม่จากภาพจริง 960x540 ใช้คะแนนตรง จุดที่ยังไม่มีภาพจริงใช้ template เดิมย่อจาก 1600x900 ×0.6 และทุกตัวต้องมี `threshold` ไม่ต่ำกว่าค่าเดิมใน `tests/template_baseline_v1.json`

---

## เริ่มใช้งานเร็ว

วิธีง่ายสุด (GUI): ดับเบิลคลิก **`hail-hydra-gui.exe`** (หรือ **`Run-Hail-Hydra.bat`**) ที่โฟลเดอร์โปรเจกต์ — ใช้ `accounts.txt` / `config.json` / `state.json` / `logs/` ของโปรเจกต์เองโดยตรง ไม่ต้องใช้ชุดใน `dist` • ถ้าไม่มี exe จะเปิด `pythonw gui.py` ให้อัตโนมัติ (หรือรัน `python gui.py` เอง)

หรือใช้ CLI เดิม:

```powershell
cd D:\project\hail-hydra

python bot.py info        # ดู MuMu instance / ADB / templates
python bot.py launch      # เปิด MuMu instance 0 (ถ้ายังไม่เปิด) แล้วรอจนพร้อม
python bot.py start       # เปิดเกมตาม package ใน config.json
python bot.py shot        # แคปหน้าจอ -> screenshots/
python bot.py run --task quest            # เริ่มเดินเควสออโต้ (Ctrl+C หยุด)
python bot.py run --task quest --cycles 4 # ทดสอบวนแค่ 4 รอบ
```

> ถ้าเกมยังอยู่หน้าแรกหรือยังไม่ล็อกอิน/ยังไม่สร้างตัวละคร บอทจะยังเล่นต่อไม่ได้ (ต้องเข้าถึงตัวละครในเกมก่อน)

---

## คำสั่งทั้งหมด

| คำสั่ง | หน้าที่ |
|---|---|
| `python bot.py info` | แสดงรายชื่อ MuMu instance, ADB port, ADB devices, config, templates ที่มี |
| `python bot.py launch [--timeout 180]` | เปิด MuMu instance ตาม config แล้วรอเชื่อม ADB |
| `python bot.py shot [--name ชื่อไฟล์]` | แคปหน้าจอเก็บไว้ใน `screenshots/` |
| `python bot.py tap X Y` | แตะหน้าจอที่พิกัด |
| `python bot.py swipe X1 Y1 X2 Y2 [--ms 300]` | ปัดหน้าจอ |
| `python bot.py key back` | กดปุ่ม Android (back/home/enter/...) — ระวัง: ปุ่ม back ในเกมอาจเปิดกล่อง "ออกจากเกม" |
| `python bot.py apps` | ดูขนาดจอปัจจุบัน, หน้าจอที่โฟกัส, แพ็กเกจที่ติดตั้ง |
| `python bot.py start [--package ...]` | เปิดเกม |
| `python bot.py pick <ชื่อ> [--source ภาพ] [--roi x y w h]` | เลือกพื้นที่บนภาพเพื่อบันทึกเป็น template (`templates/<ชื่อ>.png`) |
| `python bot.py find <ชื่อ> [--source ภาพ] [--threshold 0.8] [--region x1 y1 x2 y2] [--all]` | ทดสอบค้นหา template แล้วบันทึกภาพ debug (`screenshots/debug_<ชื่อ>.png`) |
| `python bot.py accounts [--file ...]` | ตรวจรายชื่อบัญชีใน `accounts.txt` / `accounts.json` (ซ่อนรหัสผ่าน) |
| `python bot.py state` | ดู state ล่าสุดของบอทจาก `state.json` (บัญชีที่เล่น, บัญชีที่เปลี่ยน Class 2 เสร็จแล้ว, กำลังสลับบัญชีอยู่ไหม) |
| `python bot.py reset-state` | รีเซ็ต state ทั้งหมด (ลบ `state.json`) — ครั้งต่อไปเริ่มที่บัญชีแรกสุดใหม่ (หยุดบอทก่อนใช้) |
| `python bot.py clean [--max N] [--days D]` | ลบภาพเก่าใน `screenshots/` (เก็บใหม่สุดไม่เกิน N ไฟล์ และลบที่เก่ากว่า D วัน; ค่าเริ่มต้น 200 ไฟล์ / 7 วัน) |
| `python bot.py switch [--index N] [--cycles M]` | สลับไปบัญชีถัดไป (หรือ index ที่ระบุ) ใน `accounts.txt`: (ถ้าอยู่ในเกม) เมนู ≡ -> ตั้งค่า -> กลับสู่หน้าล็อกอิน -> บัญชี -> เปลี่ยนบัญชี -> กรอก id/pass -> ล็อกอิน -> ผจญภัยต่อ แล้ววนบอทต่อ |
| `python bot.py run [--task quest] [--cycles N]` | เริ่มบอท (`--cycles 0` = ไม่จำกัด, หยุดด้วย Ctrl+C) — จัดการหน้า title/เลือกตัวละคร/ล็อกอินให้เองด้วย |

ตัวเลือกที่ใช้ร่วมได้ทุกคำสั่งที่ต่อ MuMu: `--instance N`, `--port N`, `--wait วินาที`

---

## หลักการทำงานของ `task quest` (`bot/automation.py`)

วนลูปไปเรื่อย ๆ แต่ละรอบแคปหน้าจอแล้วเช็คตามลำดับความสำคัญ (ถ้าเจออะไรให้คลิก จะ `continue` ไปรอบใหม่ทันที):

1. **ตัวละครตาย** (`handle_death_screen`) — เจอ `death_savepoint_btn` ("กลับไปยังจุดบันทึก") → กดกลับไปยังจุดบันทึกเพื่อฟื้นคืนชีพ (เช็คก่อนสลับบัญชี/หน้าจออื่น; อยู่ในลูป burst ระหว่างรอด้วย)
1. **หน้าจอเปลี่ยนอาชีพ/ยืนยัน** (`handle_class_choice`)
   - กล่องยืนยัน (`class_confirm_yes`) → กดยืนยัน (ต้องเช็คก่อน `popup_close`)
   - ตัวเลือกอาชีพในบทสนทนาทดลอง (`class_option_archer`)
   - หน้าเปลี่ยน Class T1/T2: การ์ดอาชีพเป้าหมาย (`class_t1_archer`, `class_t2_bard`) → การ์ดที่เลือกแล้ว (`*_selected`) → ปุ่มยืนยัน (`class_t1_accept`, `class_t2_accept`)
2. **คำถามตัวเลือก** (`handle_quiz`) — `quiz_vultures_eye`, `quiz_falcon`, `quiz_blitz_beat`
3. **เมนูสกิล** (`handle_skill_menu`) — แท็บพื้นฐาน: `+` (`skill_plus`) → `✓` (`skill_confirm`); แท็บ T1: "อัปแต้มทั้งหมด" (`skill_apply_all`) → `✓`; ไม่มีอะไรให้อัป → ปิดเมนู
4. **หน้าจอ Stats** (`handle_stats_screen`) — ติ๊ก "อัปแต้มอัตโนมัติ" -> ยืนยัน -> ปิด
5. **ป็อปอัปเลือกเอฟเฟกต์** (`handle_effect_select`) — ปุ่มยืนยันสีน้ำเงิน / สีเทา (`effect_confirm_enabled`, `effect_confirm_disabled`)
6. **บอร์ดเควส** (`handle_board_quest`) — การ์ดกิจกรรมบอร์ดเควส -> หน้า บอร์ดเควส -> "เริ่มงานมอบหมาย"
7. **Brave Trials** (`handle_brave_trial`) — ปุ่ม "เริ่มต่อสู้" / ส่ง Pet ลงสนาม / "เริ่มท้าทาย" / ปุ่ม "การต่อสู้" (`brave_fight_label` white_text)
7. **Auto battle** (`handle_auto_battle`) — **ถ้าเห็นข้อความ "รายการเป้าหมาย" (`quest_tracker_text` white_text) = มีเควสอยู่ จะไม่แตะปุ่มอัตโนมัติเลย**; ถ้าไม่มีเควสติดกัน 2 ครั้งขึ้นไป: ถ้าปุ่มเป็น "ยกเลิก" (`auto_label_on`) = เปิดอยู่แล้วข้าม; ถ้าเจอ "มอนสเตอร์ทั้งหมด" (`auto_target_all`) → คลิกเลือก; ถ้าปุ่มเป็น "อัตโนมัติ" (`auto_label_off`) → คลิกเปิด
7.5 **Dungeon ทดสอบสาย** (`handle_dungeon_test`) — เจอข้อความภารกิจ "กำจัดมอนสเตอร์เวฟที่" (`dungeon_test_quest`) บนแผงเควส → กดปุ่มโจมตีมุมขวาล่าง (`attack_btn`, จุดสำรอง `(668, 494)`) ซ้ำ ๆ จนจบด่าน
8. **ของที่ต้องคลิกก่อนเสมอ** (`handle_popups`) — `tap_to_skip` (white_text), `tap_to_skip2`, `tutorial_hand*`, `tutorial_hand_build`, `build_plan_play`, `build_dungeon_test` (ปุ่ม "Dungeon ทดสอบ" หน้า Build Master), `item_use_btn` (ปุ่ม "ใช้" ในป็อปอัปไอเทม), `popup_confirm`, `popup_close`, `popup_x_red`, `reward_ok`, `announcement_close`
   - **1.55) เควส "ลองขัดขืนดู"** (`handle_resist_soldier`) — เปิดกระเป๋า -> แท็บ Gear -> แตะธนู "เคปซิโบว์" -> "แทนที่" -> ปิดกระเป๋า -> กดปุ่มสกิลมุมขวาล่างเอง (ทำงานก่อน `handle_inventory_close` เพราะต้องจัดการในกระเป๋าก่อนปิด)
9. **ตัวเลือกบทสนทนา** (`handle_dialogue_choice`) — `choice_ready`, `choice_ask_eden`
10. **ลูกศรบทสนทนา/คัตซีน** (`handle_dialogue`) — เจอ `dialogue_next` → แตะจุด "แตะเพื่อข้าม" มุมขวาบน (`dialogue_skip_point`, ค่าเริ่มต้น `[897, 24]`); ถ้ายังไม่ข้าม (ไม่มีปุ่มข้าม) → แตะลูกศรเพื่อไปข้อความถัดไป
11. **ปุ่มโต้ตอบลอย** (`handle_interact`) — `interact_pill` (เปิดหีบ/เก็บของ/พูดคุย)
12. ถ้าไม่มีอะไรต้องคลิก → แตะ **แผงเควสซ้ายบน** `quest_click_point` (ค่าเริ่มต้น `[138, 171]`) เพื่อให้ตัวละครวิ่งไปตามเป้าหมายเควส
13. รอ `quest_click_interval` วินาที (ค่าเริ่มต้น 2.5, นับเวลาจริงด้วย deadline) โดยระหว่างนั้นแคปจอเช็คซ้ำทุก `check_interval` (~0.3 วิ) แล้วเรียกเฉพาะ handler ที่จำเป็นระหว่างรอ (`handle_popups(quick=True)` = ข้าม/ป็อปอัปอย่างเดียวไม่รวมรูปมือ, `effect_select`, `photo_mode`, `dialogue_choice`, `dialogue`, `interact`) — handler กลุ่มหน้าจอเมนู/สลับบัญชี/auto จะถูกเช็คครบในลูปหลัก

**การปรับความเร็วที่มีอยู่ในโค้ด**
- แคปจอใช้ `screencap` แบบ raw (ไม่บีบอัด PNG) → เร็วขึ้น ~2 เท่า (fallback เป็น PNG อัตโนมัติถ้าอ่าน header ไม่ได้)
- `popup_close` จับแบบภาพขาวดำ (`"gray": true` ใน sidecar) → เร็วขึ้น ~3 เท่า
- ลูป burst ใช้ `handle_popups(quick=True)` + ตัด handler ที่ไม่จำเป็นระหว่างรอ → CV ต่อรอบลดจาก ~1.1s เหลือ ~0.3s
- `sleep_scale` คูณเวลาหน่วงทั้งหมด (ค่าเริ่มต้น 0.4) + `check_interval` 0.3 + `quest_click_interval` 2.5

ถ้าจะเพิ่ม template ปุ่มใหม่ให้บอทคลิกเอง: สร้าง template แล้วเพิ่มชื่อลงในลิสต์ที่เกี่ยวข้องต้นไฟล์ `bot/automation.py` (`ALWAYS_CLICK_TEMPLATES`, `CLASS_*`, `QUIZ_ANSWER_TEMPLATES`, `DIALOGUE_CHOICE_TEMPLATES` ฯลฯ)

---

## Template และไฟล์ Sidecar JSON

- ไฟล์ template อยู่ใน `templates/<ชื่อ>.png` (ภาพ RGB ธรรมดา จะ match แบบ `TM_CCOEFF_NORMED` ทั้งจอ)
- ข้างไฟล์ `.png` สามารถมีไฟล์ `.json` ชื่อเดียวกันเพื่อปรับพฤติกรรมเฉพาะตัวได้:

```json
{
  "threshold": 0.78,                      // ค่าความเหมือนขั้นต่ำ (0-1) แทนค่า global ใน config.json
  "region": [1220, 280, 1500, 460],       // จำกัดพื้นที่ค้นหา x1 y1 x2 y2 (พิกัดจอจริง) ลด false positive
  "click_offset": [16, 14],               // คลิกที่ (มุมซ้ายบนของ match + dx, dy) แทนการคลิกกลาง template
  "mode": "white_text"                    // โหมดพิเศษ: หาตัวอักษรสีขาว (template ต้องเป็น PNG RGBA ที่ alpha = มาสก์ตัวอักษร)
}
```

- `mode: "white_text"` เหมาะกับข้อความสีขาวบนพื้นหลังเปลี่ยนไปมา เช่น `tap_to_skip`, `auto_label_off`, `auto_label_on`, `quest_tracker_text` (template ต้องเป็น PNG RGBA ที่ alpha = มาสก์ตัวอักษรสีขาว) — โค้ดใช้มาสก์ตัวอักษรที่เข้มขึ้น (`min > 180`, สีไม่เพี้ยน > 40) เพื่อไม่ให้ท้องฟ้า/เมฆสีอ่อนกลืนกับตัวอักษรตอนอยู่กลางแดด
- template ปกติไม่ต้องมี sidecar ก็ได้ (ใช้ `match_threshold` จาก `config.json`)
- สร้าง template ใหม่: `python bot.py pick ชื่อใหม่` (จะเปิดหน้าต่างให้ลากเลือกพื้นที่จากภาพแคปสด) หรือระบุ `--roi x y w h` / `--source screenshots/xxx.png`
- หลังสร้าง/แก้ template ให้ทดสอบด้วย `python bot.py find ชื่อใหม่` — จะได้คะแนนและภาพ `screenshots/debug_<ชื่อ>.png` ให้ตรวจว่าตรงเป้า

---

## `config.json`

```json
{
  "mumu_dir": "C:\\Program Files\\Netease\\MuMuPlayer",
  "instance": 0,
  "adb_port": null,
  "package": "com.ggv.roworldsea.aos",
  "server_name": "Stormy Knight",
  "server_tabs": ["Prontera", "Morroc", "Geffen"],
  "templates_dir": "templates",
  "screenshots_dir": "screenshots",
  "logs_dir": "logs",
  "match_threshold": 0.82,
  "delay_min": 0.25,
  "delay_max": 0.6,
  "sleep_scale": 0.4,
  "check_interval": 0.3,
  "stuck_timeout": 60.0,
  "quest_click_point": [138, 171],
  "quest_click_interval": 2.5,
  "dialogue_skip_point": [897, 24],
  "screenshots_max_files": 200,
  "screenshots_max_age_days": 7
}
```

- `instance` = ลำดับ MuMu instance (0 = ตัวแรก, 1 = ตัวที่สอง ฯลฯ) — ถ้าเปิดหลายจอให้ตั้งเลขนี้
- `adb_port` = ปล่อย `null` ให้หา ADB port อัตโนมัติจาก `MuMuManager info` (ปกติ instance 0 = 16384, +32 ต่อ instance)
- `server_name` = ชื่อเซิร์ฟเวอร์เป้าหมายที่บอทต้องเลือกหน้า title และตรวจก่อนเข้าเกม (ค่าเริ่มต้น `"Stormy Knight"`) — เปลี่ยนเป็นเซิร์ฟเวอร์อื่นได้ เช่น `"Squidgitte"`
- `server_tabs` = รายชื่อแท็บเซิร์ฟเวอร์ที่จะให้ OCR ไล่อ่าน (ค่าเริ่มต้น `["Prontera", "Morroc", "Geffen"]`)
- `quest_click_point` = จุดคลิกแผงเควสซ้ายบน
- `dialogue_skip_point` = จุดคลิกข้อความ "แตะเพื่อข้าม" มุมขวาบน (ใช้เมื่อเจอลูกศรบทสนทนา/คัตซีน)
- `screenshots_max_files` / `screenshots_max_age_days` = เกณฑ์ลบภาพเก่าใน `screenshots/` อัตโนมัติ (ทุกครั้งที่ `shot` / `find` / เริ่ม `run` และสั่ง `clean` ได้เอง) — ค่าเริ่มต้นเก็บไม่เกิน 200 ไฟล์ และลบที่เก่ากว่า 7 วัน (0 = ไม่จำกัด)
- `delay_min/max` = หน่วงสุ่มหลังการคลิกแต่ละครั้ง (ก่อนคูณ `sleep_scale`)
- `sleep_scale` = ตัวคูณเวลาหน่วงทั้งหมด (ทั้ง `delay_min/max` และ sleep เฉพาะ handler) — ค่าเริ่มต้น `0.4` (เดิม 1.0); ตั้ง `0.2` ถ้าอยากเร็วสุด ๆ หรือ `1.0` ถ้าอยากให้ช้าที่สุดแบบเดิม
- `check_interval` = รอระหว่างเช็คซ้ำในลูป burst (วินาที) — ค่าเริ่มต้น `0.3`
- `stuck_timeout` = ถ้าหน้าจอเหมือนเดิมไม่เปลี่ยนเลยนานเกินกี่วินาทีถึงจะปิด/เปิดเกมใหม่ (ค่าเริ่มต้น `60`, `0` = ปิด)
- `quest_click_interval` = ระยะเวลารอจริง (วินาที) ก่อนคลิกแผงเควสซ้ำ — ค่าเริ่มต้น `2.5`

> หมายเหตุ: ระหว่างบอททำงาน (`grab()` ในลูป) ภาพแคปถูกเก็บในหน่วยความจำอย่างเดียว **ไม่มีการเขียนไฟล์ลงดิสก์** — จะบันทึกภาพก็ต่อเมื่อสั่ง `shot` / `find` / `pick` เท่านั้น จึงไม่มีภาพใหม่สะสมจากการรันบอท

log ของการรันอยู่ใน `logs/bot_YYYYMMDD.log`

---

## ไฟล์บัญชี `accounts.txt` (login list — id,pass บรรทัดละบัญชี)

ไฟล์หลักคือ `accounts.txt` — ใส่บัญชีละ 1 บรรทัดในรูปแบบ `id,pass`:

```text
id,pass
id,pass
id,pass
id,pass
id,pass
```

- บรรทัดที่ขึ้นต้นด้วย `#` และบรรทัดว่างจะถูกข้าม
- จะเพิ่มคอลัมน์ที่ 3 เป็น note ก็ได้: `id,pass,บัญชีสำรอง`
- ตรวจไฟล์: `python bot.py accounts` (จะโชว์ id และรหัสแบบซ่อนบางส่วน)
- ยังรองรับ `accounts.json` แบบเดิมได้ (ถ้าไม่มี `accounts.txt` จะ fallback ไป `accounts.json`)

> 🔒 ทั้ง `accounts.txt` และ `accounts.json` เก็บรหัสผ่านแบบ plaintext — ถูกใส่ใน `.gitignore` แล้ว ห้ามแชร์ไฟล์/แคปหน้าจอที่มีรหัสผ่าน
>
**ขั้นตอนสลับบัญชีอัตโนมัติ (ทำงานแล้วในโค้ด)**
0. ถ้าอยู่ในเกม → เปิดเมนู **≡** (`menu_open_btn`) → กด **"ตั้งค่า"** (`menu_settings_btn`) → ที่แถว **"กลับสู่หน้าล็อกอิน"** (`settings_back_login_row`) กด **"ไป"** → กด **"ยืนยัน"** (`logout_confirm_btn`) ในกล่องยืนยัน (ไม่ปิด/เปิดเกม; ปิดเกมเฉพาะตอนค้างเท่านั้น)
1. หน้า title → กดไอคอน **"บัญชี"** (`title_account_btn`, มุมขวาบน) → แผงบัญชี → กด **"เปลี่ยนบัญชี"** (`account_switch_btn`) — ทำก่อนเลือกเซิร์ฟเวอร์เสมอ
2. หน้าต่าง **"โปรดเลือกช่องทางล็อกอิน"** (`login_window_title`) → แตะช่องบัญชี `(339, 195)` ลบข้อความเดิม (`input keycombination 113 29` + `Del`) → `input text <id>` → ช่องรหัสผ่าน `(339, 267)` ลบ + พิมพ์รหัส → กด **"ล็อกอิน"** `(339, 363)`
3. กลับมาหน้า title (ปิดป็อปอัปอีเวนต์) → **เลือกเซิร์ฟเวอร์ Prontera → Stormy Knight** (`server_stormy_knight`) → แตะหน้าจอ → หน้า **"เลือกตัวละคร"** (`char_select_title`) → กด **"ผจญภัยต่อ"** (`char_continue_btn`) → เข้าเกมด้วยบัญชีใหม่
   - หน้าเลือกเซิร์ฟเวอร์ใช้ **OCR (Windows.Media.Ocr ผ่าน `bot/ocr.ps1` + `bot/ocr.py`)** อ่านชื่อแท็บ (Prontera/Morroc/Geffen) และชื่อเซิร์ฟเวอร์ "Stormy Knight" จากข้อความบนจอจริง แล้วคลิกตามพิกัดที่อ่านได้ — ไม่จำตำแหน่งปุ่มตายตัว เพราะบัญชีใหม่ที่ยังไม่มีตัวละครทำให้จำนวนแท็บ/ลำดับการ์ดเซิร์ฟเวอร์เปลี่ยนได้
4. ทุกขั้นบันทึกลง `state.json` (`switch_phase`: `goto_login` / `after_login`, `target_index`, `current_id`, `done_ids`) — ถ้าบอทถูกปิดกลางทางแล้วรันใหม่ จะอ่าน state นี้เล่นต่อให้

> ทดสอบแล้วเฉพาะขั้นตอน UI/การพิมพ์/การลบข้อความ (offline + บนหน้าล็อกอินจริงโดยไม่กดล็อกอิน) — การล็อกอินด้วยบัญชีอื่นจริงยังต้องใส่ id/pass ของจริงใน `accounts.txt` ก่อน

---

## หมายเหตุ / ข้อจำกัดที่รู้ตอนนี้

- ขนาดจอทดสอบ 960x540 (MuMu แนวนอน) — `wm size` ของ MuMu อาจรายงานเป็น 540x960 แต่ภาพแคปจริงคือ 960x540 และพิกัด input ตรงกับภาพแคป
- ปุ่ม Android `back` ในเกมจะเปิดกล่องยืนยัน "ออกจากเกม" — เวลาปิดเมนูในเกมควรคลิกปุ่มลูกศรย้อนกลับในเกม (เช่น มุมซ้ายบน) แทน
- ขั้นตอน tutorial ของผู้เล่นใหม่มีหลายขั้น (เลือกตัวละคร, เลือกพาหนะ, เปิดเมนู, สกิล, สวม Knife, ใส่การ์ด, ตั้งค่ายา HP/SP, ช่องไอเทมด่วน ฯลฯ) — แต่ละขั้นมือชี้คนละตำแหน่ง จึงต้องมี template มือของขั้นนั้นใน `templates/` (ขณะนี้มีให้หลายขั้นแล้ว)
- `popup_close` (ปุ่ม X หัวหน้าต่างสีน้ำเงิน) อาจถูก match กับหน้าต่างอื่นที่มีปุ่ม X ตำแหน่งเดียวกัน เช่น หน้าต่างตั้งค่าใน tutorial — ระหว่างที่ tutorial บล็อกการคลิก บอทจะคลิก X ซ้ำแต่ไม่มีผลจนกว่าจะผ่าน tutorial ขั้นนั้น
- ปุ่ม/เมนูที่ไม่อยู่ใน `ALWAYS_CLICK_TEMPLATES` บอทจะไม่แตะ (เช่น ต้องเพิ่ม template เอง)
- **auto battle**: บอทจะกดปุ่ม "อัตโนมัติ" + เลือก "มอนสเตอร์ทั้งหมด" เฉพาะตอนที่ไม่มีแผงเควส (`quest_tracker_text`) บนจอเท่านั้น — ในสนาม Brave Trials (ไม่มีแผงเควส) บอทจะเปิด auto ให้เอง; ระหว่างทำเควสปกติจะไม่แตะปุ่มอัตโนมัติ — **ถ้ามีปุ่ม "ดำเนินการ" (`proceed_btn`) อยู่บนจอพร้อมปุ่มอัตโนมัติ บอทจะกด "ดำเนินการ" อย่างเดียวและไม่แตะปุ่มอัตโนมัติ**
  - **ข้อยกเว้น: Trial Dungeon / Dungeon บททดสอบสาย** — หน้าจอมีแผงเควสเหมือนกันแต่ต้องกดอัตโนมัติเพื่อสู้มอนสเตอร์เป็นเวฟ บอทจึงเช็คเครื่องหมาย `trial_wave_dots` (แถบจุดเวฟ) / `trial_dungeon_title` ("บททดสอบสาย") แล้วอนุญาตให้กด auto แม้เจอแผงเควส
  - **เข้า Trial Dungeon ได้ครั้งเดียวต่อบัญชี** — บันทึก id ที่เคยเข้าไว้ใน `state.json` (`trial_entered_ids`) ทั้งตอนกดปุ่ม `build_dungeon_test` ("Dungeon ทดสอบ") และตอนตรวจพบว่าอยู่ในด่านแล้ว; ถ้าเคยเข้าแล้ว เจอปุ่ม "Dungeon ทดสอบ" อีกจะไม่กดเข้า แต่กดลูกศรย้อนกลับออกจากหน้านั้นแทน (`handle_dungeon_entry`) — กันบอทวนเข้าด่านซ้ำหลังจบด่าน
- **จิกซอว์ (เควส "ปะติดปะต่อคำสั่งรับสมัคร")**: ต้องลากสลับชิ้นส่วนเอง (สลับช่อง 1↔9 และ 2↔8) — ยังไม่ได้ทำเป็น template/handler อัตโนมัติในบอท
- **Pet upgrade / Forge Wishlist**: เป็นขั้นที่ทำมือไปแล้ว (อัป Lunatic เป็น Lv.21/24, เลือกนักธนูมายา + Forge Bow Lv.15) ยังไม่มี handler อัตโนมัติในบอท
- **Class T2 (Bard/นักดนตรี)**: ทำครบแล้ว — ใช้ `class_t2_bard` เลือกฝั่ง Bard ในหน้าจอ "สาย Class" + ยืนยันด้วย `class_confirm_yes` และผ่านเควสเปลี่ยนอาชีพ Bard ที่ Lutie (ข้อสอบ Aiello 3 ข้อ + กล่องยืนยัน `choice_bard_confirm`) จนตัวละครกลายเป็น **Bard** จริง
- **บอร์ดเควส**: ปลดล็อกแล้ว (Base Lv.29+) — หน้าบอร์ดมีปุ่มรีเฟรชการ์ดรายใบ (`board_refresh`) และ tutorial สอนให้กดรีเฟรช 1 ครั้งก่อนกด "เริ่มงานมอบหมาย"; หลังเริ่มแล้วเควสย่อยของบอร์ดจะเข้าสู่รายการเป้าหมายให้บอทเดินทำต่อตามปกติ (tutorial รีเฟรชหน้าบอร์ดเป็นขั้นทำมือครั้งเดียว ยังไม่มี handler อัตโนมัติ)
- **สถานะล่าสุดที่ทดสอบ**: Base Lv.48 — เปลี่ยนอาชีพคลาส 1 เป็น Archer แล้วเปลี่ยนเป็น **Bard (นักดนตรี) คลาส 2** สำเร็จ (Job Lv.23) ผ่านบอร์ดเควส, Brave Trials ด่าน 1–7, Pet Lv.24, Forge Bow Lv.15, ปริศนาจิกซอว์ และเควสเนื้อเรื่องถึงคอนเสิร์ตแห่งพงไพร

---

## โครงสร้างโปรเจกต์

```
ragnarok-bot/
├─ bot.py                 # CLI ทั้งหมด
├─ gui.py                 # GUI (Tkinter) สำหรับผู้ใช้ทั่วไป
├─ assets/                # logo (icon_hz.jpg ต้นฉบับ, icon_hz.png สำหรับ GUI, icon_hz.ico สำหรับ exe)
├─ config.json            # ตั้งค่า MuMu / เกม / พิกัดเควส
├─ requirements.txt
├─ accounts.example.json  # ตัวอย่างไฟล์บัญชี (คัดลอกเป็น accounts.json)
├─ tests/                 # unittest (accounts/config/stop/GUI flow ด้วย bot จำลอง)
├─ bot/
│  ├─ config.py           # โหลด/บันทึก config + หา adb.exe / MuMuManager.exe
│  ├─ device.py           # คุย ADB: connect, screenshot, tap, swipe, key, start app ฯลฯ
│  ├─ vision.py           # template matching + white_text mode + annotate
│  ├─ automation.py       # logic บอท: task_quest, task_farm, tap, handle_popups (รองรับ request_stop)
│  └─ accounts.py         # โหลด/บันทึก/ตรวจสอบ accounts.txt / accounts.json
├─ templates/             # template รูปภาพ + sidecar .json ของแต่ละตัว
├─ screenshots/           # ภาพแคป/ภาพ debug (ไม่เก็บใน git)
└─ logs/                  # log การทำงาน (ไม่เก็บใน git)
```
