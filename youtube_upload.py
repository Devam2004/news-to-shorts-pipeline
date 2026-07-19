"""
Final publish step: upload the approved video to YouTube as a Short.

First run will open a browser window asking you to log in with the
Google account tied to your channel and approve access. After that,
a local token file (token.pickle) is saved so future runs won't need
you to re-approve.

A video counts as a "Short" automatically if it's vertical (9:16),
under 60 seconds, and the title/description includes #Shorts --
no separate "Shorts API" exists, YouTube just auto-detects it.
"""

import os
import pickle

from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
CLIENT_SECRETS_FILE = "client_secret.json"
TOKEN_FILE = "token.pickle"


def get_authenticated_service():
    credentials = None

    if os.path.exists(TOKEN_FILE):
        with open(TOKEN_FILE, "rb") as token_file:
            credentials = pickle.load(token_file)

    if not credentials or not credentials.valid:
        if credentials and credentials.expired and credentials.refresh_token:
            credentials.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES)
            credentials = flow.run_local_server(port=0)

        with open(TOKEN_FILE, "wb") as token_file:
            pickle.dump(credentials, token_file)

    return build("youtube", "v3", credentials=credentials)


def upload_short(video_path, title, description, tags=None):
    youtube = get_authenticated_service()

    if "#shorts" not in title.lower() and "#shorts" not in description.lower():
        description = f"{description}\n\n#Shorts"

    body = {
        "snippet": {
            "title": title[:100],
            "description": description,
            "tags": tags or [],
            "categoryId": "28",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(video_path, chunksize=-1, resumable=True, mimetype="video/mp4")

    request = youtube.videos().insert(
        part="snippet,status",
        body=body,
        media_body=media,
    )

    print("Uploading to YouTube...")
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"  Upload progress: {int(status.progress() * 100)}%")

    video_id = response["id"]
    video_url = f"https://youtube.com/shorts/{video_id}"
    print(f"\nUpload complete: {video_url}")
    return video_url


if __name__ == "__main__":
    test_title = "Meta's New AI Tool Sparks Privacy Backlash"
    test_description = (
        "Meta just launched Muse Image, a new AI image generator -- but users "
        "are already raising concerns over how their personal photos are being used."
    )

    upload_short(
        video_path="final_short.mp4",
        title=test_title,
        description=test_description,
        tags=["AI", "Meta", "tech news", "privacy"],
    )