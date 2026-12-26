def make_chat_name(text: str, max_length: int = 25) -> str:
    """
    Generate a chat name from the first message based on the provided text string.
    If the text string is longer than max_length, it will be truncated.
    """
    name = " ".join(text.split())
    if not name:
        return "New Chat"
    if len(name) > max_length:
        return name[:max_length].rstrip() + "..."
    return name