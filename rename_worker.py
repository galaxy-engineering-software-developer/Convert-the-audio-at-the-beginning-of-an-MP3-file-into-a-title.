# -*- coding: utf-8 -*-
"""
rename_worker.py - MP3冒頭音声リネーム ワーカー

GUI (MP3音声リネーム.exe) から呼び出される処理本体。
元の rename_mp3.py の挙動をそのまま引き継ぐ:
  - 各MP3の冒頭30秒を faster-whisper (small / CPU / int8 / 日本語 / VAD) で文字起こし
  - 発話テキストを Windows ファイル名に使える形に整形 (最大120文字)
  - 出力フォルダへその名前でコピー (既定) または移動。同名は _1, _2 連番
  - 日本語の発話が無いファイルはスキップ

進捗は機械可読な行で stdout に出す (1行ごとに flush):
  TOTAL <N>
  FILE <n>/<N> <name>
  DONE <old_name> => <new_name>
  SKIP <name> <reason>
  ERROR <name> <message>
  FATAL <message>          (モデル読込失敗など、処理を続けられない場合)
  ALLDONE <done> <skip> <error>

モデルはこのスクリプトと同じフォルダの models フォルダに置く (HF_HOME をそこへ向ける)
ので、実行時にインターネットは不要。
"""

import argparse
import os
import re
import shutil
import sys

# --- モデルの置き場所を先に決める (faster_whisper import 前に HF_HOME を設定) ---
APP_DIR = os.path.dirname(os.path.abspath(__file__))


def setup_model_env(models_dir):
    os.environ["HF_HOME"] = models_dir
    # 進捗バー等のノイズを抑える
    os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")


# ===== 元スクリプトの設定 (挙動を変えない) =====
DEVICE = "cpu"
COMPUTE_TYPE = "int8"
MAX_TITLE_LEN = 120
CHECK_SECONDS = 30


def sanitize_filename(text: str) -> str:
    """Windowsのファイル名に使えない文字を除去・整形する (元スクリプトと同一)"""
    text = re.sub(r'[\\/:*?"<>|\r\n\t]', '', text)
    text = text.strip("  。、！？!?")
    return text[:MAX_TITLE_LEN]


def get_unique_path(directory: str, base_name: str, ext: str) -> str:
    """出力先に同名ファイルがある場合は _1, _2 と連番をつける (元スクリプトと同一)"""
    candidate = os.path.join(directory, f"{base_name}{ext}")
    counter = 1
    while os.path.exists(candidate):
        candidate = os.path.join(directory, f"{base_name}_{counter}{ext}")
        counter += 1
    return candidate


def emit(line: str):
    print(line, flush=True)


def main():
    parser = argparse.ArgumentParser(description="MP3冒頭音声リネーム ワーカー")
    parser.add_argument("--input", dest="input_dir", default=None,
                        help="入力フォルダ (この中のMP3を処理)")
    parser.add_argument("--files", nargs="*", default=None,
                        help="処理するMP3ファイルの明示リスト")
    parser.add_argument("--output", dest="output_dir", required=True,
                        help="出力フォルダ")
    parser.add_argument("--model", default="small",
                        choices=["base", "small", "medium"],
                        help="Whisperモデル (既定: small)")
    parser.add_argument("--move", action="store_true",
                        help="指定時は移動、省略時はコピー (元ファイルを残す)")
    parser.add_argument("--models-dir", default=None,
                        help="モデル置き場 (既定: アプリフォルダの models)")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    models_dir = args.models_dir or os.path.join(APP_DIR, "models")
    setup_model_env(models_dir)

    # --- 対象ファイル一覧 ---
    targets = []  # (src_path, display_name)
    if args.files:
        for f in args.files:
            if os.path.isfile(f):
                targets.append((f, os.path.basename(f)))
    elif args.input_dir:
        os.makedirs(args.input_dir, exist_ok=True)
        for f in sorted(os.listdir(args.input_dir)):
            p = os.path.join(args.input_dir, f)
            if os.path.isfile(p) and f.lower().endswith(".mp3"):
                targets.append((p, f))
    else:
        emit("FATAL 入力フォルダもファイルも指定されていません")
        return 2

    os.makedirs(args.output_dir, exist_ok=True)

    total = len(targets)
    emit(f"TOTAL {total}")
    if total == 0:
        emit("ALLDONE 0 0 0")
        return 0

    # --- モデル読み込み ---
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel(args.model, device=DEVICE, compute_type=COMPUTE_TYPE)
    except Exception as e:
        emit(f"FATAL モデルの読み込みに失敗しました: {e}")
        return 2

    done = skip = error = 0
    for idx, (src_path, filename) in enumerate(targets, 1):
        emit(f"FILE {idx}/{total} {filename}")
        try:
            segments, _ = model.transcribe(
                src_path,
                language="ja",
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500)
            )

            spoken_text = ""
            for segment in segments:
                if segment.start > CHECK_SECONDS:
                    break
                spoken_text += segment.text
                if len(spoken_text) >= MAX_TITLE_LEN:
                    break

            title = sanitize_filename(spoken_text)

            if not title:
                skip += 1
                emit(f"SKIP {filename} 日本語の発話が検出されませんでした")
                continue

            dst_path = get_unique_path(args.output_dir, title, ".mp3")

            if args.move:
                shutil.move(src_path, dst_path)
            else:
                shutil.copy2(src_path, dst_path)

            done += 1
            emit(f"DONE {filename} => {os.path.basename(dst_path)}")

        except Exception as e:
            error += 1
            msg = str(e).replace("\r", " ").replace("\n", " ")
            emit(f"ERROR {filename} {msg}")

    emit(f"ALLDONE {done} {skip} {error}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
