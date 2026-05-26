import pytest
from nanobot.utils.helpers import preprocess_think

def test_preprocess_think_no_tags():
    text = "Hello, this is a normal message."
    assert preprocess_think(text) == text

def test_preprocess_think_closed_block():
    text = "<think>\nThinking about life...\nAnd everything else.\n</think>\n\nThis is the response."
    expected = "> **Thinking:**\n> Thinking about life...\n> And everything else.\n\nThis is the response."
    assert preprocess_think(text) == expected

def test_preprocess_think_closed_block_inline():
    text = "<think>Fast thinking</think>Ready!"
    expected = "> **Thinking:**\n> Fast thinking\n\nReady!"
    assert preprocess_think(text) == expected

def test_preprocess_think_streaming_block():
    text = "<think>\nThinking in progress"
    expected = "> **Thinking:**\n> \n> Thinking in progress"
    assert preprocess_think(text) == expected

def test_preprocess_think_empty():
    assert preprocess_think("") == ""
    assert preprocess_think(None) is None
