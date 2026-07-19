"""
Content Agent, Part 2: Voiceover generation.

Takes the script text generated in Part 1 and converts it to speech
using edge-tts (free, wraps Microsoft Edge's neural voices, no API
key needed). Saves an mp3 file and reports the actual audio duration,
so we can compare real spoken length against our estimated word count.
"""

import asyncio
import edge_tts
from mutagen.mp3 import MP3

VOICE = "en-US-GuyNeural"

OUTPUT_PATH = "voiceover_test.mp3"


async def generate_voiceover(script_text, output_path=OUTPUT_PATH, voice=VOICE):
    communicate = edge_tts.Communicate(script_text, voice)
    await communicate.save(output_path)


def get_audio_duration_seconds(mp3_path):
    audio = MP3(mp3_path)
    return audio.info.length


def create_voiceover(script_text, output_path=OUTPUT_PATH, voice=VOICE):
    asyncio.run(generate_voiceover(script_text, output_path, voice))
    duration = get_audio_duration_seconds(output_path)
    return duration


if __name__ == "__main__":
    test_script = (
        "Imagine an AI that can remix your social media photos without clear "
        "permission. That's the controversy swirling around Meta's new Muse "
        "Image tool. This AI generator lets users create and manipulate images, "
        "but many are pushing back. Concerns are mounting that personal photos "
        "are being used to train the underlying model without consent. One "
        "test even saw it deepfake a friend's Instagram! It's raising serious "
        "questions about privacy and how our digital content fuels powerful AI."
    )

    print("Generating voiceover...")
    duration = create_voiceover(test_script)

    word_count = len(test_script.split())
    words_per_second = word_count / duration

    print(f"\nSaved to: {OUTPUT_PATH}")
    print(f"Word count: {word_count}")
    print(f"Actual duration: {duration:.2f} seconds")
    print(f"Actual words/second: {words_per_second:.2f}")
    print(f"(Our estimate was 2.5 words/second)")