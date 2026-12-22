#!/usr/bin/env python3
"""CLI สำหรับบอท Ragnarok: The New World บน MuMu Player"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path

import cv2
import numpy as np

def _app_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


ROOT = _app_root()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bot.automation import RagnarokBot
from bot.config import Config
from bot.device import DeviceError, MumuDevice
from bot.vision import Vision


# ---------------------------------------------------------------- utilities
def setup_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def prune_screenshots(cfg: Config, log=None) -> int:
    """ลบภาพเก่าใน screenshots/ ตาม screenshots_max_files / screenshots_max_age_days (ข้าม .gitkeep)"""
    folder = cfg.screenshots_path
    files = []
    for p in folder.iterdir():
        if p.is_file() and p.name != ".gitkeep":
            try:
                files.append((p.stat().st_mtime, p))
            except OSError:
                pass
    files.sort(reverse=True)  # ใหม่สุดก่อน
    cutoff = None
    if int(cfg.screenshots_max_age_days) > 0:
        cutoff = time.time() - int(cfg.screenshots_max_age_days) * 86400
    keep = max(0, int(cfg.screenshots_max_files))
    removed = 0
    for i, (mtime, p) in enumerate(files):
        too_many = i >= keep
        too_old = cutoff is not None and mtime < cutoff
        if too_many or too_old:
            try:
                p.unlink()
                removed += 1
            except OSError:
                pass
    if removed:
        msg = f"ลบภาพเก่าใน screenshots/ แล้ว {removed} ไฟล์ (เก็บไม่เกิน {keep} ไฟล์ / {cfg.screenshots_max_age_days} วัน)"
        if log is not None:
            log.info(msg)
        else:
            print(msg)
    return removed


def save_image(path: Path, img) -> None:
    """บันทึกภาพ (รองรับ path ที่มีอักษรพิเศษ)"""
    path.parent.mkdir(parents=True, exist_ok=True)
    suffix = path.suffix or ".png"
    ok, buf = cv2.imencode(suffix, img)
    if not ok:
        raise RuntimeError(f"encode ภาพไม่สำเร็จ: {path}")
    buf.tofile(str(path))


def load_image(path: Path):
    data = np.fromfile(str(path), dtype=np.uint8)
    img = cv2.imdecode(data, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"เปิดไฟล์ภาพไม่ได้: {path}")
    return img


def parse_region(text: str | None) -> tuple[int, int, int, int] | None:
    if not text:
        return None
    parts = text.replace(",", " ").split()
    if len(parts) != 4:
        raise ValueError("--region ต้องเป็น x1 y1 x2 y2 เช่น --region 0 0 960 540")
    return tuple(int(float(p)) for p in parts)  # type: ignore[return-value]


def parse_roi(text: str) -> tuple[int, int, int, int]:
    parts = text.replace(",", " ").split()
    if len(parts) != 4:
        raise ValueError("--roi ต้องเป็น x y w h (มุมซ้ายบน + ความกว้าง + ความสูง)")
    return tuple(int(float(p)) for p in parts)  # type: ignore[return-value]


def make_cfg(args) -> Config:
    cfg = Config.load()
    if getattr(args, "instance", None) is not None:
        cfg.instance = int(args.instance)
    if getattr(args, "port", None) is not None:
        cfg.adb_port = int(args.port)
    return cfg


def connect_device(cfg: Config, args) -> MumuDevice:
    dev = MumuDevice(cfg)
    dev.connect(wait=float(getattr(args, "wait", 15)))
    return dev


def setup_logging(cfg: Config) -> logging.Logger:
    log = logging.getLogger("bot")
    log.setLevel(logging.INFO)
    log.handlers.clear()
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    log_file = cfg.logs_path / f"bot_{time.strftime('%Y%m%d')}.log"
    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler(sys.stdout)
    sh.setFormatter(fmt)
    log.addHandler(fh)
    log.addHandler(sh)
    log.info("บันทึก log ลงไฟล์: %s", log_file)
    return log


# ---------------------------------------------------------------- commands
def cmd_info(args) -> int:
    cfg = make_cfg(args)
    dev = MumuDevice(cfg)

    print(f"โฟลเดอร์ MuMu : {cfg.mumu_path}")
    print(f"adb.exe        : {cfg.adb_path}")
    print(f"MuMuManager    : {cfg.manager_path}")

    print("\nInstance ของ MuMu:")
    header = f"  {'#':>2}  {'ชื่อ':<20} {'กำลังรัน':<9} {'บูตแล้ว':<9} {'adb_port':<9}"
    print(header)
    try:
        rows = dev.all_instances()
    except DeviceError as e:
        print(f"  ⚠️ อ่านรายชื่อ instance ไม่ได้: {e}")
        rows = []
    for v in rows:
        mark = "  <-- เลือก" if int(v.get("index", -1)) == cfg.instance else ""
        name = str(v.get("name", ""))[:20]
        print(
            f"  {str(v.get('index')):>2}  {name:<20} "
            f"{str(v.get('is_process_started')):<9} {str(v.get('is_android_started')):<9} "
            f"{str(v.get('adb_port') or '-'):<9}{mark}"
        )

    try:
        devices = dev.adb_devices()
    except DeviceError:
        devices = {}
    print("\nADB devices ที่เชื่อมอยู่: " + (", ".join(f"{k} ({v})" for k, v in devices.items()) or "(ไม่มี)"))

    vision = Vision(cfg.templates_path, cfg.match_threshold)
    names = vision.template_names()
    print(
        f"\nconfig: instance={cfg.instance}, package={cfg.package}, "
        f"threshold={cfg.match_threshold}, หน่วง={cfg.delay_min}-{cfg.delay_max}s"
    )
    print(f"templates ({len(names)}): " + (", ".join(names) if names else "(ยังไม่มี — สร้างด้วย: python bot.py pick <ชื่อ>)"))
    return 0


def cmd_launch(args) -> int:
    cfg = make_cfg(args)
    dev = MumuDevice(cfg)
    print(f"กำลังเปิด MuMu instance {cfg.instance} ...")
    dev.launch(wait=True, timeout=args.timeout)
    print(f"พร้อมใช้งาน: ADB {dev.serial}")
    return 0


def cmd_shot(args) -> int:
    cfg = make_cfg(args)
    dev = connect_device(cfg, args)
    img = dev.screenshot()
    name = args.name or time.strftime("%Y%m%d_%H%M%S")
    if not Path(name).suffix:
        name += ".png"
    path = Path(name) if Path(name).is_absolute() else cfg.screenshots_path / name
    save_image(path, img)
    h, w = img.shape[:2]
    print(f"บันทึกภาพขนาด {w}x{h} -> {path}")
    prune_screenshots(cfg)
    return 0


def cmd_tap(args) -> int:
    cfg = make_cfg(args)
    dev = connect_device(cfg, args)
    dev.tap(args.x, args.y)
    print(f"แตะ ({args.x}, {args.y})")
    return 0


def cmd_swipe(args) -> int:
    cfg = make_cfg(args)
    dev = connect_device(cfg, args)
    dev.swipe(args.x1, args.y1, args.x2, args.y2, args.ms)
    print(f"ปัด ({args.x1}, {args.y1}) -> ({args.x2}, {args.y2}) ใน {args.ms} ms")
    return 0


def cmd_key(args) -> int:
    cfg = make_cfg(args)
    dev = connect_device(cfg, args)
    dev.key(args.key)
    print(f"กดปุ่ม {args.key}")
    return 0


def cmd_apps(args) -> int:
    cfg = make_cfg(args)
    dev = connect_device(cfg, args)
    try:
        w, h = dev.display_size()
        print(f"ขนาดจอปัจจุบัน: {w}x{h}")
    except DeviceError as e:
        print(f"ขนาดจอ: อ่านไม่ได้ ({e})")
    focus = dev.current_focus()
    print("หน้าจอปัจจุบัน:", focus or "-")
    print("แอปที่ติดตั้ง (third-party):")
    pkgs = dev.list_packages(third_party=True)
    if not pkgs:
        print("  (ไม่มี)")
    for p in pkgs:
        mark = "  <-- package ใน config" if p == cfg.package else ""
        print(f"  {p}{mark}")
    return 0


def cmd_start(args) -> int:
    cfg = make_cfg(args)
    dev = connect_device(cfg, args)
    pkg = args.package or cfg.package
    dev.start_app(pkg)
    print(f"สั่งเปิดแอป {pkg} แล้ว")
    return 0


def cmd_pick(args) -> int:
    cfg = make_cfg(args)
    if args.source:
        img = load_image(Path(args.source))
    else:
        dev = connect_device(cfg, args)
        img = dev.screenshot()

    if args.roi:
        x, y, w, h = parse_roi(args.roi)
    else:
        ih, iw = img.shape[:2]
        scale = min(1.0, 1280.0 / max(1, iw))
        title = "Pick template - ENTER = save, C = cancel"
        cv2.namedWindow(title, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(title, max(1, int(iw * scale)), max(1, int(ih * scale)))
        roi = cv2.selectROI(title, img, showCrosshair=True, fromCenter=False)
        cv2.destroyWindow(title)
        cv2.waitKey(1)
        x, y, w, h = (int(v) for v in roi)

    if w <= 2 or h <= 2:
        print("ยกเลิกการเลือก")
        return 1

    x = max(0, min(x, img.shape[1] - 1))
    y = max(0, min(y, img.shape[0] - 1))
    w = min(w, img.shape[1] - x)
    h = min(h, img.shape[0] - y)
    crop = img[y : y + h, x : x + w]

    out = Path(args.name)
    if not out.suffix:
        out = out.with_suffix(".png")
    if not out.is_absolute():
        out = cfg.templates_path / out
    save_image(out, crop)
    print(f"บันทึก template '{out.name}' ขนาด {w}x{h} -> {out}")
    print(f"  ตำแหน่งบนจอ: x={x} y={y} กึ่งกลาง ({x + w // 2}, {y + h // 2})")
    return 0


def cmd_find(args) -> int:
    cfg = make_cfg(args)
    vision = Vision(cfg.templates_path, cfg.match_threshold)
    region = parse_region(args.region)

    if args.source:
        img = load_image(Path(args.source))
    else:
        dev = connect_device(cfg, args)
        img = dev.screenshot()

    if not vision.exists(args.template):
        print(f"❌ ไม่พบ template '{args.template}' ใน {cfg.templates_path}")
        print("   สร้างก่อนด้วย: python bot.py pick " + args.template)
        return 1

    thr = vision.threshold_for(args.template, args.threshold)

    if args.all:
        matches = vision.find_all(img, args.template, threshold=thr, region=region, limit=args.max)
        best = vision.find(img, args.template, threshold=0.0, region=region)
    else:
        best = vision.find(img, args.template, threshold=0.0, region=region)
        matches = [best] if best is not None and best.score >= thr else []

    if not matches:
        score_txt = f"คะแนนสูงสุด {best.score:.3f}" if best is not None else "ไม่พบ template ในภาพ"
        print(f"ไม่พบ '{args.template}' ({score_txt}, threshold {thr:.2f})")
        return 1

    for m in matches:
        print(f"พบ '{m.name}' คะแนน {m.score:.3f} ที่ x={m.x} y={m.y} ขนาด {m.w}x{m.h} กึ่งกลาง {m.center}")

    out = Path(args.out) if args.out else cfg.screenshots_path / f"debug_{Path(args.template).stem}.png"
    save_image(out, vision.annotate(img, matches))
    print(f"ภาพตรวจสอบ -> {out}")
    prune_screenshots(cfg)
    return 0


def cmd_accounts(args) -> int:
    from bot.accounts import load_accounts, mask_secret, resolve_accounts_path

    path = resolve_accounts_path(args.file)
    accounts = load_accounts(path)
    try:
        shown = path.resolve().relative_to(ROOT.resolve())
    except ValueError:
        shown = path
    print(f"ไฟล์บัญชี: {shown} ({len(accounts)} บัญชี)")
    for i, a in enumerate(accounts, 1):
        note = f"  note={a.note}" if a.note else ""
        print(f"  {i}. {a.name:<24} id={a.id}  pass={mask_secret(a.password)}{note}")
    print("\n⚠️ ไฟล์นี้เก็บรหัสผ่านแบบ plaintext — ห้ามแชร์หรืออัปขึ้น git (ถูกกันไว้ใน .gitignore แล้ว)")
    return 0


def cmd_state(args) -> int:
    from bot.state import STATE_PATH, load_state

    st = load_state()
    if not STATE_PATH.exists():
        print(f"ยังไม่มีไฟล์ state ({STATE_PATH}) — จะใช้ค่าเริ่มต้นเมื่อเริ่มบอท")
    else:
        print(f"ไฟล์ state: {STATE_PATH}")
    for k, v in st.items():
        print(f"  {k}: {v}")
    return 0


def cmd_reset_state(args) -> int:
    from bot.state import STATE_PATH

    if STATE_PATH.exists():
        STATE_PATH.unlink()
        print(f"รีเซ็ต state แล้ว (ลบ {STATE_PATH})")
    else:
        print(f"ไม่มีไฟล์ state อยู่แล้ว ({STATE_PATH}) — ใช้ค่าเริ่มต้นอยู่")
    print("ครั้งต่อไปบอทจะเริ่มที่บัญชีแรก (id 1 ใน accounts.txt)")
    return 0


def cmd_switch(args) -> int:
    cfg = make_cfg(args)
    setup_logging(cfg)
    log = logging.getLogger("bot.automation")
    dev = connect_device(cfg, args)
    vision = Vision(cfg.templates_path, cfg.match_threshold)
    bot = RagnarokBot(dev, vision, cfg)
    log.info("คำสั่งสลับบัญชี (login list) — target index = %s", args.index)
    if not bot.start_account_switch(target_index=args.index, reason="manual"):
        return 1
    bot.run_loop("quest", max_cycles=args.cycles or None)
    return 0


def cmd_clean(args) -> int:
    cfg = make_cfg(args)
    if args.max is not None:
        cfg.screenshots_max_files = int(args.max)
    if args.days is not None:
        cfg.screenshots_max_age_days = int(args.days)
    removed = prune_screenshots(cfg, log=None)
    folder = cfg.screenshots_path
    left = [p for p in folder.iterdir() if p.is_file() and p.name != ".gitkeep"]
    total_mb = sum(p.stat().st_size for p in left) / (1024 * 1024)
    print(f"เหลือ {len(left)} ไฟล์ ({total_mb:.1f} MB) ใน {folder} (ลบไป {removed} ไฟล์)")
    return 0


def cmd_run(args) -> int:
    cfg = make_cfg(args)
    setup_logging(cfg)
    log = logging.getLogger("bot.automation")
    prune_screenshots(cfg, log=logging.getLogger("bot"))
    dev = connect_device(cfg, args)
    vision = Vision(cfg.templates_path, cfg.match_threshold)
    names = vision.template_names()
    try:
        w, h = dev.display_size()
        size = f"{w}x{h}"
    except DeviceError:
        size = "?"
    log.info("เชื่อมต่อ ADB %s | จอ %s | templates: %s", dev.serial, size, ", ".join(names) or "(ยังไม่มี)")
    if not names:
        log.warning("ยังไม่มี template — บอทจะแคปจอวนไปเรื่อย ๆ ยังไม่คลิกอะไร (สร้าง templates ก่อน)")
    bot = RagnarokBot(dev, vision, cfg)
    bot.run_loop(args.task, max_cycles=args.cycles or None)
    return 0


# ---------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--instance", type=int, default=None, help="เลข MuMu instance (ค่าเริ่มต้นจาก config.json)")
    common.add_argument("--port", type=int, default=None, help="ระบุ ADB port เอง (ปกติหาให้อัตโนมัติ)")
    common.add_argument("--wait", type=float, default=15.0, help="รอเชื่อม ADB กี่วินาที (ค่าเริ่มต้น 15)")

    parser = argparse.ArgumentParser(
        prog="bot.py",
        description="บอท Ragnarok: The New World บน MuMu Player (ADB + image recognition)",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="command", required=True, metavar="คำสั่ง")

    p = sub.add_parser("info", parents=[common], help="ดูข้อมูล MuMu instance, ADB และ templates")
    p.set_defaults(func=cmd_info)

    p = sub.add_parser("launch", parents=[common], help="เปิด MuMu instance แล้วรอจนพร้อม")
    p.add_argument("--timeout", type=float, default=180.0, help="รอ emulator บูตกี่วินาที")
    p.set_defaults(func=cmd_launch)

    p = sub.add_parser("shot", parents=[common], help="แคปหน้าจอบันทึกไปที่โฟลเดอร์ screenshots/")
    p.add_argument("--name", default=None, help="ชื่อไฟล์ (ไม่ต้องใส่ก็ได้)")
    p.set_defaults(func=cmd_shot)

    p = sub.add_parser("tap", parents=[common], help="แตะหน้าจอที่พิกัด x y")
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p.set_defaults(func=cmd_tap)

    p = sub.add_parser("swipe", parents=[common], help="ปัดหน้าจอจาก (x1,y1) ไป (x2,y2)")
    p.add_argument("x1", type=int)
    p.add_argument("y1", type=int)
    p.add_argument("x2", type=int)
    p.add_argument("y2", type=int)
    p.add_argument("--ms", type=int, default=300, help="ใช้เวลาปัดกี่มิลลิวินาที")
    p.set_defaults(func=cmd_swipe)

    p = sub.add_parser("key", parents=[common], help="กดปุ่ม เช่น back, home, enter")
    p.add_argument("key")
    p.set_defaults(func=cmd_key)

    p = sub.add_parser("apps", parents=[common], help="ดูขนาดจอ หน้าจอปัจจุบัน และแอปที่ติดตั้ง")
    p.set_defaults(func=cmd_apps)

    p = sub.add_parser("start", parents=[common], help="เปิดเกมตาม package ใน config")
    p.add_argument("--package", default=None, help="ระบุ package เอง")
    p.set_defaults(func=cmd_start)

    p = sub.add_parser("pick", parents=[common], help="เลือกพื้นที่บนภาพเพื่อบันทึกเป็น template")
    p.add_argument("name", help="ชื่อ template เช่น popup_close")
    p.add_argument("--source", default=None, help="ใช้ภาพจากไฟล์แทนการแคปสด")
    p.add_argument("--roi", default=None, help="ระบุ x y w h เอง (ไม่ต้องเปิดหน้าต่างเลือก)")
    p.set_defaults(func=cmd_pick)

    p = sub.add_parser("find", parents=[common], help="ทดสอบค้นหา template บนหน้าจอ/ภาพ")
    p.add_argument("template", help="ชื่อ template หรือ path ไปยังไฟล์ภาพ")
    p.add_argument("--source", default=None, help="ค้นหาในไฟล์ภาพแทนการแคปสด")
    p.add_argument("--threshold", type=float, default=None, help="ค่าความเหมือนขั้นต่ำ (0-1)")
    p.add_argument("--region", default=None, help="จำกัดพื้นที่ค้นหา: x1 y1 x2 y2")
    p.add_argument("--all", action="store_true", help="หาทุกตำแหน่งที่เจอ")
    p.add_argument("--max", type=int, default=20, help="จำนวนสูงสุดเมื่อใช้ --all")
    p.add_argument("--out", default=None, help="path ไฟล์ภาพ debug")
    p.set_defaults(func=cmd_find)

    p = sub.add_parser("accounts", parents=[common], help="ตรวจสอบรายชื่อบัญชีใน accounts.txt / accounts.json")
    p.add_argument("--file", default=None, help="path ของไฟล์บัญชี (ค่าเริ่มต้น accounts.txt แล้วจึง accounts.json)")
    p.set_defaults(func=cmd_accounts)

    p = sub.add_parser("state", parents=[common], help="ดู state ล่าสุดของบอท (state.json)")
    p.set_defaults(func=cmd_state)

    p = sub.add_parser(
        "reset-state",
        parents=[common],
        help="รีเซ็ต state ทั้งหมด (ลบ state.json) ให้เริ่มใหม่ที่บัญชีแรก — หยุดบอทก่อนใช้",
    )
    p.set_defaults(func=cmd_reset_state)

    p = sub.add_parser("clean", parents=[common], help="ลบภาพเก่าใน screenshots/ (ตามจำนวน/อายุที่กำหนด)")
    p.add_argument("--max", type=int, default=None, help="เก็บภาพใหม่สุดไม่เกินกี่ไฟล์ (ค่าเริ่มต้นจาก config: 200)")
    p.add_argument("--days", type=int, default=None, help="ลบภาพที่เก่ากว่ากี่วัน (0 = ไม่จำกัดอายุ)")
    p.set_defaults(func=cmd_clean)

    p = sub.add_parser(
        "switch",
        parents=[common],
        help="สลับไปบัญชีถัดไปใน accounts.txt (เปิดเกมใหม่ -> กรอก id/pass -> ล็อกอิน -> เข้าตัวละคร)",
    )
    p.add_argument("--index", type=int, default=None, help="index ใน accounts.txt ที่ต้องการสลับไป (เริ่มที่ 0)")
    p.add_argument("--cycles", type=int, default=0, help="วนบอทต่อหลังล็อกอินกี่รอบ (0 = ไม่จำกัด)")
    p.set_defaults(func=cmd_switch)

    p = sub.add_parser("run", parents=[common], help="เริ่มบอท (Ctrl+C เพื่อหยุด)")
    p.add_argument("--task", default="quest", help="ชื่องาน: quest = เดินเควสออโต้ (ค่าเริ่มต้น), farm = ตัวอย่างฟาร์ม")
    p.add_argument("--cycles", type=int, default=0, help="วนกี่รอบ (0 = ไม่จำกัด)")
    p.set_defaults(func=cmd_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    setup_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except DeviceError as e:
        print(f"❌ {e}", file=sys.stderr)
        return 1
    except (FileNotFoundError, ValueError) as e:
        print(f"❌ {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nหยุดแล้ว")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
