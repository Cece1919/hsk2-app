"""Nạp các bài HSK2/Day X vào HSK2_Mobile_App.html.

Sửa 02/12/2026 (bản cũ: update_app.BACKUP_20261202.py):
- KHÔNG còn chép đè index.html (index.html là trang chuyển sang hsk-master/) và KHÔNG tự git push.
- Đọc được cả `const` / `var` / `let` (Bài 4, 6 dùng `var`), lấy nét viết từ `items`, `simData`
  hoặc các lệnh HanziWriter.create('target-…', '字').
- Âm thanh bài khóa đặt tên riêng từng bài (L4_text1…) để các bài không ghi đè nhau.
- Nút nghe từ vựng `playAudio(...)` / `speakText('字')` đổi thành `playVocab(...)` dùng audio có sẵn.
- Đọc cột bảng từ vựng theo tên cột (Bài 7 có thêm cột "Biến thể Thanh điệu").

Cách chạy:
  python3 update_app.py                    # ghi HSK2_Mobile_App.html + bản iCloud
  python3 update_app.py --out /duong/dan.html   # chạy thử, chỉ ghi ra file chỉ định
Muốn đưa lên GitHub thì tự git add/commit/push sau khi đã kiểm tra.
"""
import os, re, json, glob, sys, unicodedata

hsk_dir = "/Users/trangngo95/Desktop/HSK"


def read_file(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def get_sec(html, sec_id):
    m = re.search(r'<(?:div|section)[^>]*id="' + sec_id + r'"[^>]*>(.*?)(?=<(?:div|section)[^>]*id="sec-|<script|</body)', html, re.DOTALL)
    content = m.group(1).strip() if m else ""
    content = re.sub(r'<script[^>]*>.*?</script>', '', content, flags=re.DOTALL)
    return content


def safe_json(obj):
    return json.dumps(obj).replace("</", "<\\/")


def get_js_json(html, name):
    """Đọc `const|var|let NAME = <JSON>;` — trả về None nếu không có hoặc không phải JSON hợp lệ."""
    m = re.search(r"(?:const|var|let)\s+" + name + r"\s*=\s*([\[{].*?[\]}]);", html, re.DOTALL)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except json.JSONDecodeError as e:
        print(f"[WARNING] {name} không phải JSON hợp lệ: {e}")
        return None


def get_items(html):
    for name in ("items", "simData"):
        val = get_js_json(html, name)
        if val:
            return val
    found = re.findall(r"HanziWriter\.create\(\s*['\"]target-([^'\"]+)['\"]\s*,\s*['\"]([^'\"]+)['\"]", html)
    items, seen = [], set()
    for item_id, ch in found:
        if item_id not in seen:
            seen.add(item_id)
            items.append({"id": item_id, "char": ch})
    return items


def pinyin_key(py):
    s = unicodedata.normalize("NFD", py.lower().replace("ü", "v"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z]", "", s)


def strip_tags(s):
    return re.sub(r"<[^>]+>|🔊|▶", "", s).strip()


def namespace_text_audio(html, lesson_num):
    """playText('text1'…) / playText(1) / playAudio('text1') -> playText('L{n}_text1'…)."""
    pre = f"L{lesson_num}_"
    html = re.sub(r"(playText|playAudio)\(\s*(['\"])(text\d+)\2", lambda m: f"playText('{pre}{m.group(3)}'", html)
    html = re.sub(r"playText\(\s*(\d+)\s*\)", lambda m: f"playText('{pre}text{m.group(1)}')", html)
    return html


def fix_vocab_buttons(html, hz_to_key):
    html = re.sub(r"playAudio\(\s*(['\"])([^'\"]+)\1\s*\)", lambda m: f"playVocab('{m.group(2)}')", html)

    def speak(m):
        hz = m.group(2)
        key = hz_to_key.get(hz)
        return f"playVocab('{key}', '{hz}')" if key else m.group(0)
    return re.sub(r"speakText\(\s*(['\"])([^'\"]+)\1\s*\)", speak, html)


def column_map(vocab_sec):
    heads = [strip_tags(h).lower() for h in re.findall(r"<th[^>]*>(.*?)</th>", vocab_sec, re.DOTALL)]

    def find(*words, default):
        for i, h in enumerate(heads):
            if any(w in h for w in words):
                return i
        return default
    return {
        "hz": find("chữ hán", default=1),
        "py": find("pinyin", default=2),
        "hv": find("hán việt", default=3),
        "vi": find("nghĩa", default=5),
        "eg": find("ví dụ", default=6),
    }


def update_mobile_app(out_path=None):
    day_folders = sorted(glob.glob(os.path.join(hsk_dir, "HSK2/Day *")), key=lambda p: int(re.search(r'Day (\d+)', p).group(1)) if re.search(r'Day (\d+)', p) else 0)

    print(f"Found {len(day_folders)} lesson folders: {[os.path.basename(p) for p in day_folders]}")

    all_vocab_audio = {}
    all_text_audio = {}
    all_items_dict = {}
    flashcards_data = []
    lesson_content = {}
    report = []

    for folder in day_folders:
        folder_name = os.path.basename(folder)
        match_day = re.search(r'Day (\d+)', folder_name)
        if not match_day:
            continue
        lesson_num = int(match_day.group(1))

        html_files = glob.glob(os.path.join(folder, "*_Mo_Phong_Viet.html")) or glob.glob(os.path.join(folder, "*_Tu_Hoc.html"))
        if not html_files:
            continue
        html_content = read_file(html_files[0])

        title_m = re.search(r'<title>(.*?)</title>', html_content)
        raw_title = title_m.group(1) if title_m else f"HSK 2 - Bài {lesson_num}"
        clean_title = re.sub(r'\(Có Mô Phỏng Nét Viết\)|HSK\s*2\s*-\s*Bài\s*\d+:\s*', '', raw_title).strip()

        v_dict = get_js_json(html_content, "VOCAB_AUDIO") or {}
        t_dict = get_js_json(html_content, "TEXT_AUDIO") or {}
        all_vocab_audio.update(v_dict)
        all_text_audio.update({f"L{lesson_num}_{k}": v for k, v in t_dict.items()})

        items_list = get_items(html_content)
        all_items_dict[lesson_num] = items_list

        vocab_sec = get_sec(html_content, "sec-vocab")
        cols = column_map(vocab_sec)

        # chữ Hán -> khoá audio (khớp pinyin không dấu với khoá trong VOCAB_AUDIO)
        hz_to_key = {}
        rows = re.findall(r'<tr[^>]*>(.*?)</tr>', vocab_sec, re.DOTALL)
        parsed_rows = []
        for row in rows:
            tds = re.findall(r'<td[^>]*>(.*?)</td>', row, re.DOTALL)
            if len(tds) <= max(cols["hz"], cols["py"], cols["vi"]):
                continue
            hz = strip_tags(tds[cols["hz"]])
            py = strip_tags(tds[cols["py"]])
            if not hz or not py or hz == "Chữ Hán":
                continue
            key_m = re.search(r"(?:playVocab|playAudio)\(['\"]([^'\"]+)['\"]", tds[0])
            key = key_m.group(1) if key_m else None
            if not key and pinyin_key(py) in v_dict:
                key = pinyin_key(py)
            if key:
                hz_to_key[hz] = key
            parsed_rows.append((tds, hz, py, key))

        for tds, hz, py, key in parsed_rows:
            flashcards_data.append({
                "hz": hz,
                "py": py,
                "hv": strip_tags(tds[cols["hv"]]) if len(tds) > cols["hv"] else "",
                "vi": strip_tags(tds[cols["vi"]]),
                "eg": strip_tags(tds[cols["eg"]]) if len(tds) > cols["eg"] else "",
                "key": key or hz,
                "lesson": lesson_num,
            })

        def clean(sec):
            return fix_vocab_buttons(namespace_text_audio(sec, lesson_num), hz_to_key)

        sim_sec = get_sec(html_content, "sec-sim")
        writing_sec = get_sec(html_content, "sec-writing")
        full_writing = (sim_sec + "\n" + writing_sec) if sim_sec else writing_sec

        lesson_content[lesson_num] = {
            "title": f"第{lesson_num}课 {clean_title}",
            "desc": f"Bài học số {lesson_num}",
            "vocab": clean(vocab_sec),
            "writing": clean(full_writing),
            "grammar": clean(get_sec(html_content, "sec-grammar")),
            "text": clean(get_sec(html_content, "sec-text")),
            "practice": clean(get_sec(html_content, "sec-practice")),
        }

        with_audio = sum(1 for _, _, _, k in parsed_rows if k and k in v_dict)
        report.append(f"  Bài {lesson_num}: {len(items_list)} chữ luyện viết, {with_audio}/{len(parsed_rows)} từ có audio, {len(t_dict)} audio bài khóa")

    app_path = os.path.join(hsk_dir, "HSK2_Mobile_App.html")
    html_template = read_file(app_path)

    def replace_js_var(code, var_name, new_val_json):
        marker = f"const {var_name} = "
        idx = code.find(marker)
        if idx != -1:
            end_idx = code.find(";\n", idx)
            if end_idx != -1:
                return code[:idx] + marker + new_val_json + code[end_idx:]
        print(f"[WARNING] Không tìm thấy biến {var_name} trong app")
        return code

    html_template = replace_js_var(html_template, "VOCAB_AUDIO", safe_json(all_vocab_audio))
    html_template = replace_js_var(html_template, "TEXT_AUDIO", safe_json(all_text_audio))
    html_template = replace_js_var(html_template, "FLASHCARDS", safe_json(flashcards_data))
    html_template = replace_js_var(html_template, "LESSON_ITEMS", safe_json(all_items_dict))
    html_template = replace_js_var(html_template, "LESSON_CONTENT", safe_json(lesson_content))

    pills_html = ""
    for l_num in sorted(lesson_content.keys()):
        active_class = "font-bold bg-white text-blue-950 shadow-sm" if l_num == 1 else "font-medium bg-slate-800/70 text-slate-300 hover:bg-slate-800"
        pills_html += f'''<button onclick="selectLesson({l_num})" id="btn-lesson-{l_num}" class="lesson-pill px-3.5 py-1.5 rounded-xl {active_class} whitespace-nowrap transition">Bài {l_num}</button>\n'''

    marker_pills_start = '<div class="flex items-center gap-1.5 overflow-x-auto pt-1 pb-0.5 scrollbar-none text-xs">'
    m_idx = html_template.find(marker_pills_start)
    if m_idx != -1:
        m_end = html_template.find('</div>', m_idx)
        if m_end != -1:
            html_template = html_template[:m_idx + len(marker_pills_start)] + "\n" + pills_html + html_template[m_end:]

    if out_path:
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(html_template)
        print(f"[TEST] Đã ghi bản chạy thử: {out_path} (không đụng app thật, iCloud, GitHub)")
    else:
        with open(app_path, "w", encoding="utf-8") as f:
            f.write(html_template)
        icloud_path = "/Users/trangngo95/Library/Mobile Documents/com~apple~CloudDocs/HSK2_Mobile_App.html"
        try:
            with open(icloud_path, "w", encoding="utf-8") as f:
                f.write(html_template)
            print("[SUCCESS] Synced Mobile App to iCloud Drive for iPhone access!")
        except Exception as e:
            print(f"[WARNING] iCloud sync failed: {e}")
        print("[INFO] Không tự git push. Kiểm tra xong thì tự: git add HSK2_Mobile_App.html && git commit && git push")

    print("\n".join(report))
    print(f"[SUCCESS] Updated App with {len(lesson_content)} lessons and {len(flashcards_data)} flashcards!")


if __name__ == "__main__":
    out = None
    if "--out" in sys.argv:
        out = sys.argv[sys.argv.index("--out") + 1]
    update_mobile_app(out)
