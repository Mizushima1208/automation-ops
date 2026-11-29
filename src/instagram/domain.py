"""Interpret exact publication markers without exposing media identifiers."""
import re

def publication_counts(log_text):
    reels = re.findall(r'(?m)^\[post_story\] Reels DONE media_id=\d+\s*$', log_text)
    stories = re.findall(r'(?m)^\[post_story\] Story DONE(?: media_id=\d+)?\s*$', log_text)
    return len(reels), len(stories)
