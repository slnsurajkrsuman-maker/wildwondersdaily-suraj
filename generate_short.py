"""Wildlife & Animal Science YouTube Shorts generator (1080x1920, 30fps) for @WildWondersDaily_Suraj."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import wildwonders_engine as E


def _build_beats(cfg: dict) -> list[dict]:
    p1 = cfg.get("p1_imgs", ["wwd_mountain_ibex.jpg", "wwd_snow_leopard.jpg", "wwd_arctic_polar.jpg"])
    p2 = cfg.get("p2_imgs", ["wwd_ocean_deep.jpg", "wwd_mountain_ibex.jpg"])
    cta_img = cfg.get("cta_img", "host_suraj.jpg")

    beat_specs = [
        ("hook", p1[0], "emerald", cfg.get("hook_pill", "WILD WONDER"), "sub_boom", "+4%"),
        ("setup", p1[1 % len(p1)], "amber", cfg.get("setup_pill", "NATURE'S SECRET"), "scan_pulse", "+2%"),
        ("escalate", p1[2 % len(p1)], "emerald", cfg.get("escalate_pill", "HOW IT WORKS"), "riser", "+3%"),
        ("panic", p2[0], "crimson", cfg.get("panic_pill", "EXTREME SURVIVAL"), "whoosh", "+4%"),
        ("twist", p2[1 % len(p2)], "gold", cfg.get("twist_kicker", "THE WILD FACT"), "hit", "+2%"),
        ("cta", cta_img, "emerald", cfg.get("cta_kicker", "COMMENT YOUR FAVORITE"), "scan_pulse", "+0%"),
    ]
    beats: list[dict] = []
    for key, img, grade, pill, sfx, rate in beat_specs:
        b = dict(cfg["beats"][key])
        b.setdefault("img", img)
        b.setdefault("grade", grade)
        b.setdefault("pill", pill)
        b.setdefault("sfx", sfx)
        b.setdefault("rate", rate)
        b["beat_key"] = key
        beats.append(b)
    return beats


def _render_beat(proj: str, seg: dict, total_segs: int, cfg: dict, danger: set[str], clue: set[str], cta: set[str]) -> str:
    idx, b, dur, n_frames = seg["idx"], seg["cfg"], seg["dur"], seg["n_frames"]
    out_seg_rel = f"assets/segs/seg_{idx:02d}.mp4"
    ass_rel = f"assets/seg_{idx:02d}.ass"

    E.write_segment_ass(
        os.path.join(proj, ass_rel), seg["words"], dur,
        play_res_x=1080, play_res_y=1920, font_size=62, margin_lr=72, margin_v=430,
        max_words=4, max_chars=24, danger=danger, clue=clue, cta=cta, lang=cfg.get("lang", "en"),
    )

    plate_rel = f"assets/plates/1440x2560_{b.get('grade', 'emerald')}_{b['img']}"
    D = f"{dur:.6f}"
    m_mode = idx % 4
    if m_mode == 0:
        crop = f"crop=1080:1920:'(iw-1080)*(0.15+0.70*(t/{D}))':'(ih-1920)*(0.45+0.08*sin(t*0.5))'"
    elif m_mode == 1:
        crop = f"crop=1080:1920:'(iw-1080)*(0.85-0.70*(t/{D}))':'(ih-1920)*(0.52-0.08*sin(t*0.45))'"
    elif m_mode == 2:
        crop = f"crop=1080:1920:'(iw-1080)*(0.30+0.40*(t/{D}))':'(ih-1920)*(0.75-0.50*(t/{D}))'"
    else:
        crop = f"crop=1080:1920:'(iw-1080)*(0.50+0.32*sin(t*0.45))':'(ih-1920)*(0.26+0.48*(t/{D}))'"

    host_badge = E.esc_dt(cfg.get("host_badge", "SURAJ • WILD WONDERS DAILY"))
    top_pill = E.esc_dt(b.get("pill", "WILD WONDER"))
    bar_w = max(24, int(1080 * (idx + 1) / float(total_segs)))

    filters = [
        "format=yuv420p", crop,
        "drawbox=x=0:y=0:w=1080:h=360:color=0x040812@0.56:t=fill",
        "drawbox=x=0:y=1360:w=1080:h=560:color=0x040812@0.68:t=fill",
        "drawbox=x=180:y=136:w=720:h=68:color=0x060b14@0.88:t=fill",
        "drawbox=x=180:y=136:w=720:h=68:color=0x22c55e@0.75:t=2",
        f"drawtext=fontfile=assets/fonts/FreeSansBold.ttf:expansion=none:text='{host_badge}':x=276:y=156:fontsize=25:fontcolor=0xE2E8F0",
        "drawbox=x=90:y=236:w=900:h=82:color=0x08131d@0.88:t=fill",
        "drawbox=x=90:y=236:w=10:h=82:color=0xf5b700@0.95:t=fill",
        f"drawtext=fontfile=assets/fonts/FreeSansBold.ttf:expansion=none:text='{top_pill}':x=(w-text_w)/2:y=260:fontsize=34:fontcolor=0xFDE68A",
        "drawbox=x=0:y=1906:w=1080:h=14:color=0x0f172a@0.90:t=fill",
        f"drawbox=x=0:y=1906:w={bar_w}:h=14:color=0x22c55e@0.95:t=fill",
    ]
    if b.get("beat_key") == "twist":
        tw_main = E.esc_dt(cfg.get("twist_main", "NATURE'S DESIGN"))
        filters.extend([
            "drawbox=x=80:y=420:w=920:h=136:color=0x091a12@0.90:t=fill",
            "drawbox=x=80:y=420:w=920:h=6:color=0x22c55e@0.95:t=fill",
            f"drawtext=fontfile=assets/fonts/FreeSansBold.ttf:expansion=none:text='{tw_main}':x=(w-text_w)/2:y=468:fontsize=42:fontcolor=0xFFFFFF",
        ])
    elif b.get("beat_key") == "cta":
        cta_main = E.esc_dt(cfg.get("cta_main", "Subscribe to @WildWondersDaily_Suraj"))
        filters.extend([
            "drawbox=x=80:y=1620:w=920:h=120:color=0x091628@0.92:t=fill",
            "drawbox=x=80:y=1620:w=920:h=5:color=0xf5b700@0.95:t=fill",
            f"drawtext=fontfile=assets/fonts/FreeSansBold.ttf:expansion=none:text='{cta_main}':x=(w-text_w)/2:y=1662:fontsize=30:fontcolor=0xFDE68A",
        ])

    ass_filter = f"ass={ass_rel}" if cfg.get("lang", "en") == "hi" else f"ass={ass_rel}:fontsdir=assets/fonts"
    filters.append(ass_filter)
    vf_body = ",".join(filters)

    logo_badge = "assets/host_logo_54.jpg"
    has_logo = os.path.exists(os.path.join(proj, logo_badge))
    cmd = ["ffmpeg", "-y", "-v", "error", "-loop", "1", "-framerate", str(E.FPS), "-t", f"{dur:.6f}", "-i", plate_rel]
    if has_logo:
        cmd.extend(["-i", logo_badge, "-filter_complex", f"[0:v]{vf_body}[base];[base][1:v]overlay=x=196:y=143[outv]", "-map", "[outv]"])
    else:
        cmd.extend(["-vf", vf_body])

    cmd.extend(["-frames:v", str(n_frames), "-threads", "2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(E.FPS), out_seg_rel])
    subprocess.run(cmd, cwd=proj, check=True)
    return out_seg_rel


async def run_pipeline(cfg_path: str, out_dir: str, offline: bool = False) -> tuple[str, str]:
    cfg = json.load(open(cfg_path, encoding="utf-8"))
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)
    proj = os.path.join(out_dir, "short_build")
    os.makedirs(os.path.join(proj, "assets", "segs"), exist_ok=True)

    E.copy_shared_assets(proj, cfg.get("scenes_dir", "wildwonders_scenes"))
    beats = _build_beats(cfg)
    total, timeline, master_wav = await E.build_audio_and_timeline(proj, beats, voice=cfg.get("voice", E.DEFAULT_VOICE), seed=int(cfg.get("seed", 1)), offline=offline)

    logo_src = os.path.join(proj, "assets", "scenes", cfg.get("logo_img", "channel_logo.jpg"))
    logo_badge_abs = os.path.join(proj, "assets", "host_logo_54.jpg")
    if os.path.exists(logo_src):
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", logo_src, "-vf", "scale=54:54:force_original_aspect_ratio=increase,crop=54:54", "-frames:v", "1", "-q:v", "2", logo_badge_abs], check=True)

    for b in beats:
        E.bake_plate(proj, b["img"], b.get("grade", "emerald"), 1440, 2560)

    danger = {w.lower() for w in cfg.get("danger_words", [])}
    clue = {w.lower() for w in cfg.get("clue_words", [])}
    cta = {"comment", "subscribe", "wildwonders", "below"}
    cta.update(w.lower() for w in cfg.get("cta_words", []))

    with ThreadPoolExecutor(max_workers=min(3, max(1, os.cpu_count() or 2))) as pool:
        seg_paths = [f.result() for f in [pool.submit(_render_beat, proj, seg, len(timeline), cfg, danger, clue, cta) for seg in timeline]]

    vid_list = os.path.join(proj, "assets", "segs", "concat_vid.txt")
    with open(vid_list, "w", encoding="utf-8", newline="\n") as f:
        for p in seg_paths:
            f.write(f"file '{os.path.abspath(os.path.join(proj, p))}'\n")

    merged_vid = os.path.join(proj, "assets", "merged_video.mp4")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", vid_list, "-c", "copy", merged_vid], check=True)

    out_mp4 = os.path.abspath(os.path.join(out_dir, "short.mp4"))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", merged_vid, "-i", master_wav, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", "-shortest", out_mp4], check=True)

    meta_json = os.path.abspath(os.path.join(out_dir, "resolved_metadata.json"))
    json.dump({"title": cfg["yt_title"], "description": cfg["yt_description"], "tags": cfg.get("yt_tags", []), "category_id": str(cfg.get("category_id", "15")), "lang": cfg.get("lang", "en"), "duration_sec": round(total, 2), "video_path": out_mp4}, open(meta_json, "w", encoding="utf-8"), ensure_ascii=False, indent=2)

    meta_md = os.path.abspath(os.path.join(out_dir, "youtube_upload_pack.md"))
    with open(meta_md, "w", encoding="utf-8") as f:
        f.write(f"# YouTube Shorts Upload Pack (@WildWondersDaily_Suraj)\n\n- **Video File:** `{out_mp4}` ({total:.1f}s, 1080x1920, 30 fps)\n- **Category:** Pets & Animals (`{cfg.get('category_id', '15')}`)\n- **Language:** `{cfg.get('lang', 'en')}`\n- **Title:** {cfg['yt_title']}\n- **Tags:** {', '.join(cfg.get('yt_tags', []))}\n\n## Description\n{cfg['yt_description']}\n")
    print(f"RENDER_DONE={out_mp4}")
    return out_mp4, meta_json


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--offline-audio", action="store_true")
    args = ap.parse_args()
    asyncio.run(run_pipeline(args.config, args.out_dir, offline=args.offline_audio))
