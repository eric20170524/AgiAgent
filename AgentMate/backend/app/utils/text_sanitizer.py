import re

def sanitize_for_tts(text: str) -> str:
    """
    Sanitizes text to make it suitable for Text-To-Speech (TTS) engines.
    Removes action tags, URLs, markdown formatting, emojis, and special characters,
    while preserving natural language (including CJK characters, names, places) and punctuation.
    """
    if not text:
        return ""

    # 1. Remove URLs (http://, https://, www.)
    text = re.sub(r'https?://\S+|www\.\S+', '', text)

    # 2. Remove Action/Thought tags enclosed in brackets or parentheses
    # E.g., [smiles], (sighs), *waves*, <action>
    # We remove anything between brackets if it's relatively short (< 50 chars) 
    # to avoid deleting long valid parenthetical sentences.
    text = re.sub(r'\[[^\]]{1,50}\]', '', text)
    text = re.sub(r'\([^\)]{1,50}\)', '', text)
    text = re.sub(r'【[^】]{1,50}】', '', text)
    text = re.sub(r'（[^）]{1,50}）', '', text)
    text = re.sub(r'<[^>]+>', '', text)
    
    # Remove asterisks actions like *smiles*, ignoring **bold**
    text = re.sub(r'(?<!\*)\*[^\*]{1,50}\*(?!\*)', '', text)

    # 3. Strip Markdown formatting symbols
    # Remove bold, italic, strikethrough, inline code
    text = re.sub(r'(\*\*|__|\*|_|~~|`+)', '', text)
    # Remove headers (#) and blockquotes (>) at the start of lines
    text = re.sub(r'^[#>\-\+\*]\s+', '', text, flags=re.MULTILINE)

    # 4. Remove Emojis (matching specific Emoji Unicode blocks)
    emoji_pattern = re.compile(
        r'['
        r'\U0001f600-\U0001f64f'  # emoticons
        r'\U0001f300-\U0001f5ff'  # symbols & pictographs
        r'\U0001f680-\U0001f6ff'  # transport & map symbols
        r'\U0001f700-\U0001f77f'  # alchemical symbols
        r'\U0001f780-\U0001f7ff'  # Geometric Shapes Extended
        r'\U0001f800-\U0001f8ff'  # Supplemental Arrows-C
        r'\U0001f900-\U0001f9ff'  # Supplemental Symbols and Pictographs
        r'\U0001fa00-\U0001fa6f'  # Chess Symbols
        r'\U0001fa70-\U0001faff'  # Symbols and Pictographs Extended-A
        r'\u2600-\u26ff'          # misc symbols
        r'\u2700-\u27bf'          # dingbats
        r']+',
        flags=re.UNICODE
    )
    text = emoji_pattern.sub('', text)
    
    # Remove some common symbols not caught by the block above
    text = re.sub(r'[©®™]', '', text)

    # 5. Clean up weird special characters but preserve punctuation
    text = re.sub(r'[@^&|~]', '', text)

    # 6. Normalize whitespace
    text = re.sub(r'\s+', ' ', text).strip()

    return text
