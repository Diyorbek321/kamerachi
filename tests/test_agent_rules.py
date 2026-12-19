import pytest

from kamerachi.agent_rules import classify


@pytest.mark.parametrize(
    ("process", "title", "expected"),
    [
        ("POWERPNT.EXE", "Lesson 5.pptx - PowerPoint", "presentation"),
        ("chrome.exe", "Unit 3 - Google Slides - Google Chrome", "presentation"),
        ("msedge.exe", "English song - YouTube — Microsoft Edge", "video"),
        ("vlc.exe", "", "video"),
        ("AcroRd32.exe", "Grammar.pdf - Adobe Acrobat Reader", "document"),
        ("chrome.exe", "Gmail", "browser"),
        ("Telegram.exe", "Telegram", "other"),
        ("LockApp.exe", "", "idle"),
        ("", "", "idle"),
    ],
)
def test_classify(process: str, title: str, expected: str) -> None:
    assert classify(process, title) == expected
