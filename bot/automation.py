"""Logic ของบอท — ส่วนที่ต้องแก้ไข/เพิ่มเมื่ออยากให้บอททำอะไรเพิ่ม"""

from __future__ import annotations

import logging
import random
import time
from difflib import SequenceMatcher

import cv2
import numpy as np

from . import state as bot_state
from .accounts import load_accounts
from .config import Config
from .device import DeviceError, MumuDevice
from .imgio import imread
from .ocr import last_error as ocr_last_error
from .ocr import normalize_text, ocr_lines
from .vision import Match, Vision

log = logging.getLogger("bot.automation")

PROCEED_BTN_TEMPLATES = ("proceed_btn", "proceed_btn_alt")
# หลังกด "ดำเนินการ" ใน Brave Trials ปุ่มซ้ายจะกลายเป็น "ยกเลิก" -> ห้ามกดซ้ำ (ไม่งั้นจะไปยกเลิก/หยุดสถานะที่กำลังทำงาน)
BRAVE_CANCEL_LABEL_TEMPLATE = "brave_cancel_label"  # ข้อความ "ยกเลิก" บนปุ่มซ้าย (white_text)
# ป็อปอัป "เลือกจำนวน" ตอนใช้ไอเทม (เช่น ถุงเงิน): กด MAX ก่อน แล้วค่อยกดยืนยัน
ITEM_QUANTITY_MAX_TEMPLATE = "item_quantity_max_btn"          # ปุ่ม MAX ในป็อปอัปเลือกจำนวน
ITEM_QUANTITY_CONFIRM_TEMPLATE = "item_quantity_confirm_btn"  # ปุ่มยืนยันสีน้ำเงินในป็อปอัปเลือกจำนวน
# Template ที่เจอเมื่อไหร่ให้คลิกทันทีเสมอ (มาก่อนอย่างอื่น)
#   tap_to_skip    = "แตะเพื่อข้าม" มุมขวาบนตอนโหลด
#   tutorial_hand* = รูปมือสอนการเล่น -> คลิกตามตำแหน่งที่มือชี้
ALWAYS_CLICK_TEMPLATES = [
    # รูปมือแนะนำ (tutorial hand) ต้องมาก่อนการคลิกแผงเควสเสมอ — เจอเมื่อไหร่คลิกจุดที่มือชี้ทันที
    "tap_to_skip",
    "tap_to_skip2",
    "loading_start_btn",  # ปุ่ม "เริ่ม" หน้าโหลดเข้าเกมเสร็จ (ยินดีต้อนรับกลับมา...)
    "mount_confirm_btn",  # ปุ่ม "ยืนยันการเลือก" หน้าตัวอย่างพาหนะ (บัญชีใหม่)
    "proceed_btn",  # ปุ่ม "ดำเนินการ" (crossed axes) -> กดดำเนินการอย่างเดียวแทนการกดอัตโนมัติเมื่อเจอทั้งคู่
    "proceed_btn_alt",  # ปุ่ม "ดำเนินการ" อีกสไตล์/ช่วงเวลา (ตัวอักษรหนาต่างจาก proceed_btn)
    "tutorial_hand_function",  # มือชี้ปุ่มเมนูฟังก์ชั่น (สามขีด) มุมขวาบน
    "tutorial_hand_brave_reward",  # มือชี้รางวัลเคลียร์ชั้น Brave Trials -> กดรับรางวัล
    "tutorial_hand_newquest",  # มือชี้ปุ่ม "เควสใหม่" (แจ้งเปิดเควสใหม่) มุมขวาบน
    "tutorial_hand_forge_go",  # มือชี้ปุ่ม Forge (หน้า Forge tutorial)
    "tutorial_hand_skill_menu",  # มือชี้ไอคอน "สกิล" ในเมนูหลัก (ท่าใหม่/บัญชีใหม่)
    "tutorial_hand_autopotion",  # มือชี้ช่องไอเทม "เปิดอุปกรณ์ฟื้นฟูอัตโนมัติ" ในกระเป๋า
    "tutorial_hand",
    "tutorial_hand2",
    "tutorial_hand_menu",
    "tutorial_hand_equip",
    "tutorial_hand_gear",
    "tutorial_hand_card",
    "tutorial_hand_potion",
    "tutorial_hand_hp",
    "tutorial_hand_item",
    "tutorial_hand_sp",
    "tutorial_hand_item2",
    "tutorial_hand_quickslot",
    "tutorial_hand_build",
    "build_plan_play",
    # หมายเหตุ: "build_dungeon_test" (ปุ่ม Dungeon ทดสอบ) ถูกย้ายไปจัดการใน handle_dungeon_entry() แล้ว
    # เพราะต้อง "เข้าได้ครั้งเดียวต่อบัญชี" (ถ้าเคยเข้าแล้วให้กดย้อนกลับออก ไม่ใช่คลิกซ้ำทุกครั้งที่เจอ)
]

# ถ้า template เดิม match ที่เดิมซ้ำเกินจำนวนนี้ทั้งที่หน้าจอไม่เปลี่ยน -> ถือว่าจับผิด (false positive)
# แล้วข้าม template นั้นเพื่อไปทำงานอื่นต่อ (เช่น กลับไปคลิกแผงเควส) กันบอทวนคลิกจุดเดิมไม่จบ
POPUP_REPEAT_LIMIT = 3
POPUP_REPEAT_RADIUS = 12

# Template ที่ถือว่าเป็นป็อปอัป/ปุ่มที่ต้องกดปิดหรือกดยืนยัน (เรียงตามความสำคัญ)
POPUP_TEMPLATES = [
    "item_use_btn",  # ปุ่ม "ใช้" สีน้ำเงินในป็อปอัปไอเทมที่เด้งขึ้นมา -> กดใช้ทันที (ต้องมาก่อนปุ่ม X)
    "popup_confirm",
    "popup_close",
    "popup_event_close",
    "popup_x_red",
    "promo_popup_close",
    "reward_ok",
    "announcement_close",
]

# ปุ่มโต้ตอบลอย ๆ ข้างตัวละคร (เช่น "เปิดหีบสมบัติ", "Dead Branch", "พูดคุย") — ใช้ส่วนหัวโค้งซ้ายของปุ่มเป็น template
INTERACT_TEMPLATE = "interact_pill"
# ปุ่ม "ขัดจังหวะ" ลอยกลางจอ (เควสวันอันแสนธรรมดา - ภาคต้น: ขอบขัดจังหวะการเทมของ Raphis) — ต้องกดทันทีที่โผล่
INTERRUPT_PROMPT_TEMPLATE = "interrupt_prompt"
# ลูกศรสีทองกระพริบกลางจอบน (แสดงตอนบทสนทนา/คัตซีนกำลังรอให้แตะต่อ)
DIALOGUE_TEMPLATE = "dialogue_next"
# ตัวเลือกอาชีพในหน้าจอเลือกคลาส/ทดลองอาชีพ (เรียงตามลำดับความสำคัญ)
#   class_option_bard  = คลาส 2 -> นักดนตรี (Bard)
#   class_option_archer = คลาส 1 -> นักธนู (Archer)
# ถ้าไฟล์ template ตัวไหนยังไม่มี บอทจะข้ามตัวนั้นไป (สร้างเพิ่มได้ด้วย python bot.py pick)
CLASS_CHOICE_TEMPLATES = [
    "class_option_bard",
    "class_option_archer",
]
# หน้าจอเปลี่ยน Class T1/T2:
#   *_PICK     = การ์ดอาชีพเป้าหมาย "ตอนยังไม่ถูกเลือก" -> คลิกเพื่อเลือก
#   *_SELECTED = การ์ดอาชีพเป้าหมาย "ตอนถูกเลือกแล้ว" (พื้นขาว) -> จะกดยืนยันได้เมื่อเจอตัวนี้เท่านั้น
#   *_ACCEPT   = ปุ่มยืนยัน (เช่น "รับเคส") -> คลิกเฉพาะตอนเลือกอาชีพเป้าหมายไว้แล้ว
# ตอนนี้มีครบสำหรับคลาส 1 = Archer (นักธนู); คลาส 2 = Bard (นักดนตรี) จะทำงานทันทีเมื่อวาง template class_t2_bard*
CLASS_PICK_TEMPLATES = [
    "class_t2_bard",
    "class_t1_archer",
]
CLASS_SELECTED_TEMPLATES = [
    "class_t2_bard_selected",
    "class_t1_archer_selected",
]
CLASS_ACCEPT_TEMPLATES = [
    "class_t1_accept",
    "class_t2_accept",
]
# ปุ่ม "ยืนยัน" ในกล่องยืนยันเปลี่ยนคลาส (ต้องเช็คก่อน popup_close เพราะปุ่ม X ของกล่องนี้หน้าตาเหมือน popup_close)
CLASS_CONFIRM_TEMPLATES = [
    "class_confirm_yes",
]
# ตัวเลือกคำตอบที่ถูกในคำถามระหว่างเควสเปลี่ยนอาชีพ (เช่น "ข้อใดคือสกิลของ Archer?" -> Vulture's Eye)
# ถ้าเจอตัวเลือกไหนในลิสต์นี้บนจอ ให้คลิกตอบทันที
QUIZ_ANSWER_TEMPLATES = [
    "quiz_vultures_eye",
    "quiz_falcon",
    "quiz_blitz_beat",
    "quiz_t2_alchemist",       # ข้อสอบ Class 2: "ข้อใดไม่ใช่ Class ที่เป็น Job Change ครั้งที่ 2 ของ Archer" -> Alchemist
    "quiz_t2_double_strafe",   # ข้อสอบ Class 2: "ข้อใดคือสกิลของ Archer" -> Double Strafe
    "quiz_t2_adl_hunter",      # ข้อสอบ Class 2: "ข้อใดไม่ใช่สายที่ปลดล็อกหลัง Job Change ครั้งที่ 2" -> ADL Hunter
    "quiz_bard_idun",          # ข้อสอบ Bard (Aiello): สกิลตั้งต้นของ A Poem of Bragi -> The Apple of Idun
    "quiz_bard_assassin_buff", # ข้อสอบ Bard (Aiello): Assassin Cross of Sunset มีผลอย่างไร -> มอบบัฟให้เพื่อนร่วมทีม
]
# เมนูสกิล (เปิดขึ้นเองตอนเควส [Class] Job Change ขั้น "อัปเกรดสกิล")
#   skill_menu_title = หัวมุมซ้ายบนของหน้า "สกิล"
#   skill_plus       = ปุ่ม + เพิ่มเลเวลสกิล (สกิล Novice)
#   skill_confirm    = ปุ่ม ✓ สีเหลืองยืนยันการใช้แต้ม
SKILL_MENU_TEMPLATE = "skill_menu_title"
SKILL_PLUS_TEMPLATE = "skill_plus"          # ปุ่ม + ของสกิล Novice (แท็บพื้นฐาน)
SKILL_T1_PLUS_TEMPLATE = "skill_t1_plus"    # ปุ่ม + ของสกิล T1 (Double Strafe ฯลฯ)
SKILL_APPLY_ALL_TEMPLATE = "skill_apply_all"  # ปุ่ม "อัปแต้มทั้งหมด" ในหน้า T1
SKILL_CONFIRM_TEMPLATE = "skill_confirm"
SKILL_BACK_POINT = (65, 50)
# ปุ่ม "อัตโนมัติ" (auto battle) ข้างหน้าจอ + แผงตั้งค่าเป้าหมายมอนสเตอร์
#   auto_label_off  = ข้อความ "อัตโนมัติ" (white_text) ตอนยังไม่เปิด -> คลิกปุ่มเพื่อเปิด
#   auto_label_on   = ข้อความ "ยกเลิก" (white_text) ตอนเปิดอยู่ -> ห้ามคลิกซ้ำ
#   (ใช้ข้อความแทนภาพปุ่มทั้งปุ่ม เพราะพื้นหลังปุ่มโปร่งใส เปลี่ยนตามฉากแล้ว match ไม่ชัวร์)
#   auto_target_all = ปุ่ม "มอนสเตอร์ทั้งหมด" ตอนยังไม่ถูกเลือก (สีเทา) -> คลิกเพื่อเลือกมอนสเตอร์ทั้งหมด
AUTO_BATTLE_OFF_LABEL = "auto_label_off"
AUTO_BATTLE_ON_LABEL = "auto_label_on"
AUTO_TARGET_ALL_TEMPLATE = "auto_target_all"
# ปุ่มอัตโนมัติอยู่เหนือข้อความขึ้นไปประมาณ 24px
AUTO_BUTTON_LABEL_DY = -24
# ข้อความ "รายการเป้าหมาย" บนแผงเควสซ้ายบน (white_text) — ใช้เช็คว่าตอนนี้มีเควสให้ทำอยู่หรือไม่
# ถ้ามีเควสอยู่ บอทจะไม่แตะปุ่มอัตโนมัติเลย (ปล่อยให้คลิกแผงเควสเพื่อเดิน/สู้ตามเควสแทน)
QUEST_TRACKER_TEMPLATE = "quest_tracker_text"
# เครื่องหมายหน้าจอ Trial Dungeon / Dungeon ทดสอบสาย (มีแผงเควสเหมือนกัน แต่ "ต้องกดอัตโนมัติ" เพื่อสู้มอนสเตอร์เป็นเวฟ)
TRIAL_DUNGEON_TEMPLATES = ["trial_wave_dots", "trial_dungeon_title"]
# ปุ่ม "Dungeon ทดสอบ" ในหน้า Build Master — เข้า Trial Dungeon ได้ครั้งเดียวต่อบัญชี (บันทึกใน state: trial_entered_ids)
BUILD_DUNGEON_TEST_TEMPLATE = "build_dungeon_test"
# บอร์ดเควส (Quest Board): การ์ดกิจกรรม "บอร์ดเควส" + หน้าเปลี่ยนผ่าน + ปุ่มเริ่มงานมอบหมาย
BOARD_ACTIVITY_TEMPLATE = "board_quest_activity"   # การ์ดในหน้า กิจกรรม (sidecar มี click_offset ชี้ปุ่ม "ไป")
BOARD_TITLE_TEMPLATE = "board_title"               # หัวข้อ "บอร์ดเควส" ด้านซ้ายบนของหน้าบอร์ด
BOARD_START_TEMPLATE = "board_start_button"        # ปุ่ม "เริ่มงานมอบหมาย"
BOARD_CONFIRM_TEMPLATE = "board_confirm_btn"       # ปุ่มยืนยันสีน้ำเงินในกล่อง "เริ่มงานมอบหมาย" (ต้องกดก่อน popup_close)
QUEST_BOARD_ASSIGNED_LABEL_TEMPLATE = "quest_board_assigned_label"  # ข้อความ "[งานมอบหมาย]" สีเขียวที่แผง/list ด้านซ้าย
# Brave Trials (Pet bond trial): ปุ่มเริ่มด่าน / หน้าจัดทีม Pet / ช่องว่างสำหรับส่ง Pet ลงสนาม
BRAVE_TRIAL_TITLE_TEMPLATE = "brave_trial_title"          # หัวข้อ "Brave Trials" หน้าเลือกด่าน
BRAVE_TRIAL_START_TEMPLATE = "brave_trial_start"          # ปุ่ม "เริ่มต่อสู้" หน้าเลือกด่าน
BRAVE_TRIAL_CHALLENGE_TEMPLATE = "brave_trial_challenge"  # ปุ่ม "เริ่มท้าทาย" หน้าจัดทีม
BRAVE_FIGHT_LABEL = "brave_fight_label"                   # ข้อความ "การต่อสู้" (white_text) บนปุ่มในสนามตอนยังไม่เริ่มไฟต์
BRAVE_DEFEAT_EXIT_TEMPLATE = "brave_defeat_exit"          # ปุ่ม "ออก" หน้าจอ DEFEAT ของ Brave Trials
BRAVE_VICTORY_EXIT_TEMPLATE = "brave_victory_exit"        # ปุ่ม "ออกจาก Dungeon" หน้าจอ VICTORY ของ Brave Trials
DEATH_SAVEPOINT_TEMPLATE = "death_savepoint_btn"          # ข้อความ "กลับไปยังจุดบันทึก" บนหน้าจอตาย -> คลิกกลับจุดเซฟ
PET_SLOT_EMPTY_TEMPLATE = "pet_slot_empty"                # เครื่องหมาย + ในช่องตำแหน่งที่ยังไม่มี Pet
PET_LIST_ENTRY_POINT = (85, 225)                          # รายการ Pet ฝั่งซ้าย (แตะเพื่อส่งลงสนาม)
# Dungeon ทดสอบสาย (Build Master): หน้า "[Dung บททดสอบสาย]" ต้องกดปุ่มโจมตีมุมขวาล่างเอง (คลิกแผงเควสไม่ทำให้สู้)
# ใช้ข้อความบรรทัดภารกิจ "กำจัดมอนสเตอร์เวฟที่" เพราะหัวข้อ "[Dung บททดสอบสาย]" เลื่อน/ถูกมาสก์บังได้
DUNGEON_TEST_QUEST_TEMPLATE = "dungeon_test_quest"        # ข้อความ "กำจัดมอนสเตอร์เวฟที่" บนแผงเควสซ้ายบน
ATTACK_BTN_TEMPLATE = "attack_btn"                        # ปุ่มโจมตีปกติ (รูปดาบ) มุมขวาล่าง
ATTACK_BTN_FALLBACK_POINT = (1113, 823)                   # ตำแหน่งจริงของปุ่มโจมตี (ถ้าหา template ไม่เจอ)
BACK_ARROW_POINT = (65, 45)                               # ลูกศรย้อนกลับมุมซ้ายบน (ใช้กับหลายหน้า)
# toast "ไม่สามารถดำเนินการในสถานะปัจจุบันได้" ตอนติดสถานะพาหนะ/เลื่อน (เควสบทกวีนิรันดร์ที่ Lutie) -> กดปุ่มกระโดด/ลงจากพาหนะ
TOAST_CANNOT_NOW_TEMPLATE = "toast_cannot_now"
VEHICLE_DISMOUNT_POINT = (1090, 555)                       # ปุ่ม "กระโดด"/ลงจากพาหนะ ข้างปุ่มโจมตี
GENERIC_BACK_ARROW_TEMPLATE = "generic_back_arrow"         # ลูกศรย้อนกลับมุมซ้ายบน (สำหรับหน้าที่ไม่มี handler เช่น Insert Card)
INVENTORY_TITLE_TEMPLATE = "inventory_title"              # หัวข้อ "เป๋า" (ช่องเก็บของ) มุมซ้ายบน — ไว้ปิดหน้าด้วยปุ่มย้อนกลับ
MAP_TITLE_TEMPLATE = "map_title"                          # หัวข้อ "แผนที่" (แผนที่โลก) มุมซ้ายบน — ไว้ปิดหน้าด้วยปุ่มย้อนกลับ
# หน้าเควส: ปิดการติดตามเควสแนวทางเล่น/ไกด์ที่มองเห็นบนจอ (ไม่เลื่อน/ไม่สไวป์หา)
#   quest_page_title         = หัวข้อ "เควส" มุมซ้ายบนของหน้าเควส
#   quest_howto_label        = ข้อความ "แนวทางการเล่น" ในรายการเควส (แท็บการเดินทาง)
#   quest_travel_tab_active  = แท็บ "การเดินทาง" ตอนถูกเลือกอยู่
#   quest_guide_tab_active   = แท็บ "ไกด์" ตอนถูกเลือกอยู่
#   quest_hud_guide_label    = ข้อความ "[ไกด์]" บนแผงเควสหน้าเกม (ใช้เป็นตัวกระตุ้นให้เปิดหน้าเควส)
#   quest_track_on           = ไอคอนตาเขียว (ยังเปิดติดตามอยู่) -> คลิกเพื่อปิดเป็นตาแดง
QUEST_PAGE_TITLE_TEMPLATE = "quest_page_title"
QUEST_HOWTO_LABEL_TEMPLATE = "quest_howto_label"
QUEST_TRACK_ON_TEMPLATE = "quest_track_on"
QUEST_TRAVEL_TAB_ACTIVE_TEMPLATE = "quest_travel_tab_active"
QUEST_GUIDE_TAB_ACTIVE_TEMPLATE = "quest_guide_tab_active"
QUEST_HUD_GUIDE_LABEL_TEMPLATE = "quest_hud_guide_label"
QUEST_HUD_HOWTO_LABEL_TEMPLATE = "quest_hud_howto_label"
QUEST_OPEN_BTN_POINT = (45, 240)                         # ไอคอนเปิดหน้าเควสฝั่งซ้ายบน (ในหน้าเกม)
QUEST_TRAVEL_TAB_POINT = (143, 132)                      # แท็บ "การเดินทาง" ฝั่งซ้ายของหน้าเควส
QUEST_GUIDE_TAB_POINT = (118, 229)                       # แท็บ "ไกด์" ฝั่งซ้ายของหน้าเควส
# เควส "[การเดินทาง]วันอันแสนธรรมดา - ภาคต้น" ขั้น "เอาชนะทหาร (0/1) ลองขัดขืนดู":
# ต้องเปิดกระเป๋า -> แท็บ Gear -> แตะธนู "เคปซิโบว์" -> กด "แทนที่" เพื่อสวม -> ปิดกระเป๋า -> กดปุ่มสกิลเอง (ไม่ใช้ auto battle)
RESIST_SOLDIER_QUEST_TEMPLATE = "quest_resist_soldier"        # ข้อความ "ลองขัดขืนดู" บนแผงเควส (white_text)
INVENTORY_OPEN_BTN_TEMPLATE = "inventory_open_btn"            # ไอคอนกระเป๋าทรงหน้ายิ้มมุมขวาบน (ในเกม)
INVENTORY_BOW_TEMPLATE = "inventory_bow_kepchi"               # ไอเทม "เคปซิโบว์" ในแท็บ Gear
INVENTORY_EQUIP_REPLACE_TEMPLATE = "inventory_equip_replace"  # ปุ่ม "แทนที่" ในหน้ารายละเอียดไอเทม
INVENTORY_BOW_EQUIPPED_TEMPLATE = "inventory_bow_equipped"    # ช่องอาวุธซ้ายที่สวมธนูอยู่แล้ว
RESIST_BOW_MIN_SCORE = 0.94          # ไอคอนธนูตอนยังไม่ถูกเลือก (~0.97); ตอนเลือกแล้วขอบเหลืองทำให้เหลือ ~0.88-0.91
RESIST_REPLACE_MIN_SCORE = 0.95      # ปุ่ม "แทนที่" ตอนป็อปอัปยังแอนิเมชันคะแนนจะต่ำ (~0.5-0.85) และกดไม่ติด
RESIST_POPUP_SETTLE_SEC = 1.5        # หลังแตะไอคอนธนู ต้องรอให้ป็อปอัปเริ่มนิ่งก่อนกด "แทนที่"
RESIST_BOW_RETRY_SEC = 5.0           # กันแตะไอคอนธนูซ้ำระหว่างรอป็อปอัปเปิด (จุดเดียวกันจะไปโดนเมนูอัปเกรด)
RESIST_REPLACE_RETRY_SEC = 2.5       # กันกด "แทนที่" ซ้ำระหว่างรอเกมสวมอุปกรณ์/ปิดป็อปอัป
INVENTORY_GEAR_TAB_POINT = (1492, 270)                        # แท็บ "Gear" ด้านขวาของกระเป๋า
INVENTORY_OPEN_FALLBACK_POINT = (1465, 240)                   # ปุ่มกระเป๋ามุมขวาบน (ถ้าหา template ไม่เจอ)
RESIST_SKILL_BTN_POINT = (1447, 712)                          # ปุ่มสกิลใหญ่รูปธนูมุมขวาล่าง (กดใช้สกิลเอง)
# ป็อปอัป "เลือก 1 เอฟเฟกต์" (การ์ดเอฟเฟกต์อาชีพ + ปุ่มยืนยัน)
#   effect_confirm_disabled = ปุ่มยืนยันสีเทา (ยังไม่ได้เลือกการ์ด) -> ต้องแตะการ์ดก่อน
#   effect_confirm_enabled  = ปุ่มยืนยันสีน้ำเงิน (เลือกการ์ดแล้ว) -> แตะยืนยันได้เลย
EFFECT_CONFIRM_DISABLED_TEMPLATE = "effect_confirm_disabled"
EFFECT_CONFIRM_ENABLED_TEMPLATE = "effect_confirm_enabled"
EFFECT_CONFIRM_LABEL_TEMPLATE = "effect_confirm_label"  # ข้อความ "ยืนยัน" บนปุ่ม (white_text) — ใช้ตรวจจับว่าหน้าเลือกเอฟเฟกต์เปิดอยู่แม้ปุ่มเป็นสีเทา
EFFECT_CARD_POINT = (800, 430)
# หน้าจอ "ข้อมูลตัวละคร > อัปแต้มคุณสมบัติ" (เควส [Class]อัปเกรด Stats)
STATS_SCREEN_TEMPLATE = "stats_screen_title"
STATS_CHECKBOX_OFF_TEMPLATE = "stats_checkbox_off"
STATS_CHECKBOX_ON_TEMPLATE = "stats_checkbox_on"
STATS_APPLY_TEMPLATE = "stats_apply_all"
STATS_BACK_POINT = (65, 45)
# ตัวเลือกในบทสนทนาที่เป็นปุ่มด้านขวา (ไม่มีปุ่มข้าม/ลูกศรให้กด) — เรียงตามลำดับที่อยากให้เลือก
#   choice_ready = "พร้อมแล้ว" (ตอบรับไป Prontera ต่อ)
DIALOGUE_CHOICE_TEMPLATES = [
    "choice_ready",
    "choice_ask_eden",
    "choice_bard_confirm",  # Aiello ถามยืนยันเปลี่ยนเป็น Bard: "เจตจำนงของฉันแน่วแน่!" (ต้องมาก่อน choice_aiello_yes)
    "choice_aiello_yes",    # ข้อสอบ Bard ของ Aiello: "Bard Class จำกัดเพศหรือไม่?" -> มี
]
# ตัวเลือกที่ถือว่า "ยืนยันเปลี่ยน Class 2 (Bard) ขั้นสุดท้าย" -> หลังกลับเข้าหน้าเกมปกติจะถือว่าเปลี่ยนเสร็จ แล้วสลับบัญชีถัดไป
CLASS2_FINAL_CONFIRM_TEMPLATE = "choice_bard_confirm"
# ---------- หน้า title / login / เลือกตัวละคร (สำหรับ login list + สลับ id หลังเปลี่ยน Class 2 เสร็จ) ----------
TITLE_TAP_TEMPLATE = "title_tap_text"            # ข้อความ "แตะหน้าจอ" หน้า title (white_text)
TITLE_ACCOUNT_TEMPLATE = "title_account_btn"     # ไอคอน "บัญชี" มุมขวาบนหน้า title
ACCOUNT_SWITCH_TEMPLATE = "account_switch_btn"   # ปุ่ม "เปลี่ยนบัญชี" ในแผงบัญชี
LOGIN_WINDOW_TEMPLATE = "login_window_title"     # หัวข้อ "โปรดเลือกช่องทางล็อกอิน"
CHAR_SELECT_TITLE_TEMPLATE = "char_select_title" # หัวข้อ "เลือกตัวละคร"
CHAR_CONTINUE_TEMPLATE = "char_continue_btn"     # ปุ่ม "ผจญภัยต่อ"
CHAR_CREATE_TITLE_TEMPLATE = "char_create_title" # หัวข้อ "สร้างตัวละคร" (บัญชีใหม่ที่ยังไม่มีตัวละคร)
CHAR_START_TEMPLATE = "char_start_btn"           # ปุ่ม "เริ่มผจญภัย" หลังสร้างตัวละครเสร็จ
TITLE_CENTER_POINT = (800, 660)                  # จุดแตะหน้า title เพื่อไปหน้าเลือกตัวละคร
# ตรวจว่าตัวละครเป็น Bard อยู่แล้วหรือไม่ (หน้า "ข้อมูลตัวละคร" -> ป้ายอาชีพมุมขวาบน)
CHAR_INFO_OPEN_POINT = (80, 80)                  # รูปโปรไฟล์ตัวละครมุมซ้ายบน (ในเกม) -> เปิดหน้า "ข้อมูลตัวละคร"
CLASS_BARD_BADGE_TEMPLATE = "class_bard_badge"   # ป้ายอาชีพ "Bard" ในหน้า "ข้อมูลตัวละคร"
# เซิร์ฟเวอร์เป้าหมายอ่านจาก config.json (server_name / server_tabs) เช่น "Stormy Knight"
# หน้า title: template ชื่อเซิร์ฟเวอร์ใช้เป็นทางลัดสำหรับค่าเริ่มต้น + OCR อ่านชื่อเซิร์ฟเวอร์จริงได้ทุกชื่อ
SERVER_TITLE_TEMPLATE = "server_stormy_knight"   # ข้อความ "Stormy Knight" หน้า title (white_text, ทางลัดเมื่อ server_name เป็น Stormy Knight)
SERVER_TITLE_OCR_CROP = (620, 500, 1050, 610)    # กรอบชื่อเซิร์ฟเวอร์กลางหน้าจอ title (1600x900) สำหรับ OCR
SERVER_SWITCH_ICON_POINT = (922, 551)            # ปุ่มลูกศรสลับเซิร์ฟเวอร์ข้างชื่อเซิร์ฟเวอร์หน้า title (เปิดหน้าต่างเลือกเซิร์ฟเวอร์)
SERVER_SELECT_TITLE_TEMPLATE = "server_select_title"  # หัวข้อ "เลือกเซิร์ฟเวอร์" ของหน้าต่างเลือกเซิร์ฟเวอร์
SERVER_SELECT_CLOSE_POINT = (1443, 94)           # ปุ่ม X ปิดหน้าต่างเลือกเซิร์ฟเวอร์
SERVER_SELECT_LIST_SWIPE = (900, 690, 900, 300, 500)  # ปัดรายการเซิร์ฟเวอร์ขึ้นเพื่อเลื่อนดูการ์ดแถวถัดไป
SERVER_SELECT_LIST_SCROLL_TOP = (900, 300, 900, 700, 400)  # ปัดลงเพื่อเลื่อนรายการกลับด้านบนก่อนอ่าน OCR
SERVER_SELECT_TAB_NAMES = ("Prontera", "Morroc", "Geffen")  # แท็บภาษาอังกฤษ (อ่านด้วย OCR ได้) — ตำแหน่งแท็บเลื่อนได้ตามจำนวนแท็บ
# ปุ่มเปิดเมนู ≡ มุมขวาบนในเกม (template menu_open_btn) — ใช้เปิดเมนูเพื่อไปตั้งค่า -> กลับสู่หน้าล็อกอิน
MENU_OPEN_BTN_FALLBACK_POINT = (1547, 237)
MENU_SETTINGS_BTN_TEMPLATE = "menu_settings_btn"          # ปุ่ม "ตั้งค่า" มุมขวาล่างในแผงเมนู ≡
SETTINGS_BACK_LOGIN_ROW_TEMPLATE = "settings_back_login_row"  # แถว "กลับสู่หน้าล็อกอิน" + ปุ่ม "ไป" ในหน้าตั้งค่า
LOGOUT_CONFIRM_BTN_TEMPLATE = "logout_confirm_btn"        # ปุ่ม "ยืนยัน" ในกล่องยืนยันออกจากเกมกลับหน้าล็อกอิน
# โหมดกล้องถ่ายรูป (เควสที่ต้องกดถ่ายรูป): หน้าโหมดกล้อง -> กดชัตเตอร์มุมขวาล่าง -> ภาพตัวอย่าง -> ปิด (X) -> ย้อนกลับออกจากกล้อง
CAMERA_MODE_TITLE = "camera_mode_title"          # หัว "กล้อง" + ลูกศรย้อนกลับ มุมซ้ายบนของโหมดกล้อง
PHOTO_SHUTTER_BTN = "photo_shutter_btn"          # ปุ่มชัตเตอร์ (รูปกล้อง) มุมขวาล่าง
PHOTO_PREVIEW_CLOSE = "photo_preview_close"      # ปุ่ม X ปิดภาพตัวอย่างหลังถ่ายรูป
CAMERA_BACK_POINT = (58, 46)                     # ลูกศรย้อนกลับออกจากโหมดกล้อง
# เกมจิ๊กซอว์ (เควส "ปะติดปะต่อคำสั่งรับสมัคร"): หน้าหนังสือเกมจิ๊กซอว์ -> ลากสลับช่อง 1<->9 แล้ว 2<->8 (ตัวต่อชุดนี้สุ่มแบบเดิมทุกครั้ง)
JIGSAW_TITLE_TEMPLATE = "jigsaw_title"           # หัวข้อ "เกมจิ๊กซอว์" บนหน้าหนังสือ
JIGSAW_TITLE_LEFT_TEMPLATE = "jigsaw_title_left" # เฉพาะคำว่า "เกม" ด้านซ้าย (ยังเห็นได้แม้มีป็อปอัป/ตัวละครบังหัวข้อด้านขวา)
JIGSAW_SWAPS = [((866, 258), (1240, 636)), ((1052, 258), (1052, 636))]  # (ช่อง1 -> ช่อง9), (ช่อง2 -> ช่อง8)
JIGSAW_SWIPE_MS = 700
JIGSAW_CLOSE_POINT = (1532, 70)                  # ปุ่มกากบาทชมพูมุมขวาบน (ปิดหนังสือ ถ้ายังไม่ปิดเองหลังแก้เสร็จ)
# หน้า Forge (เควส Build Master "Forge Gear 1 ชิ้น" — เปิดขึ้นเองหลังจบด่าน/เลเวลถึง):
#   เปิด Wishlist -> เลือกการ์ดสกิลพิเศษแรก -> ปิด Wishlist -> กด Forge -> กด "แทนที่" -> กดย้อนกลับออกจากหน้า Forge
FORGE_TITLE_TEMPLATE = "forge_title"                 # หัว "Forge" มุมซ้ายบน
FORGE_WISHLIST_BTN = "forge_wishlist_btn"            # ปุ่ม Wishlist (ยังไม่ได้เลือกสกิล)
FORGE_WISHLIST_SELECTED = "forge_wishlist_selected"  # ไอคอนสกิลสีม่วงในช่อง Wishlist (เลือกแล้ว)
FORGE_POPUP_TITLE = "forge_popup_title"              # หัวป็อปอัป Wishlist (ribbon สีส้ม)
FORGE_POPUP_CHECKED = "forge_popup_checked"          # เครื่องหมายถูกสีเขียวบนการ์ดสกิลที่เลือกแล้ว
FORGE_RESULT_REPLACE = "forge_result_replace"        # ปุ่ม "แทนที่" ในหน้าผลลัพธ์ "สร้างสำเร็จ"
FORGE_WISHLIST_POINT = (1458, 226)
FORGE_CARD1_POINT = (975, 270)
FORGE_POPUP_CLOSE_POINT = (1430, 232)
FORGE_GO_POINT = (1088, 737)
FORGE_BACK_POINT = (65, 45)
# หน้า Wish (สุ่ม Pet — เควส "Pet แสนพิเศษ: ได้รับ Pet 1 ตัว"):
#   กด "ฟรี อธิษฐาน 1 ครั้ง" -> ป็อปอัป Wishlist Pet (เลือก Pet ที่ปรารถนา 2 ตัว) -> ปิดป็อปอัป -> กดฟรีอีกครั้ง -> กด "รับ" -> ออกจากหน้า Wish
WISH_TITLE_TEMPLATE = "wish_title"                    # หัวข้อ "Wish" มุมซ้ายบน
WISH_FREE_BTN_TEMPLATE = "wish_free_btn"              # ปุ่มสีน้ำเงิน "ฟรี อธิษฐาน 1 ครั้ง"
WISHLIST_POPUP_TEMPLATE = "wishlist_popup_title"      # หัว "Wishlist Pet" ของป็อปอัปเลือก Pet
WISH_RECEIVE_TEMPLATE = "wish_receive_btn"            # ปุ่ม "รับ" หลังสุ่มได้ Pet
WISH_RESULT_CLAIM_TEMPLATE = "wish_result_claim"      # ปุ่ม "รับ" ในหน้าผลลัพธ์ (ใช้กับทั้ง 1 ครั้ง และ x10)
WISH_X10_BTN_TEMPLATE = "wish_x10_btn"                # ปุ่มสีส้ม "x10 อธิษฐาน 10 ครั้ง" (เควสอธิษฐาน 10 ครั้ง)
WISH_PET_POINTS = [(1165, 305), (770, 450)]           # การ์ด Sohee, Garm Baby ในป็อปอัป Wishlist
WISH_POPUP_CLOSE_POINT = (200, 700)                   # แตะพื้นที่ว่างเพื่อปิดป็อปอัป Wishlist
# ปุ่มเปิดเมนู Pet -> แท็บ "อธิษฐาน" (ทางเข้า Wish จากหน้าเกม: ≡ -> Pet -> อธิษฐาน)
MENU_OPEN_BTN_TEMPLATE = "menu_open_btn"              # ปุ่มเมนู ≡ มุมขวาบนของหน้าเกม
MENU_PET_BTN_TEMPLATE = "menu_pet_btn"                # การ์ด "Pet" ในเมนูหลัก
PET_PRAY_TAB_TEMPLATE = "pet_pray_tab"                # ปุ่ม "อธิษฐาน" มุมซ้ายล่างของหน้า Pet
# เมนู Pet (เควส "Pet แสนพิเศษ: อัปเลเวล Pet (1/20)"):
#   ภาพรวม -> การ์ด Lunatic (440,295) -> รายละเอียด (พัฒนา) -> กด "อัปเกรด" -> หน้าตัวอย่างอัปเกรด -> กดปุ่ม "อัปเกรด" (1320,845)
#   -> อนิเมชัน (คลิกพื้นที่ว่าง/คลิกแผงเควสปิด) -> กลับหน้ารายละเอียด -> ย้อนกลับ -> ออกจากเมนู Pet
PET_TITLE_TEMPLATE = "pet_title"                         # หัว "Pet" มุมซ้ายบนของเมนู Pet
PET_OVERVIEW_ACTIVE_TEMPLATE = "pet_overview_tab_active" # แท็บ "ภาพรวม" ตอนถูกเลือก (สีเหลืองอ่อน)
PET_DETAIL_UPGRADE_TEMPLATE = "pet_detail_upgrade_btn"   # ปุ่ม "อัปเกรด" ขวาบนในหน้ารายละเอียด Pet (พัฒนา)
PET_UPGRADE_TITLE_TEMPLATE = "pet_upgrade_title"        # หัว "อัปเกรด" หน้าตัวอย่างการอัปเกรด
PET_UPGRADE_PREVIEW_TEMPLATE = "pet_upgrade_preview_btn" # ปุ่ม "อัปเกรด" สีฟ้าในหน้าตัวอย่าง (มุมขวาล่าง)
PET_CARD_LUNATIC_POINT = (440, 295)                      # การ์ด Lunatic ใบแรกในแท็บภาพรวม
PET_OVERVIEW_TAB_POINT = (150, 162)                      # ปุ่มแท็บ "ภาพรวม" ฝั่งซ้าย
LOGIN_USER_POINT = (565, 325)                    # ช่องบัญชีในหน้าล็อกอิน
LOGIN_PASS_POINT = (565, 445)                    # ช่องรหัสผ่าน
LOGIN_SUBMIT_POINT = (565, 605)                  # ปุ่ม "ล็อกอิน"
LOGIN_CLOSE_POINT = (1402, 120)                  # ปุ่ม X ปิดหน้าล็อกอิน
ACCOUNT_PANEL_CLOSE_POINT = (930, 45)            # ปุ่ม X ปิดแผงบัญชี


class RagnarokBot:
    def __init__(self, device: MumuDevice, vision: Vision, cfg: Config):
        self.device = device
        self.vision = vision
        self.cfg = cfg
        self.popup_templates = list(POPUP_TEMPLATES)
        self.running = False
        self._stop_requested = False
        self.log = log
        self._dialogue_skips = 0
        self._stats_clicks = 0
        self._no_quest_frames = 0
        self._brave_start_tries = 0
        self._brave_cooldown_until = 0.0
        self._brave_proceed_pressed = False  # เคยกด "ดำเนินการ" ใน Brave Trials (ใช้กัน auto ตอนปุ่มยังเป็นสถานะเริ่ม)
        self._brave_proceed_guard_until = 0.0  # กันกดปุ่มซ้ายซ้ำทันทีหลังกด "ดำเนินการ"
        self._brave_cancel_state_seen = False  # เคยเห็นปุ่มซ้าย "ยกเลิก" แล้ว (ไว้จับตอนปุ่ม reset เมื่อเปลี่ยนด่าน)
        self._popup_repeat_name: str | None = None
        self._popup_repeat_pos: tuple[int, int] | None = None
        self._popup_repeat_count = 0
        self._popup_repeat_warned = False
        self._auto_tap_ready_at = 0.0
        self._board_activity_tries = 0
        self._board_activity_clicked_at = 0.0
        self._board_activity_ignore_until = 0.0
        self._board_assignment_search_until = 0.0
        self._board_assignment_scroll_step = 0
        self._char_create_named = False
        # ---- state ที่บันทึกลง state.json (จำข้ามการรัน) ----
        st = self._load_state()
        self._class2_done_pending = bool(st.get("class2_pending"))
        phase = st.get("switch_phase")
        self._switch_phase = phase if phase in ("goto_login", "after_login") else None
        self._login_target = None
        if self._switch_phase:
            try:
                accounts = load_accounts()
                idx = st.get("target_index")
                if idx is not None and 0 <= int(idx) < len(accounts):
                    self._login_target = accounts[int(idx)]
            except (FileNotFoundError, ValueError):
                pass
        self._title_wait = 0
        self._restart_guard_until = 0.0
        self._server_select_guard_until = 0.0
        self._item_qty_maxed = False        # ป็อปอัป "เลือกจำนวน": กด MAX แล้วหรือยัง (ขั้นถัดไปคือยืนยัน)
        self._item_qty_guard_until = 0.0    # กันกดยืนยันซ้ำระหว่างป็อปอัปกำลังปิด
        self._class_check_stage = None      # None | "opening" (กำลังเปิดหน้าข้อมูลตัวละครเพื่อตรวจอาชีพ)
        self._class_check_waits = 0
        self._class_check_misses = 0        # จำนวนครั้งที่ยังไม่เจอป้าย Bard (กันภาพช่วงเปลี่ยนหน้าจอ)
        self._class_check_retries = 0       # จำนวนครั้งที่เปิดหน้าข้อมูลตัวละครไม่สำเร็จ (จะลองใหม่เรื่อย ๆ)
        self._class_check_retry_at = 0.0    # เวลาที่จะลองเปิดหน้าข้อมูลตัวละครรอบถัดไป
        self._class_check_done_for = None   # id ของบัญชีที่ตรวจอาชีพแล้ว (กันเปิดซ้ำ)
        self._photo_taken = False
        self._resist_active = False
        self._resist_bow_ready = False
        self._resist_miss = 0
        self._resist_taps = 0
        self._resist_bow_tap_at = 0.0
        self._resist_replace_tap_at = 0.0
        self._first_run_checked = False
        self._stuck_fp = None
        self._stuck_since = time.time()
        self._stuck_restarts = 0
        self._portrait_warned = False
        self._trial_marked_for = None
        self._jigsaw_step = 0
        self._quest_travel_checked = False      # หน้าเควส: ตรวจแท็บ "การเดินทาง" แล้วหรือยัง
        self._quest_guide_checked = False       # หน้าเควส: ตรวจแท็บ "ไกด์" แล้วหรือยัง
        self._quest_pending_detail = False      # เพิ่งคลิกเลือกแถว -> รอไปกดตาที่แผงรายละเอียด
        self._quest_eye_clicks = 0              # จำนวนครั้งที่กดปิดตาที่แผงรายละเอียด
        self._quest_detail_misses = 0           # แผงรายละเอียดไม่เปลี่ยนเป็นตาเขียวซ้ำ (กันวน)
        self._quest_guard_until = 0.0           # กันคลิกซ้ำระหว่างหน้าจอเปลี่ยนสถานะ
        self._quest_tab_switch_attempts = 0
        self._quest_hud_guard_until = 0.0       # กันเปิดหน้าเควสซ้ำถ้า [ไกด์] ยังค้างบนแผงเควส
        self._quest_guide_scrolls = 0           # แท็บไกด์: จำนวนครั้งที่เลื่อนรายการลงเพื่อดูเควสถัดไป
        self._quest_scroll_pending = False      # กำลังรอผลหลังสไวป์เลื่อนรายการ
        self._quest_scroll_fp = None            # ภาพรายการก่อนสไวป์ (ไว้เช็คว่าเลื่อนสุดหรือยัง)
        self._quest_assigned_checked = False    # หน้าเควส: เช็ค [งานมอบหมาย] ในแท็บการเดินทางแล้วหรือยัง
        self._purple_tpl_cache: dict[str, np.ndarray | None] = {}
        self._green_tpl_cache: dict[str, np.ndarray | None] = {}
        self._forge_done = False
        self._wish_step = 0
        self._wish_x10_used = False
        self._pet_upgraded = False
        self._fg_warn_key = None
        self._fg_launch_after = 0.0

    # ---------- persistent state ----------
    def _load_state(self) -> dict:
        return bot_state.load_state()

    def _save_state(self, **changes) -> dict:
        return bot_state.update_state(**changes)

    # ---------- helpers ----------
    def grab(self):
        return self.device.screenshot()

    def foreground_package(self) -> str:
        """package ของแอปที่อยู่หน้าจอตอนนี้ ('' = อ่านไม่ได้)"""
        try:
            return self.device.foreground_package()
        except Exception as e:  # noqa: BLE001
            log.debug("อ่าน foreground package ไม่ได้: %s", e)
            return ""

    def game_in_foreground(self) -> bool:
        return self.foreground_package() == self.cfg.package

    def _handle_not_game_foreground(self, pkg: str) -> None:
        """เกมไม่อยู่หน้าจอ -> เปิดเกมแล้วรอ (ไม่แตะหน้าจอเด็ดขาด กันไปคลิกแอปอื่น)"""
        now = time.time()
        key = pkg or "(ไม่ทราบ)"
        if self._fg_warn_key != key:
            self._fg_warn_key = key
            self.log.warning(
                "เกม %s ยังไม่ได้อยู่หน้าจอ (ตอนนี้: %s) -> เปิดเกมแล้วรอจนขึ้นหน้าเกม (จะไม่คลิกหน้าจอ/แอปอื่น)",
                self.cfg.package,
                key,
            )
        if now >= self._fg_launch_after:
            self._fg_launch_after = now + 3.0
            try:
                self.device.start_app()
                self.log.info("สั่งเปิดเกม %s แล้ว รอจนเกมขึ้นหน้าจอ ...", self.cfg.package)
            except DeviceError as e:
                self.log.warning("สั่งเปิดเกมไม่สำเร็จ: %s (จะลองใหม่)", e)
        time.sleep(0.5)

    def ensure_game_foreground(self) -> bool:
        """เช็คว่าเกมอยู่หน้าจอจริงไหม; ถ้าไม่ใช่ (ยังไม่เปิด/หลุดไปแอปอื่น) ให้เปิดเกมแล้วรอ"""
        pkg = self.foreground_package()
        if pkg == self.cfg.package:
            self._fg_warn_key = None
            self._fg_launch_after = 0.0
            return True
        self._handle_not_game_foreground(pkg)
        return False

    def _can_act_on_game(self) -> bool:
        """กันคลิกผิดแอป: ต้องแน่ใจว่าเกมอยู่หน้าจอก่อนทุกครั้งที่จะแตะ/ปัด/พิมพ์"""
        pkg = self.foreground_package()
        if pkg == self.cfg.package:
            return True
        self._handle_not_game_foreground(pkg)
        return False

    def _clear_text(self) -> bool:
        if not self._can_act_on_game():
            return False
        self.device.clear_text()
        return True

    def _input_text(self, text: str) -> bool:
        if not self._can_act_on_game():
            return False
        self.device.input_text(text)
        return True

    def sleep_human(self, lo: float | None = None, hi: float | None = None) -> None:
        """หน่วงแบบสุ่มให้จังหวะดูเป็นธรรมชาติ (คูณด้วย sleep_scale ใน config — ยิ่งน้อยยิ่งเร็ว)"""
        scale = max(0.05, float(getattr(self.cfg, "sleep_scale", 1.0)))
        lo = (self.cfg.delay_min if lo is None else lo) * scale
        hi = (self.cfg.delay_max if hi is None else hi) * scale
        if hi <= 0 and lo <= 0:
            return
        total = max(0.0, random.uniform(min(lo, hi), max(lo, hi)))
        deadline = time.time() + total
        # นอนเป็นช่วงสั้นๆ เพื่อให้ request_stop() (ปุ่มหยุดใน GUI) หยุดได้ภายใน ~0.1 วินาที
        while not self._stop_requested:
            remaining = deadline - time.time()
            if remaining <= 0:
                return
            time.sleep(min(0.1, remaining))

    def request_stop(self) -> None:
        """ขอให้บอทหยุดจากภายนอก (ปุ่มหยุดใน GUI) — ลูปจะจบภายในไม่กี่วินาที"""
        self._stop_requested = True
        self.running = False

    def tap(self, match: Match) -> None:
        if not self._can_act_on_game():
            return
        # ถ้า template กำหนด click_offset ไว้ (จุดที่มือชี้/ปุ่มจริง) ให้คลิกตรงนั้น ไม่งั้นคลิกกลาง template
        offset = self.vision.click_offset(match.name) if self.vision.exists(match.name) else None
        if offset is not None:
            x, y = match.x + offset[0], match.y + offset[1]
        else:
            x, y = match.center
        log.info("แตะ %s ที่ (%d, %d) คะแนน %.2f", match.name, x, y, match.score)
        self.device.tap(x, y)
        self.sleep_human()

    def tap_at(self, x: int, y: int, label: str = "") -> None:
        """แตะพิกัดตรง ๆ (สุ่มขยับเล็กน้อย) + หน่วงแบบมนุษย์"""
        if not self._can_act_on_game():
            return
        x += random.randint(-4, 4)
        y += random.randint(-3, 3)
        log.info("แตะ %s ที่ (%d, %d)", label or "จุดคงที่", x, y)
        self.device.tap(x, y)
        self.sleep_human()

    def click(
        self,
        name: str,
        screen=None,
        timeout: float = 0.0,
        threshold: float | None = None,
        region: tuple[int, int, int, int] | None = None,
    ) -> Match | None:
        """หา template 'name' แล้วคลิก; ถ้า timeout > 0 จะรอจนเจอ (ไม่เจอคืน None)"""
        if timeout > 0:
            m, _ = self.vision.wait_for(
                self.grab, name, timeout=timeout, threshold=threshold, region=region
            )
        else:
            if screen is None:
                screen = self.grab()
            m = self.vision.find(screen, name, threshold=threshold, region=region)
        if m is not None:
            self.tap(m)
        return m

    def find_any(self, screen, names, region=None) -> Match | None:
        for name in names:
            if not self.vision.exists(name):
                continue
            m = self.vision.find(screen, name, region=region)
            if m is not None:
                return m
        return None

    # ---------- popups ----------
    def handle_item_quantity(self, screen) -> Match | None:
        """ป็อปอัป 'เลือกจำนวน' ของไอเทม: กด MAX ก่อน -> รอบถัดไปกดยืนยัน (ต้องมาก่อนปุ่ม 'ใช้' ที่อยู่ด้านหลัง)"""
        ok = self._find(screen, ITEM_QUANTITY_CONFIRM_TEMPLATE)
        if ok is None:
            self._item_qty_maxed = False
            return None
        if time.time() < self._item_qty_guard_until:
            # เพิ่งกดยืนยันไป ป็อปอัปอาจยังปิดไม่เสร็จ -> ห้ามคลิกซ้ำ/คลิกทะลุไปปุ่มด้านหลัง
            return ok
        if not self._item_qty_maxed:
            mx = self._find(screen, ITEM_QUANTITY_MAX_TEMPLATE)
            if mx is not None:
                self.log.info("ป็อปอัปเลือกจำนวนไอเทม -> กด MAX")
                self.tap(mx)
                self._item_qty_maxed = True
                self.sleep_human(0.5, 0.9)
                return mx
        self.log.info("ป็อปอัปเลือกจำนวนไอเทม -> กดยืนยัน")
        self.tap(ok)
        self._item_qty_maxed = False
        self._item_qty_guard_until = time.time() + 1.8
        self.sleep_human(0.8, 1.4)
        return ok

    def _reset_popup_repeat(self) -> None:
        self._popup_repeat_name = None
        self._popup_repeat_pos = None
        self._popup_repeat_count = 0
        self._popup_repeat_warned = False

    def _same_popup_spot(self, name: str, m: Match) -> bool:
        if self._popup_repeat_name != name or self._popup_repeat_pos is None:
            return False
        px, py = self._popup_repeat_pos
        return abs(m.x - px) <= POPUP_REPEAT_RADIUS and abs(m.y - py) <= POPUP_REPEAT_RADIUS

    def handle_popups(self, screen=None, extra=(), quick: bool = False) -> Match | None:
        """ถ้าเจอ template ที่ต้องคลิก (เช่น แตะเพื่อข้าม/ป็อปอัป) ให้คลิกแล้วคืน Match (ไม่เจอคืน None)
        quick=True = เช็คเฉพาะปุ่มข้าม/ป็อปอัปที่พบบ่อย (ข้ามกลุ่มรูปมือสอนที่ค่อนข้างช้า) ใช้ในลูป burst"""
        if screen is None:
            screen = self.grab()
        # ป็อปอัป "เลือกจำนวน" (MAX -> ยืนยัน) ต้องจัดการก่อนปุ่ม "ใช้" ด้านหลัง
        m_qty = self.handle_item_quantity(screen)
        if m_qty is not None:
            return m_qty
        # Brave Trials: ปุ่มซ้ายเป็น "ยกเลิก" = กำลังทำงานอยู่ ห้ามกด (ไม่งั้นจะไปสั่งยกเลิก/หยุด)
        # แต่ถ้าปุ่มกลับมาเป็น "ดำเนินการ" อีกครั้ง (เช่น รอบ/wave ถัดไป) ต้องกดได้ใหม่
        now = time.time()
        cancel_visible = self._find(screen, BRAVE_CANCEL_LABEL_TEMPLATE) is not None
        if cancel_visible:
            self._brave_proceed_pressed = True
            self._brave_cancel_state_seen = True
        else:
            if self._brave_cancel_state_seen:
                # ปุ่มซ้ายถูก reset กลับจาก "ยกเลิก" (เช่น เปลี่ยนด่าน/จบรอบ) -> ต้องเช็ค/กดใหม่ทันที
                self._brave_proceed_pressed = False
                self._brave_proceed_guard_until = 0.0
                self._brave_cancel_state_seen = False
                self.log.info("ปุ่มซ้าย Brave Trials รีเซ็ตกลับสู่ปกติ (เช่น เปลี่ยนด่าน) -> ตรวจปุ่มใหม่ทันที")
            elif now >= self._brave_proceed_guard_until:
                self._brave_proceed_pressed = False
        blocked_proceed = cancel_visible or now < self._brave_proceed_guard_until
        # เช็ค ALWAYS_CLICK_TEMPLATES ก่อนเสมอ เช่น เจอ "แตะเพื่อข้าม" มุมขวาบนให้คลิกทันที
        if quick:
            names = (
                "tap_to_skip",
                "tap_to_skip2",
                "loading_start_btn",
                "mount_confirm_btn",
                "proceed_btn",
                "proceed_btn_alt",
                "tutorial_hand_function",
                "tutorial_hand_brave_reward",
                "tutorial_hand_newquest",
                "tutorial_hand_forge_go",
                "tutorial_hand_skill_menu",
                *extra,
                *self.popup_templates,
            )
        else:
            names = (*ALWAYS_CLICK_TEMPLATES, *extra, *self.popup_templates)
        if blocked_proceed:
            names = tuple(n for n in names if n not in PROCEED_BTN_TEMPLATES)
        m = None
        remaining = list(names)
        while remaining:
            cand = self.find_any(screen, remaining)
            if cand is None:
                break
            if self._same_popup_spot(cand.name, cand):
                self._popup_repeat_count += 1
            else:
                self._popup_repeat_name = cand.name
                self._popup_repeat_pos = (cand.x, cand.y)
                self._popup_repeat_count = 1
                self._popup_repeat_warned = False
            if self._popup_repeat_count > POPUP_REPEAT_LIMIT:
                if not self._popup_repeat_warned:
                    self._popup_repeat_warned = True
                    self.log.warning(
                        "template '%s' ตรงจุดเดิมซ้ำ %d ครั้งแต่หน้าจอไม่เปลี่ยน -> ข้าม (น่าจะจับภาพผิด)",
                        cand.name,
                        POPUP_REPEAT_LIMIT,
                    )
                remaining = [n for n in remaining if n != cand.name]
                continue
            m = cand
            break
        if m is None:
            if self._popup_repeat_count > POPUP_REPEAT_LIMIT and self._popup_repeat_name:
                # ยังเห็น template เดิมค้างอยู่ไหม? ถ้าหายไป/ย้ายที่แล้วค่อยล้างสถานะ suppression
                name = self._popup_repeat_name
                still = self.vision.find(screen, name) if self.vision.exists(name) else None
                if still is None or not self._same_popup_spot(name, still):
                    self._reset_popup_repeat()
            else:
                self._reset_popup_repeat()
            return None
        if m.name == "tutorial_hand_newquest":
            # มือ "เปิดเควสใหม่แล้ว" อาจโผล่ค้างอยู่หลังป็อปอัป/หน้าต่างบัง -> ถ้ามีป็อปอัปให้ปิดป็อปอัปก่อน
            pm = self.find_any(screen, self.popup_templates)
            if pm is not None:
                m = pm
        self.tap(m)
        if m.name in PROCEED_BTN_TEMPLATES:
            self._brave_proceed_pressed = True
            self._brave_proceed_guard_until = time.time() + 1.8
            self.log.info("กด 'ดำเนินการ' แล้ว -> จะไม่กดซ้ำระหว่างที่ปุ่มยังเป็น 'ยกเลิก' (ถ้ากลับเป็น 'ดำเนินการ' จะกดใหม่ได้)")
        self.sleep_human(0.5, 1.2)
        return m

    # ---------- dialogue / interact ----------
    def handle_dialogue(self, screen) -> bool:
        """เจอลูกศรบทสนทนา/คัตซีน -> แตะ 'แตะเพื่อข้าม' มุมขวาบน (ถ้าข้ามไม่ผ่านให้แตะลูกศรต่อ)"""
        m = self.vision.find(screen, DIALOGUE_TEMPLATE)
        if m is None:
            self._dialogue_skips = 0
            return False
        sx, sy = (int(v) for v in self.cfg.dialogue_skip_point[:2])
        if self._dialogue_skips == 0:
            # ลองแตะ "แตะเพื่อข้าม" ก่อนหนึ่งครั้ง (บางบทสนทนามีปุ่มนี้แต่ template สีขาวอาจไม่ match ตอนพื้นหลังสว่าง)
            self.tap_at(sx, sy, "ข้ามบทสนทนา")
            self._dialogue_skips = 1
        else:
            # ยังเจอลูกศรอยู่ = ปุ่มข้ามไม่ทำงาน/ไม่มีปุ่มข้าม -> แตะลูกศรเพื่อไปข้อความถัดไป
            self.tap_at(m.center[0], m.center[1], "ไปบทสนทนาถัดไป")
        return True

    def handle_quiz(self, screen) -> bool:
        """เจอคำถามแบบตัวเลือก (เช่น ข้อสอบเปลี่ยนอาชีพ) -> คลิกคำตอบที่ถูกของอาชีพที่เลือก"""
        for name in QUIZ_ANSWER_TEMPLATES:
            if not self.vision.exists(name):
                continue
            m = self.vision.find(screen, name)
            if m is not None:
                self.log.info("ตอบคำถาม: '%s'", name)
                self.tap(m)
                self.sleep_human(0.8, 1.4)
                return True
        return False

    def _find_skill_confirm_color(self, screen):
        """หาปุ่มยืนยัน/แนะนำสีเหลืองมุมขวาล่างของเมนูสกิล (เผื่อปุ่มถูกมือสอน/ป็อปอัปบังจน template จับไม่เจอ)
        คืน (x, y) หรือ None"""
        x1, y1, x2, y2 = 1400, 740, 1600, 900
        h, w = screen.shape[:2]
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(w, x2), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            return None
        roi = screen[y1:y2, x1:x2]
        hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, np.array([10, 90, 160], np.uint8), np.array([35, 255, 255], np.uint8))
        num, _labels, stats, cents = cv2.connectedComponentsWithStats(mask, 8)
        best = None
        best_area = 0
        for i in range(1, num):
            bx, by, bw, bh, area = stats[i]
            if area < 800 or area > 8000:
                continue
            if not (45 <= bw <= 110 and 45 <= bh <= 110):
                continue
            if area > best_area:
                best_area = area
                best = (int(round(cents[i][0])) + x1, int(round(cents[i][1])) + y1)
        return best

    def handle_skill_menu(self, screen) -> bool:
        """จัดการเมนูสกิลตอนเควสบังคับอัปเกรดสกิล: กด + เพิ่มเลเวล -> กด ✓ ยืนยัน -> ทำซ้ำจนแต้มหมด -> ปิดเมนู"""
        if not self.vision.exists(SKILL_MENU_TEMPLATE):
            return False
        if self.vision.find(screen, SKILL_MENU_TEMPLATE) is None:
            return False
        if self.vision.exists(SKILL_CONFIRM_TEMPLATE):
            m = self.vision.find(screen, SKILL_CONFIRM_TEMPLATE)
            if m is not None:
                self.tap(m)
                self.sleep_human(0.5, 0.9)
                return True
        # ปุ่มยืนยัน/แนะนำสีเหลืองอาจถูกมือสอน/ป็อปอัปบัง -> หา จากสีเหลืองแทน
        pt = self._find_skill_confirm_color(screen)
        if pt is not None:
            self.log.info("เจอปุ่มแนะนำ/ยืนยันสกิลสีเหลือง (อาจถูกมือสอนบัง) -> กด")
            self.tap_at(pt[0], pt[1], "ปุ่มแนะนำ/ยืนยันสกิล")
            self.sleep_human(0.5, 0.9)
            return True
        if self.vision.exists(SKILL_PLUS_TEMPLATE):
            # ระหว่างมือสอน บอทชี้ปุ่ม + อาจบังบางส่วน (คะแนนลดลงเหลือ ~0.58) -> ยอมรับ threshold ต่ำลง
            m = self.vision.find(screen, SKILL_PLUS_TEMPLATE, threshold=0.55)
            if m is not None:
                self.tap(m)
                self.sleep_human(0.5, 0.9)
                return True
        # แท็บ T1: ถ้ามีปุ่ม + ค้างอยู่ (ยังมีแต้มให้อัป) ให้กด "อัปแต้มทั้งหมด" แล้วค่อยกด ✓ ในรอบถัดไป
        t1_plus = self.vision.exists(SKILL_T1_PLUS_TEMPLATE) and self.vision.find(screen, SKILL_T1_PLUS_TEMPLATE) is not None
        if t1_plus and self.vision.exists(SKILL_APPLY_ALL_TEMPLATE):
            m = self.vision.find(screen, SKILL_APPLY_ALL_TEMPLATE)
            if m is not None:
                self.log.info("กด 'อัปแต้มทั้งหมด' ในหน้า สกิล T1")
                self.tap(m)
                self.sleep_human(0.8, 1.4)
                return True
        # ไม่มีปุ่ม + หรือ ✓ แล้ว (แต้มหมด/ไม่มีอะไรต้องอัป) -> กดลูกศรย้อนกลับปิดเมนู
        self.tap_at(SKILL_BACK_POINT[0], SKILL_BACK_POINT[1], "ปิดเมนูสกิล")
        return True

    @staticmethod
    def _effect_confirm_is_enabled(screen, cx: int, cy: int) -> bool:
        """ปุ่มยืนยันในหน้าเลือกเอฟเฟกต์เป็นสีน้ำเงิน (เลือกการ์ดแล้ว) หรือสีเทา (ยังไม่ได้เลือก)"""
        h, w = screen.shape[:2]
        x1, x2 = max(0, int(cx) - 100), min(w, int(cx) + 100)
        y1, y2 = max(0, int(cy) - 26), min(h, int(cy) + 26)
        if x2 <= x1 or y2 <= y1:
            return False
        roi = screen[y1:y2, x1:x2].astype("float32")
        b, g, r = roi[:, :, 0].mean(), roi[:, :, 1].mean(), roi[:, :, 2].mean()
        # ปุ่มสีน้ำเงิน/ม่วงอมฟ้า: B สูงกว่า R ชัดเจน; ปุ่มสีเทา: B≈G≈R
        return (b - r) > 30.0

    def handle_effect_select(self, screen) -> bool:
        """ป็อปอัป 'เลือก 1 เอฟเฟกต์':
        - ปุ่มยืนยันเป็นสีน้ำเงิน (เลือกการ์ดแล้ว) -> กดยืนยัน
        - ยังเป็นสีเทา/ยังไม่ได้เลือกการ์ด -> แตะการ์ดสกิลก่อน"""
        center = None
        # ตรวจว่าหน้าเลือกเอฟเฟกต์เปิดอยู่จากข้อความ "ยืนยัน" (white_text ทนพื้นหลัง/สีปุ่มเปลี่ยน)
        if self.vision.exists(EFFECT_CONFIRM_LABEL_TEMPLATE):
            m = self.vision.find(screen, EFFECT_CONFIRM_LABEL_TEMPLATE)
            if m is not None:
                center = m.center
        if center is None:
            for name in (EFFECT_CONFIRM_ENABLED_TEMPLATE, EFFECT_CONFIRM_DISABLED_TEMPLATE):
                if self.vision.exists(name):
                    m = self.vision.find(screen, name)
                    if m is not None:
                        center = m.center
                        break
        if center is None:
            return False
        cx, cy = center
        if self._effect_confirm_is_enabled(screen, cx, cy):
            self.log.info("ยืนยันเอฟเฟกต์ที่เลือก")
            self.tap_at(cx, cy, "ปุ่มยืนยันเอฟเฟกต์")
            self.sleep_human(0.8, 1.4)
            return True
        self.log.info("หน้าเลือกเอฟเฟกต์ (ยังไม่ได้เลือกการ์ด) -> แตะการ์ดสกิลก่อน")
        self.tap_at(EFFECT_CARD_POINT[0], EFFECT_CARD_POINT[1], "เลือกการ์ดเอฟเฟกต์")
        self.sleep_human(0.8, 1.4)
        return True

    def has_quest_tracker(self, screen) -> bool:
        """ตอนนี้มีแผงเควส (รายการเป้าหมาย) อยู่บนจอหรือไม่"""
        if not self.vision.exists(QUEST_TRACKER_TEMPLATE):
            return False
        return self.vision.find(screen, QUEST_TRACKER_TEMPLATE) is not None

    def in_trial_dungeon(self, screen) -> bool:
        """อยู่ใน Trial Dungeon (Dungeon บททดสอบสาย — มีแถบเวฟ/หัวข้อ Dungeon) หรือไม่"""
        for name in TRIAL_DUNGEON_TEMPLATES:
            if self.vision.exists(name) and self.vision.find(screen, name) is not None:
                return True
        return False

    def handle_auto_battle(self, screen) -> bool:
        """เปิด auto battle: กดปุ่ม 'อัตโนมัติ' -> เลือก 'มอนสเตอร์ทั้งหมด'
        - ถ้ามีเควสอยู่ (เห็นแผงรายการเป้าหมาย) จะไม่กดอัตโนมัติเลย **ยกเว้น** อยู่ใน Trial Dungeon (ต้องกดเพื่อสู้เวฟมอนสเตอร์)
        - ต้องแน่ใจว่าไม่มีแผงเควสติดกันอย่างน้อย 2 ครั้ง (กันภาพ transient ตอนเปลี่ยนฉาก)"""
        # Brave Trials: ถ้าปุ่มซ้ายกำลังเป็น "ยกเลิก" หรือเพิ่งกด "ดำเนินการ" -> ห้ามกดปุ่มอัตโนมัติ
        # (การไปกด auto battle จะไปสลับสถานะปุ่มซ้ายกลับเป็น "ดำเนินการ" ทำให้บอทกดสลับไปมา/หยุด ๆ เดิน ๆ)
        if self._find(screen, BRAVE_CANCEL_LABEL_TEMPLATE) is not None:
            self._brave_proceed_pressed = True
            self._brave_cancel_state_seen = True
            return False
        if self._brave_proceed_pressed:
            return False
        # ถ้ามีปุ่ม "ดำเนินการ" (เช่น ในสนาม Brave Trials) ห้ามแตะปุ่มอัตโนมัติ -> ให้ handle_popups กด "ดำเนินการ" แทน
        for name in PROCEED_BTN_TEMPLATES:
            if self.vision.exists(name) and self.vision.find(screen, name) is not None:
                return False
        if self.has_quest_tracker(screen) and not self.in_trial_dungeon(screen):
            self._no_quest_frames = 0
            return False
        self._no_quest_frames += 1
        if self._no_quest_frames < 2:
            return False
        # ถ้า auto เปิดอยู่แล้ว (ข้อความบนปุ่มเป็น "ยกเลิก") ห้ามกดซ้ำ ไม่งั้นจะกลายเป็นสลับเปิด-ปิด
        if self.vision.exists(AUTO_BATTLE_ON_LABEL):
            if self.vision.find(screen, AUTO_BATTLE_ON_LABEL) is not None:
                return False
        if self.vision.exists(AUTO_TARGET_ALL_TEMPLATE):
            m = self.vision.find(screen, AUTO_TARGET_ALL_TEMPLATE)
            if m is not None:
                self.log.info("เลือกเป้าหมาย auto: มอนสเตอร์ทั้งหมด")
                self.tap(m)
                self.sleep_human(0.8, 1.4)
                return True
        if self.vision.exists(AUTO_BATTLE_OFF_LABEL):
            # หลังกดปุ่มอัตโนมัติ ต้องรอให้แผงเลือกเป้าหมายขึ้นก่อน ไม่งั้นจะกดซ้ำแล้วปิดแผงเอง
            if time.time() < self._auto_tap_ready_at:
                return False
            m = self.vision.find(screen, AUTO_BATTLE_OFF_LABEL)
            if m is not None:
                self.log.info("กดปุ่มอัตโนมัติ (auto battle)")
                self.tap_at(m.center[0] + 4, m.center[1] + AUTO_BUTTON_LABEL_DY, "อัตโนมัติ")
                self._auto_tap_ready_at = time.time() + 1.2
                self.sleep_human(0.8, 1.4)
                return True
        return False

    def handle_resist_soldier(self, screen) -> bool:
        """เควส 'ลองขัดขืนดู' (เอาชนะทหาร): เปิดกระเป๋า -> แท็บ Gear -> แตะธนู -> 'แทนที่' -> ปิดกระเป๋า -> กดปุ่มสกิลเอง"""
        inv_open = self._find(screen, INVENTORY_TITLE_TEMPLATE) is not None
        tracker = (
            self.vision.exists(RESIST_SOLDIER_QUEST_TEMPLATE)
            and self.vision.find(screen, RESIST_SOLDIER_QUEST_TEMPLATE) is not None
        )
        if tracker:
            self._resist_miss = 0
            if not self._resist_active:
                self.log.info("เจอเควส 'ลองขัดขืนดู' -> เปิดกระเป๋าใส่ธนูแล้วกดใช้สกิลเอง")
            self._resist_active = True
        elif self._resist_active and inv_open:
            # ระหว่างอยู่ในกระเป๋า/หน้ารายละเอียดไอเทม แผงเควสจะถูกบัง -> ยังถือว่ายังทำขั้นนี้อยู่
            self._resist_miss = 0
        elif self._resist_active:
            # ไม่เจอทั้งแผงเควสและกระเป๋า: อาจเป็นช่วงเปลี่ยนหน้าจอสั้น ๆ -> รอไม่กี่รอบก่อนรีเซ็ต
            self._resist_miss += 1
            if self._resist_miss < 6:
                return True
            self._resist_active = False
            self._resist_bow_ready = False
            self._resist_miss = 0
            self._resist_bow_tap_at = 0.0
            self._resist_replace_tap_at = 0.0
            return False
        if not self._resist_active:
            return False

        now = time.time()
        # 1) อยู่ในกระเป๋า
        if inv_open:
            # 1.1) หน้ารายละเอียดไอเทม -> กดปุ่ม "แทนที่" (สวมธนู)
            #      ต้องรอป็อปอัปนิ่ง (คะแนน >= 0.95) และไม่กดซ้ำระหว่างรอผล เพราะปุ่มช่วงแอนิเมชันกดไม่ติด
            if now - self._resist_replace_tap_at >= RESIST_REPLACE_RETRY_SEC:
                m = self.vision.find(
                    screen, INVENTORY_EQUIP_REPLACE_TEMPLATE, threshold=RESIST_REPLACE_MIN_SCORE
                )
                if m is not None and now - self._resist_bow_tap_at >= RESIST_POPUP_SETTLE_SEC:
                    self.log.info("กระเป๋า: กด 'แทนที่' เพื่อสวมธนู")
                    self.tap(m)
                    self._resist_replace_tap_at = time.time()
                    self.sleep_human(1.0, 1.6)
                    return True
            # 1.2) ช่องอาวุธซ้ายเป็นธนูแล้ว -> สวมเสร็จ ปิดกระเป๋าไปสู้
            if self._find(screen, INVENTORY_BOW_EQUIPPED_TEMPLATE) is not None:
                self._resist_bow_ready = True
                self._resist_bow_tap_at = 0.0
                self._resist_replace_tap_at = 0.0
                self.log.info("สวมธนูเรียบร้อย -> ปิดกระเป๋า")
                self.tap_at(BACK_ARROW_POINT[0], BACK_ARROW_POINT[1], "ปิดหน้าช่องเก็บของหลังสวมธนู")
                self.sleep_human(0.8, 1.4)
                return True
            # 1.3) เจอไอเทมธนูในตาราง -> แตะเปิดรายละเอียด (เฉพาะตอนยังไม่ถูกเลือก)
            #      ห้ามแตะซ้ำระหว่างรอป็อปอัป เพราะพิกัดเดิมจะทับปุ่มในเมนูที่กำลังเปิด (เช่น "อัปเกรด")
            if now - self._resist_bow_tap_at >= RESIST_BOW_RETRY_SEC:
                m = self.vision.find(screen, INVENTORY_BOW_TEMPLATE, threshold=RESIST_BOW_MIN_SCORE)
                if m is not None:
                    self.log.info("กระเป๋า: เจอธนู 'เคปซิโบว์' -> แตะเพื่อสวม")
                    self.tap(m)
                    self._resist_bow_tap_at = time.time()
                    self.sleep_human(0.8, 1.4)
                    return True
            # 1.35) เพิ่งแตะธนู/แทนที่ -> รอแอนิเมชันและผลลัพธ์ก่อน อย่าสลับแท็บหรือแตะซ้ำ
            if now - self._resist_replace_tap_at < RESIST_REPLACE_RETRY_SEC:
                return True
            if now - self._resist_bow_tap_at < RESIST_BOW_RETRY_SEC:
                return True
            if self._find(screen, INVENTORY_BOW_TEMPLATE) is not None:
                # เห็นไอเทมธนูแบบถูกเลือกอยู่ (คะแนนต่ำกว่าเกณฑ์แตะ) = ป็อปอัปยังเปิดไม่เสร็จ -> รอต่อ
                return True
            # 1.4) ยังไม่เจอธนู (อยู่แท็บอื่น เช่น ใช้บ่อย) -> ไปแท็บ Gear
            self.log.info("กระเป๋า: สลับไปแท็บ Gear")
            self.tap_at(INVENTORY_GEAR_TAB_POINT[0], INVENTORY_GEAR_TAB_POINT[1], "แท็บ Gear")
            self.sleep_human(0.8, 1.4)
            return True

        # 2) ยังไม่ได้สวมธนู -> เปิดกระเป๋าจากไอคอนกระเป๋ามุมขวาบน
        if not self._resist_bow_ready:
            m = self._find(screen, INVENTORY_OPEN_BTN_TEMPLATE)
            if m is not None:
                self.log.info("เควส 'ลองขัดขืนดู': เปิดกระเป๋า")
                self.tap(m)
            else:
                self.tap_at(INVENTORY_OPEN_FALLBACK_POINT[0], INVENTORY_OPEN_FALLBACK_POINT[1], "เปิดกระเป๋า")
            self.sleep_human(1.0, 1.6)
            return True

        # 3) สวมธนูแล้ว -> กดปุ่มสกิลเอง (ไม่ใช้ auto battle เพราะมีแผงเควสอยู่)
        #    สลับคลิกแผงเควสเป็นระยะเพื่อเดินเข้าหาเป้าหมาย (ถ้าอยู่ไกลจะขึ้น "ไม่มีเป้าหมายในระยะ")
        self._resist_taps += 1
        if self._resist_taps % 3 == 0:
            qx, qy = (int(v) for v in self.cfg.quest_click_point[:2])
            self.tap_at(qx, qy, "เดินเข้าใกล้เป้าหมาย (ลองขัดขืนดู)")
            self.sleep_human(0.8, 1.3)
            return True
        self.tap_at(RESIST_SKILL_BTN_POINT[0], RESIST_SKILL_BTN_POINT[1], "กดใช้สกิล (ธนู)")
        self.sleep_human(0.5, 0.9)
        return True

    def handle_inventory_close(self, screen) -> bool:
        """หน้าช่องเก็บของ (เป๋า) / แผนที่ ที่ไม่มีมือแนะนำแล้ว -> กดลูกศรย้อนกลับเพื่อกลับเข้าเกม (ก่อนไปคลิกแผงเควส)"""
        for name, label in (
            (INVENTORY_TITLE_TEMPLATE, "ช่องเก็บของ (เป๋า)"),
            (MAP_TITLE_TEMPLATE, "แผนที่"),
            ("shop_title", "ร้านค้า"),
            ("growth_title", "หัวข้อ/ของรางวัลการฝึกฝน"),
        ):
            if not self.vision.exists(name):
                continue
            m = self.vision.find(screen, name)
            if m is not None:
                self.log.info("หน้า%s -> กดย้อนกลับออกจากหน้า", label)
                self.tap_at(BACK_ARROW_POINT[0], BACK_ARROW_POINT[1], f"ปิดหน้า{label}")
                self.sleep_human(0.8, 1.4)
                return True
        return False

    def _find_purple_hud_label(self, screen, name: str, threshold: float = 0.85) -> bool:
        """หาแท็กสีม่วงบนแผงเควสหน้าเกม (เช่น [ไกด์] / [แนวทางการเล่น]) ด้วยการ match บนมาสก์สีม่วง
        ทนต่อพื้นหลัง/ความสว่างที่เปลี่ยนไป และข้อความที่เลื่อนซ้าย-ขวา (marquee)"""
        if name not in self._purple_tpl_cache:
            path = self.vision.resolve(name)
            raw = imread(path, cv2.IMREAD_UNCHANGED) if path is not None else None
            if raw is None or raw.ndim != 3 or raw.shape[2] < 4:
                self._purple_tpl_cache[name] = None
            else:
                self._purple_tpl_cache[name] = (raw[:, :, 3] > 127).astype(np.float32) * 255.0
        tpl = self._purple_tpl_cache[name]
        if tpl is None:
            return False
        h, w = screen.shape[:2]
        x1, y1, x2, y2 = 65, 120, 390, min(h, 650)
        if x2 <= x1 or y2 <= y1:
            return False
        crop = screen[y1:y2, x1:x2]
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        hh, ss, vv = cv2.split(hsv)
        smask = ((hh >= 135) & (hh <= 168) & (ss >= 55) & (vv >= 40)).astype(np.float32) * 255.0
        if smask.shape[0] < tpl.shape[0] or smask.shape[1] < tpl.shape[1]:
            return False
        res = cv2.matchTemplate(smask, tpl, cv2.TM_CCORR_NORMED)
        res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
        _, max_val, _, _ = cv2.minMaxLoc(res)
        return float(max_val) >= threshold

    def handle_quest_guide_hud(self, screen) -> bool:
        """เห็นเควส [ไกด์] หรือ [แนวทางการเล่น] บนแผงเควสหน้าเกม -> เปิดหน้าเควสเพื่อเข้าไปปิดการติดตาม"""
        if self._find(screen, QUEST_PAGE_TITLE_TEMPLATE) is not None:
            return False
        if time.time() < self._quest_hud_guard_until:
            return False
        guide_hit = self._find_purple_hud_label(screen, QUEST_HUD_GUIDE_LABEL_TEMPLATE)
        howto_hit = self._find_purple_hud_label(screen, QUEST_HUD_HOWTO_LABEL_TEMPLATE) if not guide_hit else False
        if not guide_hit and not howto_hit:
            return False
        found = "แนวทางการเล่น" if howto_hit else "ไกด์"
        self.log.info("เห็นเควส [%s] บนแผงเควส -> เปิดหน้าเควสเพื่อไปปิดการติดตาม", found)
        self.tap_at(QUEST_OPEN_BTN_POINT[0], QUEST_OPEN_BTN_POINT[1], "เปิดหน้าเควส")
        self._quest_hud_guard_until = time.time() + 8.0
        self.sleep_human(0.8, 1.4)
        return True

    def _quest_detail_eye(self, screen) -> Match | None:
        """ไอคอนตาเขียวที่มุมขวาบนของแผงรายละเอียดในหน้าเควส (ไอคอนปิดการติดตามของเควสที่เลือกอยู่)"""
        h, w = screen.shape[:2]
        dx1, dy1 = 1420, 100
        dx2, dy2 = min(w, 1570), min(h, 230)
        if dx2 <= dx1 or dy2 <= dy1 or not self.vision.exists(QUEST_TRACK_ON_TEMPLATE):
            return None
        eyes = self.vision.find_all(screen, QUEST_TRACK_ON_TEMPLATE, region=(dx1, dy1, dx2, dy2))
        if not eyes:
            return None
        return min(eyes, key=lambda m: m.center[0])

    @staticmethod
    def _quest_list_fp(screen):
        """ภาพย่อส่วนรายการเควส (ใช้เทียบว่าสไวป์เลื่อนรายการแล้วหรือยัง/สุดหรือยัง)"""
        h = screen.shape[0]
        roi = screen[95:min(h, 890), 260:715]
        if roi.size == 0:
            return None
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY) if roi.ndim == 3 else roi
        return cv2.resize(gray, (32, 24), interpolation=cv2.INTER_AREA)

    def _scroll_guide_list_to_top(self) -> None:
        """เลื่อนรายการแท็บไกด์กลับขึ้นด้านบน (หลังไล่ปิดครบแล้ว)"""
        if not self._can_act_on_game():
            return
        swipes = max(1, min(int(self._quest_guide_scrolls), 12))
        for _ in range(swipes):
            self.device.swipe(480, 300, 480, 760, 280)
            time.sleep(0.12)
        self._quest_guide_scrolls = 0

    def _find_green_label(self, screen, name: str, region: tuple[int, int, int, int], threshold: float = 0.9) -> Match | None:
        """หาแท็กตัวอักษรสีเขียว (เช่น [งานมอบหมาย]) ด้วยการ match บนมาสก์สีเขียว
        ทนต่อพื้นหลังที่ต่างกัน (แผงเควสมืดบน HUD หรือการ์ดสีขาวในหน้าเควส)"""
        if name not in self._green_tpl_cache:
            path = self.vision.resolve(name)
            raw = imread(path, cv2.IMREAD_COLOR) if path is not None else None
            if raw is None:
                self._green_tpl_cache[name] = None
            else:
                hsv = cv2.cvtColor(raw, cv2.COLOR_BGR2HSV)
                hh, ss, vv = cv2.split(hsv)
                mask = (((hh >= 45) & (hh <= 80) & (ss >= 60) & (vv >= 80)).astype(np.float32)) * 255.0
                self._green_tpl_cache[name] = mask if float(mask.sum()) > 0 else None
        tpl = self._green_tpl_cache[name]
        if tpl is None:
            return None
        x1, y1, x2, y2 = region
        h, w = screen.shape[:2]
        x1, y1, x2, y2 = max(0, x1), max(0, y1), min(w, x2), min(h, y2)
        if x2 <= x1 or y2 <= y1:
            return None
        crop = screen[y1:y2, x1:x2]
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        hh, ss, vv = cv2.split(hsv)
        smask = (((hh >= 45) & (hh <= 80) & (ss >= 60) & (vv >= 80)).astype(np.float32)) * 255.0
        if smask.shape[0] < tpl.shape[0] or smask.shape[1] < tpl.shape[1]:
            return None
        res = cv2.matchTemplate(smask, tpl, cv2.TM_CCORR_NORMED)
        res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if float(max_val) < threshold:
            return None
        return Match(name, float(max_val), x1 + int(max_loc[0]), y1 + int(max_loc[1]), int(tpl.shape[1]), int(tpl.shape[0]))

    def handle_quest_guide_tracking(self, screen) -> bool:
        """หน้าเควส: ปิดการติดตามเควสแนวทางเล่น/ไกด์
        - แท็บ "การเดินทาง": ถ้ามี [งานมอบหมาย] ให้คลิกเลือกแถวนั้นก่อนเป็นอันดับแรก
        - แท็บ "การเดินทาง": ปิดเฉพาะเควส "แนวทางการเล่น" (เฉพาะที่มองเห็น)
        - แท็บ "ไกด์": ปิดเควส [ไกด์] ทุกแถวที่ยังเป็นตาเขียว (คลิกเลือกแถว -> กดตาที่แผงรายละเอียด)
          ถ้ามีหลายรายการจะเลื่อนรายการลงเพื่อดูแถวถัดไปจนสุด (ไม่แตะเควสอื่นในแท็บการเดินทาง)"""
        if self._find(screen, QUEST_PAGE_TITLE_TEMPLATE) is None:
            self._quest_travel_checked = False
            self._quest_guide_checked = False
            self._quest_pending_detail = False
            self._quest_eye_clicks = 0
            self._quest_detail_misses = 0
            self._quest_guard_until = 0.0
            self._quest_tab_switch_attempts = 0
            self._quest_guide_scrolls = 0
            self._quest_scroll_pending = False
            self._quest_scroll_fp = None
            self._quest_assigned_checked = False
            return False
        now = time.time()
        if now < self._quest_guard_until:
            return True
        if not self.vision.exists(QUEST_TRACK_ON_TEMPLATE):
            return False
        if self._quest_scroll_pending:
            self._quest_scroll_pending = False
            cur_fp = self._quest_list_fp(screen)
            old_fp = self._quest_scroll_fp
            self._quest_scroll_fp = None
            same = False
            if cur_fp is not None and old_fp is not None and cur_fp.shape == old_fp.shape:
                diff = float(np.mean(np.abs(cur_fp.astype(np.int16) - old_fp.astype(np.int16))))
                same = diff < 3.0
            if same:
                self.log.info("แท็บไกด์: เลื่อนรายการสุดแล้ว -> กลับขึ้นด้านบน")
                self._scroll_guide_list_to_top()
                self._quest_guide_checked = True
                self._quest_guard_until = time.time() + 0.8
                return True
        h, w = screen.shape[:2]
        travel_active = self._find(screen, QUEST_TRAVEL_TAB_ACTIVE_TEMPLATE) is not None
        guide_active = self._find(screen, QUEST_GUIDE_TAB_ACTIVE_TEMPLATE) is not None
        if not travel_active and not guide_active:
            # อยู่แท็บอื่น/กำลังเปลี่ยนแท็บ -> ไปแท็บการเดินทางก่อน (จำกัดจำนวนครั้งกันวน)
            if self._quest_tab_switch_attempts >= 3:
                return False
            self._quest_tab_switch_attempts += 1
            self._quest_pending_detail = False
            self._quest_detail_misses = 0
            self.tap_at(QUEST_TRAVEL_TAB_POINT[0], QUEST_TRAVEL_TAB_POINT[1], "เปิดแท็บการเดินทาง")
            self._quest_guard_until = time.time() + 1.0
            self.sleep_human(0.8, 1.4)
            return True
        if self._quest_pending_detail:
            eye = self._quest_detail_eye(screen)
            if eye is not None:
                if self._quest_eye_clicks >= 40:
                    return False
                self._quest_eye_clicks += 1
                self._quest_detail_misses = 0
                self._quest_pending_detail = False
                self.log.info("กดปิดการติดตามที่ไอคอนตาแผงรายละเอียด (ครั้งที่ %d)", self._quest_eye_clicks)
                self.tap(eye)
                self._quest_guard_until = time.time() + 1.8
                self.sleep_human(0.8, 1.4)
                return True
            # แผงรายละเอียดยังไม่เปลี่ยนเป็นตาเขียว (อนิเมชัน/โหลด) -> รอสั้น ๆ ก่อน ไม่สลับแท็บระหว่างนี้
            self._quest_detail_misses += 1
            if self._quest_detail_misses >= 8:
                self._quest_pending_detail = False
                self._quest_detail_misses = 0
            self._quest_guard_until = time.time() + 0.4
            return True
        if not self._quest_assigned_checked:
            if travel_active:
                # แท็บ "การเดินทาง": ถ้ามีแท็ก [งานมอบหมาย] ในรายการ ให้คลิกเลือกแถวนั้นก่อนเป็นอันดับแรก
                self._quest_assigned_checked = True
                assigned = self._find_green_label(
                    screen,
                    QUEST_BOARD_ASSIGNED_LABEL_TEMPLATE,
                    (250, 90, 800, min(h, 890)),
                )
                if assigned is not None:
                    self.log.info("เจอ [งานมอบหมาย] ในแท็บเควส -> คลิกเลือกงานมอบหมายก่อน")
                    self.tap(assigned)
                    self._quest_guard_until = time.time() + 1.2
                    self.sleep_human(0.8, 1.4)
                    return True
            elif guide_active:
                # เปิดหน้าเควสมาแท็บไกด์ -> ไปแท็บการเดินทางก่อนเพื่อเช็ค [งานมอบหมาย]
                self._quest_pending_detail = False
                self._quest_detail_misses = 0
                self.tap_at(
                    QUEST_TRAVEL_TAB_POINT[0], QUEST_TRAVEL_TAB_POINT[1], "เปิดแท็บการเดินทาง"
                )
                self._quest_guard_until = time.time() + 1.0
                self.sleep_human(0.8, 1.4)
                return True
        if travel_active:
            label = self._find(screen, QUEST_HOWTO_LABEL_TEMPLATE)
            # (แท็บการเดินทาง) ไม่เลื่อนหา: ปิดเฉพาะแถว "แนวทางการเล่น" ที่มองเห็น
            if label is not None:
                x1 = max(0, label.x + label.w - 12)
                y1 = max(0, label.y - 24)
                x2 = min(w, label.x + label.w + 220)
                y2 = min(h, label.y + label.h + 24)
                row_eyes = (
                    self.vision.find_all(screen, QUEST_TRACK_ON_TEMPLATE, region=(x1, y1, x2, y2))
                    if x2 > x1 and y2 > y1
                    else []
                )
                if row_eyes:
                    self.log.info("เจอเควส 'แนวทางการเล่น' ที่ยังเปิดติดตาม (ตาเขียว) -> เลือกแถวเพื่อปิดที่แผงรายละเอียด")
                    self.tap(label)
                    self._quest_pending_detail = True
                    self._quest_guard_until = time.time() + 1.0
                    self.sleep_human(0.8, 1.4)
                    return True
            self._quest_travel_checked = True
            if not self._quest_guide_checked:
                self.log.info("หน้าเควส: ไปแท็บ 'ไกด์' เพื่อปิดเควส [ไกด์] (เลื่อนดูได้ถ้ามีหลายรายการ)")
                self._quest_pending_detail = False
                self._quest_detail_misses = 0
                self._quest_guide_scrolls = 0
                self._quest_scroll_pending = False
                self._quest_scroll_fp = None
                self.tap_at(QUEST_GUIDE_TAB_POINT[0], QUEST_GUIDE_TAB_POINT[1], "เปิดแท็บไกด์")
                self._quest_guard_until = time.time() + 1.2
                self.sleep_human(0.8, 1.4)
                return True
            self._quest_hud_guard_until = time.time() + 20.0
            return False
        # guide_active: หาไอคอนตาเขียวทุกแถวที่มองเห็นในลิสต์แท็บไกด์
        eyes = self.vision.find_all(screen, QUEST_TRACK_ON_TEMPLATE, region=(250, 90, 760, h))
        if eyes:
            eye = min(eyes, key=lambda m: (m.center[1], m.center[0]))
            self.log.info("เจอเควส [ไกด์] ที่ยังเปิดติดตาม (ตาเขียว) ที่ y=%d -> เลือกแถวเพื่อปิดที่แผงรายละเอียด", eye.center[1])
            self.tap_at(430, eye.center[1], "เลือกแถวเควส [ไกด์]")
            self._quest_pending_detail = True
            self._quest_guard_until = time.time() + 1.0
            self.sleep_human(0.8, 1.4)
            return True
        if not self._quest_guide_checked:
            if self._quest_guide_scrolls < 8:
                self._quest_guide_scrolls += 1
                self._quest_scroll_fp = self._quest_list_fp(screen)
                self._quest_scroll_pending = True
                self.log.info("แท็บไกด์: เลื่อนดูรายการถัดไป (ครั้งที่ %d)", self._quest_guide_scrolls)
                if self._can_act_on_game():
                    self.device.swipe(480, 770, 480, 300, 350)
                self._quest_guard_until = time.time() + 1.2
                self.sleep_human(0.8, 1.4)
                return True
            self._quest_guide_checked = True
            self._scroll_guide_list_to_top()
        if not self._quest_travel_checked:
            self.log.info("หน้าเควส: ไปแท็บ 'การเดินทาง' เพื่อเช็คเควส 'แนวทางการเล่น'")
            self._quest_pending_detail = False
            self._quest_detail_misses = 0
            self.tap_at(QUEST_TRAVEL_TAB_POINT[0], QUEST_TRAVEL_TAB_POINT[1], "เปิดแท็บการเดินทาง")
            self._quest_guard_until = time.time() + 1.2
            self.sleep_human(0.8, 1.4)
            return True
        self._quest_hud_guard_until = time.time() + 20.0
        return False

    def handle_jigsaw(self, screen) -> bool:
        """เกมจิ๊กซอว์ (หน้าหนังสือ 'เกมจิ๊กซอว์'): ลากสลับช่อง 1<->9 แล้ว 2<->8 ตามลำดับ แล้วปิดหนังสือถ้ายังเปิดอยู่"""
        if (
            self._find(screen, JIGSAW_TITLE_TEMPLATE) is None
            and self._find(screen, JIGSAW_TITLE_LEFT_TEMPLATE) is None
        ):
            self._jigsaw_step = 0
            return False
        if self._jigsaw_step < len(JIGSAW_SWAPS):
            (x1, y1), (x2, y2) = JIGSAW_SWAPS[self._jigsaw_step]
            label = ("1<->9", "2<->8")[self._jigsaw_step]
            self._jigsaw_step += 1
            if not self._can_act_on_game():
                self._jigsaw_step -= 1
                return True
            self.log.info("เกมจิ๊กซอว์: ลากสลับช่อง %s (%d,%d) -> (%d,%d)", label, x1, y1, x2, y2)
            self.device.swipe(x1, y1, x2, y2, JIGSAW_SWIPE_MS)
            self.sleep_human(0.6, 1.0)
            return True
        self.log.info("เกมจิ๊กซอว์: ปิดหน้าหนังสือ")
        self.tap_at(JIGSAW_CLOSE_POINT[0], JIGSAW_CLOSE_POINT[1], "ปิดเกมจิ๊กซอว์")
        self._jigsaw_step = 0
        self.sleep_human(0.8, 1.4)
        return True

    def handle_forge(self, screen) -> bool:
        """หน้า Forge: ทำตาม tutorial ให้ครบ (Wishlist -> เลือกการ์ดแรก -> ปิด -> Forge -> แทนที่ -> ย้อนกลับ)"""
        if self._find(screen, FORGE_TITLE_TEMPLATE) is None:
            self._forge_done = False
            return False
        # 1) ป็อปอัป Wishlist
        if self._find(screen, FORGE_POPUP_TITLE) is not None:
            if self._find(screen, FORGE_POPUP_CHECKED) is not None:
                self.log.info("Forge: ปิดหน้าต่าง Wishlist")
                self.tap_at(FORGE_POPUP_CLOSE_POINT[0], FORGE_POPUP_CLOSE_POINT[1], "ปิด Wishlist")
            else:
                self.log.info("Forge: เลือกการ์ดสกิลพิเศษใน Wishlist (การ์ดแรก)")
                self.tap_at(FORGE_CARD1_POINT[0], FORGE_CARD1_POINT[1], "เลือกการ์ด Wishlist")
            self.sleep_human(0.8, 1.4)
            return True
        # 2) หน้าผลลัพธ์ "สร้างสำเร็จ"
        m = self._find(screen, FORGE_RESULT_REPLACE)
        if m is not None:
            self.log.info("Forge: สร้างสำเร็จ -> กด 'แทนที่' สวมอุปกรณ์ใหม่")
            self.tap_at(m.center[0], m.center[1], "แทนที่")
            self._forge_done = True
            self.sleep_human(1.0, 1.8)
            return True
        # 3) ทำครบแล้ว -> ออกจากหน้า Forge
        if self._forge_done:
            self.log.info("Forge: ทำครบแล้ว -> กดย้อนกลับออกจากหน้า Forge")
            self.tap_at(FORGE_BACK_POINT[0], FORGE_BACK_POINT[1], "ออกจาก Forge")
            self._forge_done = False
            self.sleep_human(1.0, 1.8)
            return True
        # 4) เลือกสกิล Wishlist แล้ว -> กด Forge
        if self._find(screen, FORGE_WISHLIST_SELECTED) is not None:
            self.log.info("Forge: กดปุ่ม Forge เพื่อสร้างอุปกรณ์ 1 ชิ้น")
            self.tap_at(FORGE_GO_POINT[0], FORGE_GO_POINT[1], "Forge")
            self.sleep_human(1.2, 2.0)
            return True
        # 5) ยังไม่ได้เลือก Wishlist -> เปิด Wishlist ก่อน
        if self._find(screen, FORGE_WISHLIST_BTN) is not None:
            self.log.info("Forge: เปิด Wishlist เลือกสกิลพิเศษ")
            self.tap_at(FORGE_WISHLIST_POINT[0], FORGE_WISHLIST_POINT[1], "Wishlist")
            self.sleep_human(0.8, 1.4)
            return True
        # 6) อยู่หน้า Forge แต่ปุ่ม Wishlist ถูกมือ tutorial บัง (match ไม่ได้) -> แตะตำแหน่ง Wishlist โดยตรง
        self.log.info("Forge: ปุ่ม Wishlist ถูก tutorial บัง -> แตะตำแหน่ง Wishlist")
        self.tap_at(FORGE_WISHLIST_POINT[0], FORGE_WISHLIST_POINT[1], "Wishlist")
        self.sleep_human(0.8, 1.4)
        return True

    def handle_wish(self, screen) -> bool:
        """หน้า Wish (สุ่ม Pet): เลือก Wishlist 2 ตัว -> กดฟรีอธิษฐาน / x10 อธิษฐาน 10 ครั้ง -> รับ Pet -> ออก"""
        # ออกจากหน้า Wish/Pet กลับเข้าเกมหรือหน้า Pet แล้ว -> อนุญาตให้กด x10 ได้อีกครั้งในการเข้าครั้งถัดไป
        if (
            self._wish_x10_used
            and self._find(screen, WISH_TITLE_TEMPLATE) is None
            and (
                self.has_quest_tracker(screen)
                or self._find(screen, PET_TITLE_TEMPLATE) is not None
                or self._find(screen, MENU_OPEN_BTN_TEMPLATE) is not None
            )
        ):
            self._wish_x10_used = False
        # 0) หน้าผลการสุ่ม (ไม่มีหัวข้อ Wish) -> กด "รับ"
        for tpl in (WISH_RECEIVE_TEMPLATE, WISH_RESULT_CLAIM_TEMPLATE, "wish_result_claim_x10"):
            m = self._find(screen, tpl)
            if m is not None:
                self.log.info("Wish: สุ่มได้ Pet -> กด 'รับ'")
                self.tap(m)
                self.sleep_human(1.0, 1.8)
                return True
        # 1) ป็อปอัปเลือก Wishlist Pet (เช็คก่อนหัวข้อ Wish เพราะหัวข้อด้านหลังจะถูกมืดจน match ไม่ได้)
        if self._find(screen, WISHLIST_POPUP_TEMPLATE) is not None:
            if self._wish_step < len(WISH_PET_POINTS):
                x, y = WISH_PET_POINTS[self._wish_step]
                self._wish_step += 1
                self.log.info("Wish: เลือก Pet ที่ปรารถนา #%d", self._wish_step)
                self.tap_at(x, y, "เลือก Pet Wishlist")
            else:
                self._wish_step = 0
                self.log.info("Wish: ปิดป็อปอัป Wishlist")
                self.tap_at(WISH_POPUP_CLOSE_POINT[0], WISH_POPUP_CLOSE_POINT[1], "ปิด Wishlist")
            self.sleep_human(0.6, 1.0)
            return True
        if self._find(screen, WISH_TITLE_TEMPLATE) is None:
            self._wish_step = 0
            return False
        # 2) หลังสุ่มได้ Pet -> กด "รับ"
        m = self._find(screen, WISH_RECEIVE_TEMPLATE)
        if m is not None:
            self.log.info("Wish: สุ่มได้ Pet -> กด 'รับ'")
            self.tap(m)
            self.sleep_human(1.0, 1.8)
            return True
        # 3) ปุ่ม "ฟรี อธิษฐาน 1 ครั้ง"
        m = self._find(screen, WISH_FREE_BTN_TEMPLATE)
        if m is not None:
            self.log.info("Wish: กด 'ฟรี อธิษฐาน 1 ครั้ง'")
            self.tap(m)
            self.sleep_human(1.5, 2.5)
            return True
        # 3.5) เควส "อธิษฐาน 10 ครั้ง": กดปุ่ม "x10 อธิษฐาน 10 ครั้ง" (ครั้งเดียวต่อการเข้าใช้ Wish 1 ครั้ง)
        m = self._find(screen, WISH_X10_BTN_TEMPLATE)
        if m is not None and not self._wish_x10_used:
            self.log.info("Wish: กด 'x10 อธิษฐาน 10 ครั้ง' (เควสอธิษฐาน 10 ครั้ง)")
            self.tap(m)
            self._wish_x10_used = True
            self.sleep_human(1.5, 2.5)
            return True
        # 4) ไม่มีสิทธิ์ฟรีแล้ว / อธิษฐาน x10 ครบแล้ว -> ออกจากหน้า Wish
        self.log.info("Wish: ออกจากหน้า Wish")
        self.tap_at(BACK_ARROW_POINT[0], BACK_ARROW_POINT[1], "ออกจาก Wish")
        self.sleep_human(0.8, 1.4)
        return True

    def handle_pet_menu(self, screen) -> bool:
        """เมนู Pet: อัปเกรด Pet 1 ครั้ง (ภาพรวม -> การ์ด -> อัปเกรด -> ตัวอย่าง -> ปุ่มอัปเกรด -> ย้อนกลับออก)"""
        title = self._find(screen, PET_TITLE_TEMPLATE)
        detail = self._find(screen, PET_DETAIL_UPGRADE_TEMPLATE)
        overview = self._find(screen, PET_OVERVIEW_ACTIVE_TEMPLATE)
        upgrade_title = self._find(screen, PET_UPGRADE_TITLE_TEMPLATE) or self._find(screen, "pet_upgrade_title2")
        preview_btn = self._find(screen, PET_UPGRADE_PREVIEW_TEMPLATE)
        if title is None and detail is None and upgrade_title is None and preview_btn is None:
            # ไม่ได้อยู่ในเมนู Pet แล้ว — ถ้ากลับเข้าเกมปกติ (เห็นแผงเควส) ค่อยล้างสถานะ "อัปเกรดแล้ว"
            if self._pet_upgraded and self.has_quest_tracker(screen):
                self._pet_upgraded = False
            return False
        if preview_btn is not None:
            if self._pet_upgraded:
                # กดอัปเกรดไปแล้วแต่ยังอยู่หน้าตัวอย่าง (เช่นเลเวลเต็ม/วัสดุไม่พอ) -> ย้อนกลับออก ไม่คลิกซ้ำ
                self.log.info("Pet: ยังอยู่หน้าตัวอย่างหลังกดอัปเกรด (อาจเลเวลเต็ม/ของไม่พอ) -> ย้อนกลับ")
                self.tap_at(BACK_ARROW_POINT[0], BACK_ARROW_POINT[1], "ย้อนกลับ (Pet)")
                self.sleep_human(1.0, 1.6)
                return True
            self.log.info("Pet: กดปุ่มอัปเกรดในหน้าตัวอย่าง")
            self.tap(preview_btn)
            self._pet_upgraded = True
            self.sleep_human(2.0, 3.0)
            return True
        if upgrade_title is not None:
            # อยู่หน้าอัปเกรดแต่ไม่เจอปุ่มอัปเกรด (เช่นเลเวลเต็ม/ขึ้นอนิเมชันค้าง) -> ย้อนกลับออก
            self.log.info("Pet: หน้าอัปเกรดไม่มีปุ่ม/เลเวลเต็ม -> ย้อนกลับ")
            self._pet_upgraded = True
            self.tap_at(BACK_ARROW_POINT[0], BACK_ARROW_POINT[1], "ย้อนกลับ (Pet)")
            self.sleep_human(1.0, 1.6)
            return True
        if detail is not None:
            if self._pet_upgraded:
                self.log.info("Pet: อัปเกรดแล้ว -> ย้อนกลับออกจากหน้ารายละเอียด")
                self.tap_at(BACK_ARROW_POINT[0], BACK_ARROW_POINT[1], "ย้อนกลับ (Pet)")
            else:
                self.log.info("Pet: เปิดหน้าอัปเกรด Pet")
                self.tap(detail)
            self.sleep_human(1.2, 2.0)
            return True
        if overview is not None:
            if self._pet_upgraded:
                self.log.info("Pet: ทำครบแล้ว -> ออกจากเมนู Pet")
                self.tap_at(BACK_ARROW_POINT[0], BACK_ARROW_POINT[1], "ออกจาก Pet")
            else:
                self.log.info("Pet: เลือกการ์ด Lunatic ในแท็บภาพรวม")
                self.tap_at(PET_CARD_LUNATIC_POINT[0], PET_CARD_LUNATIC_POINT[1], "การ์ด Lunatic")
            self.sleep_human(0.8, 1.4)
            return True
        if title is not None:
            self.log.info("Pet: สลับไปแท็บภาพรวม")
            self.tap_at(PET_OVERVIEW_TAB_POINT[0], PET_OVERVIEW_TAB_POINT[1], "แท็บภาพรวม")
            self.sleep_human(0.8, 1.4)
            return True
        return False

    def handle_photo_mode(self, screen) -> bool:
        """โหมดกล้องถ่ายรูป: กดชัตเตอร์ (รูปกล้องขวาล่าง) -> ปิดภาพตัวอย่าง (X) -> ย้อนกลับออกจากโหมดกล้อง"""
        # 1) หน้าภาพตัวอย่างหลังกดถ่าย -> ปิดด้วย X เพื่อกลับเข้าโหมดกล้อง
        if self.vision.exists(PHOTO_PREVIEW_CLOSE):
            m = self.vision.find(screen, PHOTO_PREVIEW_CLOSE)
            if m is not None:
                self.log.info("โหมดกล้อง: ปิดภาพตัวอย่างหลังถ่ายรูป")
                self.tap_at(m.center[0], m.center[1], "ปิดภาพตัวอย่าง")
                self.sleep_human(0.8, 1.4)
                return True
        # 2) โหมดกล้อง
        if self.vision.exists(CAMERA_MODE_TITLE):
            m = self.vision.find(screen, CAMERA_MODE_TITLE)
            if m is not None:
                if not self._photo_taken and self.vision.exists(PHOTO_SHUTTER_BTN):
                    s = self.vision.find(screen, PHOTO_SHUTTER_BTN)
                    if s is not None:
                        self.log.info("โหมดกล้อง: กดปุ่มถ่ายรูป (ชัตเตอร์ขวาล่าง)")
                        self.tap(s)
                        self._photo_taken = True
                        self.sleep_human(1.0, 1.8)
                        return True
                # ถ่ายแล้ว หรือไม่เจอชัตเตอร์ -> ย้อนกลับออกจากโหมดกล้อง
                self.log.info("โหมดกล้อง: ย้อนกลับออกจากกล้อง")
                self.tap_at(CAMERA_BACK_POINT[0], CAMERA_BACK_POINT[1], "ย้อนกลับจากโหมดกล้อง")
                self._photo_taken = False
                self.sleep_human(1.0, 1.8)
                return True
        # ไม่อยู่ในโหมดกล้อง/ภาพตัวอย่าง -> รีเซ็ตสถานะถ่ายรูป
        self._photo_taken = False
        return False

    def handle_board_confirm(self, screen) -> bool:
        """กล่องยืนยัน 'เริ่มงานมอบหมาย' ของบอร์ดเควส -> กดปุ่มยืนยันสีน้ำเงิน (ก่อน popup_close จะไปกด X ปิดกล่อง)"""
        m = self._find(screen, BOARD_CONFIRM_TEMPLATE)
        if m is not None:
            self.log.info("ยืนยันเริ่มงานมอบหมาย (บอร์ดเควส)")
            self.tap(m)
            self.sleep_human(1.2, 2.0)
            return True
        return False

    def handle_board_quest(self, screen) -> bool:
        """บอร์ดเควส:
        - หน้าบอร์ด -> กด 'เริ่มงานมอบหมาย'; ถ้ามีงานมอบหมายค้างอยู่จะเลื่อนหา '[งานมอบหมาย]' ด้านซ้าย
        - การ์ดกิจกรรม 'บอร์ดเควส' -> กด 'ไป' ; ถ้าเข้าไม่ได้ (มีเควสค้าง) จะไม่วนกดซ้ำ และไปค้นหางานมอบหมายที่แผงซ้ายแทน"""
        # 0) อยู่หน้าบอร์ดเควสจริง ๆ -> จัดการหน้านี้ก่อน (กันการ์ดกิจกรรมด้านหลังทำให้เข้าใจผิดว่าเข้าไม่ได้)
        if self._find(screen, BOARD_TITLE_TEMPLATE) is not None:
            self._board_activity_clicked_at = 0.0
            m = self._find(screen, BOARD_START_TEMPLATE)
            if m is not None:
                self.log.info("หน้าบอร์ดเควส: กด 'เริ่มงานมอบหมาย'")
                self.tap(m)
                self.sleep_human(1.0, 1.8)
                return True
            # ไม่มีปุ่มเริ่มงาน (อาจมีงานมอบหมายค้างอยู่) -> เลื่อนหา '[งานมอบหมาย]' ฝั่งซ้าย
            if self._board_assignment_search_until <= 0.0:
                self._board_assignment_search_until = time.time() + 12.0
                self._board_assignment_scroll_step = 0
            if self.handle_board_assignment_search(screen):
                return True
            # หาไม่เจอ/หมดเวลา -> ออกจากหน้าบอร์ด แล้วไปค้นหาที่แผงเควสซ้ายในเกม
            self.log.info("หน้าบอร์ดเควส: ไม่พบ '[งานมอบหมาย]' -> ย้อนกลับไปหาในแผงเควสซ้าย")
            self.tap_at(BACK_ARROW_POINT[0], BACK_ARROW_POINT[1], "ออกจากหน้าบอร์ดเควส")
            self._board_activity_ignore_until = time.time() + 180.0
            self._board_assignment_search_until = time.time() + 18.0
            self._board_assignment_scroll_step = 0
            self.sleep_human(0.8, 1.4)
            return True

        if time.time() < self._board_activity_ignore_until:
            # เพิ่งพบว่าเข้าบอร์ดไม่ได้ (มีงานมอบหมายค้าง) -> ไม่แตะการ์ดซ้ำ
            self._board_activity_clicked_at = 0.0
            return False
        if self.vision.exists(BOARD_ACTIVITY_TEMPLATE):
            m = self.vision.find(screen, BOARD_ACTIVITY_TEMPLATE)
            if m is not None:
                if self._board_activity_clicked_at > 0:
                    if time.time() - self._board_activity_clicked_at < 2.5:
                        # เพิ่งกดไป -> รอเกมเปลี่ยนหน้า
                        return True
                    self._board_activity_clicked_at = 0.0
                    self._board_activity_tries = 0
                    self._board_activity_ignore_until = time.time() + 180.0
                    self._board_assignment_search_until = time.time() + 18.0
                    self._board_assignment_scroll_step = 0
                    self.log.info(
                        "การ์ดบอร์ดเควสเข้าไม่ได้ (มีงานมอบหมายค้างอยู่) -> ข้ามการ์ดบอร์ด แล้วเลื่อนหา '[งานมอบหมาย]' ที่แผงซ้าย"
                    )
                    self.tap_at(BACK_ARROW_POINT[0], BACK_ARROW_POINT[1], "ออกจากหน้ากิจกรรม")
                    self.sleep_human(0.8, 1.4)
                    return True
                self._board_activity_clicked_at = time.time()
                self._board_activity_tries += 1
                self.log.info("เจอการ์ดกิจกรรม 'บอร์ดเควส' -> กดไปที่บอร์ด")
                self.tap(m)
                self.sleep_human(1.0, 1.8)
                return True
        else:
            self._board_activity_clicked_at = 0.0
            self._board_activity_tries = 0
        return False

    def handle_board_assignment_search(self, screen) -> bool:
        """ค้นหา '[งานมอบหมาย]' ที่แผง/list ด้านซ้าย: ถ้าไม่เห็นให้เลื่อนขึ้น-ลงสลับกันจนเจอหรือหมดเวลา"""
        if self._board_assignment_search_until <= 0.0:
            return False
        if time.time() >= self._board_assignment_search_until:
            self._board_assignment_search_until = 0.0
            self._board_assignment_scroll_step = 0
            return False
        m = self._find(screen, QUEST_BOARD_ASSIGNED_LABEL_TEMPLATE)
        if m is not None:
            self.log.info("เจอ '[งานมอบหมาย]' ด้านซ้าย -> กดเลือกงานมอบหมาย")
            self.tap(m)
            self._board_assignment_search_until = 0.0
            self._board_assignment_scroll_step = 0
            self.sleep_human(0.8, 1.4)
            return True
        step = self._board_assignment_scroll_step
        if not self._can_act_on_game():
            return True
        # 0-4 ปัดขึ้นเพื่อดูรายการด้านล่าง, 5-8 ปัดลงกลับไปดูด้านบน
        if step < 5:
            x1, y1, x2, y2 = 230, 540, 230, 270
        else:
            x1, y1, x2, y2 = 230, 270, 230, 540
        self.log.info("เลื่อนหา '[งานมอบหมาย]' ที่แผงซ้าย (ครั้งที่ %d)", step + 1)
        self.device.swipe(x1, y1, x2, y2, 450)
        self._board_assignment_scroll_step = 0 if step + 1 >= 9 else step + 1
        time.sleep(0.5)
        return True

    def handle_death_screen(self, screen) -> bool:
        """หน้าจอตัวละครตาย -> กด 'กลับไปยังจุดบันทึก' เพื่อฟื้นคืนชีพที่จุดเซฟ"""
        m = self._find(screen, DEATH_SAVEPOINT_TEMPLATE)
        if m is None:
            return False
        self.log.info("ตัวละครตาย -> กด 'กลับไปยังจุดบันทึก'")
        self.tap(m)
        self.sleep_human(1.0, 1.6)
        return True

    def handle_brave_trial(self, screen) -> bool:
        """Brave Trials: เริ่มด่าน -> ส่ง Pet ลงสนาม -> เริ่มท้าทาย (ตัวต่อสู้จะถูกจัดการโดย auto battle ในสนาม)"""
        # 1) หน้าจัดทีม Pet: ช่องตำแหน่งว่าง -> แตะรายการ Pet เพื่อส่งลงสนาม
        if self.vision.exists(PET_SLOT_EMPTY_TEMPLATE):
            m = self.vision.find(screen, PET_SLOT_EMPTY_TEMPLATE)
            if m is not None:
                self.log.info("ส่ง Pet ลงสนาม Brave Trials")
                self.tap_at(PET_LIST_ENTRY_POINT[0], PET_LIST_ENTRY_POINT[1], "เลือก Pet ลงสนาม")
                self.sleep_human(1.0, 1.8)
                return True
        # 2) หน้าจัดทีม Pet: กดเริ่มท้าทาย
        if self.vision.exists(BRAVE_TRIAL_CHALLENGE_TEMPLATE):
            m = self.vision.find(screen, BRAVE_TRIAL_CHALLENGE_TEMPLATE)
            if m is not None:
                self.log.info("Brave Trials: กดเริ่มท้าทาย")
                self.tap(m)
                self._brave_start_tries = 0
                self._brave_proceed_pressed = False
                self.sleep_human(1.0, 1.8)
                return True
        # 0) หน้าจอ VICTORY -> กด "ออกจาก Dungeon" ออกมาก่อน
        m = self._find(screen, BRAVE_VICTORY_EXIT_TEMPLATE)
        if m is not None:
            self.log.info("Brave Trials: ชนะ -> กด 'ออกจาก Dungeon'")
            self.tap(m)
            self._brave_proceed_pressed = False
            self.sleep_human(1.5, 2.5)
            return True
        # 0.1) หน้าจอ DEFEAT -> กด "ออก" เพื่อกลับหน้าเลือกด่าน (กันค้างจน stuck timeout)
        m = self._find(screen, BRAVE_DEFEAT_EXIT_TEMPLATE)
        if m is not None:
            self.log.info("Brave Trials: แพ้ -> กด 'ออก' กลับหน้าเลือกด่าน")
            self.tap(m)
            self._brave_proceed_pressed = False
            self.sleep_human(1.5, 2.5)
            return True
        # 2.5) ในสนาม: เจอข้อความ "การต่อสู้" บนปุ่ม -> กดเริ่มไฟต์
        # ห้ามกดถ้าปุ่มซ้ายกำลังเป็น "ยกเลิก" หรือเพิ่งกด "ดำเนินการ" ไป (กันกดซ้ำแล้วไปสั่งยกเลิก/หยุด)
        if (
            time.time() >= self._brave_proceed_guard_until
            and self._find(screen, BRAVE_CANCEL_LABEL_TEMPLATE) is None
            and self.vision.exists(BRAVE_FIGHT_LABEL)
        ):
            m = self.vision.find(screen, BRAVE_FIGHT_LABEL)
            if m is not None:
                in_battle = (
                    self.vision.exists(AUTO_BATTLE_OFF_LABEL)
                    and self.vision.find(screen, AUTO_BATTLE_OFF_LABEL) is not None
                )
                if not in_battle:
                    self.log.info("Brave Trials: กดปุ่มการต่อสู้ในสนาม")
                    self.tap_at(m.center[0], m.center[1] - 28, "การต่อสู้")
                    self.sleep_human(1.0, 1.8)
                    return True
        # 3) หน้าเลือกด่าน: กดเริ่มต่อสู้ (ถ้าเข้าไม่ได้ติด ๆ เช่นเลเวลไม่พอ -> กดย้อนกลับออกมา)
        if self.vision.exists(BRAVE_TRIAL_TITLE_TEMPLATE) and self.vision.find(screen, BRAVE_TRIAL_TITLE_TEMPLATE) is not None:
            if self.vision.exists(BRAVE_TRIAL_START_TEMPLATE):
                m = self.vision.find(screen, BRAVE_TRIAL_START_TEMPLATE)
                if m is not None:
                    if time.time() < self._brave_cooldown_until:
                        self.log.info("เข้า Brave Trials ไม่ได้ (อาจเลเวลไม่พอ) -> ออกก่อน")
                        self.tap_at(BACK_ARROW_POINT[0], BACK_ARROW_POINT[1], "ออกจาก Brave Trials")
                        self._brave_cooldown_until = 0.0
                        self._brave_start_tries = 0
                        self._brave_proceed_pressed = False
                        return True
                    self.log.info("Brave Trials: กดเริ่มต่อสู้")
                    self.tap(m)
                    self._brave_start_tries += 1
                    self._brave_proceed_pressed = False
                    if self._brave_start_tries >= 2:
                        self.log.warning("กดเริ่มต่อสู้แล้วไม่เข้าด่าน (น่าจะติดเลเวล) -> จะออกจาก Brave Trials ในรอบถัดไป")
                        self._brave_cooldown_until = time.time() + 120.0
                    self.sleep_human(1.0, 1.8)
                    return True
        else:
            # ไม่อยู่หน้าเลือกด่านแล้ว (เช่น เข้าด่าน/กำลังโหลด) -> รีเซ็ตตัวนับ
            self._brave_start_tries = 0
        return False

    def _current_account_id(self) -> str:
        try:
            return str(self._load_state().get("current_id") or "")
        except Exception:  # noqa: BLE001
            return ""

    def _mark_trial_entered(self) -> None:
        """บันทึกว่าบัญชีปัจจุบันเข้า Trial Dungeon แล้ว (กันเข้าซ้ำ) — เขียน state.json เฉพาะครั้งแรกต่อบัญชี"""
        cur = self._current_account_id()
        if not cur or self._trial_marked_for == cur:
            return
        st = self._load_state()
        entered = list(st.get("trial_entered_ids") or [])
        if cur not in entered:
            entered.append(cur)
            self._save_state(trial_entered_ids=entered)
            self.log.info("บันทึกว่า account '%s' เข้า Trial Dungeon แล้ว (จะไม่เข้าซ้ำอีก)", cur)
        self._trial_marked_for = cur

    def handle_dungeon_entry(self, screen) -> bool:
        """ปุ่ม 'Dungeon ทดสอบ' (หน้า Build Master):
        - ครั้งแรกของบัญชี -> กดเข้าไป (บันทึก trial_entered_ids)
        - ถ้าเคยเข้าแล้ว -> ไม่กดเข้า ซ้ำ ให้กดลูกศรย้อนกลับออกจากหน้านั้นแทน"""
        m = self._find(screen, BUILD_DUNGEON_TEST_TEMPLATE)
        if m is None:
            return False
        cur = self._current_account_id()
        entered = list(self._load_state().get("trial_entered_ids") or [])
        if cur and cur in entered:
            self.log.info("Trial Dungeon เข้าไปแล้ว 1 ครั้ง (account '%s') -> ไม่เข้าซ้ำ กดย้อนกลับออกจากหน้า", cur)
            self.tap_at(BACK_ARROW_POINT[0], BACK_ARROW_POINT[1], "ออกจากหน้า Dungeon ทดสอบ")
            self.sleep_human(0.8, 1.4)
            return True
        if cur:
            entered.append(cur)
            self._save_state(trial_entered_ids=entered)
            self._trial_marked_for = cur
        self.log.info("เข้า Trial Dungeon ครั้งแรก (account '%s')", cur or "?")
        self.tap(m)
        self.sleep_human(1.0, 1.8)
        return True

    def handle_dungeon_test(self, screen) -> bool:
        """Dungeon ทดสอบสาย (Build Master): เจอหัวเควส '[Dung บททดสอบสาย]' -> กดปุ่มโจมตีมุมขวาล่าง"""
        if not self.vision.exists(DUNGEON_TEST_QUEST_TEMPLATE):
            return False
        if self.vision.find(screen, DUNGEON_TEST_QUEST_TEMPLATE) is None:
            return False
        if self.vision.exists(ATTACK_BTN_TEMPLATE):
            m = self.vision.find(screen, ATTACK_BTN_TEMPLATE)
            if m is not None:
                self.log.info("Dungeon ทดสอบ: กดปุ่มโจมตี")
                self.tap_at(m.center[0], m.center[1], "โจมตี")
                self.sleep_human(0.35, 0.7)
                return True
        self.log.info("Dungeon ทดสอบ: กดปุ่มโจมตี (จุดคงที่)")
        self.tap_at(ATTACK_BTN_FALLBACK_POINT[0], ATTACK_BTN_FALLBACK_POINT[1], "โจมตี")
        self.sleep_human(0.35, 0.7)
        return True

    def handle_stats_screen(self, screen) -> bool:
        """หน้าจออัปแต้มคุณสมบัติ: ติ๊ก 'อัปแต้มอัตโนมัติ' -> ยืนยัน (dialog จัดการโดย handle_class_choice) -> ปิดหน้าจอ"""
        if not self.vision.exists(STATS_SCREEN_TEMPLATE) or self.vision.find(screen, STATS_SCREEN_TEMPLATE) is None:
            self._stats_clicks = 0
            return False
        if self.vision.exists(STATS_CHECKBOX_OFF_TEMPLATE):
            m = self.vision.find(screen, STATS_CHECKBOX_OFF_TEMPLATE)
            if m is not None:
                self.log.info("ติ๊ก 'อัปแต้มอัตโนมัติ'")
                self.tap(m)
                self.sleep_human(0.8, 1.4)
                return True
        # ถ้ายังไม่ได้ติ๊กออโต้ (เช่นมีแต้มค้าง) ให้กดปุ่มอัปแต้มทั้งหมดสุดขอบหน้าจอไม่เกิน 2 ครั้งต่อการเปิดหน้าจอ
        if self._stats_clicks < 2 and self.vision.exists(STATS_APPLY_TEMPLATE):
            m = self.vision.find(screen, STATS_APPLY_TEMPLATE)
            if m is not None:
                self._stats_clicks += 1
                self.log.info("กด 'อัปแต้มทั้งหมด'")
                self.tap(m)
                self.sleep_human(0.8, 1.4)
                return True
        self.tap_at(STATS_BACK_POINT[0], STATS_BACK_POINT[1], "ปิดหน้าจอ Stats")
        self._stats_clicks = 0
        return True

    def handle_dialogue_choice(self, screen) -> bool:
        """บทสนทนาที่มีปุ่มตัวเลือกด้านขวา -> คลิกตัวเลือกที่กำหนด"""
        for name in DIALOGUE_CHOICE_TEMPLATES:
            if not self.vision.exists(name):
                continue
            m = self.vision.find(screen, name)
            if m is not None:
                self.log.info("เลือกคำตอบบทสนทนา: '%s'", name)
                self.tap(m)
                self.sleep_human(0.8, 1.4)
                if name == CLASS2_FINAL_CONFIRM_TEMPLATE:
                    # เพิ่งยืนยันเปลี่ยนเป็น Bard ขั้นสุดท้าย — รอเข้าหน้าเกมปกติแล้วค่อยถือว่า Class 2 เสร็จ
                    self._class2_done_pending = True
                    self._save_state(class2_pending=True, last_screen="class2_confirm")
                    self.log.info("ยืนยันเปลี่ยนเป็น Bard แล้ว — รอเข้าหน้าเกมเพื่อสลับบัญชีถัดไป")
                return True
        return False

    # ---------- title / login / character select + สลับบัญชี ----------
    def _restart_game(self) -> None:
        """บังคับปิดเกมแล้วเปิดใหม่เพื่อกลับไปหน้า title (ใช้ตอนสลับบัญชี)"""
        self.log.info("รีสตาร์ทเกมเพื่อกลับหน้า title ...")
        try:
            self.device.shell(f"am force-stop {self.cfg.package}", timeout=15)
        except Exception as e:  # noqa: BLE001
            self.log.warning("force-stop ไม่สำเร็จ: %s", e)
        time.sleep(1.5)
        try:
            self.device.start_app()
        except Exception as e:  # noqa: BLE001
            self.log.warning("เปิดเกมใหม่ไม่สำเร็จ: %s", e)
        time.sleep(2.0)

    def _find(self, screen, name: str) -> Match | None:
        if not self.vision.exists(name):
            return None
        return self.vision.find(screen, name)

    @staticmethod
    def _is_landscape(screen) -> bool:
        """ภาพแคปเป็นแนวนอนหรือไม่ (template/พิกัดทั้งหมดอิงจอแนวนอน 1600x900)"""
        h, w = screen.shape[:2]
        return w >= h

    @staticmethod
    def _fingerprint(screen) -> np.ndarray:
        """ภาพย่อขนาดเล็กสำหรับเทียบว่าหน้าจอเปลี่ยนไปจากเดิมหรือยัง"""
        small = cv2.resize(screen, (32, 18), interpolation=cv2.INTER_AREA)
        return cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype("float32")

    def _check_stuck(self, screen) -> bool:
        """ถ้าหน้าจอเหมือนเดิมไม่เปลี่ยนเลยติดกันนานเกิน stuck_timeout วินาที -> รีสตาร์ทเกม (คืน True ถ้ารีสตาร์ท)"""
        timeout = float(getattr(self.cfg, "stuck_timeout", 0))
        if timeout <= 0:
            return False
        # กำลังต่อสู้แบบ auto อยู่ (ปุ่มขวาเป็น "ยกเลิก" และไม่มีปุ่ม "การต่อสู้" ในสนาม) -> หน้าจออาจนิ่งได้นาน ห้ามรีสตาร์ท
        if (
            self.vision.exists(AUTO_BATTLE_ON_LABEL)
            and self.vision.find(screen, AUTO_BATTLE_ON_LABEL) is not None
            and self.vision.exists(BRAVE_FIGHT_LABEL)
            and self.vision.find(screen, BRAVE_FIGHT_LABEL) is None
        ):
            self._stuck_since = time.time()
            self._stuck_fp = None
            return False
        fp = self._fingerprint(screen)
        now = time.time()
        if self._stuck_fp is not None and float(np.abs(fp - self._stuck_fp).mean()) < 1.5:
            if now - self._stuck_since >= timeout:
                self.log.warning(
                    "หน้าจอค้างไม่เปลี่ยนนาน %.0f วิ (timeout %.0f วิ) -> ปิด/เปิดเกมใหม่ (ครั้งที่ %d)",
                    now - self._stuck_since, timeout, self._stuck_restarts + 1,
                )
                self._stuck_restarts += 1
                self._stuck_since = now
                self._stuck_fp = None
                self._restart_game()
                return True
        else:
            self._stuck_since = now
        self._stuck_fp = fp
        return False

    def _do_login_inputs(self) -> None:
        """กรอก id/pass ของบัญชีเป้าหมายในหน้าล็อกอิน แล้วกดล็อกอิน"""
        acc = self._login_target
        if acc is None:
            try:
                accounts = load_accounts()
                idx = self._load_state().get("target_index")
                if idx is not None and 0 <= int(idx) < len(accounts):
                    acc = accounts[int(idx)]
                    self._login_target = acc
            except (FileNotFoundError, ValueError) as e:
                self.log.error("โหลด accounts ไม่ได้: %s", e)
        if acc is None:
            self.log.warning("ไม่มีข้อมูลบัญชีสำหรับล็อกอิน -> ปิดหน้าล็อกอิน")
            self.tap_at(LOGIN_CLOSE_POINT[0], LOGIN_CLOSE_POINT[1], "ปิดหน้าล็อกอิน")
            return
        self.log.info("กรอกบัญชี '%s' ที่หน้าล็อกอิน", acc.id)
        if not self._can_act_on_game():
            return
        self.tap_at(LOGIN_USER_POINT[0], LOGIN_USER_POINT[1], "ช่องบัญชี")
        self.sleep_human(0.3, 0.6)
        self._clear_text()
        self.sleep_human(0.2, 0.4)
        self._input_text(acc.id)
        self.sleep_human(0.3, 0.6)
        self.tap_at(LOGIN_PASS_POINT[0], LOGIN_PASS_POINT[1], "ช่องรหัสผ่าน")
        self.sleep_human(0.3, 0.6)
        self._clear_text()
        self.sleep_human(0.2, 0.4)
        self._input_text(acc.password)
        self.sleep_human(0.3, 0.6)
        self.tap_at(LOGIN_SUBMIT_POINT[0], LOGIN_SUBMIT_POINT[1], "ปุ่มล็อกอิน")
        self.sleep_human(1.2, 2.0)
        self._switch_phase = "after_login"
        self._save_state(switch_phase="after_login", last_screen="login_submitted")
        self.log.info("ส่งข้อมูลล็อกอินบัญชี '%s' แล้ว — รอหน้า title/เลือกตัวละคร", acc.id)

    def _finish_account_switch(self) -> None:
        acc = self._login_target
        label = acc.id if acc is not None else "(unknown)"
        self.log.info("สลับบัญชีสำเร็จ: เข้าเกมด้วยบัญชี '%s'", label)
        self._switch_phase = None
        self._login_target = None
        self._title_wait = 0
        self._class_check_stage = None
        self._class_check_waits = 0
        self._class_check_misses = 0
        self._class_check_retries = 0
        self._class_check_retry_at = 0.0
        self._dialogue_skips = 0
        self._stats_clicks = 0
        self._no_quest_frames = 0
        self._brave_start_tries = 0
        self._brave_cooldown_until = 0.0
        self._brave_proceed_pressed = False
        self._brave_cancel_state_seen = False
        self._board_activity_clicked_at = 0.0
        self._board_activity_ignore_until = 0.0
        self._board_assignment_search_until = 0.0
        self._board_assignment_scroll_step = 0
        self._save_state(switch_phase=None, last_screen="in_game")

    def start_account_switch(self, target_index: int | None = None, reason: str = "class2_done") -> bool:
        """เริ่มสลับไปบัญชีถัดไปใน accounts.txt (ข้ามบัญชีที่เปลี่ยน Class 2 เสร็จแล้ว) แล้วรีสตาร์ทเกม"""
        try:
            accounts = load_accounts()
        except (FileNotFoundError, ValueError) as e:
            self.log.error("สลับบัญชีไม่ได้: %s", e)
            return False
        if not accounts:
            self.log.error("สลับบัญชีไม่ได้: ไม่มีบัญชีใน accounts.txt")
            return False
        st = self._load_state()
        done = set(str(x) for x in (st.get("done_ids") or []))
        start = int(st.get("current_index", -1)) + 1 if target_index is None else int(target_index)
        target = None
        # ไล่ไปข้างหน้าอย่างเดียวจนถึงบัญชีสุดท้ายใน accounts.txt — ห้ามวนกลับไปบัญชีแรก
        for idx in range(max(0, start), len(accounts)):
            if accounts[idx].id not in done:
                target = idx
                break
        if target is None:
            self.log.info(
                "ถึงบัญชีสุดท้ายแล้ว / ไม่มีบัญชีถัดไปที่ต้องทำ (accounts.txt มี %d บัญชี) -> ปิดเกมและหยุดบอท",
                len(accounts),
            )
            self.running = False
            self._switch_phase = None
            self._login_target = None
            self._save_state(switch_phase=None, class2_pending=False, last_screen="all_done")
            try:
                self.device.shell(f"am force-stop {self.cfg.package}", timeout=15)
                self.log.info("ปิดเกม %s แล้ว", self.cfg.package)
            except Exception as e:  # noqa: BLE001
                self.log.warning("สั่งปิดเกมไม่สำเร็จ: %s", e)
            return False
        acc = accounts[target]
        self._login_target = acc
        self._switch_phase = "goto_login"
        self._title_wait = 0
        self._class_check_stage = None
        self._class_check_waits = 0
        self._class_check_misses = 0
        self._class_check_retries = 0
        self._class_check_retry_at = 0.0
        self._board_activity_clicked_at = 0.0
        self._board_activity_ignore_until = 0.0
        self._board_assignment_search_until = 0.0
        self._board_assignment_scroll_step = 0
        self._save_state(
            current_index=target,
            current_id=acc.id,
            target_index=target,
            switch_phase="goto_login",
            class2_pending=False,
            last_screen="switching",
        )
        self.log.info("เริ่มสลับบัญชี (%s) -> บัญชี #%d: %s", reason, target + 1, acc.id)
        self.log.info("จะกลับสู่หน้าล็อกอินผ่านเมนู ≡ -> ตั้งค่า -> กลับสู่หน้าล็อกอิน (ไม่ปิดเกม)")
        return True

    def _mark_class2_done_and_switch(self, reason: str, message: str) -> None:
        """บันทึกว่าบัญชีปัจจุบันเปลี่ยน Class 2 (Bard) เสร็จแล้ว -> เริ่มสลับบัญชีถัดไป"""
        self._class2_done_pending = False
        st = self._load_state()
        cur_id = st.get("current_id") or ""
        done = list(st.get("done_ids") or [])
        if cur_id and cur_id not in done:
            done.append(cur_id)
        self._save_state(done_ids=done, class2_pending=False, last_screen="class2_done")
        self.log.info(message, cur_id or "(current)")
        self.start_account_switch(reason=reason)

    def _on_class2_done(self) -> None:
        """เรียกเมื่อตรวจพบว่าเปลี่ยน Class 2 เสร็จแล้ว (กลับเข้าหน้าเกมปกติหลังยืนยัน Bard) -> บันทึก state -> สลับบัญชี"""
        self._mark_class2_done_and_switch(
            "class2_done",
            "Class 2 (Bard) เสร็จสมบูรณ์สำหรับบัญชี '%s' -> เริ่มขั้นตอนเปลี่ยน id",
        )

    def handle_class_check(self, screen) -> bool:
        """ตรวจว่าตัวละครปัจจุบันเป็น Bard อยู่แล้วหรือไม่ (เปิดหน้า 'ข้อมูลตัวละคร' ดูป้ายอาชีพ)
        - ถ้าเป็น Bard แล้ว -> บันทึกว่าเสร็จ + เปลี่ยน id ถัดไปทันที
        - ถ้ายังไม่ใช่ -> ปิดหน้าข้อมูลตัวละครแล้วเล่นต่อ (ตรวจบัญชีละครั้ง)"""
        if self._switch_phase is not None or self._class2_done_pending:
            return False
        cur = self._current_account_id()
        if not cur or self._class_check_done_for == cur:
            return False
        info_open = self._find(screen, STATS_SCREEN_TEMPLATE) is not None

        if info_open:
            if self._class_check_stage != "opening":
                # หน้าข้อมูลตัวละครเปิดจากที่อื่น (เช่น เควส Stats) -> ให้ handler ปกติจัดการต่อ
                return False
            self._class_check_waits = 0
            if self._find(screen, CLASS_BARD_BADGE_TEMPLATE) is not None:
                self._class_check_stage = None
                self._class_check_misses = 0
                self._class_check_done_for = cur
                self.log.info("ตัวละครบัญชี '%s' เป็น Bard อยู่แล้ว -> เปลี่ยน id ทันที", cur)
                self._mark_class2_done_and_switch(
                    "already_bard",
                    "บัญชี '%s' เป็น Bard อยู่แล้ว -> บันทึกว่าเสร็จและเริ่มขั้นตอนเปลี่ยน id",
                )
                return True
            # หน้าอาจยังกำลังเลื่อน/โหลดการ์ดไม่ครบ -> เช็คซ้ำอีก 2 รอบก่อนสรุปว่าไม่ใช่ Bard
            self._class_check_misses += 1
            if self._class_check_misses < 3:
                self.log.info(
                    "ยังไม่เห็นป้าย Bard ในหน้าข้อมูลตัวละคร (ครั้งที่ %d/3) -> รอเช็คซ้ำ",
                    self._class_check_misses,
                )
                time.sleep(0.5)
                return True
            self._class_check_stage = None
            self._class_check_misses = 0
            self._class_check_done_for = cur
            self.log.info("ตัวละครบัญชี '%s' ยังไม่ใช่ Bard -> ปิดหน้าข้อมูลตัวละครแล้วเล่นต่อ", cur)
            self.tap_at(STATS_BACK_POINT[0], STATS_BACK_POINT[1], "ปิดหน้าข้อมูลตัวละคร (ตรวจอาชีพแล้ว)")
            self.sleep_human(0.8, 1.4)
            return True

        if self._class_check_stage == "opening":
            # เพิ่งแตะรูปโปรไฟล์ไป -> รอหน้า 'ข้อมูลตัวละคร' ขึ้น (ถ้าไม่ขึ้นจะลองเปิดใหม่เรื่อย ๆ จนได้)
            self._class_check_waits += 1
            if self._class_check_waits <= 6:
                time.sleep(0.4)
                return True
            self._class_check_stage = None
            self._class_check_waits = 0
            self._class_check_misses = 0
            self._class_check_retries += 1
            self._class_check_retry_at = time.time() + 2.0
            self.log.warning(
                "เปิดหน้าข้อมูลตัวละครไม่สำเร็จ (ครั้งที่ %d บัญชี '%s') -> จะลองเปิดใหม่เรื่อย ๆ จนกว่าจะเปิดได้",
                self._class_check_retries,
                cur,
            )
            return False

        # เริ่มตรวจเมื่ออยู่ในเกมปกติ (เห็นแผงเควส) เท่านั้น
        if not self.has_quest_tracker(screen):
            return False
        if time.time() < self._class_check_retry_at:
            return False
        self._class_check_stage = "opening"
        self._class_check_waits = 0
        self._class_check_misses = 0
        self.log.info(
            "ตรวจอาชีพตัวละครบัญชี '%s': เปิดหน้าข้อมูลตัวละคร%s",
            cur,
            f" (ลองครั้งที่ {self._class_check_retries + 1})" if self._class_check_retries else "",
        )
        self.tap_at(CHAR_INFO_OPEN_POINT[0], CHAR_INFO_OPEN_POINT[1], "รูปโปรไฟล์ (เปิดข้อมูลตัวละคร)")
        self.sleep_human(0.8, 1.4)
        return True

    def handle_login_flow(self, screen) -> bool:
        """จัดการหน้า title / แผงบัญชี / หน้าล็อกอิน / เลือกตัวละคร — ใช้ทั้งตอนสลับบัญชีและตอนเปิดเกมใหม่"""
        # 0.25) หน้าต่าง "เลือกเซิร์ฟเวอร์" เปิดค้างอยู่ (เช่น รอบก่อนเลือกไม่สำเร็จ) -> จัดการต่อทันที ไม่ปล่อยให้คลิกทะลุด้านหลัง
        if self._find(screen, SERVER_SELECT_TITLE_TEMPLATE) is not None:
            if self._switch_phase == "goto_login":
                # ต้องเปลี่ยนบัญชีก่อนเสมอ -> ปิดหน้าต่างเลือกเซิร์ฟเวอร์ก่อน
                self.log.info("เจอหน้าต่างเลือกเซิร์ฟเวอร์ตอนกำลังจะเปลี่ยนบัญชี -> ปิดก่อน")
                self.tap_at(SERVER_SELECT_CLOSE_POINT[0], SERVER_SELECT_CLOSE_POINT[1], "ปิดหน้าต่างเลือกเซิร์ฟเวอร์")
                self.sleep_human(0.8, 1.4)
            else:
                self._select_target_server()
            return True
        # 0.5) บัญชีใหม่ที่ยังไม่มีตัวละคร: สร้างตัวละคร (ตั้งชื่อ -> กดยืนยันผ่านหน้าปรับแต่ง -> เริ่มผจญภัย)
        m_start = self._find(screen, CHAR_START_TEMPLATE)
        if m_start is not None:
            self.log.info("สร้างตัวละครเสร็จ -> กด 'เริ่มผจญภัย'")
            self.tap(m_start)
            self._char_create_named = False
            self.sleep_human(1.5, 2.5)
            return True
        if self._find(screen, CHAR_CREATE_TITLE_TEMPLATE) is not None:
            if not self._char_create_named:
                name = self._login_target.id if self._login_target is not None else (self._load_state().get("current_id") or "Player")
                self.log.info("หน้าสร้างตัวละคร -> ตั้งชื่อ '%s'", name)
                self.tap_at(500, 788, "ช่องชื่อตัวละคร")
                self.sleep_human(1.0, 1.5)
                self._clear_text()
                self._input_text(str(name))
                self.sleep_human(0.4, 0.7)
                self.tap_at(1528, 850, "ตกลงชื่อ")
                self._char_create_named = True
                self.sleep_human(1.0, 1.5)
            else:
                self.log.info("หน้าสร้างตัวละคร -> ยืนยันการปรับแต่ง")
                self.tap_at(1411, 807, "ยืนยันการปรับแต่ง/สร้างตัวละคร")
                self.sleep_human(1.0, 1.5)
            return True
        # 1) หน้าล็อกอิน
        if self._find(screen, LOGIN_WINDOW_TEMPLATE) is not None:
            if self._switch_phase in ("goto_login", "after_login"):
                self._do_login_inputs()
            else:
                self.log.info("เจอหน้าล็อกอินแต่ไม่ได้อยู่ในโหมดสลับบัญชี -> ปิดหน้าต่าง")
                self.tap_at(LOGIN_CLOSE_POINT[0], LOGIN_CLOSE_POINT[1], "ปิดหน้าล็อกอิน")
                self.sleep_human(0.6, 1.0)
            return True
        # 2) แผงบัญชี (หน้า title)
        m = self._find(screen, ACCOUNT_SWITCH_TEMPLATE)
        if m is not None:
            if self._switch_phase == "goto_login":
                self.log.info("กด 'เปลี่ยนบัญชี'")
                self.tap(m)
                self.sleep_human(1.0, 1.8)
            else:
                self.tap_at(ACCOUNT_PANEL_CLOSE_POINT[0], ACCOUNT_PANEL_CLOSE_POINT[1], "ปิดแผงบัญชี")
                self.sleep_human(0.6, 1.0)
            return True
        # 3) หน้าเลือกตัวละคร
        if self._find(screen, CHAR_SELECT_TITLE_TEMPLATE) is not None:
            m = self._find(screen, CHAR_CONTINUE_TEMPLATE)
            if m is not None:
                self.log.info("หน้าเลือกตัวละคร -> กด 'ผจญภัยต่อ'")
                self.tap(m)
                self.sleep_human(1.5, 2.5)
                if self._switch_phase == "after_login":
                    self._finish_account_switch()
                return True
            self.log.warning("หน้าเลือกตัวละครแต่ไม่พบปุ่ม 'ผจญภัยต่อ' (อาจยังไม่มีตัวละครในบัญชีนี้)")
            return False
        # 4) หน้า title
        title_tap = self._find(screen, TITLE_TAP_TEMPLATE) is not None
        title_acc = self._find(screen, TITLE_ACCOUNT_TEMPLATE) is not None
        if title_tap or title_acc:
            # ตอนกำลังสลับบัญชี (goto_login) ต้องเปลี่ยนบัญชีให้เสร็จก่อน แล้วค่อยไปเลือกเซิร์ฟเวอร์ตอนล็อกอินบัญชีใหม่แล้ว
            if self._switch_phase == "goto_login":
                if title_acc:
                    m = self._find(screen, TITLE_ACCOUNT_TEMPLATE)
                    self.log.info("หน้า title -> เปิดเมนูบัญชีเพื่อเปลี่ยน id")
                    self.tap(m)
                    self.sleep_human(1.0, 1.8)
                    self._title_wait = 0
                else:
                    # ไอคอนบัญชียังไม่ขึ้น (ฉาก title กำลังเปลี่ยน) -> รอแป๊บ
                    self._title_wait += 1
                    if self._title_wait in (1, 12):
                        self.log.info("หน้า title: รอไอคอน 'บัญชี' ขึ้นก่อนจึงจะสลับ id ...")
                    time.sleep(0.8)
                return True
            # ต้องอยู่เซิร์ฟเวอร์ตามที่ตั้งใน config.json (server_name) ก่อนเข้าเกม/สร้างตัวละคร
            # (เช็คจากหน้าจอ title เลย ไม่รอไอคอน 'บัญชี' เพราะข้อความแตะหน้าจอขึ้นก่อนไอคอนได้)
            if not self._title_server_is_target(screen):
                if time.time() < self._server_select_guard_until:
                    # เพิ่งเลือกเซิร์ฟเวอร์ไป -> รอหน้า title อัปเดตชื่อเซิร์ฟเวอร์ก่อน (กันคลิกรัว/วนซ้ำ)
                    time.sleep(0.5)
                    return True
                self._select_target_server()
                return True
            self.log.info("หน้า title -> แตะหน้าจอเพื่อไปหน้าเลือกตัวละคร")
            self.tap_at(TITLE_CENTER_POINT[0], TITLE_CENTER_POINT[1], "แตะหน้าจอ")
            self.sleep_human(1.5, 2.5)
            return True
        return False

    def _target_server_name(self) -> str:
        return str(getattr(self.cfg, "server_name", "") or "Stormy Knight").strip()

    def _title_server_is_target(self, screen) -> bool:
        """หน้า title อยู่เซิร์ฟเวอร์เป้าหมายตาม config.json หรือยัง
        - ค่าเริ่มต้น Stormy Knight ใช้ template ทางลัดก่อน (เร็วสุด)
        - ชื่อเซิร์ฟเวอร์อื่น/กรณี template ไม่ตรง ใช้ OCR อ่านชื่อเซิร์ฟเวอร์กลางจอ"""
        target = self._target_server_name()
        if normalize_text(target) == "stormyknight" and self._find(screen, SERVER_TITLE_TEMPLATE) is not None:
            return True
        x1, y1, x2, y2 = SERVER_TITLE_OCR_CROP
        h, w = screen.shape[:2]
        crop = screen[max(0, y1):min(h, y2), max(0, x1):min(w, x2)]
        if crop.size == 0:
            return False
        big = cv2.resize(crop, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        for line in ocr_lines(big):
            if self._ocr_line_matches(line, target, min_ratio=0.80):
                return True
        return False

    @staticmethod
    def _ocr_line_matches(line: dict, target: str, min_ratio: float = 0.82) -> bool:
        norm = normalize_text(line.get("text", ""))
        want = normalize_text(target)
        if not norm or not want:
            return False
        if want in norm:
            return True
        return SequenceMatcher(None, norm, want).ratio() >= min_ratio

    def _ocr_find_line(self, lines: list[dict], target: str, x_min: int = 0, x_max: int = 99999) -> dict | None:
        best = None
        best_score = 0.0
        for line in lines:
            x = int(line.get("x", 0))
            if x < x_min or x > x_max:
                continue
            if self._ocr_line_matches(line, target):
                norm = normalize_text(line.get("text", ""))
                score = SequenceMatcher(None, norm, normalize_text(target)).ratio()
                if normalize_text(target) in norm:
                    score = 1.0
                if score > best_score:
                    best = line
                    best_score = score
        return best

    def _select_target_server(self) -> None:
        """เลือกเซิร์ฟเวอร์เป้าหมายตาม config.json (server_name) ด้วยการอ่านข้อความ (OCR) แทนจำตำแหน่งตายตัว
        เพราะบัญชีใหม่ที่ยังไม่มีตัวละครทำให้จำนวนแท็บ/ลำดับการ์ดเซิร์ฟเวอร์เปลี่ยนไป"""
        target = self._target_server_name()
        self.log.info("ยังไม่ได้อยู่เซิร์ฟเวอร์ '%s' -> ใช้ OCR อ่านชื่อเซิร์ฟเวอร์แล้วเลือก", target)
        screen = self.grab()
        if not self._is_landscape(screen):
            time.sleep(0.5)
            return
        modal_open = self._find(screen, SERVER_SELECT_TITLE_TEMPLATE) is not None
        if not modal_open:
            self.tap_at(SERVER_SWITCH_ICON_POINT[0], SERVER_SWITCH_ICON_POINT[1], "ปุ่มเลือกเซิร์ฟเวอร์")
            deadline = time.time() + 8.0
            while time.time() < deadline:
                time.sleep(0.5)
                screen = self.grab()
                if self._is_landscape(screen) and self._find(screen, SERVER_SELECT_TITLE_TEMPLATE) is not None:
                    modal_open = True
                    break
            if not modal_open:
                self.log.warning("ไม่พบหน้าต่างเลือกเซิร์ฟเวอร์หลังกดปุ่ม -> จะลองใหม่รอบหน้า")
                self._server_select_guard_until = time.time() + 2.0
                return
        # อ่านแท็บซ้าย (ค่าเริ่มต้น Prontera / Morroc / Geffen) จากข้อความจริงบนจอ — ไม่ fix พิกัดเพราะจำนวนแท็บเปลี่ยนได้
        tabs = list(getattr(self.cfg, "server_tabs", None) or SERVER_SELECT_TAB_NAMES)
        lines = ocr_lines(screen)
        if not lines:
            self.log.warning("OCR หน้าเลือกเซิร์ฟเวอร์ไม่ได้ (%s) -> จะลองใหม่รอบหน้า", ocr_last_error() or "ไม่พบข้อความ")
            self._server_select_guard_until = time.time() + 2.0
            return
        tab_lines: list[tuple[str, dict]] = []
        for tab_name in tabs:
            line = self._ocr_find_line(lines, tab_name, x_min=60, x_max=400)
            if line is not None:
                tab_lines.append((tab_name, line))
        if not tab_lines:
            self.log.warning("OCR ไม่พบแท็บเซิร์ฟเวอร์ (%s) ในหน้าต่างเลือกเซิร์ฟเวอร์ -> ลองใหม่รอบหน้า", ", ".join(tabs))
            self._server_select_guard_until = time.time() + 2.0
            return

        for tab_name, tab_line in tab_lines:
            tab_x = int(tab_line["x"]) + int(tab_line["w"]) // 2
            tab_y = int(tab_line["y"]) + int(tab_line["h"]) // 2
            self.tap_at(tab_x, tab_y, f"แท็บ {tab_name} (ตำแหน่งจาก OCR)")
            time.sleep(0.7)
            # เริ่มจากรายการด้านบนสุด แล้วไล่อ่าน+เลื่อนลงทีละหน้า
            if self._can_act_on_game():
                self.device.swipe(*SERVER_SELECT_LIST_SCROLL_TOP)
                time.sleep(0.5)
            for scroll_step in range(3):
                screen = self.grab()
                if not self._is_landscape(screen):
                    break
                lines = ocr_lines(screen)
                hit = self._ocr_find_line(lines, target, x_min=400)
                if hit is not None:
                    cx = int(hit["x"]) + int(hit["w"]) // 2
                    cy = int(hit["y"]) + int(hit["h"]) // 2
                    self.log.info(
                        "OCR เจอเซิร์ฟเวอร์ '%s' ใต้แท็บ %s ที่ (%d, %d) -> แตะเลือก",
                        hit["text"], tab_name, cx, cy,
                    )
                    self.tap_at(cx, cy, f"เซิร์ฟเวอร์ {target} (จาก OCR)")
                    time.sleep(1.2)
                    self._server_select_guard_until = time.time() + 4.0
                    return
                if scroll_step < 2:
                    if not self._can_act_on_game():
                        return
                    self.device.swipe(*SERVER_SELECT_LIST_SWIPE)
                    time.sleep(0.6)
        self.log.warning("OCR อ่านครบทุกแท็บแล้วไม่พบเซิร์ฟเวอร์ '%s' -> จะลองใหม่รอบหน้า", target)
        self._server_select_guard_until = time.time() + 2.0

    def handle_return_to_login(self, screen) -> bool:
        """กำลังจะสลับบัญชี (goto_login) แต่ยังอยู่ในเกม -> ออกจากเกมด้วยเมนูในเกมแทนการปิด/เปิดเกม
        ขั้นตอน: เมนู ≡ -> ตั้งค่า -> กลับสู่หน้าล็อกอิน (ไป) -> ยืนยัน
        คืน True = จัดการ/กำลังรอในหน้าระหว่างออกจากเกม, False = ปล่อยให้ป็อปอัป/หน้า title/login ทำงานตามปกติ"""
        # 1) กล่องยืนยัน "ต้องการออกจากเกมและกลับไปยังหน้าล็อกอินหรือไม่?" -> กดยืนยัน
        m = self._find(screen, LOGOUT_CONFIRM_BTN_TEMPLATE)
        if m is not None:
            self.log.info("กลับหน้าล็อกอิน: กด 'ยืนยัน' ในกล่องยืนยันออกจากเกม")
            self.tap(m)
            self.sleep_human(1.2, 2.0)
            return True
        # 2) หน้าตั้งค่า -> แถว "กลับสู่หน้าล็อกอิน" กดปุ่ม "ไป"
        m = self._find(screen, SETTINGS_BACK_LOGIN_ROW_TEMPLATE)
        if m is not None:
            self.log.info("กลับหน้าล็อกอิน: หน้าตั้งค่า -> กด 'ไป' ที่ 'กลับสู่หน้าล็อกอิน'")
            self.tap(m)
            self.sleep_human(1.0, 1.8)
            return True
        # 3) แผงเมนู ≡ -> กดปุ่ม "ตั้งค่า" มุมขวาล่าง
        m = self._find(screen, MENU_SETTINGS_BTN_TEMPLATE)
        if m is not None:
            self.log.info("กลับหน้าล็อกอิน: กดปุ่ม 'ตั้งค่า' ในเมนู")
            self.tap(m)
            self.sleep_human(1.0, 1.8)
            return True
        # 4) หน้า title / login / เลือกตัวละคร -> ให้ handle_popups + handle_login_flow จัดการตามปกติ
        for name in (
            TITLE_TAP_TEMPLATE,
            TITLE_ACCOUNT_TEMPLATE,
            SERVER_SELECT_TITLE_TEMPLATE,
            ACCOUNT_SWITCH_TEMPLATE,
            LOGIN_WINDOW_TEMPLATE,
            CHAR_SELECT_TITLE_TEMPLATE,
            CHAR_CREATE_TITLE_TEMPLATE,
            CHAR_START_TEMPLATE,
        ):
            if self._find(screen, name) is not None:
                return False
        # 5) ป็อปอัป/ข้อความข้ามตามปกติ (เช่น ป็อปอัปอีเวนต์หน้า title) -> ปล่อยให้ handle_popups จัดการ
        if self.find_any(screen, (*self.popup_templates, "tap_to_skip", "tap_to_skip2")) is not None:
            return False
        # 6) ยังอยู่ในเกมปกติ -> เปิดเมนู ≡
        m = self._find(screen, MENU_OPEN_BTN_TEMPLATE)
        if m is not None:
            self.log.info("กลับหน้าล็อกอิน: เปิดเมนู ≡")
            self.tap(m)
            self.sleep_human(1.0, 1.8)
            return True
        if self.has_quest_tracker(screen) or self._find(screen, INTERACT_TEMPLATE) is not None:
            self.log.info("กลับหน้าล็อกอิน: เปิดเมนู ≡ (จุดคงที่)")
            self.tap_at(MENU_OPEN_BTN_FALLBACK_POINT[0], MENU_OPEN_BTN_FALLBACK_POINT[1], "เปิดเมนู ≡")
            self.sleep_human(1.0, 1.8)
            return True
        # 7) หน้าช่วงเปลี่ยน/โหลด -> รอ (ไม่คลิกสุ่มระหว่างกลับหน้าล็อกอิน)
        time.sleep(0.5)
        return True

    def handle_generic_back(self, screen) -> bool:
        """ถ้าเจอลูกศรย้อนกลับมุมซ้ายบนในหน้าที่ไม่มี handler เฉพาะ (เช่น Insert Card) -> กดออกจากหน้านั้นเลย"""
        m = self._find(screen, GENERIC_BACK_ARROW_TEMPLATE)
        if m is None:
            return False
        self.log.info("เจอลูกศรย้อนกลับมุมซ้ายบน (หน้าอื่น เช่น Insert Card) -> กดออกจากหน้า")
        self.tap(m)
        self.sleep_human(0.8, 1.4)
        return True

    def handle_vehicle_state(self, screen) -> bool:
        """ถ้าขึ้น toast 'ไม่สามารถดำเนินการในสถานะปัจจุบันได้' (ติดสถานะนั่งเลื่อน/พาหนะ) -> กดปุ่มกระโดด/ลงจากพาหนะ"""
        if self._find(screen, TOAST_CANNOT_NOW_TEMPLATE) is None:
            return False
        self.log.info("ติดสถานะพาหนะ/เลื่อน (toast ห้ามทำรายการ) -> กดปุ่มกระโดด/ลงจากพาหนะ")
        self.tap_at(VEHICLE_DISMOUNT_POINT[0], VEHICLE_DISMOUNT_POINT[1], "ลงจากพาหนะ/เลื่อน")
        self.sleep_human(0.8, 1.4)
        return True

    def handle_interrupt_prompt(self, screen) -> bool:
        """เจอปุ่ม 'ขัดจังหวะ' ลอยกลางจอ (ต้องกดให้ทันจังหวะ) -> คลิกทันที"""
        if not self.vision.exists(INTERRUPT_PROMPT_TEMPLATE):
            return False
        m = self.vision.find(screen, INTERRUPT_PROMPT_TEMPLATE)
        if m is None:
            return False
        self.log.info("เจอปุ่ม 'ขัดจังหวะ' กลางจอ -> กดทันที")
        self.tap(m)
        self.sleep_human(0.15, 0.3)
        return True

    def handle_interact(self, screen) -> bool:
        """เจอปุ่มโต้ตอบลอยข้างตัวละคร (เปิดหีบ/เก็บของ/พูดคุย) -> คลิก"""
        if not self.vision.exists(INTERACT_TEMPLATE):
            return False
        m = self.vision.find(screen, INTERACT_TEMPLATE)
        if m is None:
            return False
        self.tap(m)
        self.sleep_human(0.6, 1.2)
        return True

    def handle_class_choice(self, screen) -> bool:
        """เจอหน้าจอเลือกอาชีพ -> เลือกอาชีพที่ตั้งไว้ (คลาส 1 = นักธนู, คลาส 2 = นักดนตรี)"""
        # 0) กล่อง "ยืนยันเปลี่ยนคลาส" -> กดปุ่มยืนยัน (ก่อนปุ่ม X จะถูกจัดการเป็น popup_close)
        for name in CLASS_CONFIRM_TEMPLATES:
            if not self.vision.exists(name):
                continue
            m = self.vision.find(screen, name)
            if m is not None:
                self.log.info("ยืนยันเปลี่ยนคลาส ('%s')", name)
                self.tap(m)
                self.sleep_human(1.2, 2.2)
                return True
        for name in CLASS_CHOICE_TEMPLATES:
            if not self.vision.exists(name):
                continue
            m = self.vision.find(screen, name)
            if m is not None:
                self.log.info("เจอตัวเลือกอาชีพ '%s' -> เลือก!", name)
                self.tap(m)
                self.sleep_human(1.0, 2.0)
                return True
        # หน้าจอ "เปลี่ยน Class T1/T2": เลือกการ์ดอาชีพเป้าหมายก่อน แล้วค่อยกดยืนยัน
        for name in CLASS_PICK_TEMPLATES:
            if not self.vision.exists(name):
                continue
            m = self.vision.find(screen, name)
            if m is not None:
                self.log.info("เจอการ์ดอาชีพ '%s' (ยังไม่เลือก) -> คลิกเลือก", name)
                self.tap(m)
                self.sleep_human(0.8, 1.4)
                return True
        # จะกดยืนยันได้ต่อเมื่อการ์ดอาชีพเป้าหมายเปลี่ยนเป็นสถานะถูกเลือกแล้วเท่านั้น (กันเลือกอาชีพผิด)
        target_selected = any(
            self.vision.exists(name) and self.vision.find(screen, name) is not None
            for name in CLASS_SELECTED_TEMPLATES
        )
        if not target_selected:
            return False
        for name in CLASS_ACCEPT_TEMPLATES:
            if not self.vision.exists(name):
                continue
            m = self.vision.find(screen, name)
            if m is not None:
                self.log.info("อาชีพเป้าหมายถูกเลือกแล้ว -> กดยืนยัน '%s'", name)
                self.tap(m)
                self.sleep_human(1.0, 2.0)
                return True
        return False

    # ---------- tasks ----------
    def task_quest(self, max_cycles: int | None = None) -> None:
        """เดินเควสออโต้:
        - เจอ tap_to_skip ("แตะเพื่อข้าม" มุมขวาบน) / มือสอน (tutorial_hand*) / ป็อปอัป -> คลิกก่อนเสมอ
        - เจอลูกศรบทสนทนา/คัตซีน -> แตะข้ามมุมขวาบน
        - เจอปุ่ม "ขัดจังหวะ" ลอยกลางจอ (interrupt_prompt) -> กดทันทีที่โผล่ (ก่อน handler อื่น)
        - เจอปุ่มโต้ตอบลอยข้างตัวละคร (interact_pill) -> คลิกเพื่อเปิดหีบ/เก็บของ/พูดคุย
        - ไม่มีอะไรต้องจัดการ -> คลิกแผงเควสซ้ายบน เพื่อให้ตัวละครวิ่งไปตามเป้าหมายเควส
        - ระหว่างรอจะแคปจอเช็คเป็นระยะ เผื่อมีมือสอน/กล่องบทสนทนา/ปุ่มข้าม/ปุ่มโต้ตอบโผล่มา
        """
        cycle = 0
        qx, qy = (int(v) for v in self.cfg.quest_click_point[:2])

        # รันครั้งแรกกับ login list: ถ้ายังไม่เคยเริ่มด้วยรายการบัญชี (current_index < 0) ให้เริ่มที่บัญชีแรก (id 1) ทันที
        if self._switch_phase is None and not self._first_run_checked:
            self._first_run_checked = True
            st = self._load_state()
            if int(st.get("current_index", -1)) < 0:
                self.log.info("รันครั้งแรกกับ login list: เริ่มที่บัญชี #1 (id แรกใน accounts.txt)")
                self.start_account_switch(target_index=0, reason="first_run")

        while self.running:
            if not self.ensure_game_foreground():
                continue
            screen = self.grab()

            # ระหว่างเปิดเกมใหม่/หมุนจอ MuMu อาจแคปได้เป็นแนวตั้ง (900x1600) ชั่วคราว
            # พิกัด/template ทั้งหมดเป็นแนวนอน -> รอจนจอกลับเป็นแนวนอนก่อน ไม่งั้นจะคลิกผิดจุดหรือ error region
            if not self._is_landscape(screen):
                if not self._portrait_warned:
                    h, w = screen.shape[:2]
                    self.log.info("จอเป็นแนวตั้ง %dx%d (เกมกำลังโหลด/หมุนจอ) -> รอจนเป็นแนวนอนก่อน", w, h)
                    self._portrait_warned = True
                time.sleep(0.5)
                continue
            self._portrait_warned = False

            cycle += 1
            if max_cycles and cycle > max_cycles:
                break

            # -1) กันค้าง: ถ้าหน้าจอเดิมไม่เปลี่ยนเลยนานเกิน stuck_timeout -> รีสตาร์ทเกมแล้วเริ่มรอบใหม่
            if self._check_stuck(screen):
                continue

            # -0.5) ถ้าอยู่ใน Trial Dungeon แล้ว -> บันทึกว่าบัญชีนี้ "เข้าไปแล้ว" (จะได้ไม่เข้าซ้ำหลังจบด่าน)
            if self._trial_marked_for != self._current_account_id() and self.in_trial_dungeon(screen):
                self._mark_trial_entered()

            # 0) เพิ่งยืนยันเปลี่ยน Class 2 (Bard) ขั้นสุดท้าย -> ถ้ากลับเข้าหน้าเกมปกติแล้ว (เห็นแผงเควส) ถือว่าเสร็จ -> สลับบัญชีถัดไป
            if self._class2_done_pending and self.has_quest_tracker(screen):
                self._on_class2_done()
                continue

            # 0.4) ตัวละครตาย -> กด "กลับไปยังจุดบันทึก" เพื่อฟื้นคืนชีพที่จุดเซฟ (มาก่อนสลับบัญชี/หน้าจออื่น)
            if self.handle_death_screen(screen):
                continue

            # 0.45) ปุ่ม "ขัดจังหวะ" กลางจอ (ต้องกดให้ทันจังหวะ) -> กดทันที ก่อน handler อื่นที่ใช้เวลานาน
            if self.handle_interrupt_prompt(screen):
                continue

            # 0.5) กำลังจะสลับบัญชี (goto_login) แต่ยังอยู่ในเกม -> ออกจากระบบผ่านเมนู ≡ -> ตั้งค่า -> กลับสู่หน้าล็อกอิน (ไม่ปิด/เปิดเกม)
            if self._switch_phase == "goto_login" and self.handle_return_to_login(screen):
                continue

            # 1) หน้าจอเลือกอาชีพ/กล่องยืนยันเปลี่ยนคลาส -> จัดการก่อน (ต้องมาก่อน popup_close)
            if self.handle_class_choice(screen):
                continue

            # 1.2) กล่องยืนยันของบอร์ดเควส (ต้องเช็คก่อน popup_close เพราะปุ่ม X ของกล่องนี้จะไปปิดกล่องแทนที่จะยืนยัน)
            if self.handle_board_confirm(screen):
                continue

            # 1.25) เห็นเควส [ไกด์] บนแผงเควสหน้าเกม -> เปิดหน้าเควสเพื่อไปปิดการติดตาม (ไม่เลื่อนหา)
            if self.handle_quest_guide_hud(screen):
                continue

            # 1.3) หน้าเควส: ปิดการติดตามเควส "แนวทางการเล่น" (แท็บการเดินทาง) + เควส [ไกด์] (แท็บไกด์) ที่มองเห็น
            if self.handle_quest_guide_tracking(screen):
                continue

            # 1.5) สิ่งที่ต้องคลิกก่อนเสมอ (แตะเพื่อข้าม / รูปมือแนะนำ / ป็อปอัป) — เช็คก่อนกลุ่มที่เหลือและก่อนคลิกแผงเควส
            if self.handle_popups(screen):
                continue

            # 1.52) เกมจิ๊กซอว์ (เควสปะติดปะต่อคำสั่งรับสมัคร: ลากสลับช่อง 1<->9, 2<->8) — เช็คเร็ว ไม่ให้เสียเวลาข้ามไปคลิกแผงเควสก่อน
            if self.handle_jigsaw(screen):
                continue

            # 1.55) เควส 'ลองขัดขืนดู': เปิดกระเป๋า -> สวมธนู -> ปิดกระเป๋า -> กดใช้สกิลเอง
            if self.handle_resist_soldier(screen):
                continue

            # 1.6) หน้าช่องเก็บของ (เป๋า) ที่ไม่มีมือแนะนำแล้ว -> ปิดกลับเข้าเกม
            if self.handle_inventory_close(screen):
                continue

            # 1.65) ตรวจว่าตัวละครเป็น Bard อยู่แล้วหรือไม่ -> ถ้าใช่ให้เปลี่ยน id ถัดไปทันที
            if self.handle_class_check(screen):
                continue

            # 2) คำถามตัวเลือก (ข้อสอบเปลี่ยนอาชีพ) -> ตอบข้อที่ถูก
            if self.handle_quiz(screen):
                continue

            # 2.5) เมนูสกิล (เควสอัปเกรดสกิล) -> กด + แล้ว ✓ จนหมดแต้ม
            if self.handle_skill_menu(screen):
                continue

            # 2.6) หน้าจออัปแต้ม Stats
            if self.handle_stats_screen(screen):
                continue

            # 2.7) ป็อปอัปเลือกเอฟเฟกต์อาชีพ
            if self.handle_effect_select(screen):
                continue

            # 2.706) หน้า Forge (เควส Build Master: Forge Gear 1 ชิ้น -> Wishlist -> Forge -> แทนที่ -> ออก)
            if self.handle_forge(screen):
                continue

            # 2.708) หน้า Wish (เควส Pet แสนพิเศษ: สุ่ม Pet ฟรี 1 ครั้ง -> รับ -> ออก)
            if self.handle_wish(screen):
                continue

            # 2.709) เมนู Pet (เควส Pet แสนพิเศษ: อัปเกรด Pet -> ออกจากเมนู)
            if self.handle_pet_menu(screen):
                continue

            # 2.71) โหมดกล้องถ่ายรูป (เควสที่ต้องถ่ายรูป: กดชัตเตอร์ -> ปิดภาพตัวอย่าง -> ย้อนกลับ)
            if self.handle_photo_mode(screen):
                continue

            # 2.72) บอร์ดเควส (การ์ดกิจกรรม -> หน้า บอร์ดเควส -> เริ่มงานมอบหมาย)
            if self.handle_board_quest(screen):
                continue

            # 2.73) งานมอบหมายค้างอยู่: เลื่อนหา '[งานมอบหมาย]' ที่แผง/list ด้านซ้ายแล้วกดเลือก
            if self.handle_board_assignment_search(screen):
                continue

            # 2.74) ปุ่ม "Dungeon ทดสอบ" (Build Master) -> เข้า Trial Dungeon ได้ครั้งเดียวต่อบัญชี (ถ้าเคยเข้าแล้วกดย้อนกลับออก)
            if self.handle_dungeon_entry(screen):
                continue

            # 2.75) Brave Trials (ลุยด่านทดสอบ Pet)
            if self.handle_brave_trial(screen):
                continue

            # 2.8) เปิด auto battle + ตั้งเป้าหมายมอนสเตอร์ทั้งหมด
            if self.handle_auto_battle(screen):
                continue

            # 2.85) Dungeon ทดสอบสาย (Build Master) -> กดปุ่มโจมตีมุมขวาล่าง
            if self.handle_dungeon_test(screen):
                continue

            # 3.1) หน้า title / แผงบัญชี / ล็อกอิน / เลือกตัวละคร (เปิดเกมใหม่หรือกำลังสลับ id)
            if self.handle_login_flow(screen):
                continue

            # 3.4) บทสนทนาแบบมีตัวเลือก -> เลือกคำตอบ
            if self.handle_dialogue_choice(screen):
                continue

            # 3.5) บทสนทนา/คัตซีน -> ข้าม
            if self.handle_dialogue(screen):
                continue

            # 4) ปุ่มโต้ตอบลอย (เปิดหีบ/เก็บของ/พูดคุย)
            if self.handle_interact(screen):
                continue

            # 4.5) toast "ไม่สามารถดำเนินการในสถานะปัจจุบันได้" (ติดสถานะพาหนะ/เลื่อน) -> ลงจากพาหนะก่อน
            if self.handle_vehicle_state(screen):
                continue

            # 4.8) หน้าที่ไม่รู้จักแต่มีปุ่มย้อนกลับมุมซ้ายบน (เช่น Insert Card) -> กดออกไปเลย
            if self.handle_generic_back(screen):
                continue

            # 5) คลิกแผงเควสซ้ายบน -> auto เดินไปตามเป้าหมาย
            if not self._can_act_on_game():
                continue
            self.log.info("คลิกแผงเควสซ้ายบน (%d, %d) เพื่อ auto เดินเควส", qx, qy)
            self.device.tap(qx + random.randint(-6, 6), qy + random.randint(-4, 4))

            # 5) รอระหว่างรอบ (นับเวลาจริงด้วย deadline) + คอยเช็คเฉพาะ handler ที่จำเป็นระหว่างรอ
            #    (ปุ่มข้าม/ป็อปอัป/บทสนทนา/ปุ่มโต้ตอบ/เอฟเฟกต์/กล้อง) — ไม่เช็คกลุ่มหน้าจอเมนู/สลับบัญชี/auto ในลูปนี้
            #    เพื่อให้ตอบสนองไวขึ้น แล้วกลับไปเช็คครบในลูปหลัก
            check_iv = max(0.05, float(getattr(self.cfg, "check_interval", 0.3)))
            deadline = time.time() + max(0.0, float(self.cfg.quest_click_interval))
            while time.time() < deadline and self.running:
                time.sleep(check_iv)
                if not self.game_in_foreground():
                    break
                burst = self.grab()
                if not self._is_landscape(burst):
                    continue
                if (
                    self.handle_interrupt_prompt(burst)
                    or self.handle_death_screen(burst)
                    or self.handle_popups(burst, quick=True)
                    or self.handle_quest_guide_hud(burst)
                    or self.handle_quest_guide_tracking(burst)
                    or self.handle_jigsaw(burst)
                    or self.handle_effect_select(burst)
                    or self.handle_photo_mode(burst)
                    or self.handle_dialogue_choice(burst)
                    or self.handle_dialogue(burst)
                    or self.handle_interact(burst)
                ):
                    break

        log.info("จบ task_quest (วนไป %d รอบ)", cycle - (1 if max_cycles and cycle > max_cycles else 0))

    def task_farm(self, max_cycles: int | None = None) -> None:
        """ตัวอย่าง loop ฟาร์ม — แก้ชื่อ template/ขั้นตอนให้ตรงกับเกมจริง"""
        cycle = 0
        while self.running:
            if not self.ensure_game_foreground():
                continue
            screen = self.grab()
            if not self._is_landscape(screen):
                time.sleep(0.5)
                continue
            cycle += 1
            if max_cycles and cycle > max_cycles:
                break

            # 1) ปิดป็อปอัป/ของรางวัลก่อน
            if self.handle_popups(screen):
                continue

            # 1.5) ตัวละครตาย -> กลับไปยังจุดบันทึก
            if self.handle_death_screen(screen):
                continue

            # 2) เปิด Auto Battle ถ้ายังไม่เปิด
            #    (สร้าง template ปุ่ม auto ตอนที่ยังไม่เปิด ชื่อ auto_battle_off)
            m = self.find_any(screen, ["auto_battle_off"])
            if m is not None:
                self.tap(m)
                self.sleep_human(1.0, 2.0)
                continue

            # 3) กดสกิล/เก็บของเมื่อเจอปุ่มที่พร้อมกด
            m = self.find_any(screen, ["skill_ready", "loot_pickup"])
            if m is not None:
                self.tap(m)
                continue

            # 4) ไม่มีอะไรต้องทำ -> รอรอบถัดไป
            time.sleep(1.0)

        log.info("จบ task_farm (วนไป %d รอบ)", cycle - (1 if max_cycles and cycle > max_cycles else 0))

    def run_loop(self, task: str = "quest", max_cycles: int | None = None) -> None:
        tasks = {"quest": self.task_quest, "farm": self.task_farm}
        if task not in tasks:
            raise ValueError(f"ไม่มี task '{task}' — มีให้เลือก: {', '.join(tasks)}")
        if self._stop_requested:
            log.info("ได้รับคำสั่งหยุดก่อนเริ่ม — ไม่เริ่มทำงาน")
            return
        self.running = True
        log.info("เริ่ม task '%s' (กด Ctrl+C หรือปุ่มหยุดใน GUI เพื่อหยุด)", task)
        consecutive_failures = 0
        last_fail_at = 0.0
        try:
            while self.running:
                try:
                    tasks[task](max_cycles=max_cycles)
                    break
                except DeviceError as e:
                    # ADB/MuMu หลุดชั่วคราว (เช่น input service ยังไม่พร้อม) -> ต่อใหม่แล้วเล่นต่อ ไม่ให้บอทตาย
                    now = time.time()
                    if now - last_fail_at > 60.0:
                        consecutive_failures = 0
                    last_fail_at = now
                    consecutive_failures += 1
                    log.warning(
                        "ADB/MuMu มีปัญหา: %s -> กำลังเชื่อมต่อใหม่ (ครั้งที่ %d)",
                        e,
                        consecutive_failures,
                    )
                    time.sleep(1.0)
                    if self.device.reconnect(wait=10.0):
                        if consecutive_failures >= 5:
                            raise DeviceError(
                                f"ADB/MuMu ยังใช้ไม่ได้หลังลองซ้ำ {consecutive_failures} ครั้ง: {e}"
                            ) from e
                        log.info("เชื่อมต่อ ADB กลับมาแล้ว -> เล่นต่อ")
                        continue
                    log.warning("เชื่อมต่อ ADB ไม่ได้ -> ลองเปิด/รอ MuMu instance %s", self.cfg.instance)
                    try:
                        self.device.launch(wait=True, timeout=120)
                        log.info("MuMu พร้อมแล้ว (ADB %s) -> เล่นต่อ", self.device.serial)
                        continue
                    except DeviceError as e2:
                        log.error("เปิด/เชื่อมต่อ MuMu ไม่สำเร็จ: %s", e2)
                        if consecutive_failures >= 5:
                            raise DeviceError(f"เชื่อมต่อ MuMu/ADB ไม่ได้: {e2}") from e
                        time.sleep(5.0)
        except KeyboardInterrupt:
            log.info("ได้รับ Ctrl+C — กำลังหยุด...")
        finally:
            self.running = False
