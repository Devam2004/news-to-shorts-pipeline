"""
Content Agent, Part 3 + 4: Clip fetching, trimming, and final assembly.

Takes segments (already containing narration, visual_search_term,
audio_path, and duration_seconds from segment_voiceover.py) and:

  1. Searches Pexels for an HD clip matching each segment's visual term
  2. Downloads the clip
  3. Resizes/crops it to 1080x1920 (vertical short format)
  4. Trims (or loops, if too short) the clip to match that segment's
     exact audio duration
  5. Attaches that segment's voiceover audio to the trimmed clip
  6. Concatenates all 5 segment clips into one final video

Output: a single mp4 file, ready to review before posting.

NOTE: written for moviepy 2.x, which removed the moviepy.editor
submodule and renamed several methods (resize->resized, crop->cropped,
subclip->subclipped, set_audio->with_audio, fx->with_effects).
"""

import os
import requests

from moviepy import (
    VideoFileClip,
    AudioFileClip,
    concatenate_videoclips,
    vfx,
)

PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY")
if not PEXELS_API_KEY:
    raise RuntimeError("PEXELS_API_KEY not found in environment variables.")

PEXELS_VIDEO_SEARCH_URL = "https://api.pexels.com/videos/search"

MIN_WIDTH = 1080
CANDIDATES_TO_CHECK = 5

TARGET_WIDTH = 1080
TARGET_HEIGHT = 1920

RAW_CLIPS_DIR = "raw_clips"
TRIMMED_CLIPS_DIR = "trimmed_clips"
FINAL_OUTPUT_PATH = "final_short.mp4"


def pick_best_video_file(video_files):
    hd_files = [f for f in video_files if f.get("width", 0) >= MIN_WIDTH]
    if not hd_files:
        return None
    hd_files.sort(key=lambda f: abs(f.get("width", 0) - MIN_WIDTH))
    return hd_files[0]


def search_pexels_video(query, per_page=CANDIDATES_TO_CHECK):
    headers = {"Authorization": PEXELS_API_KEY}
    params = {"query": query, "per_page": per_page, "orientation": "portrait"}

    response = requests.get(PEXELS_VIDEO_SEARCH_URL, headers=headers, params=params, timeout=10)
    if response.status_code != 200:
        print(f"[error] Pexels search failed for '{query}': {response.status_code}")
        return None

    data = response.json()
    for video in data.get("videos", []):
        best_file = pick_best_video_file(video.get("video_files", []))
        if best_file:
            return best_file["link"]

    print(f"[warning] No HD result found for '{query}'.")
    return None


def download_clip(url, output_path):
    response = requests.get(url, stream=True, timeout=30)
    if response.status_code != 200:
        print(f"[error] Failed to download clip: {response.status_code}")
        return False

    with open(output_path, "wb") as f:
        for chunk in response.iter_content(chunk_size=8192):
            f.write(chunk)
    return True


def fit_to_vertical(clip, target_width=TARGET_WIDTH, target_height=TARGET_HEIGHT):
    clip_ratio = clip.w / clip.h
    target_ratio = target_width / target_height

    if clip_ratio > target_ratio:
        resized = clip.resized(height=target_height)
    else:
        resized = clip.resized(width=target_width)

    return resized.cropped(
        x_center=resized.w / 2,
        y_center=resized.h / 2,
        width=target_width,
        height=target_height,
    )


def fit_to_duration(clip, target_duration):
    if clip.duration >= target_duration:
        return clip.subclipped(0, target_duration)
    else:
        return clip.with_effects([vfx.Loop(duration=target_duration)])


def assemble_video(segments, output_path=FINAL_OUTPUT_PATH):
    os.makedirs(RAW_CLIPS_DIR, exist_ok=True)
    os.makedirs(TRIMMED_CLIPS_DIR, exist_ok=True)

    final_clips = []

    for seg in segments:
        seg_num = seg["segment_number"]
        print(f"\n--- Processing segment {seg_num} ---")

        print(f"Searching Pexels for: '{seg['visual_search_term']}'")
        video_url = search_pexels_video(seg["visual_search_term"])

        if not video_url:
            print(f"[error] No clip found for segment {seg_num}, skipping video assembly.")
            return None

        raw_path = os.path.join(RAW_CLIPS_DIR, f"raw_{seg_num}.mp4")
        print(f"Downloading clip...")
        if not download_clip(video_url, raw_path):
            print(f"[error] Download failed for segment {seg_num}.")
            return None

        raw_clip = VideoFileClip(raw_path)
        vertical_clip = fit_to_vertical(raw_clip)
        matched_clip = fit_to_duration(vertical_clip, seg["duration_seconds"])

        segment_audio = AudioFileClip(seg["audio_path"])
        matched_clip = matched_clip.with_audio(segment_audio)

        final_clips.append(matched_clip)
        print(f"Segment {seg_num} ready: {matched_clip.duration:.2f}s")

    print("\n--- Concatenating final video ---")
    final_video = concatenate_videoclips(final_clips, method="compose")
    final_video.write_videofile(output_path, fps=30, codec="libx264", audio_codec="aac")

    print(f"\nFinal video saved to: {output_path}")
    return output_path


if __name__ == "__main__":
    from script_generator import generate_segmented_script
    from segment_voiceover import generate_segment_audio

    test_story = {
        "techcrunch_title": "Meta just launched a new AI generator, Muse Image, and users are already pushing back over use of their photos",
        "techcrunch_summary": (
            "Meta has rolled out a new AI image generation tool called Muse Image. "
            "The tool allows users to generate and remix images, but some users have "
            "raised concerns about their personal photos being used to train or "
            "power the underlying model without clear consent."
        ),
        "cnet_title": "Meta Has a New AI Image Tool, and I Already Used It to Deepfake My Friend's Instagram",
        "cnet_summary": (
            "CNET tested Meta's new Muse Image tool and found it capable of generating "
            "convincing manipulated images based on existing social media photos, "
            "raising questions about consent and misuse."
        ),
        "has_discrepancy": False,
        "discrepancy_note": "",
    }

    print("Generating segmented script...")
    segments = generate_segmented_script(test_story)

    print("Generating per-segment voiceovers...")
    segments = generate_segment_audio(segments)

    print("Assembling final video...")
    assemble_video(segments)