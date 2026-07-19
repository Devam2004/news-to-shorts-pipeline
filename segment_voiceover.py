"""
Content Agent, Part 2 (rebuilt): Per-segment voiceover generation.

Instead of generating one audio file for the whole script, this
generates one audio file PER SEGMENT, and captures each segment's
real spoken duration. These per-segment durations are what let us
trim each segment's paired visual clip to the exact right length
later, so visuals change in sync with the narration.
"""

import asyncio
import os
import edge_tts
from mutagen.mp3 import MP3

VOICE = "en-US-GuyNeural"
AUDIO_OUTPUT_DIR = "segment_audio"


async def _generate_one(script_text, output_path, voice):
    communicate = edge_tts.Communicate(script_text, voice)
    await communicate.save(output_path)


def get_audio_duration_seconds(mp3_path):
    audio = MP3(mp3_path)
    return audio.info.length


def generate_segment_audio(segments, voice=VOICE, output_dir=AUDIO_OUTPUT_DIR):
    """
    Takes the list of segment dicts (from script_generator.py) and
    generates one mp3 per segment. Returns the same list of segments,
    with 'audio_path' and 'duration_seconds' added to each.
    """
    os.makedirs(output_dir, exist_ok=True)

    for seg in segments:
        seg_num = seg["segment_number"]
        output_path = os.path.join(output_dir, f"segment_{seg_num}.mp3")

        asyncio.run(_generate_one(seg["narration"], output_path, voice))
        duration = get_audio_duration_seconds(output_path)

        seg["audio_path"] = output_path
        seg["duration_seconds"] = duration

    return segments


if __name__ == "__main__":
    test_segments = [
        {
            "segment_number": 1,
            "narration": "Imagine your photos, without your permission, powering new AI. Meta just dropped Muse Image.",
            "visual_search_term": "Person scrolling phone",
        },
        {
            "segment_number": 2,
            "narration": "This new AI generator lets users create and remix images with impressive speed and detail.",
            "visual_search_term": "AI digital art",
        },
        {
            "segment_number": 3,
            "narration": "But some users are worried their personal photos were used to train the model without clear consent.",
            "visual_search_term": "Data privacy warning",
        },
        {
            "segment_number": 4,
            "narration": "CNET even tested it, deepfaking a friend's Instagram, highlighting its powerful manipulation capabilities.",
            "visual_search_term": "Social media feed",
        },
        {
            "segment_number": 5,
            "narration": "It raises serious questions about consent and the potential misuse of your online images. Something to consider.",
            "visual_search_term": "Thinking person",
        },
    ]

    print("Generating per-segment voiceovers...\n")
    result_segments = generate_segment_audio(test_segments)

    total_duration = 0
    for seg in result_segments:
        print(f"Segment {seg['segment_number']}: {seg['duration_seconds']:.2f}s -- {seg['audio_path']}")
        total_duration += seg["duration_seconds"]

    print(f"\nTotal combined duration: {total_duration:.2f} seconds")