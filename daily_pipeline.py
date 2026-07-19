"""
Full daily pipeline: runs Steps 1-4 (fetch, match, HN check, score),
sends each resulting story to Telegram for approval (Checkpoint 1),
then for each approved story: generates a segmented script, per-segment
voiceover, sources matching visuals, assembles the final video, sends
it to Telegram for final approval (Checkpoint 2), and if approved,
publishes it to YouTube as a Short.
"""

import time

from news_pipeline import run_pipeline
from telegram_notify import send_story_message, send_plain_message
from telegram_wait import wait_for_decision
from script_generator import generate_segmented_script
from segment_voiceover import generate_segment_audio
from video_assembler import assemble_video
from video_approval import get_video_approval
from youtube_upload import upload_short


def build_youtube_metadata(story, segments):
    """Build a title, description, and tags for the YouTube upload
    from the approved story and its generated script segments."""
    title = story["techcrunch_title"]
    if len(title) > 90:
        title = title[:87] + "..."

    hook = segments[0]["narration"] if segments else ""
    description = f"{hook}\n\nSource: {story['techcrunch_link']}\nSource: {story['cnet_link']}"

    tags = ["tech news", "technology", "AI"]

    return title, description, tags


def process_approved_story(story, story_index):
    """
    Takes one Checkpoint-1-approved story through the full Content
    Agent pipeline, sends it for Checkpoint 2 approval, and if
    approved, uploads it to YouTube.
    Returns the YouTube URL if published, None otherwise.
    """
    print(f"\n=== Generating content for: {story['techcrunch_title']} ===")

    print("Generating segmented script...")
    segments = generate_segmented_script(story)
    if not segments:
        print("[error] Script generation failed, skipping this story.")
        return None

    print("Generating per-segment voiceovers...")
    segments = generate_segment_audio(segments)

    print("Assembling final video...")
    output_path = f"final_short_{story_index}.mp4"
    result_path = assemble_video(segments, output_path=output_path)

    if not result_path:
        print("[error] Video assembly failed, skipping this story.")
        return None

    print("Sending video for Checkpoint 2 approval...")
    video_id = f"vid_{int(time.time())}_{story_index}"
    decision = get_video_approval(result_path, story["techcrunch_title"], video_id)

    if decision != "approve":
        print(f"Video for story #{story_index} REJECTED. Not publishing.")
        return None

    print(f"Video for story #{story_index} APPROVED. Publishing to YouTube...")
    title, description, tags = build_youtube_metadata(story, segments)

    try:
        video_url = upload_short(result_path, title, description, tags)
        return video_url
    except Exception as e:
        print(f"[error] YouTube upload failed: {e}")
        return None


def main():
    qualifying_top, fallback_top = run_pipeline()

    if qualifying_top:
        stories_to_show = qualifying_top
        below_threshold = False
    elif fallback_top:
        stories_to_show = fallback_top
        below_threshold = True
    else:
        print("No matched stories today.")
        send_plain_message("No matched stories found today across TechCrunch and CNET.")
        return

    if below_threshold:
        send_plain_message(
            "No stories cleared the 0.7 threshold today. "
            "Here are the closest near-misses, if you want to approve one anyway:"
        )

    approved_stories = []

    for rank, story in enumerate(stories_to_show, start=1):
        story_id = f"{int(time.time())}_{rank}"

        send_story_message(story, rank=rank, story_id=story_id, below_threshold=below_threshold)

        decision = wait_for_decision(story_id)

        if decision == "approve":
            print(f"Story #{rank} APPROVED (Checkpoint 1).")
            approved_stories.append(story)
        else:
            print(f"Story #{rank} REJECTED (Checkpoint 1).")

    print(f"\n=== Checkpoint 1 done. {len(approved_stories)} stor(y/ies) approved. ===")

    published_urls = []

    for i, story in enumerate(approved_stories, start=1):
        video_url = process_approved_story(story, i)
        if video_url:
            published_urls.append((story, video_url))

    print(f"\n=== Pipeline complete. {len(published_urls)} video(s) published. ===")
    for s, url in published_urls:
        print(f"  - {s['techcrunch_title']}")
        print(f"    {url}")

    return published_urls


if __name__ == "__main__":
    main()