import glob, os, re, subprocess

files = sorted(glob.glob("assets/audio/music/*.mp3"))
items = ["    {'name': 'Без музики (тиша)', 'file': ''}"]

print("\n=== ПЕРЕЙМЕНУВАННЯ МЕЛОДІЙ ДЛЯ ДИХАННЯ ===")
print("Зараз буде грати кожен трек. Введіть назву українською і натисніть Enter.\n")

for idx, fpath in enumerate(files, 1):
    fname = os.path.basename(fpath)
    proc = subprocess.Popen(
        ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-ss", "15", fpath],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    try:
        user_name = input(f"[{idx}/{len(files)}] Файл {fname} -> Введіть назву: ").strip()
    finally:
        proc.terminate()
        proc.wait()

    if not user_name:
        user_name = f"Мелодія №{idx}"
    clean_title = user_name.replace("'", "’")
    items.append(f"    {{'name': '{idx}. {clean_title}', 'file': 'audio/music/{fname}'}}")

with open("lib/breathing_screen.dart", "r", encoding="utf-8") as f:
    code = f.read()

pattern = re.compile(r"final List<Map<String, String>> _musicTracks = \[.*?\];", re.DOTALL)
new_block = "final List<Map<String, String>> _musicTracks = [\n" + ",\n".join(items) + "\n  ];"
code, count = pattern.subn(new_block, code)

if count == 1:
    with open("lib/breathing_screen.dart", "w", encoding="utf-8") as f:
        f.write(code)
    print("\nУсі ваші українські назви успішно збережено в додаток!")
